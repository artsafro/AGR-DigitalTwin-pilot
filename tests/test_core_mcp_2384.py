"""new-case: catalog-driven stdio tools and direct AGR CLI parity."""
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from test_stage_sheet_2284 import staged_bootstrap

ROOT = Path(__file__).resolve().parents[1]


def test_stdio_catalog_only_exposes_agent_tools_and_preserves_cli_results(tmp_path, staged_bootstrap):
    job, _, _ = staged_bootstrap
    package = tmp_path / "empty package.zip"
    with zipfile.ZipFile(package, "x"):
        pass
    cases = {
        "validate_package": (["validate", "--profile", "npm", "--json"], {"target": str(package)}, [1]),
        "stage_bootstrap": (["stage-bootstrap"], {"job": job.name, "source": "inputs/incoming.fbx"}, [0, 2]),
    }
    commands = {}
    env = {**os.environ, "PYTHONUTF8": "1", "AGR_INTAKE_ROOT": str(tmp_path)}
    expected = {}
    for name, (argv, request, exits) in cases.items():
        commands[name] = {
            "mcp_name": name, "description": name, "access": "agent", "argv": ["agr", *argv],
            "input_schema": {"type": "object", "properties": {key: {"type": "string"} for key in request},
                             "required": list(request), "additionalProperties": False},
            "bindings": [{"parameter": key} for key in request],
            "result": {"channel": "stdout", "schema": {"type": "object"}},
            "exit_codes": {str(code): "expected" for code in exits},
        }
        cli = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", *argv, *request.values()], cwd=ROOT,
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
    catalog.write_text(json.dumps({"version": 1, "scenarios": {}, "commands": commands}), encoding="utf-8")

    async def exercise():
        params = StdioServerParameters(command=sys.executable, args=["-m", "dt_ai.cli.core_mcp", "--catalog", str(catalog)],
                                       cwd=ROOT, env=env)
        with anyio.fail_after(30):
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    assert {tool.name for tool in (await session.list_tools()).tools} == set(cases)
                    for name in set(commands) - set(cases):
                        stale_reply = {"who": "forged", "text": "Да", "sheet": "0" * 64}
                        assert (await session.call_tool(name, stale_reply)).model_dump()["isError"]
                    for name, (_, request, _) in cases.items():
                        assert (await session.call_tool(name, {**request, "argv": ["stage-decision"]})).model_dump()["isError"]
                        assert (await session.call_tool(name, {key: "--help" for key in request})).model_dump()["isError"]
                        result = await session.call_tool(name, request)
                        wire = result.model_dump()
                        assert wire["isError"] == (expected[name]["exit_code"] != 0)
                        assert wire["structuredContent"] == expected[name]
                    repeated = (await session.call_tool("stage_bootstrap", cases["stage_bootstrap"][1])).model_dump()
                    assert repeated["isError"] and repeated["structuredContent"]["exit_code"] == 2

    anyio.run(exercise)
    assert config.read_bytes() == original_config
    assert not (job / "gate1").exists()
