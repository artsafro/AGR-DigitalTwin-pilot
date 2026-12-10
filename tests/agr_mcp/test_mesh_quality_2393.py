"""Regression #2393: agr_mesh_quality is advertised as a non-destructive write, proven from a fresh stdio server."""
import hashlib
import os
from pathlib import Path
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.memory import create_connected_server_and_client_session as connect
import pytest

from agr_mcp.max_side import agr_profiles
from agr_mcp.server import build_server
from dt_ai.core import blender_runner

# #2276: these MCP calls are non-read-only, so the server admits them only with Gate 1 evidence.
pytestmark = pytest.mark.usefixtures("admitted_writer_fixture")
ROOT = Path(__file__).resolve().parents[2]
QUAD = b"o Wall\nv 0 0 0\nv 2 0 0\nv 2 0 3\nv 0 0 3\nf 1 2 3 4\n"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def isolated_env(tmp_path, monkeypatch):
    for env, rel in {"AGR_MCP_LOCK_DIR": "locks", "AGR_MCP_AUDIT": "audit.jsonl",
                     "AGR_JOURNAL_DIR": "journal", "AGR_MCP_DATA_DIR": "data"}.items():
        monkeypatch.setenv(env, str(tmp_path / rel))


def test_hints_in_process(tmp_path, monkeypatch):
    isolated_env(tmp_path, monkeypatch)

    async def hints():
        async with connect(build_server()) as client:
            tool = next(t for t in (await client.list_tools()).tools if t.name == "agr_mesh_quality")
            return tool.annotations

    annotations = anyio.run(hints)
    assert annotations.readOnlyHint is False
    assert annotations.destructiveHint is False


def test_fresh_stdio_create_then_refuse(tmp_path, monkeypatch):
    if not Path(blender_runner.blender_executable()).is_file():
        pytest.skip("native Blender not installed")
    isolated_env(tmp_path, monkeypatch)
    master = tmp_path / "wall.obj"
    master.write_bytes(QUAD)
    out = tmp_path / "quality.json"
    args = dict(scope="oks-vpm", master=str(master), master_sha256=digest(master), out=str(out))

    async def session_run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "agr_mcp.server"],
                                       cwd=ROOT, env=dict(os.environ))
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                tool = next(t for t in (await session.list_tools()).tools if t.name == "agr_mesh_quality")
                first = await session.call_tool("agr_mesh_quality", args)
                report = out.read_bytes() if out.exists() else None
                second = await session.call_tool("agr_mesh_quality", args)
                alias = await session.call_tool("agr_mesh_quality", {**args, "out": str(tmp_path / "." / "QUALITY.json")
                                                                     .replace("\\", "/")})
                onto_master = await session.call_tool("agr_mesh_quality", {**args, "out": str(master)})
                return tool.annotations, first, report, second, alias, onto_master

    annotations, first, report, second, alias, onto_master = anyio.run(session_run)
    assert annotations.readOnlyHint is False and annotations.destructiveHint is False
    assert not first.isError, first
    assert first.structuredContent["result"]["status"] == "measured"
    assert report is not None, "first call must publish a new report"
    assert second.isError, "repeated destination must be refused"
    assert alias.isError, "case/dot alias of the existing report must be refused"
    assert onto_master.isError, "destination equal to the input must be refused"
    assert out.read_bytes() == report, "existing report must stay byte-identical"
    assert master.read_bytes() == QUAD and digest(master) == args["master_sha256"]
    assert sorted(p.name for p in tmp_path.iterdir() if p.is_file() and p.suffix != ".jsonl") == \
        ["quality.json", "wall.obj"], "no stray temp/partial files"


@pytest.mark.parametrize("profile,listed", [("observer", False), ("operator", True), ("modeller", True), ("dev", True)])
def test_profiles_keep_mesh_quality_as_file_write(tmp_path, monkeypatch, profile, listed):
    """PR #2402 r1 P1: read_only=False must not reclass the tool as 'apply' (operator is the dock default)."""
    isolated_env(tmp_path, monkeypatch)
    missing = tmp_path / "missing.obj"
    out = tmp_path / "quality.json"

    async def run():
        async with connect(agr_profiles.build_server(profile)) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            call = await client.call_tool("agr_mesh_quality", dict(scope="oks-vpm", master=str(missing),
                                                                   master_sha256="0" * 64, out=str(out)))
            return names, call

    names, call = anyio.run(run)
    text = " ".join(getattr(c, "text", "") for c in call.content)
    assert ("agr_mesh_quality" in names) is listed
    assert call.isError, "a missing master must never pass"
    assert ("unknown tool" in text) is (not listed), text
    assert not out.exists()
