"""Tool creation, transfer, partial invalidation, and conservative method selection."""
import os
from types import SimpleNamespace

import numpy as np
import pytest

from dt_ai.continuity import rectangles, studio, toolbox
from dt_ai.core.io import digest, file_sha256, read_json, write_json
from test_studio import fixture, run
from tools.architecture.reuse_audit import functions


def test_duplicate_candidates_and_streaming_hash(tmp_path):
    raw = b'def original(path):\n    with path.open("rb") as stream:\n        return hashlib.file_digest(stream, "sha256").hexdigest()\n'
    path = tmp_path/"source"
    path.write_bytes(raw*50000)
    assert file_sha256(path) == digest(path.read_bytes())
    a, b, c = functions(raw+raw.replace(b"original", b"alias")+raw.replace(b"sha256", b"sha512"), "file")
    assert a[:2] == b[:2] and a[0] != c[0] and a[1] == c[1]


def test_decision_needs_agreement_and_margin():
    good = dict(scalar=[100, 100, 100], batch=[10, 10, 300], equal=True)
    assert rectangles.choose([good]) == "batch"
    assert rectangles.choose([good, dict(good, equal=False)]) == "scalar"
    assert rectangles.choose([dict(good, batch=[95]*3)]) == "scalar"
    assert rectangles.choose([]) == "scalar"


def test_masks_match_near_boundaries_and_first_failure(tmp_path):
    faces = []
    for height in (0, 1e-10, .1, 5):
        for dx in (0, np.nextafter(1e-8, 0), 1e-8, np.nextafter(1e-8, 1), .1):
            faces.append(SimpleNamespace(id=str(len(faces)), vertices=[
                [0., 0., 0.], [1., 0., 0.], [1.+dx, height, 0.], [dx, height, 0.]]))
    assert np.array_equal(rectangles.reference(faces), rectangles.batched(faces))
    box = toolbox.Toolbox(tmp_path/"tools", "a"*64, tmp_path/"job", tmp_path/"out")
    with pytest.raises(ValueError, match="surface 0$"):
        rectangles.validate(faces, box)
    assert not box.root.exists()


def test_no_learning_without_verification(tmp_path):
    job, out, tools = fixture(tmp_path), tmp_path/"out", tmp_path/"tools"
    with pytest.raises(ValueError, match="separate"):
        run(job, out, actor="one", toolbox=job/"box")
    run(job, out, actor="one", toolbox=tools, pause=True)
    result = run(job, out, actor="two", toolbox=tools)
    assert result["toolbox"]["recipe"] is None and not tools.exists()
    with pytest.raises(studio.StepError):
        run(job, tmp_path/"new", actor="two", toolbox=tools, blender=str(tmp_path/"absent"))
    assert not tools.exists()


def change(job, field):
    data = read_json((job/"project.json").read_bytes())
    data["project"]["address_token"] = "Other"
    mat = data["registry"]["materials"][0]
    if field == "diffuse":
        mat["diffuse_rgb"][0] ^= 1
    if field == "status":
        mat["status"] = "proposed"
        mat["approval"] = None
    write_json(job/"project.json", data)


@pytest.mark.skipif(not os.environ.get("DT_BLENDER"), reason="requires Blender")
def test_verified_learning_and_replay(tmp_path):
    tools = tmp_path/"library"
    job = fixture(tmp_path, name="First", count=2)
    run(job, tmp_path/"a", actor="first", toolbox=tools, pause=True)
    a = run(job, tmp_path/"a", actor="second", toolbox=tools, blender=os.environ["DT_BLENDER"])
    recipe = tools/a["toolbox"]["recipe"]
    assert b"Synthetic_001" not in recipe.read_bytes() and b"First" not in recipe.read_bytes()
    assert toolbox.replay(recipe, "Other", tmp_path/"maps") == 7
    assert len(list((tmp_path/"maps").rglob("T_Other_*.png"))) == 7
    with pytest.raises(ValueError):
        toolbox.replay(recipe, "../Other", tmp_path/"unsafe")
    with pytest.raises(FileExistsError):
        toolbox.replay(recipe, "Other", tmp_path/"maps")
    other = fixture(tmp_path, name="Second", count=3)
    change(other, None)
    b = run(other, tmp_path/"b", actor="third", toolbox=tools)
    assert b["toolbox"]["reused_maps"] == 7 and b["toolbox"]["generated_maps"] == 0
    assert b["toolbox"]["geometry"]["source"] == "history"
    assert not b["delivery_passed"]
    for field, hits in [(None, 7), ("diffuse", 5)]:
        folder = tmp_path/str(field)
        baseline, candidate = fixture(folder/"base", count=3), fixture(folder/"new", count=3)
        change(baseline, field)
        change(candidate, field)
        cold = run(baseline, folder/"a", actor="test")
        warm = run(candidate, folder/"b", actor="test", toolbox=tools)
        assert warm["toolbox"]["reused_maps"] == hits
        assert warm["export"]["bundle_sha256"] == cold["export"]["bundle_sha256"]
    change(other, "status")
    with pytest.raises(studio.StepError, match="approved"):
        run(other, tmp_path/"bad", actor="third", toolbox=tools)
    recipe.write_bytes(b"damaged")
    repaired = run(fixture(tmp_path, name="Fresh"), tmp_path/"c", actor="third", toolbox=tools)
    assert repaired["toolbox"]["generated_maps"] == 7 and repaired["toolbox"]["damaged"] == 1
    with pytest.raises(ValueError):
        toolbox.replay(recipe, "Other", tmp_path/"invalid")


def test_fbx_precision_order_and_corner_bindings():
    from dt_ai.validate.bundle import same_triangles

    vertices = [[58., 0., 0.], [59., 0., 0.], [59., 0., 1.], [58., 0., 1.]]
    coords = [[0., 0.], [1., 0.], [1., 1.], [0., 1.]]
    surfaces = [dict(vertices=vertices, npm_uv=coords)]
    order = [(3, 0, 2), (2, 1, 0)]
    obj = dict(faces_world=[[vertices[i].copy() for i in tri] for tri in order],
               face_uv=[[coords[i].copy() for i in tri] for tri in order])
    obj["faces_world"][0][0][1] = -6.1e-6
    assert same_triangles(obj, surfaces, "npm")
    obj["faces_world"][0][0][1] = 1.01e-5
    assert not same_triangles(obj, surfaces, "npm")
    obj["faces_world"][0][0][1] = 0.
    obj["face_uv"][0][0][1] += 2e-6
    assert not same_triangles(obj, surfaces, "npm")
    obj["face_uv"][0][0][1] = 1.
    obj["face_uv"][0].reverse()
    assert not same_triangles(obj, surfaces, "npm")
    for values in obj.values():
        values[0] = values[1]
    assert not same_triangles(obj, surfaces, "npm")
