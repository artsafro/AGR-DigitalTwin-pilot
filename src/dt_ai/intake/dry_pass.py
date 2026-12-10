"""Dry pass: walk one catalogue scenario through the core stdio MCP like an OpenCode client (#2385).

Pattern: n/a | new-case: scenario gate that drives catalogue stages over MCP with fixture user answers.

The client lists the core tools, then for every stage of the scenario in catalogue order calls each
stage command with the fixture's arguments, checks the reply (exit code, declared result) and only
then moves on. A stage that shows a sheet (``png`` + ``sha256``) or needs a ``human_reply`` command
is a user stop: the fixture's answer for that stage is recorded with the sheet hash; it is not sent
to ``stage-decision`` (that path needs the operator's own session proof, D468).

The pass stops at the first stage that cannot be completed and names what is missing:
``command`` (catalogue stage without an available command, or a tool the server does not list),
``input`` (fixture argument or user answer absent, or a CLI refusal) or ``scenario`` (no contracted
stages). Every call records its arguments, exit code, seconds and result file; ``stdout`` results are
written by the pass under the report directory, ``json_file`` results are the command's own file.

    python -m dt_ai.intake.dry_pass FIXTURE.json --workspace DIR --out NEW_REPORT.json

Exit 0 = every stage passed (gate green), 1 = the pass stopped (gate red, see ``missing``),
2 = the pass could not run (bad fixture, existing report, server start failure).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / "docs/scenarios/stage-command-catalog.json"
FIXTURE_SCHEMA = "agr-dry-pass-fixture/1"
REPORT_SCHEMA = "agr-dry-pass/1"
_PLACEHOLDER = re.compile(r"\{(workspace|sha256:[^{}]+)\}")


class DryPassError(Exception):
    """The pass itself cannot run (exit 2); a stopped stage is a report, not this error."""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
    return fixture


def _scenario(catalog: dict, scenario_id: str) -> dict:
    found = [item for item in catalog.get("scenarios", []) if item.get("id") == scenario_id]
    if len(found) != 1:
        raise DryPassError(f"scenario {scenario_id!r} occurs {len(found)} times in the catalogue")
    return found[0]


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
    return f"exit {payload.get('exit_code')}"


async def _walk(session, catalog: dict, scenario: dict, fixture: dict, workspace: Path, results: Path) -> dict:
    tools = {tool.name: tool for tool in (await session.list_tools()).tools}
    stages, missing, failed_stage = [], None, None
    calls = fixture.get("calls", {})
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
        for command_id in [] if missing else stage.get("commands", []):
            entry = catalog["commands"].get(command_id)
            if entry is None:
                missing = {"kind": "command", "name": command_id, "reason": "stage names a command absent from the catalogue"}
                break
            if entry.get("access") == "human_reply":
                needs_answer = True  # the operator's reply path, never an MCP tool
                continue
            name = entry["mcp_name"]
            if name not in tools:
                missing = {"kind": "command", "name": " ".join(entry["argv"]), "reason": f"core MCP does not list tool {name}"}
                break
            try:
                arguments = _expand(calls[name], workspace) if name in calls else None
            except FileNotFoundError as exc:
                missing = {"kind": "input", "name": f"{name}: {exc}", "reason": "fixture placeholder file is absent"}
                break
            absent = sorted(set(tools[name].inputSchema.get("required", [])) - set(arguments or {}))
            if arguments is None or absent:
                missing = {"kind": "input", "name": ", ".join(f"{name}.{key}" for key in absent) or name,
                           "reason": "fixture gives no arguments for this call"}
                break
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
            if isinstance(payload["result"].get("png"), str) and isinstance(payload["result"].get("sha256"), str):
                sheet = payload["result"]["sha256"]
                needs_answer = True
        if missing is None and needs_answer:
            answer = answers.get(stage["id"])
            if not isinstance(answer, dict) or not isinstance(answer.get("text"), str) or not answer["text"].strip():
                missing = {"kind": "input", "name": f"answer:{stage['id']}", "reason": "user stop without a fixture answer"}
            else:
                record["answer"] = {"text": answer["text"], "sheet_sha256": sheet}
        if missing is not None:
            record["status"] = "fail"
            failed_stage = stage["id"]
    not_reached = [{"id": item["id"], "status": item.get("status"), "missing_command": item.get("missing_command")}
                   for item in pending]
    return {"stages": stages, "missing": missing, "failed_stage": failed_stage, "not_reached": not_reached}


def run(fixture_path: Path, workspace: Path, out: Path, *, catalog_path: Path = CATALOG,
        env: dict | None = None, limit: float = 600) -> dict:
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
    # An unmapped fixture key is an error naming it, never silently unused.
    tools = {catalog["commands"][c]["mcp_name"] for s in scenario.get("stages", []) for c in s.get("commands", [])
             if c in catalog["commands"]}
    stray = sorted(set(fixture.get("calls", {})) - tools) + sorted(
        f"answers.{key}" for key in set(fixture.get("answers", {})) - {s["id"] for s in scenario.get("stages", [])})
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
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    args = parser.parse_args(argv)
    try:
        report = run(args.fixture, args.workspace, args.out, catalog_path=args.catalog)
    except (DryPassError, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"schema": REPORT_SCHEMA, "status": "error", "reason": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({key: report[key] for key in ("status", "scenario", "failed_stage", "missing", "seconds")},
                     ensure_ascii=False))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
