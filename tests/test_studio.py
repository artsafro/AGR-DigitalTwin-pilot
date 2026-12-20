"""Synthetic coordination regression. No authorizations or customer projects."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import sqlite3

import pytest

from adapters.max.agr_tools import passport_core
from dt_ai.continuity import studio
from dt_ai.core.io import digest, write_json


def fixture(parent, *, facade=True, name="SYNTH_001", count=1):
    root = parent/name
    root.mkdir(parents=True)
    source = studio.ROOT/"jobs/SYNTH-001"
    master = json.loads((source/"project.json").read_bytes())
    master["project"]["project_id"] = name
    shutil.copyfile(source/"fixture-definition.json", root/"fixture-definition.json")
    if facade:
        panels = [dict(id=f"south{i}", outward=[0, -1], origin_m=[i*3.5, 0, 0], size_m=[3, .3, 2],
                       openings=[dict(kind="window", id=f"w{i}", rect_m=[1, .5, 2, 1.5])]) for i in range(count)]
        cfg = dict(materials=dict(wall=1, reveal=6), windows=dict(columns=2, rows=1, inset_m=.05))
        spec = dict(panels=panels, config=cfg,
                    material_map={"1": "MAT_Plaster", "6": "MAT_Copper", "4": "MAT_Copper", "10": "MAT_Plaster"})
        write_json(root/"facade.json", spec)
        master["project"]["inputs"]["facade.json"] = digest((root/"facade.json").read_bytes())
    write_json(root/"project.json", master)
    (root/"passport.json").write_bytes(passport_core.dumps(
        passport_core.new_passport(name, "project.json", ts="2026-01-01T00:00:00Z")))
    return root


def run(job, out, **kwargs):
    return asyncio.run(studio.coordinate(job, out, **kwargs))


def test_manual_baseline_and_two_workers_match(tmp_path):
    from dt_ai.core.build import build
    job = fixture(tmp_path, facade=False)
    before = build(studio.ROOT, job/"project.json", tmp_path/"baseline")
    after = run(job, tmp_path/"preview", actor="planner")
    assert after["export"]["bundle_sha256"] == digest(before.read_bytes())
    assert after["export"]["checks"]["C004"] == "not_run" and not after["delivery_passed"]


def test_resume_and_reuse(tmp_path):
    job, out = fixture(tmp_path), tmp_path/"out"
    first = run(job, out, actor="first", pause=True)
    assert not out.exists() and first["next_tool"] == "uv"
    second = run(job, out, actor="other", revision=first["revision"])
    assert all(v["cached"] and v["actor"] == "first" for v in second["tasks"].values())
    assert second["export"]["surfaces"] == 84 and second["export"]["panels"] == 1
    assert run(job, out, actor="third")["export"]["reused"]
    (out/"development_bundle.zip").write_bytes(b"changed")
    with pytest.raises(ValueError, match="export changed"):
        run(job, out, actor="third")


@pytest.mark.parametrize("fault", ["unapproved", "mapping", "density", "unsafe", "changed", "checkpoint"])
def test_failures_are_not_published(tmp_path, fault):
    job, out = fixture(tmp_path), tmp_path/"out"
    first = run(job, out, actor="first", pause=True)
    project = json.loads((job/"project.json").read_bytes())
    if fault == "unapproved":
        project["registry"]["materials"][0]["status"] = "proposed"
    if fault in ("mapping", "changed", "density"):
        spec = json.loads((job/"facade.json").read_bytes())
        if fault == "mapping":
            del spec["material_map"]["10"]
        else:
            spec["panels"][0]["size_m"][0] = 25
        write_json(job/"facade.json", spec)
        if fault != "changed":
            project["project"]["inputs"]["facade.json"] = digest((job/"facade.json").read_bytes())
    if fault == "unsafe":
        out.symlink_to(job)
    if fault == "checkpoint":
        with sqlite3.connect(job/".agr-preview.sqlite") as db:
            db.execute("UPDATE studio SET payload=?", (b"broken",))
    write_json(job/"project.json", project)
    with pytest.raises((ValueError, studio.StepError)):
        run(job, out, actor="second")
    assert not (out/"development_bundle.zip").exists()
    if fault == "density":
        with pytest.raises(ValueError, match="stale"):
            run(job, out, actor="second", revision=first["revision"])


def test_input_changes_during_stage(tmp_path, monkeypatch):
    job, out = fixture(tmp_path), tmp_path/"out"
    real = studio.geometry
    def replace(*args):
        result = real(*args)
        with (job/"project.json").open("ab") as f:
            f.write(b" ")
        return result
    monkeypatch.setattr(studio, "geometry", replace)
    with pytest.raises(ValueError, match="changed"):
        run(job, out, actor="preview")
    assert not out.exists()


def test_offline_memory(tmp_path):
    memory = studio.Mnemos(tmp_path/"missing", tmp_path/"store")
    report = run(fixture(tmp_path), tmp_path/"out", memory=memory, actor="preview")
    assert report["entry"]["status"] == "unavailable" and not report["delivery_passed"]


@pytest.mark.skipif(not os.environ.get("AGR_MNEMOS_TEST") or not os.environ.get("DT_BLENDER"),
                    reason="requires optional Mnemos and Blender")
def test_recover_verify_and_transfer(tmp_path):
    mem = studio.Mnemos(Path(os.environ["AGR_MNEMOS_TEST"]), tmp_path/"memory", share_methods=True)
    job, out = fixture(tmp_path), tmp_path/"out"
    first = run(job, out, actor="first", pause=True, memory=mem)
    assert not first["entry"]["known_method"]
    assert not (tmp_path/"memory/methods.db").exists()
    with pytest.raises(studio.StepError, match="export"):
        run(job, out, actor="bad", blender=str(tmp_path/"missing"), memory=mem)
    assert not out.exists() and not (tmp_path/"memory/methods.db").exists()
    second = run(job, out, actor="second", revision=first["revision"],
                 blender=os.environ["DT_BLENDER"], memory=mem)
    assert second["entry"]["matched"] and second["export"]["checks"]["C004"] == "pass"
    assert second["export"]["lessons"] == [dict(stage="export", advice=studio.LESSONS["export"])]
    other = run(fixture(tmp_path, name="Other"), tmp_path/"target", memory=mem, actor="third", pause=True)
    assert other["entry"]["known_method"] and not other["entry"]["matched"]
    assert other["precautions"] == [studio.LESSONS["export"]]


def test_two_external_worker_processes(tmp_path):
    import subprocess
    from concurrent.futures import ThreadPoolExecutor

    root, out = fixture(tmp_path), tmp_path/"out"
    plan = run(root, out, actor="lead", dispatch=("a", "b"))
    with pytest.raises(ValueError, match="missing"):
        run(root, out, actor="lead", revision=plan["revision"], collect=True)
    def invoke(argv):
        return json.loads(subprocess.check_output(argv, text=True, timeout=60))
    with ThreadPoolExecutor(2) as pool:
        workers = list(pool.map(invoke, [c["argv"] for c in plan["assignments"]]))
    assert not out.exists()
    assert [list(r["tasks"]) for r in workers] == [["geometry"], ["textures"]]
    assert invoke(plan["assignments"][0]["argv"])["tasks"]["geometry"]["cached"]
    final = invoke(plan["collect"])
    assert final["export"]["surfaces"] == 84
    assert final["tasks"]["geometry"]["actor"] == "a" and final["tasks"]["textures"]["actor"] == "b"


def test_no_foreign_task_or_mixed_revision(tmp_path):
    a = fixture(tmp_path, name="A")
    b = fixture(tmp_path, name="B")
    plan = run(a, tmp_path/"out", actor="lead", dispatch=("a", "b"))
    with pytest.raises(ValueError, match="stale"):
        run(b, tmp_path/"out2", actor="b", revision=plan["revision"], task="textures")
    with pytest.raises(ValueError, match="revision"):
        run(a, tmp_path/"out", actor="a", task="geometry")


def test_alias_facade_cannot_silently_select_default_geometry(tmp_path):
    root = fixture(tmp_path)
    project = json.loads((root/"project.json").read_bytes())
    inputs = project["project"]["inputs"]
    inputs["./facade.json"] = inputs.pop("facade.json")
    write_json(root/"project.json", project)
    with pytest.raises(ValueError, match="facade.json"):
        studio._inputs(root)
