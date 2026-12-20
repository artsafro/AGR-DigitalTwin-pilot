"""Dry pass: walk one catalogue scenario through the core stdio MCP like an OpenCode client (#2385).

Pattern: n/a | new-case: scenario gate that drives catalogue stages over MCP with fixture user answers.

The client lists the core tools, then for every stage of the scenario in catalogue order calls each
stage command with the fixture's arguments, checks the reply (exit code, declared result) and only
then moves on. A stage that shows a sheet (``png`` + ``sha256``) or needs a ``human_reply`` command
is a user stop: the fixture's answer for that stage is recorded with the sheet hash; it is not sent
to ``stage-decision`` (that path needs the operator's own session proof, D468).

A tool that several stages call needs its own arguments per stage: ``stage_calls.<stage>.<tool>``
overrides the flat ``calls.<tool>``, and a flat entry binds only the tool's first catalogue occurrence.
A later occurrence without its own entry stops the pass at that stage, naming ``stage_calls.<stage>.<tool>``
(#2414); an earlier call's arguments or output are never reused.

The pass stops at the first stage that cannot be completed and names what is missing:
``command`` (catalogue stage without an available command, or a tool the server does not list),
``input`` (fixture argument or user answer absent, or a CLI refusal) or ``operator`` (outside MCP) or ``scenario`` (no contracted
stages). Every call records its arguments, exit code, seconds and result file; ``stdout`` results are
written by the pass under the report directory, ``json_file`` results are the command's own file.

    python -m dt_ai.intake.dry_pass FIXTURE.json --workspace DIR --out NEW_REPORT.json

Exit 0 = every stage passed (gate green), 1 = the pass stopped (gate red, see ``missing``),
2 = the pass could not run (bad fixture, existing report, server start failure).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

from dt_ai.cli.master_qa import SCOPES as MASTER_QA_SCOPES
from dt_ai.core.io import file_sha256 as _sha

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / "docs/scenarios/stage-command-catalog.json"
FIXTURE_SCHEMA = "agr-dry-pass-fixture/1"
REPORT_SCHEMA = "agr-dry-pass/1"
_PLACEHOLDER = re.compile(r"\{(workspace|sha256:[^{}]+)\}")


class DryPassError(Exception):
    """The pass itself cannot run (exit 2); a stopped stage is a report, not this error."""


def _expand(value: Any, workspace: Path) -> Any:
    """Fill ``{workspace}`` and ``{sha256:<workspace-relative file>}`` in fixture strings."""
    if isinstance(value, dict):
        return {key: _expand(item, workspace) for key, item in value.items()}
    if isinstance(value, list):
        return [_expand(item, workspace) for item in value]
    if not isinstance(value, str):
        return value

    def fill(match: re.Match) -> str:
        token = match.group(1)
        if token == "workspace":
            return workspace.as_posix()
        target = workspace / token[len("sha256:"):]
        if not target.is_file():
            raise FileNotFoundError(f"{token[len('sha256:'):]} (fixture hash placeholder)")
        return _sha(target)

    return _PLACEHOLDER.sub(fill, value)


def load_fixture(path: Path) -> dict:
    def refuse(token):
        raise DryPassError(f"fixture holds a non-finite number {token}: {path}")

    fixture = json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=refuse)
    if not isinstance(fixture, dict) or fixture.get("schema") != FIXTURE_SCHEMA:
        raise DryPassError(f"fixture schema must be {FIXTURE_SCHEMA}: {path}")
    if not isinstance(fixture.get("scenario"), str) or not fixture["scenario"]:
        raise DryPassError("fixture needs a scenario id")
    for key in ("calls", "answers"):
        if not isinstance(fixture.get(key, {}), dict):
            raise DryPassError(f"fixture {key} must be an object")
        for name, item in fixture.get(key, {}).items():
            if not isinstance(item, dict):
                raise DryPassError(f"fixture {key}.{name} must be an object")
    scoped = fixture.get("stage_calls", {})
    if not isinstance(scoped, dict):
        raise DryPassError("fixture stage_calls must be an object")
    for stage_id, by_tool in scoped.items():
        if not isinstance(by_tool, dict):
            raise DryPassError(f"fixture stage_calls.{stage_id} must be an object")
        for name, item in by_tool.items():
            if not isinstance(item, dict):
                raise DryPassError(f"fixture stage_calls.{stage_id}.{name} must be an object")
    return fixture


def _scenario(catalog: dict, scenario_id: str) -> dict:
    found = [item for item in catalog.get("scenarios", []) if item.get("id") == scenario_id]
    if len(found) != 1:
        raise DryPassError(f"scenario {scenario_id!r} occurs {len(found)} times in the catalogue")
    return found[0]


def _occurrences(catalog: dict, scenario: dict) -> dict[str, list[str]]:
    """MCP tool -> stage ids that call it, in catalogue order (human replies are not MCP tools)."""
    found: dict[str, list[str]] = {}
    for stage in scenario.get("stages", []):
        for command_id in stage.get("commands", []):
            entry = catalog["commands"].get(command_id)
            if entry is not None and entry.get("access") == "agent" and entry.get("mcp_name"):
                found.setdefault(entry["mcp_name"], []).append(stage["id"])
    return found


def _stray_keys(catalog: dict, scenario: dict, fixture: dict) -> list[str]:
    """Fixture keys that no scenario call would use; an unmapped key is an error, never silently unused."""
    occurrences = _occurrences(catalog, scenario)
    stage_ids = {s["id"] for s in scenario.get("stages", [])}
    scoped = fixture.get("stage_calls", {})
    stray = sorted(set(fixture.get("calls", {})) - set(occurrences))
    stray += sorted(f"calls.{tool} (shadowed by stage_calls.{occurrences[tool][0]}.{tool})"
                    for tool in fixture.get("calls", {})
                    if tool in occurrences and tool in scoped.get(occurrences[tool][0], {}))
    for stage_id, by_tool in sorted(scoped.items()):
        if stage_id not in stage_ids:
            stray.append(f"stage_calls.{stage_id}")
            continue
        stray += sorted(f"stage_calls.{stage_id}.{tool}" for tool in by_tool
                        if stage_id not in occurrences.get(tool, []))
    stray += sorted(f"answers.{key}" for key in set(fixture.get("answers", {})) - stage_ids)
    return stray


def _arguments(fixture: dict, occurrences: dict, stage_id: str, name: str, used: set) -> tuple[Any, str, str | None]:
    """Raw fixture arguments for ``name`` at ``stage_id``, the key that names them, and a stop reason."""
    key = f"stage_calls.{stage_id}.{name}"
    if (stage_id, name) in used:
        return None, key, f"stage {stage_id} calls {name} more than once; fixture arguments cannot be scoped per call"
    used.add((stage_id, name))
    scoped = fixture.get("stage_calls", {}).get(stage_id, {})
    if name in scoped:
        return scoped[name], key, None
    first = occurrences.get(name, [stage_id])[0]
    if first != stage_id:
        return None, key, (f"{name} repeats at stage {stage_id}; the flat calls.{name} binds only its first "
                           f"occurrence (stage {first})")
    return fixture.get("calls", {}).get(name), name, None


def _result_file(entry: dict, arguments: dict) -> Path | None:
    result = entry["result"]
    if result["channel"] != "json_file":
        return None
    base = Path(arguments[result["parameter"]])
    base = base if base.is_absolute() else ROOT / base
    return base / result["relative_path"] if "relative_path" in result else base.with_name(base.name + result["suffix"])


def _reason(payload: dict) -> str:
    for key in ("error", "stdout", "stderr"):
        text = payload.get(key)
        if isinstance(text, str) and text.strip():
            return text.strip()[-600:]
    result = payload.get("result")
    if isinstance(result, dict) and isinstance(result.get("reason"), str) and result["reason"].strip():
        return result["reason"].strip()[-600:]
    return f"exit {payload.get('exit_code')}"


async def _walk(session, catalog: dict, scenario: dict, fixture: dict, workspace: Path, results: Path) -> dict:
    tools = {tool.name: tool for tool in (await session.list_tools()).tools}
    stages, missing, failed_stage = [], None, None
    occurrences, used = _occurrences(catalog, scenario), set()
    answers = fixture.get("answers", {})
    pending = list(scenario["stages"])
    while pending and missing is None:
        stage = pending.pop(0)
        record: dict[str, Any] = {"id": stage["id"], "status": "pass", "calls": [], "answer": None}
        stages.append(record)
        if stage.get("status") != "available":
            missing = {"kind": "command", "name": stage.get("missing_command") or stage["id"],
                       "reason": f"catalogue stage status {stage.get('status')!r}", "issue": stage.get("issue_url")}
        elif not stage.get("commands"):
            missing = {"kind": "command", "name": stage["id"], "reason": "available stage lists no commands"}
        sheet = None
        needs_answer = False
        proposal = None
        inspected_source = None
        answer = answers.get(stage["id"])
        answered = isinstance(answer, dict) and isinstance(answer.get("text"), str) and bool(answer["text"].strip())
        for command_id in [] if missing else stage.get("commands", []):
            entry = catalog["commands"].get(command_id)
            if entry is None:
                missing = {"kind": "command", "name": command_id, "reason": "stage names a command absent from the catalogue"}
                break
            if entry.get("access") == "operator":
                missing = {"kind": "operator", "name": command_id, "reason": "operator evidence required outside MCP"}
                break
            if entry.get("access") == "human_reply":
                needs_answer = True  # the operator's reply path, never an MCP tool
                if not answered:
                    break  # report the missing reply before any dependent tool
                continue
            name = entry["mcp_name"]
            if name not in tools:
                missing = {"kind": "command", "name": " ".join(entry["argv"]), "reason": f"core MCP does not list tool {name}"}
                break
            raw, key, refused = _arguments(fixture, occurrences, stage["id"], name, used)
            if refused is not None:
                missing = {"kind": "input", "name": key, "reason": refused}
                break
            try:
                arguments = _expand(raw, workspace) if raw is not None else None
            except FileNotFoundError as exc:
                missing = {"kind": "input", "name": f"{key}: {exc}", "reason": "fixture placeholder file is absent"}
                break
            absent = sorted(set(tools[name].inputSchema.get("required", [])) - set(arguments or {}))
            if arguments is None or absent:
                missing = {"kind": "input", "name": ", ".join(f"{key}.{item}" for item in absent) or key,
                           "reason": "fixture gives no arguments for this call"}
                break
            qa_profile = MASTER_QA_SCOPES.get(scenario["id"]) if name == "master_qa" else None
            if qa_profile and arguments.get("scope") != scenario["id"]:
                missing = {"kind": "input", "name": f"{key}.scope",
                           "reason": f"master QA requires scope {scenario['id']}"}
                break
            if name == "stage_sheet" and scenario["id"] in ("oks-vpm", "oks-npm"):
                # An explicit second call can still copy the first call's stage number.
                required = {"scene-prepare": "0", "inspect": "3"}.get(stage["id"])
                if required is not None and arguments.get("stage") != required:
                    missing = {"kind": "input", "name": f"{key}.stage",
                               "reason": f"{stage['id']} requires sheet stage {required}"}
                    break
            if name == "gate1_check" and proposal is not None:
                pins = {"job": proposal["job"], "scenario": scenario["id"], "stage": "body",
                        "sheet_sha256": sheet, "parts_sha256": proposal["parts"], "source_sha256": proposal["source"]}
                if (not all(pins.values()) or (inspected_source and inspected_source != pins["source_sha256"])
                        or any(arguments.get(k, v) != v for k, v in pins.items())):
                    missing = {"kind": "input", "name": name, "reason": "scope differs from the displayed proposal"}
                    break
                arguments.update(pins)
            started = time.perf_counter()
            reply = (await session.call_tool(name, arguments)).model_dump()
            seconds = round(time.perf_counter() - started, 3)
            payload = reply.get("structuredContent") or {}
            call = {"tool": name, "argv": entry["argv"], "arguments": arguments, "exit_code": payload.get("exit_code"),
                    "is_error": bool(reply.get("isError")), "seconds": seconds, "result_file": None, "result_sha256": None}
            record["calls"].append(call)
            if reply.get("isError") or payload.get("exit_code") != 0 or payload.get("result") is None:
                missing = {"kind": "input", "name": name, "reason": _reason(payload)}
                break
            target = _result_file(entry, arguments)
            if target is None:
                target = results / f"{len([c for s in stages for c in s['calls']]):02d}-{name}.json"
                target.write_text(json.dumps(payload["result"], ensure_ascii=False, indent=1), encoding="utf-8")
            if not target.is_file():
                missing = {"kind": "input", "name": name, "reason": f"declared result file is absent: {target}"}
                break
            call["result_file"], call["result_sha256"] = str(target), _sha(target)
            if qa_profile:
                scope = payload["result"].get("scope")
                if (not isinstance(scope, dict) or scope.get("cell") != scenario["id"]
                        or scope.get("stage") != stage["id"] or scope.get("xview_profile") != qa_profile):
                    missing = {"kind": "input", "name": f"{key}.scope",
                               "reason": f"master QA receipt must match {scenario['id']}/{stage['id']} ({qa_profile})"}
                    break
            if name == "inspect":
                inspected_source = payload["result"].get("source_sha256")
            if name == "stage_sheet":
                expected = arguments["stage"]
                actual = payload["result"].get("stage")
                if actual != expected or payload["result"].get("requested_stage") != expected:
                    missing = {"kind": "input", "name": f"{key}.stage",
                               "reason": f"requested stage {expected}, returned stage {actual}; check split acceptance"}
                    break
                if actual == "3":
                    inputs = payload["result"].get("inputs", {})
                    proposal = {"job": Path(arguments["job"]).name, "source": inputs.get("source"),
                                "parts": inputs.get("parts")}
            if isinstance(payload["result"].get("png"), str) and isinstance(payload["result"].get("sha256"), str):
                sheet = payload["result"]["sha256"]
                needs_answer = True
        if missing is None and not needs_answer and stage["id"] in answers:
            missing = {"kind": "input", "name": f"answers.{stage['id']}",
                       "reason": "fixture supplies an answer for a stage without a user stop"}
        if missing is None and needs_answer:
            if not answered:
                missing = {"kind": "input", "name": f"answer:{stage['id']}", "reason": "user stop without a fixture answer"}
            else:
                record["answer"] = {"text": answer["text"], "sheet_sha256": sheet}
        if missing is not None:
            record["status"] = "fail"
            failed_stage = stage["id"]
    not_reached = [{"id": item["id"], "status": item.get("status"), "missing_command": item.get("missing_command")}
                   for item in pending]
    return {"stages": stages, "missing": missing, "failed_stage": failed_stage, "not_reached": not_reached}


def _resume_gate1(scenario: dict, fixture: dict, workspace: Path) -> tuple[dict, dict]:
    """Recheck a displayed proposal without regenerating it or replaying an operator reply.

    Only the two read-only commands receive arguments. The first body call remains an explicit
    stop. This verifies the handoff, never the upstream intake, downstream construction or release.
    """
    stages = scenario["stages"]
    ids = [stage["id"] for stage in stages]
    if scenario["id"] not in ("oks-npm", "oks-vpm") or "inspect" not in ids:
        raise DryPassError("Gate 1 resume requires a contracted OKS profile")
    i = ids.index("inspect")
    if (ids[i:i+2] != ["inspect", "body"]
            or stages[i]["commands"] != ["inspect", "stage-sheet", "stage-decision", "gate1-check"]):
        raise DryPassError("unexpected Gate 1 route")
    calls = fixture.get("calls", {})
    if set(calls) != {"inspect", "gate1_check"} or fixture.get("answers") or fixture.get("stage_calls"):
        raise DryPassError("resume accepts only calls.inspect and calls.gate1_check, without answers")
    inspect = _expand(calls["inspect"], workspace)
    gate = calls["gate1_check"]
    if gate.get("scenario") != scenario["id"] or gate.get("stage") != "body":
        raise DryPassError("Gate 1 scenario or body stage mismatch")
    for name, digest in (("source_sha256", inspect.get("source_sha256")),
                         ("sheet_sha256", gate.get("sheet_sha256")), ("parts_sha256", gate.get("parts_sha256"))):
        if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
            raise DryPassError(f"resume requires a pinned {name}")
    if gate.get("source_sha256", inspect["source_sha256"]) != inspect["source_sha256"]:
        raise DryPassError("conflicting source_sha256")
    resume = {**stages[i], "commands": ["inspect", "gate1-check"]}
    return ({**scenario, "stages": [resume, *stages[i+1:]]},
            {**fixture, "calls": {"inspect": inspect, "gate1_check": {**gate, "source_sha256": inspect["source_sha256"]}}})


def run(fixture_path: Path, workspace: Path, out: Path, *, catalog_path: Path = CATALOG,
        env: dict | None = None, limit: float = 600, resume_gate1: bool = False) -> dict:
    """Run the pass and write ``out``; return the report."""
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    started = time.perf_counter()
    fixture = load_fixture(fixture_path)
    workspace = Path(workspace).resolve()
    out = Path(out).resolve()
    catalog_path = Path(catalog_path).resolve()
    if not workspace.is_dir():
        raise DryPassError(f"workspace is not a directory: {workspace}")
    results = Path(str(out) + ".results")
    if os.path.lexists(out) or os.path.lexists(results) or out in (Path(fixture_path).resolve(), catalog_path):
        raise DryPassError(f"report must be a new file (exists or is an input): {out}")
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    scenario = _scenario(catalog, fixture["scenario"])
    if resume_gate1:
        if catalog_path != CATALOG.resolve():
            raise DryPassError("Gate 1 resume requires the checked-in catalogue")
        scenario, fixture = _resume_gate1(scenario, fixture, workspace)
    # An unmapped fixture key is an error naming it, never silently unused.
    stray = _stray_keys(catalog, scenario, fixture)
    if stray:
        raise DryPassError(f"fixture keys outside scenario {scenario['id']}: {', '.join(stray)}")
    report: dict[str, Any] = {"schema": REPORT_SCHEMA, "scenario": scenario["id"], "catalog_sha256": _sha(catalog_path),
                              "fixture_sha256": _sha(Path(fixture_path)), "status": "fail"}
    if scenario.get("status") != "contracted" or not scenario.get("stages"):
        walk = {"stages": [], "failed_stage": None, "not_reached": [],
                "missing": {"kind": "scenario", "name": scenario["id"],
                            "reason": scenario.get("reason") or f"scenario status {scenario.get('status')!r}"}}
    else:
        results.mkdir(parents=True)
        params = StdioServerParameters(command=sys.executable, args=["-m", "dt_ai.cli.core_mcp", "--catalog", str(catalog_path)],
                                       cwd=ROOT, env={**(os.environ if env is None else env), "AGR_INTAKE_ROOT": str(workspace)})

        async def exercise():
            with anyio.fail_after(limit):
                async with stdio_client(params) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        return await _walk(session, catalog, scenario, fixture, workspace, results)

        walk = anyio.run(exercise)
    if resume_gate1:
        report["resume"] = {"checkpoint": "gate1", "rechecked": ["inspect", "gate1_check"],
                            "verified": walk["failed_stage"] == "body"}
    report.update(walk)
    report["status"] = "pass" if walk["missing"] is None else "fail"
    report["seconds"] = round(time.perf_counter() - started, 3)
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = Path(str(out) + ".partial")
    partial.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(partial, out)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m dt_ai.intake.dry_pass", description="Dry pass of a catalogue scenario over the core MCP")
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--workspace", type=Path, required=True, help="operator-staged AGR_INTAKE_ROOT")
    parser.add_argument("--out", type=Path, required=True, help="new report JSON")
    parser.add_argument("--resume-gate1", action="store_true",
                        help="recheck a pinned project sheet and stop at the first body input")
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    args = parser.parse_args(argv)
    try:
        report = run(args.fixture, args.workspace, args.out, catalog_path=args.catalog, resume_gate1=args.resume_gate1)
    except (DryPassError, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"schema": REPORT_SCHEMA, "status": "error", "reason": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({key: report[key] for key in ("status", "scenario", "failed_stage", "missing", "seconds")},
                     ensure_ascii=False))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
