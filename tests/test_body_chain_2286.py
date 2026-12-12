"""new-case: public copy → measurement → body → decision sheet, in fresh processes."""
import hashlib
import json
import os
import subprocess
import sysconfig
from pathlib import Path

import pytest
from PIL import Image

from test_body_plan_2286 import _fixture


def dump(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def agr(*args, ok=True):
    exe = Path(sysconfig.get_path("scripts")) / ("agr.exe" if os.name == "nt" else "agr")
    proc = subprocess.run([str(exe), *map(str, args)], capture_output=True,
                          timeout=180, encoding="utf-8")
    assert (proc.returncode == 0) == ok, proc.stdout + proc.stderr
    return proc


@pytest.fixture(scope="module")
def step0(tmp_path_factory):
    blender = os.environ.get("AGR_TEST_BLENDER")
    if not blender:
        pytest.skip("set AGR_TEST_BLENDER for native chain")
    root = tmp_path_factory.mktemp("step0")
    walls, refs, *_ = _fixture()
    meshes = {**walls, **refs, "slat": refs["W1"], "disputed": refs["W2"]}
    dump(root / "tris.json", {name: data.tolist() for name, data in meshes.items()})
    script = root / "fixture.py"
    script.write_text('''import bpy, json, sys
from pathlib import Path
p = Path(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
for name, faces in json.loads((p / "tris.json").read_bytes()).items():
    ids = {}
    indices = [[ids.setdefault(tuple(v), len(ids)) for v in face] for face in faces]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(list(ids), [], indices)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new(name, mesh))
bpy.ops.wm.save_as_mainfile(filepath=str(p / "scene_layers.blend"))
bpy.ops.export_scene.fbx(filepath=str(p / "split_PROPOSED.fbx"), bake_anim=False)
''', encoding="utf-8")
    subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script),
                    "--", str(root)], capture_output=True, check=True, timeout=60)
    dump(root / "census.json", {"schema": "agr-scene-census/1", "source_sha256": "1" * 64,
                                "objects": [{"name": name} for name in meshes]})
    return root, blender, walls, refs


@pytest.fixture
def admission(step0, tmp_path):
    split, blender, walls, refs = step0
    gate = tmp_path / "gate1"
    gate.mkdir()
    budget = {"npm": 0, "vpm": 0}
    groups = [("walls", "wall", walls), ("windows", "window", refs), ("slats", "decor", ["slat"]),
              ("disputed", "other", ["disputed"])]
    parts = tmp_path / "PartsList.json"
    dump(parts, dict(synthetic=False, object_id="test", source_tier="B", triangle_budget=budget,
                     sources=[dict(kind="model", reference=name, sha256=sha(split / name)) for name in
                              ("scene_layers.blend", "split_PROPOSED.fbx", "census.json")],
                     parts=[dict(id=key, part_class=kind, operation="keep", triangle_budget=budget,
                                 sources=[dict(kind="object", reference=name) for name in names])
                            for key, kind, names in groups]))
    png = gate / "sheet.png"
    Image.new("RGB", (16, 16), "blue").save(png)
    record = gate / "confirmation.json"
    dump(record, dict(schema="agr-gate1-confirmation/1", stage="gate1", decision="accept", status="project",
                      source="chat", text="confirmed fixture", who="Artem", when="2026-12-04T13:00:00+01:00",
                      project_ref="https://example.test/confirmation", deferred_groups=["disputed"],
                      parts_list_sha256=sha(parts), sheet_sha256=sha(png)))
    return split, blender, parts, png, record


def apply(admission, out, *, ok=True):
    split, blender, parts, png, record = admission
    return agr("scene", "apply-decision", parts.parent, "--split", split, "--decision", record, "--out", out,
               "--blender", blender, ok=ok)


@pytest.mark.usefixtures("native_writer")
def test_public_body_chain(admission, tmp_path):
    split, blender, parts, png, record = admission
    protected = [parts, png, record, *split.glob("*")]
    hashes = [sha(path) for path in protected]
    copied, plan, body, sheet = [tmp_path / name for name in ("split", "plan", "body", "sheet")]
    apply(admission, copied)
    applied = json.loads((copied / "applied.json").read_bytes())
    assert applied["decision_sha256"] == sha(record)
    assert applied["layers"]["DECOR_INSET"] == ["slat"] and applied["layers"]["DEFERRED"] == ["disputed"]
    assert (copied / "split_CORRECTED.fbx").is_file()
    agr("body-plan", copied, "--floor", "11.1..14.25", "--out", plan, "--blender", blender)
    measured = json.loads((plan / "measurements.json").read_bytes())
    assert measured["matched"] == 2 and len(measured["unmatched_windows"]) == 1
    assert len(measured["unmatched_wall_openings"]) == 1
    agr("body", "--blender", blender, plan / "BodyPlan.json", body)
    agr("body-sheet", copied, plan, body, "--out", sheet, "--blender", blender)
    data = json.loads((sheet / "receipt.json").read_bytes())
    assert data["stage"] == "body" and data["status"] == "awaiting_decision" and len(data["reply_options"]) == 3
    assert data["sha256"] == sha(sheet / "sheet.png")
    assert data["matched"] == 2 and data["window_count"] == 3 and data["camera"]["projection"] == "orthographic"
    assert not (tmp_path / "body-decision.json").exists()
    with Image.open(sheet / "sheet.png") as review:
        source_colors = review.crop((15, 446, 635, 791)).getcolors() or []
        body_colors = review.crop((645, 446, 1265, 791)).getcolors() or []
        assert any(color == (147, 149, 149) for _, color in source_colors)
        assert any(color == (50, 111, 159) for _, color in body_colors)
    apply(admission, copied, ok=False)
    assert hashes == [sha(path) for path in protected]
    candidate = body / "body.blend"
    candidate.write_bytes(candidate.read_bytes() + b"stale")
    assert "Stale" in agr("body-sheet", copied, plan, body, "--out", tmp_path / "stale",
                          "--blender", blender, ok=False).stderr
    assert not (tmp_path / "stale").exists()
    for invalid in ("", "nan..14.25", "11.1..inf", "0..0.0024"):
        assert "--floor" in agr("body-plan", copied, "--floor", invalid, "--out", tmp_path / "invalid",
                                ok=False).stderr
    assert not (tmp_path / "invalid").exists()


@pytest.mark.parametrize("fault, error", [("parts", "parts_list_sha256"), ("sheet", "sheet_sha256"),
                                          ("local", "Gate 1"), ("deferred", "missing_id"),
                                          ("alias", "new directory"), ("partial", "Gate 1"),
                                          ("unknown_name", "NO_SUCH_WINDOW")])
def test_rejected_apply(admission, tmp_path, fault, error):
    split, _, parts, png, record = admission
    data = json.loads(record.read_bytes())
    out = tmp_path / "split"
    if fault == "parts":
        parts.write_bytes(parts.read_bytes() + b" ")
    elif fault == "sheet":
        png.write_bytes(png.read_bytes() + b" ")
    elif fault == "local":
        data["status"] = "local"
    elif fault == "deferred":
        data["deferred_groups"] = ["missing_id"]
    elif fault == "alias":
        out = split / "scene_layers.blend"
    elif fault == "partial":
        data.pop("sheet_sha256")
    else:
        payload = json.loads(parts.read_bytes())
        payload["parts"][1]["sources"].append({"kind": "object", "reference": "NO_SUCH_WINDOW"})
        dump(parts, payload)
        data["parts_list_sha256"] = sha(parts)
    dump(record, data)
    protected = [parts, png, record, split / "scene_layers.blend"]
    hashes = [sha(path) for path in protected]
    assert error in apply(admission, out, ok=False).stderr
    assert not out.exists() or fault == "alias"
    assert hashes == [sha(path) for path in protected]


def test_aliased_input(admission, tmp_path):
    split, blender, parts, png, _ = admission
    alias = tmp_path / "aliased-decision.json"
    os.link(parts, alias)
    attempt = (split, blender, parts, png, alias)
    before = sha(parts)
    assert "Aliased inputs" in apply(attempt, tmp_path / "result", ok=False).stderr
    assert sha(parts) == sha(alias) == before
    assert not (tmp_path / "result").exists()


def test_mutated_record_during_apply(admission, tmp_path, monkeypatch):
    from dt_ai.intake import body_chain

    split, blender, parts, _, record = admission
    native = body_chain._blender

    def changed(*args):
        native(*args)
        record.write_bytes(record.read_bytes() + b" ")

    monkeypatch.setattr(body_chain, "_blender", changed)
    out = tmp_path / "result"
    with pytest.raises(ValueError, match="Input changed during the run"):
        body_chain.apply(parts.parent, split, record, out, blender)
    assert not (out / "applied.json").exists()


def test_section_schedule_requires_exact_confirmed_bytes(admission, tmp_path):
    split, blender, parts, _, record = admission
    schedule = tmp_path / "ContourSchedule.json"
    dump(schedule, {"schema": "agr-wall-section-schedule/1", "source_sha256": "1" * 64,
                    "floor_m": [12, 14.2], "levels_m": [13.8, 14], "closure_polygons_xy_m": []})
    copied, plan = tmp_path / "copied", tmp_path / "plan"
    part_data = json.loads(parts.read_bytes())
    part_data["sources"].append(dict(kind="model", reference=schedule.name, sha256=sha(schedule)))
    dump(parts, part_data)
    dump(record, dict(json.loads(record.read_bytes()), parts_list_sha256=sha(parts)))
    apply(admission, copied)
    args = ("body-plan", copied, "--floor", "12..14.2", "--out", plan, "--blender", blender)
    before = schedule.read_bytes()
    assert "schedule" in agr(*args, ok=False).stderr.lower()
    schedule.write_bytes(before + b" ")
    assert "stale" in agr(*args, "--contour-schedule", schedule, ok=False).stderr.lower()
    assert not plan.exists()
    schedule.write_bytes(before)
    alias = tmp_path / "schedule-link"
    os.link(schedule, alias)
    assert "new directory" in agr("body-plan", copied, "--floor", "12..14.2", "--out", alias,
                                  "--contour-schedule", schedule, ok=False).stderr
    assert alias.read_bytes() == before
    for wrong_band in ("11.1..14.2", "12..14.25"):
        assert "wrong source/band" in agr("body-plan", copied, "--floor", wrong_band, "--out", plan,
                                          "--contour-schedule", schedule, ok=False).stderr
    assert not plan.exists()
    agr(*args, "--contour-schedule", schedule)
    report = json.loads((plan / "measurements.json").read_bytes())
    assert report["contour_schedule_sha256"] == sha(schedule)
    assert report["matched"] == 2 and report["cap_deviation_mm"] is None
