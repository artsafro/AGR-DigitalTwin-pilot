"""The optional toolbox only reuses source-equivalent intermediates."""
import os
from pathlib import Path

import pytest

from adapters.max.agr_tools import passport_core
from dt_ai.continuity import registry, reuse, studio
from dt_ai.continuity.workflow import advance
from dt_ai.core.io import digest, read_json, write_json
from test_continuity import fixture as site
from test_studio import fixture as facade, run


def test_placement_rebinds_origin_and_rejects_stale_terrain(tmp_path, monkeypatch):
    box = tmp_path/"tools"

    def step(job, **kwargs):
        return advance(job, actor="preview", toolbox=box, include_result=True, **kwargs)

    a, b = site(tmp_path, "North"), site(tmp_path, "South")
    assert step(a, inspect=True)["next_tool"] == "placement" and not box.exists()
    assert step(a)["toolbox"]["placement"] == "miss"
    first = step(a)["results"]
    passport = b/"passport.json"
    doc = passport_core.loads(passport.read_bytes())
    doc["normalization"]["origin_m"][0] += 3
    passport.write_bytes(passport_core.dumps(doc))
    with monkeypatch.context() as m:
        m.setattr(registry, "place", lambda _: pytest.fail("unexpected engine call"))
        assert step(b)["toolbox"]["placement"] == "hit"
        other = step(b)["results"]
    assert first["placement"] == other["placement"]
    assert {i["library_id"] for i in other["placement"]["instances"]} == {"tree", "bench"}
    assert other["scene-plan"]["offset"] == [20, 0, 0]
    for old, new in zip(first["scene-plan"]["instances"], other["scene-plan"]["instances"], strict=True):
        assert new["scene_pivot"][0] == pytest.approx(old["scene_pivot"][0]-3)
    path = b/"South data.json"
    data = read_json(path.read_bytes())
    for point in data["ground"]["vertices"]:
        point[2] += .25
    write_json(path, data)
    changed = step(b)
    assert changed["toolbox"]["placement"] == "miss"
    assert changed["results"]["placement"] != first["placement"]
    data["seed"] += 1
    write_json(path, data)
    assert step(b)["toolbox"]["placement"] == "miss"


def test_placement_bad_entry_and_unverified_report(tmp_path, monkeypatch):
    box = tmp_path/"tools"
    a, b = site(tmp_path, "North"), site(tmp_path, "South")
    with pytest.raises(ValueError):
        advance(a, actor="test", toolbox=a/"bad")
    original = registry.place
    with monkeypatch.context() as m:
        m.setattr(registry, "place", lambda args: dict(original(args), status="review"))
        assert advance(a, actor="test", toolbox=box)["status"] == "review"
        assert not box.exists()
    first = advance(b, actor="test", toolbox=box, include_result=True)
    entry, = box.rglob("*.entry")
    entry.write_bytes(b"broken")
    second = advance(site(tmp_path, "East"), actor="test", toolbox=box, include_result=True)
    assert second["toolbox"]["placement"] == "invalid"
    assert first["results"] == second["results"]


def test_fbx_keys_track_bridge_inputs(tmp_path):
    job, box = tmp_path/"job", tmp_path/"box"
    path = tmp_path/"example.fbx"
    layout = {"surfaces": [dict(vertices=[[0, 0, 0]], npm_uv=[[0, 0]], vpm_uv=[[1, 0]])]}

    def export(profile, address="One", binary="v1", atlas=b"atlas"):
        runner = reuse.PreviewRun(job, box, "current")
        request = dict(layout=layout, fbx=str(path), profile=profile, address=address)

        def produce():
            path.write_bytes(b"example")
            return dict(profile=profile, operation="export", fbx_sha256=digest(b"example"))

        _, raw = reuse.export(runner, binary, request, {"npm/atlas.png": atlas}, produce)
        assert raw == b"example"
        runner.publish()
        return runner.metrics()["fbx"][profile]

    assert [export(p) for p in ("npm", "vpm")] == ["miss", "miss"]
    assert export("npm", atlas=b"new") == "miss" and export("vpm", atlas=b"new") == "hit"
    assert export("vpm", binary="v2") == "miss" and export("vpm", address="Two") == "miss"
    layout["surfaces"][0]["npm_uv"][0][0] = .5
    assert export("npm") == "miss" and export("vpm") == "hit"
    layout["surfaces"][0]["vertices"][0][0] = 1
    assert export("npm") == export("vpm") == "miss"


def edit_panel(job):
    path = job/"facade.json"
    spec = read_json(path.read_bytes())
    spec["panels"][-1]["openings"][0]["rect_m"][0] = .9
    write_json(path, spec)
    model = read_json((job/"project.json").read_bytes())
    model["project"]["inputs"]["facade.json"] = digest(path.read_bytes())
    write_json(job/"project.json", model)


@pytest.mark.skipif(not os.environ.get("DT_BLENDER"), reason="requires Blender")
def test_handoff_partial_panel_and_reimport(tmp_path, monkeypatch):
    box, out = tmp_path/"box", tmp_path/"out"
    a, b = facade(tmp_path, name="Alpha", count=3), facade(tmp_path, name="Beta", count=3)
    first = run(a, out, actor="first", toolbox=box, pause=True)
    assert first["toolbox"]["panels"] == {"miss": 3} and not box.exists()
    options = dict(actor="review", toolbox=box, blender=os.environ["DT_BLENDER"])
    cold = run(a, out, **options)
    assert cold["toolbox"]["fbx"] == {"npm": "miss", "vpm": "miss"}
    with monkeypatch.context() as m:
        m.setattr(studio.build, "run_blender", lambda *args: pytest.fail("unexpected re-export"))
        warm = run(b, tmp_path/"other", **options)
    assert warm["toolbox"]["panels"] == {"hit": 3}
    assert warm["toolbox"]["fbx"] == {"npm": "hit", "vpm": "hit"}
    assert warm["export"]["checks"]["C004"] == "pass" and not warm["delivery_passed"]
    assert warm["export"]["layout_sha256"] == cold["export"]["layout_sha256"]
    edit_panel(b)
    changed = run(b, tmp_path/"changed", actor="test", toolbox=box)
    assert changed["toolbox"]["panels"] == {"hit": 2, "miss": 1}
    reference = facade(tmp_path/"base", name="Beta", count=3)
    edit_panel(reference)
    baseline = run(reference, tmp_path/"control", actor="test")
    assert baseline["export"]["bundle_sha256"] == changed["export"]["bundle_sha256"]


def test_failed_audit_leaves_no_shared_entries(tmp_path, monkeypatch):
    box = tmp_path/"tools"
    job = facade(tmp_path, count=2)

    def fail(*args):
        raise ValueError("forced independent rejection")

    def fake_export(executable, root, request, work):
        data = b"synthetic failure test"
        Path(request["fbx"]).write_bytes(data)
        return dict(profile=request["profile"], operation="export", fbx_sha256=digest(data))

    monkeypatch.setattr(studio.build, "run_blender", fake_export)
    monkeypatch.setattr(studio.bundle, "validate", fail)
    with pytest.raises(studio.StepError, match="forced independent rejection"):
        run(job, tmp_path/"out", actor="test", toolbox=box, blender=__file__)
    assert not box.exists() and not (tmp_path/"out").exists()


def test_pending_panels_cannot_escape_the_cache(tmp_path):
    run = reuse.PreviewRun(tmp_path/"job", tmp_path/"tools", "v1")
    with pytest.raises(ValueError, match="panel key"):
        run.restore({"../other": "YWJj"})
    assert not run.pending


def test_pending_site_write_is_discarded_on_input_change(tmp_path, monkeypatch):
    a = site(tmp_path, "North")
    place = registry.place

    def edit(args):
        result = place(args)
        with (a/"North data.json").open("ab") as f:
            f.write(b" ")
        return result

    monkeypatch.setattr(registry, "place", edit)
    with pytest.raises(ValueError, match="changed"):
        advance(a, actor="engine", toolbox=tmp_path/"tools")
    assert not (tmp_path/"tools").exists()


def test_executable_change_while_hashing_is_refused(tmp_path, monkeypatch):
    exe = tmp_path/"blender"
    exe.write_bytes(b"one")
    original = reuse.file_sha256

    def replace(path):
        checksum = original(path)
        path.write_bytes(b"replacement")
        return checksum

    monkeypatch.setattr(reuse, "file_sha256", replace)
    with pytest.raises(ValueError, match="changed"):
        reuse.blender_id(exe)
