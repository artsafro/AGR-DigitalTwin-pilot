"""Pattern: new-case. Read one AGR stage. Neither this lookup nor a previously saved stop grants approval."""
from __future__ import annotations

import argparse
import json
import re

from dt_ai.core.io import digest, file_sha256, read_json
from dt_ai.intake.dry_pass import CATALOG, REPORT_SCHEMA
from dt_ai.intake.staged_review import staged_file, workspace

SCHEMA = "agr-scenario-plan/1"


def _command(commands, key):
    item = commands[key]
    result = dict(id=key, argv=item["argv"], access=item["access"],
                  required=item["input_schema"]["required"], description=item["description"])
    if item["access"] == "agent":
        result["mcp_name"] = item["mcp_name"]
    return result


def _stop(args, result):
    if args.stage is not None or not args.sha256:
        raise ValueError("Resume requires --sha256 and selects its own stage")
    raw = staged_file(args.resume, args.sha256).read_bytes()
    doc = read_json(raw)
    if (digest(raw) != args.sha256 or not isinstance(doc, dict)
            or doc.get("scenario") != result["scenario"] or doc.get("catalog_sha256") != result["catalog_sha256"]):
        raise ValueError("Stale plan or different scenario")
    if doc.get("schema") == SCHEMA:
        for key in ("job", "passport_sha256", "registry_sha256", "tags"):
            if doc.get(key) != result.get(key):
                raise ValueError(f"Changed plan scope: {key}")
        return doc["stage"]["id"]
    # A synthetic stop is navigation only. It cannot supply another job's decisions or arguments.
    if (doc.get("schema") != REPORT_SCHEMA or doc.get("status") != "fail" or not doc.get("failed_stage")
            or result["status"] != "contracted" or args.job is not None
            or not isinstance(doc.get("stages"), list) or not doc["stages"] or doc["stages"][-1]["id"] != doc["failed_stage"]
            or doc["stages"][-1]["status"] != "fail"):
        raise ValueError("Expected a stopped dry pass without a project binding")
    stop = {k: doc["missing"][k] for k in ("kind", "name")}
    if not all(isinstance(v, str) and 0 < len(v) <= 256 for v in stop.values()):
        raise ValueError("Invalid stop")
    if stop["kind"] not in ("command", "input", "operator"):
        raise ValueError("Unknown dry-pass stop")
    # Drop arbitrary file names and exception text from placeholder diagnostics.
    name = stop["name"].split(": ", 1)[0]
    if not re.fullmatch(r"[A-Za-z0-9_.:, -]+", name):
        raise ValueError("Malformed dry-pass stop name")
    result["stop"] = dict(kind=stop["kind"], name=name)
    return doc["failed_stage"]


def plan(args):
    raw = CATALOG.read_bytes()
    catalog = read_json(raw)
    cell = next((s for s in catalog["scenarios"] if s["id"] == args.scenario), None)
    if not cell or cell["status"] not in ("contracted", "planned") or not cell["stages"]:
        raise ValueError("Unknown, frozen or unsupported scenario")
    registry = CATALOG.with_name("scenarios.json").read_bytes()
    ids = [s["id"] for s in cell["stages"]]
    result = dict(schema=SCHEMA, advisory=True, scenario=args.scenario, status=cell["status"], stages=ids,
                  catalog_sha256=digest(raw), registry_sha256=digest(registry))
    if args.job is not None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.job):
            raise ValueError("Expected a single staged job ID")
        job = workspace() / "jobs" / args.job
        passport = job / "passport.json"
        if (passport.resolve(strict=True) != passport or not passport.is_file()
                or passport.stat().st_nlink != 1 or passport.stat().st_size > 1024 * 1024):
            raise ValueError("Expected a staged K1 passport without aliases")
        result.update(job=args.job, passport_sha256=file_sha256(passport), tags=args.tag)
    elif args.tag:
        raise ValueError("Use --tag with --job")
    if args.sha256 is not None and not args.resume:
        raise ValueError("Use --sha256 with --resume")
    stage = _stop(args, result) if args.resume is not None else (ids[0] if args.stage is None else args.stage)
    if stage not in ids:
        raise ValueError("Stage outside the chosen scenario")
    row = cell["stages"][ids.index(stage)]
    result.update(stage=row, commands=[_command(catalog["commands"], k) for k in row["commands"]],
                  advisories=[_command(catalog["commands"], k) for k in row.get("advisories", [])])
    if cell["status"] == "contracted":
        source = next(s for s in read_json(registry)["cells"] if s["id"] == args.scenario)
        contract = next(c for c in source["stage_contracts"] if c["id"] == stage)
        result.update(working=contract["working"], check=contract["check"],
                      trail=f"docs/scenarios/{args.scenario}/{stage}/CONTEXT.md",
                      fresh_fbx_prerequisite=source["fresh_fbx_prerequisite"])
    else:
        for key in ("prerequisites", "activation", "trail", "decisions", "config_keys"):
            if key in cell:
                result[key] = cell[key]
    if args.job is not None:
        from dt_ai.continuity.experience import related_jobs

        profile = args.scenario.split("-")[-1] if args.scenario.startswith(("oks-", "ground-")) else None
        result["experience"] = related_jobs(job, stage, profile=profile, tags=args.tag, scenario=args.scenario)
        if result["experience"]["status"] == "unavailable" or file_sha256(passport) != result["passport_sha256"]:
            raise ValueError("Check the staged passport, profile and query tags")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(prog="agr scenario-plan", description=__doc__, allow_abbrev=False)
    parser.add_argument("scenario")
    parser.add_argument("--stage")
    parser.add_argument("--job", help="staged job ID for advisory local references")
    parser.add_argument("--tag", action="append", default=[])
    parser.add_argument("--resume", help="staged plan or stopped dry-pass JSON under inputs/")
    parser.add_argument("--sha256")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(plan(args), ensure_ascii=False, allow_nan=False, separators=(",", ":")))
        return 0
    except (ValueError, OSError, KeyError, TypeError, IndexError, RecursionError, StopIteration) as exc:
        print(json.dumps(dict(status="blocked", reason=str(exc))))
        return 2
