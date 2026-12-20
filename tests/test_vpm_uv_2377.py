"""new-case: OKS VPM UV stage witnesses for CLI and MCP, with a native Blender master (#2377)."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from dt_ai.core.blender_runner import BlenderRunError, blender_executable, run_blender

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("scene", "inventory", "table", "sheet", "library")
MAPS = ("Diffuse", "ERM", "Normal")
SCOPE = dict(job_id="isolated", run_id="run-2", object_id="fixture", selection="floor-A", version="v002")
HAS_BLENDER = Path(blender_executable()).is_file()
needs_blender = pytest.mark.skipif(not HAS_BLENDER, reason="pinned Blender 5.1 not on this PC")

# Three quads on the wall y=0 (normal -y): faces 0, 1 in scope (working ID 21), face 2 outside
# (working ID 22, no schedule row requested); object `other` is unrelated. `crossing` makes all
# three faces one continuous UV island, so the scope boundary cuts an island.
MAKE = r'''
import sys, bpy
out, crossing, extra = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
def obj(name, verts, faces, uvs):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    layer = me.uv_layers.new(name='UVMap')
    for p in me.polygons:
        for li in p.loop_indices:
            layer.uv[li].vector = uvs(p.index, me.vertices[me.loops[li].vertex_index].co)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
v = [(0, 0, 0), (2, 0, 0), (2, 0, 3), (0, 0, 3), (4, 0, 0), (4, 0, 3), (6, 0, 0), (6, 0, 3)]
f = [(0, 1, 2, 3), (1, 4, 5, 2), (4, 6, 7, 5)]
if crossing == '1':
    obj('shell', v, f, lambda i, co: (co.x / 3, co.z / 3))
else:
    obj('shell', v, f, lambda i, co: (co.x / 3 + 10 * i, co.z / 3))
obj('other', [(0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)], [(0, 1, 2, 3)], lambda i, co: (co.x + 0.3, co.z + 0.7))
# `extra` (#2405 P1): evaluated geometry that differs from the base mesh the worker writes.
shell, other = bpy.data.objects['shell'], bpy.data.objects['other']
if extra == 'array':
    shell.modifiers.new('Arr', 'ARRAY').count = 2
elif extra == 'mirror':
    shell.modifiers.new('Mir', 'MIRROR')
elif extra == 'shapekey':
    shell.shape_key_add(name='Basis')
    shell.shape_key_add(name='Key 1').data[0].co.z += 0.5
elif extra == 'other_array':  # modifier only on an unscoped object: not the stage's business
    other.modifiers.new('Arr', 'ARRAY').count = 2
bpy.ops.wm.save_as_mainfile(filepath=out)
open(out + '.json', 'w').write('{}')
'''

DUMP = r'''
import sys, json, bpy
path, out = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
data = {}
for o in bpy.data.objects:
    me = o.data
    data[o.name] = dict(verts=[list(v.co) for v in me.vertices],
                        uv={p.index: [list(me.uv_layers['UVMap'].uv[li].vector) for li in p.loop_indices]
                            for p in me.polygons})
open(out, 'w').write(json.dumps(data))
'''


def put(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def blender_script(tmp, text, args, output):
    script = tmp / f"script_{hashlib.sha1(text.encode()).hexdigest()[:8]}.py"
    script.write_text(text, encoding="utf-8")
    run_blender(script, args, output_json=output, timeout=180, log_path=tmp / (script.stem + ".log"))
    return json.loads(Path(output).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def scenes(tmp_path_factory):
    """Real native .blend scenes, generated once (separate island / crossing island)."""
    if not HAS_BLENDER:
        return {}
    tmp = tmp_path_factory.mktemp("scenes")
    out = {}
    for name, flag, extra in (("separate", "0", "none"), ("crossing", "1", "none"), ("array", "0", "array"),
                              ("mirror", "0", "mirror"), ("shapekey", "0", "shapekey"),
                              ("other_array", "0", "other_array")):
        target = tmp / f"{name}.blend"
        blender_script(tmp, MAKE, [target, flag, extra], str(target) + ".json")
        out[name] = target
    return out


def make_case(tmp, scene_bytes, approve=True, rows=None):
    """Accepted ID set on `scene_bytes` (faces 0,1 -> ID 21; face 2 -> ID 22) + approved schedule."""
    ev = tmp / "evidence"
    ev.mkdir(parents=True)
    paths = dict(zip(ROLES, (ev / n for n in ("floor.blend", "faces.json", "ids.json", "shown.png", "lib.json"))))
    paths["scene"].write_bytes(scene_bytes)
    Image.new("RGB", (4, 4)).save(paths["sheet"])
    scene = sha(paths["scene"])
    wid = {0: 21, 1: 21, 2: 22}
    put(paths["inventory"], dict(schema="agr-material-id-inventory/1", scope=SCOPE, scene_sha256=scene,
                                 status="complete", faces=[dict(face_id=f"shell:{i}", mesh="shell", index=i,
                                                                role="main", working_id=wid[i]) for i in wid]))
    put(paths["table"], dict(schema="agr-material-id-table/1", scope=SCOPE, scene_sha256=scene,
                             faces=[dict(face_id=f"shell:{i}", disposition="matched", working_id=wid[i],
                                         library_id=wid[i] + 50, source=f"fixture legend {i}") for i in wid]))
    put(paths["library"], dict(schema=1, version="v901", materials=[dict(
        library_id=lid, key=f"fixture_{lid}", name_ru="Fixture", **{"class": "paint"}, ral=None,
        rgb_srgb=[10, 20, 30], rgb_note="fixture", roughness=200, metallic=0, emissive=0,
        recipe={"kind": "solid"}, base_map=None, status="approved", source={"decision": "fixture"},
        maf_v005_id=None) for lid in (71, 72)]))
    put(ev / "id-request.json", dict(scope=SCOPE, **{k: p.name for k, p in paths.items()}))
    put(ev / "id-receipt.json", dict(schema="agr-material-id-project-review/1", scope=SCOPE, status="project",
                                     decision="accept", coverage="whole", approval_ref="https://example.invalid/ids",
                                     hashes={k: sha(p) for k, p in paths.items()}))
    maps = {}
    for w in (21, 22):
        for n, role in enumerate(MAPS):
            maps[w, role] = tmp / "maps" / f"Fixture{w}_{role}.png"
            maps[w, role].parent.mkdir(exist_ok=True)
            Image.new("RGB", (2048, 2048), (40 * n + 1, w, 3)).save(maps[w, role])
    put(tmp / "sources.json", dict(job="isolated", files=[dict(path=str(p), sha256=sha(p), kind="texture")
                                                          for p in maps.values()]))
    tile = dict(kind="course", basis="approved", source="fixture scale row", floor_height_mm=3000.0,
                floor_course_count=30, tile_course_count=40, tile_unit_count=10, joint_px=4)  # repeat 4000 mm
    rows = rows or [dict(working_id=w, library_id=w + 50, finish=f"Fixture {w}", disposition="textured",
                         maps={r: str(maps[w, r]) for r in MAPS}, tile=tile, phase="fixture phase")
                    for w in (21, 22)]
    put(tmp / "schedule-request.json", dict(scope=SCOPE, ids=dict(request="evidence/id-request.json",
                                                                   receipt="evidence/id-receipt.json"),
                                            sources="sources.json", rows=rows))
    from dt_ai.intake.texture_schedule import run_texture_schedule

    draft = run_texture_schedule(str(tmp / "schedule-request.json"))
    assert draft["status"] == "needs_human", draft["errors"]
    approval = tmp / "schedule-approval.json"
    put(approval, dict(schema="agr-texture-schedule-project-review/1", scope=SCOPE, status="project",
                       decision="accept" if approve else "pending", coverage="whole",
                       approval_ref="https://example.invalid/schedule", schedule_sha256=draft["schedule_sha256"]))
    request = dict(scope=SCOPE, schedule=dict(request="schedule-request.json", approval="schedule-approval.json"),
                   scene="evidence/floor.blend", uv_layer="UVMap", working_ids=[21])
    req = tmp / "uv-request.json"
    put(req, request)
    return dict(tmp=tmp, req=req, request=request, scene=paths["scene"], approval=approval)


def snapshot(root):
    return {p: p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


def cli(argv, capsys):
    from dt_ai.cli.agr import main

    rc = main(["vpm-uv", *argv])
    out = capsys.readouterr().out
    assert len(out.strip().splitlines()) == 1, out  # exactly one JSON document
    return rc, json.loads(out)


def mcp(args, tmp_path, monkeypatch):
    import anyio
    from mcp.shared.memory import create_connected_server_and_client_session as connect

    from agr_mcp.server import build_server

    for key in ("LOCK_DIR", "DATA_DIR", "AUDIT"):
        monkeypatch.setenv(f"AGR_MCP_{key}", str(tmp_path.parent / f"mcp-{key}"))
    monkeypatch.setenv("AGR_JOURNAL_DIR", str(tmp_path.parent / "mcp-journal"))
    monkeypatch.setenv("AGR_MCP_INLINE_MAX", "1000000")

    async def call():
        async with connect(build_server()) as client:
            listed = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert listed["agr_oks_vpm_uv"].annotations.readOnlyHint is False
            return await client.call_tool("agr_oks_vpm_uv", args)

    result = anyio.run(call)
    assert not result.isError, result.content
    envelope = result.structuredContent
    assert envelope["status"] == envelope["result"]["status"]
    return envelope["result"]


def both(c, capsys, monkeypatch, name="out"):
    """CLI and MCP on the same inputs into two new dirs; same verdict; inputs untouched."""
    before = snapshot(c["tmp"])
    rc, out = cli([str(c["req"]), "--out", str(c["tmp"].parent / f"{c['tmp'].name}-{name}-cli")], capsys)
    via_mcp = mcp({"request": str(c["req"]), "out": str(c["tmp"].parent / f"{c['tmp'].name}-{name}-mcp")},
                  c["tmp"], monkeypatch)
    strip = lambda r: {k: v for k, v in r.items() if k != "master"}  # noqa: E731 (paths differ by out dir)
    assert strip(via_mcp) == strip(out)
    assert snapshot(c["tmp"]) == before  # inputs and approved versions read-only
    assert (rc == 0) == (out["status"] == "pass")
    return rc, out, via_mcp


def outs(c, name="out"):
    return [c["tmp"].parent / f"{c['tmp'].name}-{name}-{k}" for k in ("cli", "mcp")]


# --------------------------------------------------------------------- native (real Blender)

@needs_blender
@pytest.mark.usefixtures("uv_writer")
def test_pass_projects_only_the_scope_and_keeps_everything_else(tmp_path, scenes, capsys, monkeypatch):
    c = make_case(tmp_path / "case", scenes["separate"].read_bytes())
    rc, out, via_mcp = both(c, capsys, monkeypatch)
    assert rc == 0 and out["status"] == "pass", out["errors"]
    assert out["udim_assigned"] is False and out["out_of_scope_unchanged"] is True
    assert sorted(f["face_id"] for f in out["faces"]) == ["shell:0", "shell:1"]
    assert all(abs(f["scale_ratio"] - 1) < 1e-6 and f["S_m"] == 4.0 for f in out["faces"])
    assert out["scope_seams"]["shell"] == {"shared_edges": 1, "seam_edges": 0}
    for result, folder in zip((out, via_mcp), outs(c)):
        master = folder / "uv_master.blend"
        assert result["master"] == {"path": str(master), "sha256": sha(master)}
        assert not (folder / "uv_master.partial.blend").exists()
        assert json.loads((folder / "report.json").read_text(encoding="utf-8")) == result
    # Independent readback of the saved master against the untouched input.
    folder = outs(c)[0]
    src = blender_script(tmp_path, DUMP, [c["scene"], tmp_path / "src.json"], tmp_path / "src.json")
    new = blender_script(tmp_path, DUMP, [folder / "uv_master.blend", tmp_path / "new.json"], tmp_path / "new.json")
    assert src["other"] == new["other"] and src["shell"]["verts"] == new["shell"]["verts"]
    assert src["shell"]["uv"]["2"] == new["shell"]["uv"]["2"]  # out-of-scope face, same island data
    for face in ("0", "1"):
        verts = [new["shell"]["verts"][i] for i in ((0, 1, 2, 3) if face == "0" else (1, 4, 5, 2))]
        expected = [[v[0] / 4.0, v[2] / 4.0] for v in verts]  # world metres / 4 m repeat, -y projection
        assert all(abs(a - b) < 1e-6 for uv, ex in zip(new["shell"]["uv"][face], expected) for a, b in zip(uv, ex))


@needs_blender
@pytest.mark.usefixtures("uv_writer")
def test_island_crossing_the_scope_is_refused_before_any_write(tmp_path, scenes, capsys, monkeypatch):
    c = make_case(tmp_path / "case", scenes["crossing"].read_bytes())
    rc, out, _ = both(c, capsys, monkeypatch)
    assert rc == 1 and out["status"] == "fail" and out["master"] is None
    assert any("UV island crosses the scope at faces 1/2" in e for e in out["errors"]), out["errors"]
    for folder in outs(c):
        assert not any(folder.glob("*.blend"))  # nothing saved
        assert json.loads((folder / "report.json").read_text(encoding="utf-8"))["status"] == "fail"


@needs_blender
@pytest.mark.parametrize("scene,fragment", [
    ("array", "object shell: has modifiers ['Arr' (ARRAY)]"),
    ("mirror", "object shell: has modifiers ['Mir' (MIRROR)]"),
    ("shapekey", "object shell: has shape keys ['Basis', 'Key 1']"),
])
@pytest.mark.usefixtures("uv_writer")
def test_scoped_object_with_modifier_or_shape_keys_is_refused_before_any_write(tmp_path, scenes, capsys,
                                                                                monkeypatch, scene, fragment):
    """#2405 P1: UVs go into the base mesh; evaluated copies/mirrors/keys are outside the ID evidence."""
    c = make_case(tmp_path / "case", scenes[scene].read_bytes())
    rc, out, _ = both(c, capsys, monkeypatch)
    assert rc == 1 and out["status"] == "fail" and out["master"] is None
    assert any(fragment in e for e in out["errors"]), out["errors"]
    for folder in outs(c):
        assert not any(folder.glob("*.blend"))
        assert json.loads((folder / "report.json").read_text(encoding="utf-8"))["status"] == "fail"


@needs_blender
@pytest.mark.usefixtures("uv_writer")
def test_modifier_on_an_unscoped_object_still_passes(tmp_path, scenes, capsys, monkeypatch):
    c = make_case(tmp_path / "case", scenes["other_array"].read_bytes())
    rc, out, _ = both(c, capsys, monkeypatch)
    assert rc == 0 and out["status"] == "pass", out["errors"]


@needs_blender
@pytest.mark.usefixtures("uv_writer")
def test_unmapped_uv_layer_and_object_are_named_errors(tmp_path, scenes, capsys, monkeypatch):
    c = make_case(tmp_path / "case", scenes["separate"].read_bytes())
    put(c["req"], c["request"] | {"uv_layer": "UVChannel_9"})
    rc, out, _ = both(c, capsys, monkeypatch)
    assert rc == 1 and any("UV layer 'UVChannel_9' missing" in e for e in out["errors"]), out["errors"]


# --------------------------------------------------------------------- evidence gates (no write)

def fake_case(tmp_path, **kw):
    return make_case(tmp_path / "case", b"BLENDER-v501 isolated fixture scene", **kw)


@pytest.mark.parametrize("name, fragment", [
    ("approval_pending", "schedule: no approved texture schedule"),
    ("approval_missing", "schedule: no approved texture schedule"),
    ("approval_stale", "schedule: no approved texture schedule"),
    ("scene_stale", "schedule: no approved texture schedule"),  # ID evidence no longer matches the scene
    ("scene_other_version", "scene: bytes are not the accepted ID scene"),
    ("unscheduled_id", "working ID 23: not in the accepted texture schedule"),
    ("scene_not_blend", "scene: expected a native .blend"),
])
@pytest.mark.usefixtures("admitted_writer_fixture")
def test_missing_stale_or_unapproved_evidence_fails_and_writes_nothing(tmp_path, capsys, monkeypatch, name,
                                                                       fragment):
    c = fake_case(tmp_path, approve=name != "approval_pending")
    if name == "approval_missing":
        c["approval"].unlink()
    elif name == "approval_stale":
        review = json.loads(c["approval"].read_text(encoding="utf-8"))
        put(c["approval"], review | {"schedule_sha256": "0" * 64})
    elif name == "scene_stale":
        c["scene"].write_bytes(c["scene"].read_bytes() + b"\0")
    elif name == "scene_other_version":
        other = c["tmp"] / "evidence" / "floor_v003.blend"
        other.write_bytes(b"BLENDER-v501 another version")
        put(c["req"], c["request"] | {"scene": "evidence/floor_v003.blend"})
    elif name == "unscheduled_id":
        put(c["req"], c["request"] | {"working_ids": [21, 23]})
    elif name == "scene_not_blend":
        shutil.copy(c["scene"], c["tmp"] / "evidence" / "floor.fbx")
        put(c["req"], c["request"] | {"scene": "evidence/floor.fbx"})
    rc, out, _ = both(c, capsys, monkeypatch)
    assert rc == 1 and out["status"] == "fail" and out["master"] is None
    assert any(fragment in e for e in out["errors"]), out["errors"]
    assert not any(p.exists() for p in outs(c))  # gate failed before the output directory


def test_untextured_working_id_has_no_scale_and_fails(tmp_path, capsys, monkeypatch):
    from dt_ai.intake import vpm_uv_stage

    c = fake_case(tmp_path)
    schedule = vpm_uv_stage.run_texture_schedule(str(c["tmp"] / "schedule-request.json"),
                                                  str(c["approval"]))
    assert schedule["status"] == "pass"
    schedule["rows"][0]["disposition"] = "untextured"
    request = vpm_uv_stage.VpmUvRequest.model_validate(json.loads(c["req"].read_text()) | {
        "scene": str(c["scene"]), "schedule": {"request": str(c["tmp"] / "schedule-request.json"),
                                               "approval": str(c["approval"])}})
    out = vpm_uv_stage.build_vpm_uv(request, str(tmp_path / "new"), verify_schedule=lambda *_: schedule)
    assert out["status"] == "fail" and "working ID 21: schedule disposition untextured" in out["errors"][0]
    assert not (tmp_path / "new").exists()


@pytest.mark.usefixtures("admitted_writer_fixture")
def test_missing_blender_is_fail_never_pass(tmp_path, capsys, monkeypatch):
    c = fake_case(tmp_path)
    monkeypatch.setenv("TWINQA_BLENDER", str(tmp_path / "no-blender.exe"))
    rc, out, _ = both(c, capsys, monkeypatch)
    assert rc == 1 and out["status"] == "fail" and out["dcc"] == "not_found" and out["master"] is None
    assert "blender: executable not found" in out["errors"][0]
    assert not any(p.exists() for p in outs(c))


@pytest.mark.parametrize("target", ["existing_dir", "request_file", "scene_file", "missing_parent"])
def test_output_that_exists_or_aliases_an_input_writes_nothing(tmp_path, capsys, monkeypatch, target):
    c = fake_case(tmp_path)
    monkeypatch.setenv("TWINQA_BLENDER", sys.executable)  # any existing file: gate must stop before launch
    existing = tmp_path / "taken"
    existing.mkdir()
    (existing / "keep.txt").write_text("keep")
    out_path = {"existing_dir": existing, "request_file": c["req"], "scene_file": c["scene"],
                "missing_parent": tmp_path / "nope" / "new"}[target]
    before = snapshot(tmp_path)
    rc, out = cli([str(c["req"]), "--out", str(out_path)], capsys)
    assert rc == 1 and out["status"] == "fail" and any(e.startswith("error: out:") for e in out["errors"])
    assert snapshot(tmp_path) == before


def _native_case(tmp_path, report=None, exc=None):
    from dt_ai.intake import vpm_uv_stage

    c = fake_case(tmp_path)
    request = vpm_uv_stage.VpmUvRequest.model_validate(json.loads(c["req"].read_text()) | {
        "scene": str(c["scene"]), "schedule": {"request": str(c["tmp"] / "schedule-request.json"),
                                               "approval": str(c["approval"])}})

    def native(scene, plan, out, *, blender):
        if exc:
            raise exc
        (out / "uv_master.partial.blend").write_bytes(b"fake")
        if report in ("touch_scene", "touch_approval"):  # state changing during the run
            target = scene if report == "touch_scene" else c["approval"]
            target.write_bytes(target.read_bytes() + b" ")
            return _good(json.loads(plan.read_text()))
        return report(json.loads(plan.read_text())) if callable(report) else report

    return vpm_uv_stage.build_vpm_uv(request, str(tmp_path / "new"), blender=sys.executable, native=native)


def _good(plan):
    return dict(schema="agr-vpm-uv-native/1", status="pass", errors=[], out_of_scope_unchanged=True,
                scope_seams={}, faces=[dict(face_id=f["face_id"], scale_ratio=1.0) for f in plan["faces"]])


@pytest.mark.parametrize("name, report, exc, fragment", [
    ("good", _good, None, None),
    ("native_error", None, BlenderRunError(dict(message="Blender exit 1: boom")), "blender: Blender exit 1"),
    ("no_report", None, None, "native: missing or malformed"),
    ("native_fail", lambda p: _good(p) | {"status": "fail", "errors": ["x"]}, None, "native: x"),
    ("outside_changed", lambda p: _good(p) | {"out_of_scope_unchanged": False}, None, "unchanged out-of-scope"),
    ("face_dropped", lambda p: _good(p) | {"faces": _good(p)["faces"][:1]}, None, "face set differs"),
    ("scale_off", lambda p: _good(p) | {"faces": [f | {"scale_ratio": 1.001} for f in _good(p)["faces"]]},
     None, "scale ratio 1.001"),
    ("scale_nan", lambda p: _good(p) | {"faces": [f | {"scale_ratio": float("nan")} for f in _good(p)["faces"]]},
     None, "scale ratio nan"),
    ("scale_at_tolerance", lambda p: _good(p) | {"faces": [f | {"scale_ratio": 1.0001} for f in _good(p)["faces"]]},
     None, "scale ratio 1.0001"),
    ("scale_bool", lambda p: _good(p) | {"faces": [f | {"scale_ratio": True} for f in _good(p)["faces"]]},
     None, "scale ratio True"),
    ("scene_changed_during_run", "touch_scene", None, "scene: input changed during the UV run"),
    ("approval_changed_during_run", "touch_approval", None, "input changed during the UV run"),
    ("status_string_pass", lambda p: _good(p) | {"out_of_scope_unchanged": "true"}, None, "unchanged out-of-scope"),
])
def test_native_readback_is_checked_never_trusted(tmp_path, name, report, exc, fragment):
    out = _native_case(tmp_path, report, exc)
    folder = tmp_path / "new"
    if fragment is None:
        assert out["status"] == "pass", out["errors"]
        assert (folder / "uv_master.blend").exists() and not (folder / "uv_master.partial.blend").exists()
        assert sorted(f["face_id"] for f in json.loads((folder / "plan.json").read_text())["faces"]) == [
            "shell:0", "shell:1"]  # face 2 (ID 22) is outside the requested scope
    else:
        assert out["status"] == "fail" and out["master"] is None
        assert any(fragment in e for e in out["errors"]), out["errors"]
        assert not (folder / "uv_master.blend").exists()
    assert json.loads((folder / "report.json").read_text(encoding="utf-8")) == out


MUTATIONS = {
    "status": lambda r: r | {"status": "fail"},
    "outside": lambda r: r | {"out_of_scope_unchanged": False},
    "drop_face": lambda r: r | {"faces": r["faces"][1:]},
    "extra_face": lambda r: r | {"faces": r["faces"] + [dict(face_id="shell:2", scale_ratio=1.0)]},
    "scale": lambda r: r | {"faces": [f | {"scale_ratio": 0.5} for f in r["faces"]]},
    "schema": lambda r: r | {"schema": "agr-vpm-uv-native/0"},
}


def test_probe_every_mutation_combination_never_passes(tmp_path):
    """Probe: pass <=> no mutation, over all 2^6 = 64 combinations of native-report defects."""
    import itertools

    seen = 0
    for n, combo in enumerate(itertools.product((False, True), repeat=len(MUTATIONS))):
        chosen = [m for m, on in zip(MUTATIONS.values(), combo) if on]

        def report(plan, chosen=chosen):
            r = _good(plan)
            for m in chosen:
                r = m(r)
            return r

        out = _native_case(tmp_path / f"p{n}", report)
        assert (out["status"] == "pass") == (not any(combo)), (combo, out["errors"])
        seen += 1
    assert seen == 64


@pytest.mark.parametrize("patch", [
    {"working_ids": []}, {"working_ids": [0]}, {"working_ids": [21.0]}, {"working_ids": ["21"]},
    {"uv_layer": ""}, {"extra": 1}, {"approved": True}, {"scope": None},
])
def test_invalid_request_is_exit_2(tmp_path, capsys, patch):
    c = fake_case(tmp_path)
    put(c["req"], c["request"] | patch)
    rc, out = cli([str(c["req"]), "--out", str(tmp_path / "new")], capsys)
    assert rc == 2 and out["status"] == "fail" and not (tmp_path / "new").exists()


@pytest.mark.usefixtures("admitted_writer_fixture")
def test_duplicate_working_ids_fail(tmp_path, capsys, monkeypatch):
    c = fake_case(tmp_path)
    put(c["req"], c["request"] | {"working_ids": [21, 21]})
    rc, out, _ = both(c, capsys, monkeypatch)
    assert rc == 1 and "working_ids: duplicate entries" in out["errors"]


def test_fresh_process_cli(tmp_path):
    c = fake_case(tmp_path, approve=False)
    env = {k: v for k, v in os.environ.items() if k not in ("MSYS_NO_PATHCONV", "MSYS2_ARG_CONV_EXCL")}
    proc = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "vpm-uv", str(c["req"]), "--out",
                           str(tmp_path / "new")], cwd=ROOT, capture_output=True, text=True, env=env, timeout=120)
    assert proc.returncode == 1, proc.stderr
    out = json.loads(proc.stdout)
    assert out["schema"] == "agr-vpm-uv-result/1" and out["status"] == "fail"
    assert not (tmp_path / "new").exists()

@pytest.fixture
def uv_writer(native_writer, admitted_writer_fixture, monkeypatch):
    from dt_ai.intake import vpm_uv_stage
    monkeypatch.setattr(vpm_uv_stage, "WORKER", native_writer / "tools/blender/vpm_uv_stage_blender.py")
