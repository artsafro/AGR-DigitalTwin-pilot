"""new-case: catalog-driven stdio tools and direct AGR CLI parity."""
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from dt_ai.cli import core_mcp
from test_stage_sheet_2284 import staged_bootstrap  # noqa: F401 - pytest fixture

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "docs/scenarios/stage-command-catalog.json"


def _session(catalog, env, body, limit=240):
    async def exercise():
        params = StdioServerParameters(command=sys.executable, args=["-m", "dt_ai.cli.core_mcp", "--catalog", str(catalog)],
                                       cwd=ROOT, env=env)
        with anyio.fail_after(limit):
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    return await body(session)
    return anyio.run(exercise)


def _snapshot(root: Path):
    return sorted((str(p.relative_to(root)), p.is_file() and p.read_bytes()) for p in root.rglob("*"))


def _refusal_request(schema: dict, missing: Path) -> dict:
    """Schema-valid input that names only absent paths, so every CLI must refuse without writing."""
    request = {}
    for name, prop in schema["properties"].items():
        if "enum" in prop:
            request[name] = prop["enum"][0]
        elif "const" in prop:
            request[name] = prop["const"]
        elif prop.get("type") == "boolean":
            request[name] = False
        elif prop.get("type") in ("number", "integer"):
            # Integration 2026-12-10: mesh_quality (#2391) brings the first numeric input (cell_m > 0).
            request[name] = 1
        elif "pattern" in prop and "64" in prop["pattern"]:
            request[name] = "0" * 64
        elif "pattern" in prop and "inputs" in prop["pattern"]:
            request[name] = "inputs/absent.fbx"
        elif "pattern" in prop:
            request[name] = "absentjob"
        elif prop.get("type") == "array":
            request[name] = ["absent"]
        elif name == "floor":
            request[name] = "1.0..2.0"
        else:
            request[name] = str(missing / name)
    return request


def test_every_agent_command_of_the_checked_catalog_is_listed_and_answers(tmp_path):
    catalog = json.loads(CATALOG.read_bytes())["commands"]
    agent = {entry["mcp_name"]: entry for entry in catalog.values() if entry["access"] == "agent"}
    assert "stage_bootstrap" in agent and "stage_decision" not in agent
    env = {**os.environ, "PYTHONUTF8": "1", "AGR_INTAKE_ROOT": str(tmp_path)}
    before = _snapshot(tmp_path)
    missing = tmp_path / "absent"

    async def body(session):
        listed = {tool.name: tool for tool in (await session.list_tools()).tools}
        assert set(listed) == set(agent)
        answers = {}
        for name, entry in agent.items():
            assert listed[name].inputSchema == entry["input_schema"]
            wire = (await session.call_tool(name, _refusal_request(entry["input_schema"], missing))).model_dump()
            answers[name] = wire["structuredContent"]
            assert "error" not in wire["structuredContent"], (name, wire["structuredContent"])
            assert str(wire["structuredContent"]["exit_code"]) in entry["exit_codes"], (name, wire)
            assert wire["isError"] == (wire["structuredContent"]["exit_code"] != 0)
        return answers

    answers = _session(CATALOG, env, body)
    # The read-only MAF plan takes no paths, so no missing input can fail this query.
    maf = answers.pop("maf_plan")
    assert maf["exit_code"] == 0 and maf["result"]["status"] == "plan_only" and not maf["result"]["passed"]
    assert all(answer["exit_code"] != 0 for answer in answers.values()), answers
    assert _snapshot(tmp_path) == before


def test_lowering_follows_catalog_argv_and_refuses_option_like_values():
    commands = core_mcp.load_commands(CATALOG)
    assert core_mcp._arguments(commands["scene_prepare"], {"source": "a.fbx", "out": "split"}) == [
        "scene", "prepare", "a.fbx", "--out", "split"]
    assert core_mcp._arguments(commands["stage_sheet"], {"job": "J", "stage": "0", "out": "o", "plan_only": True}) == [
        "stage-sheet", "J", "0", "--out", "o", "--plan-only"]
    for bad in ({"source": "--help", "out": "split"}, {"source": "a.fbx", "out": "-x"},
                {"source": "a.fbx", "out": "split", "extra": "1"}, {"source": "", "out": "split"},
                {"source": "a\x00b", "out": "split"}, {"source": 1.5, "out": "split"}):
        with pytest.raises(Exception):
            core_mcp._arguments(commands["scene_prepare"], bad)


class _Fake:
    def __init__(self, code=0, stdout="", write=None):
        self.code, self.stdout, self.write, self.calls = code, stdout, write, []

    def __call__(self, argv):
        self.calls.append(argv)
        if self.write:
            path, data = self.write
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")
        return subprocess.CompletedProcess(argv, self.code, self.stdout, "")


CENSUS = {"schema": "agr-scene-census/1", "source_sha256": "a" * 64, "objects": [{}], "unclassified": [], "dropped": []}


def test_json_file_result_reads_only_a_fresh_declared_file(tmp_path):
    commands = core_mcp.load_commands(CATALOG)
    prepare = commands["scene_prepare"]
    out = tmp_path / "split"
    request = {"source": str(tmp_path / "a.fbx"), "out": str(out)}

    fresh = _Fake(code=1, write=(out / "census.json", CENSUS))
    payload, failed = core_mcp.execute(prepare, request, fresh)
    assert payload == {"exit_code": 1, "result": CENSUS} and failed and len(fresh.calls) == 1

    stale = _Fake(code=0)  # census.json from the previous call is still there
    payload, failed = core_mcp.execute(prepare, request, stale)
    assert failed and "exists" in payload["error"] and stale.calls == []

    absent = _Fake(code=0)
    payload, failed = core_mcp.execute(prepare, {**request, "out": str(tmp_path / "other")}, absent)
    assert failed and payload["result"] is None and "error" in payload

    invalid = _Fake(code=0, write=(tmp_path / "third/census.json", {**CENSUS, "objects": []}))
    payload, failed = core_mcp.execute(prepare, {**request, "out": str(tmp_path / "third")}, invalid)
    assert failed and "contract" in payload["error"]

    ucx = commands["ucx"]
    target = tmp_path / "col.fbx"
    report = {"command": "agr ucx", "decision": "D330", "target": "Main", "out": str(target),
              "steps": {"build": {}, "readback": {}}}
    suffix = _Fake(code=0, write=(tmp_path / "col.fbx.agr_ucx.json", report))
    payload, failed = core_mcp.execute(ucx, {"model": str(tmp_path / "m.fbx"), "out": str(target), "target": "Main"}, suffix)
    assert payload == {"exit_code": 0, "result": report} and not failed and suffix.calls


def test_exit_outside_result_codes_keeps_output_without_contract_and_undeclared_exit_fails(tmp_path):
    commands = core_mcp.load_commands(CATALOG)
    inspect = commands["inspect"]
    request = {"manifest": str(tmp_path / "m.json")}
    payload, failed = core_mcp.execute(inspect, request, _Fake(code=1, stdout="diagnostic text"))
    assert payload == {"exit_code": 1, "result": None, "stdout": "diagnostic text"} and failed
    payload, failed = core_mcp.execute(inspect, request, _Fake(code=7, stdout="{}"))
    assert failed and "Undeclared" in payload["error"]
    payload, failed = core_mcp.execute(inspect, request, _Fake(code=0, stdout="not json"))
    assert failed and "contract" in payload["error"]


def test_stdio_catalog_only_exposes_agent_tools_and_preserves_cli_results(tmp_path, staged_bootstrap):  # noqa: F811
    job, _, _ = staged_bootstrap
    package = tmp_path / "empty package.zip"
    with zipfile.ZipFile(package, "x"):
        pass
    cases = {
        "validate_package": (["validate"], {"target": str(package), "profile": "npm", "json": True}, [0, 1]),
        "stage_bootstrap": (["stage-bootstrap"], {"job": job.name, "source": "inputs/incoming.fbx"}, [0, 2]),
    }
    options = {"profile": {"option": "--profile"}, "json": {"option": "--json", "kind": "flag"}}
    commands = {}
    env = {**os.environ, "PYTHONUTF8": "1", "AGR_INTAKE_ROOT": str(tmp_path)}
    expected = {}
    for name, (argv, request, exits) in cases.items():
        commands[name] = {
            "mcp_name": name, "description": name, "access": "agent", "argv": ["agr", *argv],
            "input_schema": {"type": "object", "properties": {key: {"type": "boolean" if key == "json" else "string"}
                                                              for key in request},
                             "required": list(request), "additionalProperties": False},
            "bindings": [{"parameter": key, **options.get(key, {})} for key in request],
            "result": {"channel": "stdout", "schema": {"type": "object"}, "codes": exits},
            "exit_codes": {str(code): "expected" for code in exits},
        }
        tokens = [token for key, value in request.items()
                  for token in ([options[key]["option"]] if value is True else [options[key]["option"], value]
                                if key in options else [value])]
        cli = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", *argv, *tokens], cwd=ROOT,
                             env=env, capture_output=True, encoding="utf-8")
        assert cli.returncode in exits, cli.stderr
        expected[name] = {"exit_code": cli.returncode, "result": json.loads(cli.stdout)}
    assert expected["stage_bootstrap"]["exit_code"] == 0
    config = job / "stage-sheet.json"
    original_config = config.read_bytes()
    config.unlink()  # reset the test-owned job, not another agent's state
    for name, access in {"human_reply": "human_reply", "operator": "operator", "unknown": "UNKNOWN",
                         "missing": None, "mislabelled": "agent"}.items():
        commands[name] = {**commands["stage_bootstrap"], "mcp_name": name, "access": access}
        if name == "mislabelled":
            commands[name]["argv"] = ["agr", "stage-decision"]
        if access is None:
            del commands[name]["access"]
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"version": 1, "scenarios": [], "commands": commands}), encoding="utf-8")

    async def body(session):
        assert {tool.name for tool in (await session.list_tools()).tools} == set(cases)
        for name in set(commands) - set(cases):
            stale_reply = {"who": "forged", "text": "Да", "sheet": "0" * 64}
            assert (await session.call_tool(name, stale_reply)).model_dump()["isError"]
        for name, (_, request, _) in cases.items():
            assert (await session.call_tool(name, {**request, "argv": ["stage-decision"]})).model_dump()["isError"]
            assert (await session.call_tool(name, {key: "--help" for key in request})).model_dump()["isError"]
            wire = (await session.call_tool(name, request)).model_dump()
            assert wire["isError"] == (expected[name]["exit_code"] != 0)
            assert wire["structuredContent"] == expected[name]
        repeated = (await session.call_tool("stage_bootstrap", cases["stage_bootstrap"][1])).model_dump()
        assert repeated["isError"] and repeated["structuredContent"]["exit_code"] == 2

    _session(catalog, env, body, limit=60)
    assert config.read_bytes() == original_config
    assert not (job / "gate1").exists()


def test_checked_catalog_bootstrap_over_stdio_matches_direct_cli(tmp_path, staged_bootstrap):  # noqa: F811
    job, _, _ = staged_bootstrap
    env = {**os.environ, "PYTHONUTF8": "1", "AGR_INTAKE_ROOT": str(tmp_path)}
    request = {"job": job.name, "source": "inputs/incoming.fbx"}
    direct = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "stage-bootstrap", *request.values()],
                            cwd=ROOT, env=env, capture_output=True, encoding="utf-8")
    assert direct.returncode == 0, direct.stderr
    config = job / "stage-sheet.json"
    published = config.read_bytes()
    config.unlink()

    async def body(session):
        first = (await session.call_tool("stage_bootstrap", request)).model_dump()
        second = (await session.call_tool("stage_bootstrap", request)).model_dump()
        return first, second

    first, second = _session(CATALOG, env, body, limit=60)
    assert not first["isError"] and first["structuredContent"] == {"exit_code": 0, "result": json.loads(direct.stdout)}
    assert second["isError"] and second["structuredContent"]["exit_code"] == 2
    assert second["structuredContent"]["result"] is None and "already exists" in second["structuredContent"]["stdout"]
    assert config.read_bytes() == published


@pytest.mark.parametrize("key", ["validate-npm", "validate-site-npm", "npm-ids", "ground-repair-check", "twin-review", "stage-study"])
def test_mislabeled_validation_stays_operator_owned(tmp_path, key):
    doc = json.loads(CATALOG.read_bytes())
    entry = doc["commands"][key]
    if key in {"ground-repair-check", "twin-review", "stage-study"}:
        entry["bindings"].append({"parameter": "out", "option": "--out"})
        entry["input_schema"]["properties"]["out"] = {"type": "string"}
    entry["access"] = "agent"
    doc["commands"]["renamed"] = dict(entry, mcp_name="renamed")
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(doc))
    assert not {entry["mcp_name"], "renamed"}.intersection(core_mcp.load_commands(path))
