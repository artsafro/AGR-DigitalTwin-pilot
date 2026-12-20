"""Shared shapes must preserve per-object transforms, materials and validation."""
import os

import pytest

from dt_ai.continuity import instances, studio
from dt_ai.continuity.workflow import advance
from dt_ai.core.io import digest, read_json, write_json
from dt_ai.geometry import facade
from test_continuity import fixture as site
from test_pipeline_reuse import edit_panel
from test_studio import fixture, run


def parameters(job):
    spec = read_json((job/"facade.json").read_bytes())
    return spec["panels"], spec["config"], read_json(studio.STANDARD.read_bytes())


def test_exact_shapes_and_independent_poses(tmp_path):
    panels, config, standard = parameters(fixture(tmp_path, count=6))
    panels[1]["outward"] = [.6, -.8]
    panels[2]["openings"][0]["rect_m"][0] += .00001
    config.update(mesh_origin_m=[1, 0, 0], panel_windows={"south3": dict(columns=1, rows=1, inset_m=.06)},
                  projections={"south4": [dict(kind="cornice", rect_m=[0, 1.6, 3, 1.7], depth_m=.2, material=4)]})
    full, expected = facade.build(panels, config, standard)
    scene, checks = facade.build(panels, config, standard, instances=True)
    assert scene["panel_types"] == 4
    assert scene["objects"][0]["mesh"] == scene["objects"][2]["mesh"]
    assert scene["objects"][0]["mesh"] != scene["objects"][4]["mesh"]
    assert len(scene["meshes"]) < len(scene["objects"])
    assert list(facade.expand_instances(scene)) == full["meshes"]
    assert checks == expected


@pytest.mark.parametrize("fault", ["precision", "origin", "axes", "overlap"])
def test_invalid_second_instance_never_inherits_first_check(tmp_path, fault):
    panels, config, standard = parameters(fixture(tmp_path, count=2))
    second = panels[1]
    if fault == "precision":
        second["origin_m"][0] = 1e8
    if fault == "origin":
        second["origin_m"][1] = True
    if fault == "axes":
        second["outward"] = [1, 1]
    if fault == "overlap":
        second["openings"] *= 2
    with pytest.raises(ValueError):
        facade.build(panels, config, standard, instances=True)


def test_compact_preview_no_overwrite_or_bad_mapping(tmp_path):
    job = fixture(tmp_path, count=5)
    result = instances.preview(job, tmp_path/"out")
    assert result["meshes"] == 2 and result["objects"] == 10 and not result["delivery_passed"]
    with pytest.raises(ValueError):
        instances.preview(job, tmp_path/"out")
    path = job/"facade.json"
    spec = read_json(path.read_bytes())
    spec["material_map"]["1"] = "Unknown"
    write_json(path, spec)
    data = read_json((job/"project.json").read_bytes())
    data["project"]["inputs"][path.name] = digest(path.read_bytes())
    write_json(job/"project.json", data)
    with pytest.raises(ValueError, match="material"):
        instances.preview(job, tmp_path/"bad")
    assert not (tmp_path/"bad").exists()


def test_auto_site_boundary(tmp_path):
    box = tmp_path/"library"
    for size, label, state in [(15,"Small","bypass"), (16,"First","miss"), (16,"Second","hit")]:
        job = site(tmp_path, label, size=size)
        result = advance(job, actor="test", toolbox=box, auto=True)
        assert result["toolbox"]["placement"] == state
        if size==15:
            assert not box.exists()
    with pytest.raises(ValueError, match="toolbox"):
        advance(job, actor="test", auto=True)


def test_auto_handoff_is_pinned(tmp_path):
    job, out = fixture(tmp_path, count=3), tmp_path/"out"
    box = tmp_path/"box"
    plan = run(job, out, actor="test", auto=True, toolbox=box, dispatch=("first","second"))
    assert all("--auto" in item["argv"] for item in plan["assignments"])
    assert "--auto" in plan["collect"]
    with pytest.raises(ValueError, match="stale"):
        run(job, out, actor="test", toolbox=box, revision=plan["revision"])
    result = run(job, out, actor="test", toolbox=box, auto=True)
    assert result["toolbox"]["policy"]["meshes"] == 2 and not box.exists()


@pytest.mark.skipif(not os.environ.get("DT_BLENDER"), reason="requires Blender")
def test_linked_blender_reopens(tmp_path):
    job = fixture(tmp_path, count=10)
    result = instances.preview(job, tmp_path/"linked", blender=os.environ["DT_BLENDER"])
    assert result["audit"]["reopened"] and result["audit"]["objects"] == 20
    assert result["audit"]["meshes"] == 2


@pytest.mark.skipif(not os.environ.get("DT_BLENDER"), reason="requires Blender")
def test_auto_admission_needs_verified_recurrence(tmp_path):
    box = tmp_path/"library"
    previous = None
    for i, (decision, state) in enumerate([("seed","miss"), ("bypass", None), ("lookup","miss"), ("lookup","hit")]):
        job = fixture(tmp_path/str(i), count=2)
        if i:
            edit_panel(job)
        result = run(job, tmp_path/f"out{i}", actor="test", toolbox=box, auto=True, blender=os.environ["DT_BLENDER"])
        metrics = result["toolbox"]
        assert metrics["policy"]["export"] == decision
        assert metrics["fbx"] == (dict(npm=state, vpm=state) if state else {})
        assert result["export"]["checks"]["C004"] == "pass" and not result["delivery_passed"]
        if i > 1:
            assert result["export"]["layout_sha256"] == previous
        previous = result["export"]["layout_sha256"]


@pytest.mark.parametrize("linked", [False, True])
def test_unknown_opening_never_becomes_a_void(tmp_path, linked):
    panels, config, standard = parameters(fixture(tmp_path))
    panels[0]["openings"][0]["kind"] = "windwo"
    with pytest.raises(ValueError, match="opening kind"):
        facade.build(panels, config, standard, instances=linked)


@pytest.mark.parametrize("origin,edge", [(35000.00099, 1.50194), (16999.9998, 1.50116)])
def test_stored_float_transform_preserves_each_occurrence(tmp_path, origin, edge):
    panels, config, standard = parameters(fixture(tmp_path, count=2))
    for panel in panels:
        panel["openings"] = [dict(kind="void", id=str(i), rect_m=[x, .5, y, 1.5])
                             for i, (x, y) in enumerate([(1, 1.5), (edge, 2)])]
    panels[1]["origin_m"][0] = origin
    with pytest.raises(ValueError, match="precision|degenerate"):
        facade.build(panels, config, standard, instances=True)
