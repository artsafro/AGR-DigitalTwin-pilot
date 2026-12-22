"""Pattern: new-case. Optional real Blender round trip of a three-way patch."""
from copy import deepcopy
import os
from pathlib import Path

import pytest

from dt_ai.core.blender_runner import BlenderRunError, run_blender
from dt_ai.core.io import file_sha256, read_json, write_json
from test_staged_study import lab, plate, scene  # noqa: F401

FIXTURE = """
import bpy
import sys
import json
from pathlib import Path
path = Path(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("asset")
mesh.from_pydata([(0,0,0), (1,0,0), (1,0,1), (0,0,1)], [], [(0,1,2,3)])
mesh.materials.append(bpy.data.materials.new("painted"))
layer = mesh.uv_layers.new(name="atlas")
for loop, uv in zip(layer.data, [(.125,.5),(.25,.5),(.25,.75),(.125,.75)]):
    loop.uv = uv
for i, key in enumerate(["stay", "manual", "conflict", "lock", "decor", "cutter"]):
    obj = bpy.data.objects.new(key, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location.x = i * 3 + (.25 if key == "conflict" else 0)
    obj["artist_note"] = "retain"
    if key != "decor":
        obj["agr_id"], obj["agr_kind"] = key, "panel"
    if key == "lock":
        obj["agr_lock"] = True
mod = bpy.data.objects["decor"].modifiers.new("Boolean", "BOOLEAN")
mod.object = bpy.data.objects["cutter"]
bpy.ops.wm.save_as_mainfile(filepath=str(path))
"""

READBACK = """
import bpy, json, sys
from pathlib import Path
src, dst = sys.argv[-2:]
bpy.ops.wm.open_mainfile(filepath=src, use_scripts=False)
rows = {o.name: dict(x=o.matrix_world.translation.x, note=o["artist_note"], users=o.data.users,
                    material=o.data.materials[0].name, uv=[list(l.uv) for l in o.data.uv_layers["atlas"].data])
        for o in bpy.context.scene.objects}
Path(dst).write_text(json.dumps(rows,sort_keys=True))
"""


@pytest.mark.skipif(not os.environ.get("AGR_SCENE_BLENDER"), reason="requires configured Blender")
def test_copy_and_reopen(lab, tmp_path):
    pin, run = lab
    source, target = tmp_path/"working.blend", tmp_path/"updated.blend"
    script = Path(__file__).resolve().parents[1] / "tools/blender/twin_revision.py"
    fixture, check = tmp_path/"create.py", tmp_path/"check.py"
    fixture.write_text(FIXTURE)
    check.write_text(READBACK)

    def invoke(tool, args, dest, key):
        run_blender(tool, args, executable=os.environ["AGR_SCENE_BLENDER"], outputs=[dest],
                    log_path=tmp_path/(key+".log"))

    invoke(fixture, [source], source, "create")
    sha = file_sha256(source)
    snapshot = tmp_path/"inputs/working.json"
    snapshot.parent.mkdir(exist_ok=True)
    invoke(script, [source, snapshot], snapshot, "snapshot")
    original = [plate(k, 3*i) for i, k in enumerate(("stay", "manual", "conflict", "lock"))]
    original.append(plate("cutter", 15))
    updated = deepcopy(original)
    for part in updated[1:]:
        for point in part["vertices"]:
            point[0] += .125
    req = dict(frame="local", tolerance_mm=10, reference=scene(pin, "base.json", *original),
               candidate=scene(pin, "new.json", *updated),
               working=dict(file=dict(path="inputs/working.json", sha256=file_sha256(snapshot))))
    result = run(req, 1, tmp_path/"previews/plan.html")
    assert result["counts"] == dict(preserve=1, translate=1, conflict=1, locked=2)
    report = tmp_path/"report.json"
    write_json(report, result)
    args = ["--report", report, "--sha256", file_sha256(report)]
    invoke(script, [source, target, *args], target, "apply")
    assert file_sha256(source) == sha
    before, after = tmp_path/"before.json", tmp_path/"after.json"
    invoke(check, [source, before], before, "before")
    invoke(check, [target, after], after, "after")
    expected = read_json(before.read_bytes())
    expected["manual"]["x"] += .125
    assert expected == read_json(after.read_bytes())
    # A large offset rounded by mathutils must fail before publication.
    unsafe = deepcopy(result)
    next(r for r in unsafe["components"] if r["action"] == "translate")["translation_m"][0] = 1048576.051
    bad = tmp_path/"precision.json"
    write_json(bad, unsafe)
    dest = tmp_path/"precision.blend"
    with pytest.raises(BlenderRunError):
        invoke(script, [source, dest, "--report", bad, "--sha256", file_sha256(bad)], dest, "precision")
    assert not dest.exists()
    for name, src, digest in [("replay", target, args[-1]), ("corrupt", source, "0"*64)]:
        dest = tmp_path/(name+".blend")
        with pytest.raises(BlenderRunError):
            invoke(script, [src, dest, *args[:-1], digest], dest, name)
        assert not dest.exists()
