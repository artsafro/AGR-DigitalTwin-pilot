"""Synthetic two-project preview and optional Mnemos integration."""
import json
import os
from pathlib import Path
import sqlite3

import pytest

from adapters.max.agr_tools import passport_core
from dt_ai.continuity.memory import Mnemos
from dt_ai.continuity.registry import suggest
from dt_ai.continuity.workflow import advance
from dt_ai.placement import scene


def fixture(root, name="North", seed=17, size=12):
    job = root / name
    job.mkdir(parents=True)
    path = job / f"{name} data.json"
    doc = passport_core.new_passport(name, path.name, ts="2026-01-01T00:00:00Z")
    doc["normalization"]["origin_m"] = [seed, 0, 0]
    (job/"passport.json").write_bytes(passport_core.dumps(doc))
    points = [dict(handle=f"P{i}", label="tree" if i % 2 else "bench", x=seed+1+i%16,
                   y=1+i//16, z=0, inside=True, rotation=seed) for i in range(size)]
    ground = dict(vertices=[[seed, 0, 0], [seed+20, 0, 1], [seed+20, 100, 2], [seed, 100, 1]],
                  triangles=[[0, 1, 2], [2, 3, 0]])
    facts = {"tree": dict(bbox_min=[-1, -1, 0], bbox_max=[1, 1, 4]),
             "bench": dict(bbox_min=[-1, -.5, 0], bbox_max=[1, .5, 1], bottom_faces=[])}
    library = [scene.flora_entry("tree", facts["tree"], (4, 4)), scene.maf_entry("bench", facts["bench"], None)]
    path.write_text(json.dumps(dict(project_id=name, points=points, ground=ground, library=library,
                                    facts=facts, seed=seed)))
    return job


def test_transfer_resume_and_stale_actor(tmp_path):
    job = fixture(tmp_path)
    a = advance(job, actor="first", expected="placement")
    assert a["next_tool"] == "scene-plan" and a["totals"]["placed"] == 12
    with pytest.raises(ValueError, match="stale"):
        advance(job, actor="old", expected="placement")
    b = advance(job, actor="second", expected="scene-plan", include_result=True)
    assert [x["actor"] for x in b["history"]] == ["first", "second"]
    assert b["results"]["scene-plan"]["offset"] == [17, 0, 0]
    assert b["next_tool"] == "done" and not b["delivery_passed"]
    c = advance(job, actor="third", include_result=True)
    assert c["executed"] is None and b["results"] == c["results"]


def test_new_inputs_and_project_are_independent(tmp_path):
    a = fixture(tmp_path)
    b = fixture(tmp_path, "South", 33)
    one = advance(a, actor="first")
    two = advance(b, actor="first")
    assert one["run_id"] != two["run_id"] and one["history"] != two["history"]
    assert advance(a, actor="reader", inspect=True)["next_tool"] == "scene-plan"
    src = a/"North data.json"
    src.write_text(json.dumps(dict(json.loads(src.read_bytes()), seed=42)))
    with pytest.raises(ValueError, match="stale"):
        advance(a, actor="second", expected="scene-plan")
    assert advance(a, actor="second")["run_id"] != one["run_id"]
    assert advance(b, actor="second")["next_tool"] == "done"


def test_missing_sidecar_falls_back(tmp_path):
    job = fixture(tmp_path)
    advance(job, actor="initial")
    receipt = advance(job, actor="next", memory=Mnemos(tmp_path/"missing", tmp_path/"store"))
    assert receipt["memory"]["status"] == "unavailable" and receipt["executed"] == "scene-plan"


@pytest.mark.parametrize("fault", ["project", "passport", "traversal", "symlink", "duplicate", "facts", "seed"])
def test_invalid_job_no_preview(tmp_path, fault):
    job = fixture(tmp_path)
    path = job/"North data.json"
    data = json.loads(path.read_bytes())
    if fault == "project":
        data["project_id"] = "South"
    if fault in ("passport", "traversal"):
        pp = job/"passport.json"
        pp.write_bytes(passport_core.dumps(passport_core.new_passport(
            "Other" if fault == "passport" else "North", "../North/North data.json")))
    if fault == "duplicate":
        data["points"].append(data["points"][0])
    if fault == "facts":
        data["facts"]["tree"]["bbox_max"][2] = 40
    if fault == "seed":
        data["seed"] = False
    path.write_text(json.dumps(data))
    if fault == "symlink":
        path.rename(tmp_path/"other")
        path.symlink_to(tmp_path/"other")
    with pytest.raises((ValueError, scene.PlacementStopped)):
        advance(job, actor="test")
    if (job/".agr-preview.sqlite").exists():
        with sqlite3.connect(job/".agr-preview.sqlite") as db:
            assert db.execute("SELECT count(*) FROM sqlite_master WHERE name='previews'").fetchone()[0] == 0


def test_checkpoint_damage(tmp_path):
    job = fixture(tmp_path)
    advance(job, actor="first")
    with sqlite3.connect(job/".agr-preview.sqlite") as db:
        db.execute("UPDATE previews SET payload=?", (b"{}",))
    with pytest.raises(ValueError, match="damaged"):
        advance(job, actor="second")


def test_catalog_suggestions_bind_current_job_only(tmp_path):
    job = fixture(tmp_path)
    stage = ("oks-vpm", "inspect")
    result = suggest(job, *stage, {"inspect": {"manifest": "{source}"}})
    assert result["commands"]["inspect"]["argv"] == ["agr", "inspect", "--manifest", str(job/"North data.json")]
    assert "stage-decision" not in result["commands"]
    assert not suggest(job, "oks-vpm", "delivery-export")["commands"]
    with pytest.raises(ValueError):
        suggest(job, *stage, {"stage-decision": {}})
    with pytest.raises(ValueError):
        suggest(job, *stage, {"inspect": {"manifest": "{workspace}/../South/other.json"}})


@pytest.mark.skipif(not os.getenv("AGR_MNEMOS_TEST"), reason="optional Mnemos 0.8.0")
def test_real_mcp_between_models_and_jobs(tmp_path):
    memory = Mnemos(Path(os.environ["AGR_MNEMOS_TEST"]), tmp_path/"memory", share_methods=True)
    job = fixture(tmp_path)
    a = advance(job, actor="model-A", memory=memory)
    b = advance(job, actor="model-B", memory=memory)
    c = advance(fixture(tmp_path, "South", 33), actor="model-B", memory=memory)
    for response in (a, b, c):
        assert response["memory"]["status"] == "available", response["memory"]
    assert a["memory"]["saved"] and not a["memory"]["known_method"]
    assert b["memory"]["matched"] and b["executed"] == "scene-plan"
    assert c["memory"]["known_method"] and not c["memory"]["matched"] and c["executed"] == "placement"


def test_inspect_and_changed_revision(tmp_path):
    job = fixture(tmp_path)
    before = advance(job, actor="old", inspect=True)
    assert not (job/".agr-preview.sqlite").exists()
    path = job/"North data.json"
    path.write_bytes(path.read_bytes()+b" ")
    with pytest.raises(ValueError, match="revision"):
        advance(job, actor="new", revision=before["run_id"], expected="placement")


def test_multiple_workers_cannot_repeat_a_step(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    job = fixture(tmp_path)
    def attempt(actor):
        try:
            return advance(job, actor=actor, expected="placement")["executed"]
        except ValueError as exc:
            assert "stale" in str(exc)
            return "refused"
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt, ["first", "second"])) == ["placement", "refused"]


def test_no_facts_no_scene_plan(tmp_path):
    job = fixture(tmp_path)
    path = job/"North data.json"
    data = json.loads(path.read_bytes())
    del data["facts"]
    path.write_text(json.dumps(data))
    receipt = advance(job, actor="first", include_result=True)
    assert receipt["next_tool"] == "done" and set(receipt["results"]) == {"placement"}


def test_roll_back_on_source_change(tmp_path, monkeypatch):
    from dt_ai.continuity import registry

    job = fixture(tmp_path)
    original = registry.place
    def changed(args):
        report = original(args)
        (job/"North data.json").write_text("{}")
        return report
    monkeypatch.setattr(registry, "place", changed)
    with pytest.raises(ValueError, match="changed"):
        advance(job, actor="test")


def test_source_bound_automatically_and_foreign_path_refused(tmp_path):
    job = fixture(tmp_path)
    source = job/"source.fbx"
    source.write_bytes(b"catalog binding fixture only")
    (job/"passport.json").write_bytes(passport_core.dumps(passport_core.new_passport(job.name, source.name)))
    proposal = suggest(job, "oks-vpm", "scene-prepare", {"scene-prepare": {"out": "{workspace}/staging"}})
    assert str(source) in proposal["commands"]["scene-prepare"]["argv"]
    assert proposal["commands"]["stage-bootstrap"]["missing"] == ["source"]
    staged = suggest(job, "oks-vpm", "scene-prepare", {"stage-bootstrap": {"source": "inputs/file.fbx"}})
    assert "inputs/file.fbx" in staged["commands"]["stage-bootstrap"]["argv"]
    with pytest.raises(ValueError, match="project-relative"):
        suggest(job, "oks-vpm", "inspect", {"inspect": {"manifest": str(tmp_path/"South/file.json")}})


def test_duplicate_json_key(tmp_path):
    job = fixture(tmp_path)
    path = job/"North data.json"
    path.write_text('{"seed":44,' + path.read_text()[1:])
    with pytest.raises(ValueError, match="duplicate"):
        advance(job, actor="first")
