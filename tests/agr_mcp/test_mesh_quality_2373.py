"""new-case: public OBSERVE parity and fail-closed evidence at the CLI/MCP boundary (#2373)."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.memory import create_connected_server_and_client_session as connect
import pytest

from agr_mcp.server import build_server
from dt_ai.cli import agr
from dt_ai.core import blender_runner

# #2276: these MCP calls are non-read-only, so the server admits them only with Gate 1 evidence.
pytestmark = pytest.mark.usefixtures("admitted_writer_fixture")
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def request_args(tmp_path, monkeypatch):
    for env, rel in {"AGR_MCP_LOCK_DIR": "locks", "AGR_MCP_AUDIT": "audit.jsonl",
                     "AGR_JOURNAL_DIR": "journal", "AGR_MCP_DATA_DIR": "data"}.items():
        monkeypatch.setenv(env, str(tmp_path / rel))
    source = tmp_path / "wall.obj"
    source.write_bytes(b"# pinned master\n")
    return dict(scope="oks-vpm", master=str(source), master_sha256=digest(source),
                out=str(tmp_path / "quality.json"))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def argv(args):
    result = ["mesh-quality", args["master"]]
    for key, value in args.items():
        if key != "master":
            result.extend(["--" + key.replace("_", "-"), str(value)])
    return result


def mcp_call(args):
    async def call():
        async with connect(build_server()) as client:
            tool = next((item for item in (await client.list_tools()).tools if item.name == "agr_mesh_quality"), None)
            assert tool is not None, "agr_mesh_quality must be discoverable"
            assert tool.annotations.readOnlyHint is False and tool.annotations.destructiveHint is False
            return await client.call_tool(tool.name, args)
    return anyio.run(call)


def dump_for(corners):
    return {"objects": [{"name": "Wall", "verts": [[0, 0, 0], [2, 0, 0], [2, 0, 1], [1, 0, 2], [0, 0, 1]],
                         "faces": [[0, 1, 2, 4] if corners == 4 else list(range(corners))], "materials": ["M"]}],
            "dropped": [], "blender": "test boundary"}


def child(monkeypatch, dump=None, case="fresh", source=None):
    # Stub only the operating-system child. Exercise the real Blender runner's
    # evidence checks, scoring, measurement, publication and both adapters.
    def run(command, **kwargs):
        native, output = map(Path, command[-2:])
        assert command[-5:-2] == [str(ROOT / "tools/blender/mesh_quality_dump.py"), "--", "--strict-native"]
        assert kwargs["stdin"] == subprocess.DEVNULL  # never hand the MCP protocol stream to Blender
        if case == "dcc":
            raise FileNotFoundError("Blender unavailable")
        if case != "no-dump":
            output.write_text(json.dumps(dump), encoding="utf-8")
        if case == "old-dump":
            os.utime(output, (1, 1))
        if case == "changed":
            assert source is not None and native != source
            source.write_bytes(b"changed during measurement")
        if case == "snapshot-changed":
            native.write_bytes(b"changed snapshot")
        return subprocess.CompletedProcess(command, 0, "native chatter", "")
    monkeypatch.setattr(blender_runner.subprocess, "run", run)


@pytest.mark.parametrize("corners", [3, 4, 5])
def test_observe_public(request_args, monkeypatch, capsys, corners):
    child(monkeypatch, dump_for(corners))
    assert agr.main(argv(request_args)) == 0
    cli = json.loads(capsys.readouterr().out)
    assert cli["status"] == "measured" and cli["scope"] == "oks-vpm"
    assert cli["approval"] == "not_evaluated"
    assert cli["report"]["status"] == ("fail" if corners > 4 else "measured")
    assert cli["report"]["returns_work"] is False
    assert cli["report"]["cells"]["measured_faces"] == 1
    output = Path(request_args["out"])
    original = output.read_bytes()
    assert cli["report"] == json.loads(original)
    repeated = mcp_call(request_args)
    assert repeated.isError and output.read_bytes() == original
    response = mcp_call({**request_args, "out": str(output.with_name("mcp.json"))})
    assert not response.isError, response
    assert response.structuredContent["status"] == "ok"
    assert response.structuredContent["result"] == cli
    assert digest(request_args["master"]) == request_args["master_sha256"]


@pytest.mark.parametrize("case", ["missing", "stale-pin", "json-dump", "unsupported", "dcc", "no-dump", "old-dump",
                                  "partial", "empty", "nan", "inf", "zero-cell", "scope", "alias", "hardlink",
                                  "existing", "temp", "changed", "snapshot-changed", "duplicate"])
def test_observe_failure(request_args, monkeypatch, capsys, case):
    args = request_args.copy()
    master = Path(args["master"])
    output = Path(args["out"])
    dump = dump_for(4)
    if case == "missing":
        args["master"] = str(master.with_name("missing.obj"))
    if case == "stale-pin":
        args["master_sha256"] = "0" * 64
    if case in ("json-dump", "unsupported"):
        args["master"] = str(master.with_suffix(".json" if case == "json-dump" else ".txt"))
        Path(args["master"]).write_text(json.dumps(dump), encoding="utf-8")
        args["master_sha256"] = digest(args["master"])
    if case == "partial":
        dump["objects"].append({**dump["objects"][0], "name": "Truncated", "materials": []})
    if case == "duplicate":
        dump["objects"].append(dump["objects"][0].copy())
    if case == "empty":
        dump["objects"].clear()
    if case in ("nan", "inf"):
        dump["objects"][0]["verts"][0][0] = float(case)
    if case == "zero-cell":
        args["cell_m"] = 0
    if case == "scope":
        args["scope"] = "oks-npm"
    if case == "alias":
        args["out"] = str(master.parent / ".." / master.parent.name / master.name)
    if case == "hardlink":
        os.link(master, output)
    if case == "existing":
        output.write_bytes(b"approved report")
    if case == "temp":
        output.with_suffix(".json.partial").write_bytes(b"owned by another run")
    child(monkeypatch, dump, case, master)
    before = {p: p.read_bytes() for p in master.parent.iterdir()}
    assert agr.main(argv(args)) != 0
    cli = json.loads(capsys.readouterr().out)
    assert cli["status"] == "error" and cli["error"]
    # Run the mutation witness independently at each entry point.
    if case == "changed":
        assert master.read_bytes() == b"changed during measurement"
        master.write_bytes(before[master])
    response = mcp_call(args)
    assert response.isError and response.structuredContent["status"] == "error"
    if case == "changed":
        before[master] = b"changed during measurement"
    assert {p: p.read_bytes() for p in master.parent.iterdir() if p.is_file() and p.name != "audit.jsonl"} == before


def test_late_report_collision(request_args, monkeypatch, capsys):
    child(monkeypatch, dump_for(4))
    output = Path(request_args["out"])
    native_link = os.link

    def competing_link(src, dest, *args, **kwargs):
        if dest == output:
            output.write_bytes(b"concurrent owner")
        return native_link(src, dest, *args, **kwargs)

    monkeypatch.setattr(os, "link", competing_link)
    assert agr.main(argv(request_args)) != 0
    assert json.loads(capsys.readouterr().out)["status"] == "error"
    assert output.read_bytes() == b"concurrent owner"
    assert not list(output.parent.glob("*.partial"))


def test_fresh_cli_missing_dcc(request_args, monkeypatch):
    monkeypatch.setenv("TWINQA_BLENDER", str(Path(request_args["master"]).with_name("missing.exe")))
    proc = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", *argv(request_args)], cwd=ROOT,
                          capture_output=True, text=True, check=False)
    assert proc.returncode != 0
    doc = json.loads(proc.stdout)
    assert doc["status"] == "error" and "missing.exe" in doc["error"]
    assert not Path(request_args["out"]).exists()


def test_mesh_quality_route():
    context = (ROOT / "docs/scenarios/oks-vpm/mesh-quality/CONTEXT.md").read_text(encoding="utf-8")
    assert 'uv run agr mesh-quality "$MASTER" --scope oks-vpm --master-sha256 "$MASTER_SHA256"' in context
    assert "Shared command unavailable" not in context
    assert "agr_mesh_quality" in context


@pytest.fixture
def native_blender():
    executable = blender_runner.blender_executable()
    if not Path(executable).is_file():
        pytest.skip(f"native Blender not installed: {executable}")
    return executable


NGON = b"o Wall\nv 0 0 0\nv 2 0 0\nv 2 0 1\nv 1 0 2\nv 0 0 1\nf 1 2 3 4 5\n"
PINNED_CONTRACT = "oks-vpm/mesh-quality/CONTEXT.md"


def native_args(args, data, suffix=".obj"):
    master = Path(args["master"]).with_suffix(suffix)
    master.write_bytes(data)
    return {**args, "master": str(master), "master_sha256": digest(master)}


def assert_public_error(args, capsys, reason):
    original = Path(args["master"]).read_bytes()
    assert agr.main(argv(args)) != 0
    failure = json.loads(capsys.readouterr().out)
    assert failure["status"] == "error" and reason in failure["error"], failure
    response = mcp_call(args)
    assert response.isError and reason in response.structuredContent["error"], response
    assert not Path(args["out"]).exists()
    assert Path(args["master"]).read_bytes() == original


@pytest.mark.parametrize("transport", ["cli", "stdio"])
@pytest.mark.parametrize("coordinate", ["2_000", "1e39", "2000", "+.2e+4"])
def test_native_obj_numeric_tokens(native_blender, request_args, transport, coordinate):
    source = f"o Wall\nv 0 0 0\nv 2 0 0\nv {coordinate} 0 3\nv 0 0 3\nf 1 2 3 4\n"
    args = native_args(request_args, source.encode("ascii"))
    invalid = coordinate in {"2_000", "1e39"}
    out = Path(args["out"])

    async def stdio_call():
        params = StdioServerParameters(command=sys.executable, args=["-m", "agr_mcp.server"],
                                       cwd=ROOT, env=dict(os.environ))
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                return await session.call_tool("agr_mesh_quality", args)

    if transport == "cli":
        proc = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", *argv(args)], cwd=ROOT,
                              capture_output=True, text=True, encoding="utf-8", timeout=90, check=False)
        result = json.loads(proc.stdout)
        assert (proc.returncode != 0) == invalid, result
        assert result["status"] == ("error" if invalid else "measured")
    else:
        reply = anyio.run(stdio_call).model_dump(by_alias=True)
        assert reply["isError"] == invalid, reply
        content = reply["structuredContent"]
        result = content if invalid else content["result"]

    assert digest(args["master"]) == args["master_sha256"]
    if invalid:
        assert "OBJ line 4: invalid v coordinates" in result["error"]
        assert not out.exists()
    else:
        assert result["status"] == "measured" and result["approval"] == "not_evaluated"
        report = result["report"]
        assert report["returns_work"] is False
        assert report["cells"]["max_cell_defect_area_m2"] == pytest.approx(3003.0)
        assert json.loads(out.read_bytes()) == report


@pytest.mark.parametrize("record", ["v {} 0 0", "vt 0 {}", "vn 0 0 {}"])
@pytest.mark.parametrize("token", ["1_0", "１", "1e+", "1\u00a0", "-1e39"])
def test_reject_obj_numeric_tail(native_blender, request_args, capsys, record, token):
    args = native_args(request_args, NGON + (record.format(token) + "\n").encode("utf-8"))
    assert_public_error(args, capsys, f"OBJ line 8: invalid {record.split()[0]} coordinates")


@pytest.mark.parametrize(("tail", "reason"), [
    (b"f 1 2 999\n", "v index 999"),
    (b"o Broken\nf 1 2 999\n", "v index 999"),
    (b"f -6 -5 -4\n", "v index -6"),
    (b"f 1 2 0\n", "v index 0"),
    (b"f 1/99 2/99 3/99\n", "vt index 99"),
    (b"f 1//99 2//99 3//99\n", "vn index 99"),
    (b"v nan 0 0\n", "invalid v coordinates"),
    (b"v 0 inf 0\n", "invalid v coordinates"),
    (b"mtllib unpinned.mtl\n", "unsupported record 'mtllib'"),
    (b"curv 0 1 1 2\n", "unsupported record 'curv'"),
])
def test_reject_partial_obj(native_blender, request_args, capsys, tail, reason):
    args = native_args(request_args, NGON + tail)
    assert_public_error(args, capsys, f"OBJ line 8: {reason}" if not tail.startswith(b"o ")
                        else f"OBJ line 9: {reason}")


def test_unverified_fbx(request_args, capsys, monkeypatch):
    args = native_args(request_args, b"unchecked FBX source", ".fbx")
    child(monkeypatch, dump_for(4))
    assert_public_error(args, capsys, "FBX import completeness")


def test_native_pinned_bytes(native_blender, request_args, monkeypatch, capsys):
    # Include legal relative indices so strict parsing is exercised on a positive control too.
    pinned = NGON.replace(b"1 2 3 4 5", b"-5 -4 -3 -2 -1")
    args = native_args(request_args, pinned)
    source = Path(args["master"])
    native_run = blender_runner.subprocess.run
    launches = []

    def swap_and_restore(command, **kwargs):
        if str(command[0]) != native_blender:
            return native_run(command, **kwargs)
        launches.append(command)
        source.write_bytes(NGON.replace(b"1 2 3 4 5", b"1 2 3 5"))
        try:
            return native_run(command, **kwargs)
        finally:
            source.write_bytes(pinned)

    monkeypatch.setattr(blender_runner.subprocess, "run", swap_and_restore)
    assert agr.main(argv(args)) == 0
    cli = json.loads(capsys.readouterr().out)
    assert cli["report"]["cells"]["defect_faces"] == 1
    assert cli["report"]["status"] == "fail" and cli["report"]["returns_work"] is False
    assert cli["status"] == "measured" and cli["approval"] == "not_evaluated"
    assert cli["report"]["input"]["sha256"] == digest(source) == args["master_sha256"]
    assert Path(cli["report"]["input"]["path"]) == source
    out = Path(args["out"]).with_name("mcp.json")
    response = mcp_call({**args, "out": str(out)})
    assert not response.isError and response.structuredContent["result"] == cli
    assert json.loads(out.read_bytes()) == cli["report"]
    assert source.read_bytes() == pinned and len(launches) == 2
    assert not list(source.parent.glob("mesh-quality-*"))


def test_native_blend_scale(native_blender, request_args, capsys, tmp_path):
    script = tmp_path / "make_walls.py"
    script.write_text('''import bpy
from pathlib import Path
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
mesh = bpy.data.meshes.new('Wall')
mesh.from_pydata([(0, 0, 0), (2, 0, 0), (2, 0, 1), (1, 0, 2), (0, 0, 1)], [], [(0, 1, 2, 3, 4)])
obj = bpy.data.objects.new('Wall', mesh)
scene.collection.objects.link(obj)
out = Path(__file__).parent
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'metre.blend'))
for v in mesh.vertices:
    v.co *= 1000
scene.unit_settings.scale_length = 0.001
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'millimetre.blend'))
scene.unit_settings.scale_length = 1
texture = bpy.data.textures.new('Displacement', type='IMAGE')
image = bpy.data.images.new('Unpinned', 1, 1)
image.filepath = '//unpinned.png'
image.source = 'FILE'
texture.image = image
obj.modifiers.new('Displace', 'DISPLACE').texture = texture
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'external.blend'))
''', encoding="utf-8")
    metre, mm, external = (tmp_path / f"{name}.blend" for name in ("metre", "millimetre", "external"))
    blender_runner.run_blender(script, executable=native_blender, outputs=[metre, mm, external],
                               log_path=tmp_path / "fixture.log", timeout=60)
    args = {**request_args, "master": str(metre), "master_sha256": digest(metre)}
    assert agr.main(argv(args)) == 0
    cli = json.loads(capsys.readouterr().out)
    assert cli["report"]["cells"]["defect_faces"] == 1
    out = Path(args["out"]).with_name("mcp.json")
    response = mcp_call({**args, "out": str(out)})
    assert not response.isError and response.structuredContent["result"] == cli
    assert digest(metre) == args["master_sha256"]
    assert_public_error({**args, "master": str(mm), "master_sha256": digest(mm),
                         "out": str(tmp_path / "unsupported-scale.json")}, capsys, "scale_length")
    assert_public_error({**args, "master": str(external), "master_sha256": digest(external),
                         "out": str(tmp_path / "external.json")}, capsys, "unpinned external dependency")


def test_live_mesh_quality_route():
    def show(cell):
        return subprocess.check_output([sys.executable, "tools/architecture/skeleton_guard.py", "--show", cell],
                                       cwd=ROOT, text=True, encoding="utf-8")

    vpm, npm = show("oks-vpm"), show("oks-npm")
    assert "trail: docs/scenarios/oks-vpm.md" in vpm
    stage = next(line for line in vpm.splitlines() if "mesh-quality -" in line)
    assert f"docs/scenarios/{PINNED_CONTRACT}" in stage
    assert "mesh_quality_observe.py stage" not in stage
    trail = (ROOT / "docs/scenarios/oks-vpm.md").read_text(encoding="utf-8")
    assert f"]({PINNED_CONTRACT})" in trail
    assert "mesh-quality - uv run python tools/qa/mesh_quality_observe.py stage MASTER" in npm
