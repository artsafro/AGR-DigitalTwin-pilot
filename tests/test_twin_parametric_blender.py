"""Pattern: new-case. Real Blender copy, two UV layers, packed image and shared frame."""
from copy import deepcopy
import os
from pathlib import Path

import pytest

from dt_ai.core.blender_runner import BlenderRunError, run_blender
from dt_ai.core.io import file_sha256, read_json, write_json
from test_staged_study import lab, scene  # noqa: F401

FIXTURE = """
import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
image = bpy.data.images.new("ink", 4, 4)
image.pixels[:] = [0.125, 0.5, 0.75, 1.] * 16
image.pack()
material = bpy.data.materials.new("manual")
material.use_nodes = True
nodes = material.node_tree.nodes
tex = nodes.new("ShaderNodeTexImage")
tex.image = image
material.node_tree.links.new(tex.outputs[0], nodes.get("Principled BSDF").inputs["Base Color"])

def asset(name, verts, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(material)
    mesh.edges[0].use_seam = True
    for i, key in enumerate(["Atlas", "Bake"]):
        layer = mesh.uv_layers.new(name=key)
        for j, loop in enumerate(layer.data):
            loop.uv = ((j%4 in (1,2))*.25 + (j//4)*.0625, (j%4>1)*.25 + i*.5)
    return mesh

def add(name, kind, mesh, x, parent=None):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location.x = x
    obj["agr_id"], obj["agr_kind"] = name, kind
    if parent:
        obj["agr_depends_on"] = '["' + parent + '"]'
    return obj

box = asset("slab", [(x,y,z) for z in (0,.25) for x,y in [(0,0),(4,0),(4,3),(0,3)]],
            [[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]])
frame = asset("frame", [(x,0,z) for x in (0,.125,.875,1) for z in (0,1)],
              [[i,i+2,i+3,i+1] for i in (0,2,4)])
panel = asset("panel", [(0,0,0),(2,0,0),(2,0,3),(0,0,3)], [[0,1,2,3]])
add("level","floor",box,0)
add("wall","facade",panel,6,"level")
add("window","window",frame,10,"wall")
add("other","window",frame,15)
add("held","facade",panel,20)
add("trim","panel",panel,25,"held")
add("cap","panel",panel,30,"trim")
cutter = add("cutter","panel",panel,40)
body = add("body","panel",box,45)
body.modifiers.new("cut","BOOLEAN").object = cutter
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""

READ = """
import bpy, json, sys, hashlib
from pathlib import Path
bpy.ops.wm.open_mainfile(filepath=sys.argv[-2],use_scripts=False)
rows = {}
for obj in bpy.context.scene.objects:
    m = obj.data
    tex = next(n for n in m.materials[0].node_tree.nodes if n.type=="TEX_IMAGE")
    rows[obj.name] = dict(vertices=[list(obj.matrix_world @ v.co) for v in m.vertices],
        mesh=m.name, faces=[list(p.vertices) for p in m.polygons],
        seams=[e.use_seam for e in m.edges], material=m.materials[0].name,
        uv={uv.name:[list(p.uv) for p in uv.data] for uv in m.uv_layers},
        image=hashlib.sha256(tex.image.packed_file.data).hexdigest(), linked=tex.outputs[0].is_linked)
Path(sys.argv[-1]).write_text(json.dumps(rows, sort_keys=True))
"""


@pytest.mark.skipif(not os.environ.get("AGR_SCENE_BLENDER"), reason="requires configured Blender")
def test_resized_copy(lab, tmp_path):
    pin, run = lab
    create, check = tmp_path/"create.py", tmp_path/"read.py"
    create.write_text(FIXTURE)
    check.write_text(READ)
    script = Path(__file__).resolve().parents[1]/"tools/blender/twin_revision.py"

    def invoke(tool, args, dest, name):
        run_blender(tool, args, executable=os.environ["AGR_SCENE_BLENDER"], outputs=[dest],
                    log_path=tmp_path/(name+".log"))

    source, dest = tmp_path/"before.blend", tmp_path/"after.blend"
    invoke(create, [source], source, "fixture")
    original = file_sha256(source)
    snapshot = tmp_path/"inputs/working.json"
    snapshot.parent.mkdir(exist_ok=True)
    invoke(script, [source, snapshot], snapshot, "snapshot")
    old = read_json(snapshot.read_bytes())["parts"]
    for p in old:
        p.pop("depends_on", None)
        p.pop("locked")
        if p["id"] == "window":
            p["materials"] = ["design"] * len(p["faces"])
    new = {r["id"]: r for r in deepcopy(old)}
    for name in ("held", "wall", "window", "level", "cutter"):
        for v in new[name]["vertices"]:
            if name == "level" and v[2] > 0:
                v[2] = .375
            if name == "wall" and v[0] == 8:
                v[0] = 8.5
            if name == "window" and v[0] > 10.5:
                v[0] += .5
            if name in ("held", "cutter"):
                v[0] += .25
    rules = {k: dict(axes=[axis], uv="preserve") for k, axis in
             [("window", "x"), ("level", "z"), ("wall", "x")]}
    req = dict(frame="site", tolerance_mm=10, reference=scene(pin, "base.json", *old),
               candidate=scene(pin, "next.json", *new.values()), parametric=rules,
               working=dict(file=dict(path="inputs/working.json", sha256=file_sha256(snapshot))))
    report = run(req, 1, tmp_path/"previews/plan.html")
    assert report["graph"]["held"] == ["body", "cap", "cutter", "held", "trim"]
    assert report["graph"]["order"] == ["level", "wall", "window"]
    assert report["counts"]["resize"] == 3
    path = tmp_path/"plan.json"
    write_json(path, report)
    invoke(script, [source, dest, "--report", path, "--sha256", file_sha256(path)], dest, "apply")
    assert file_sha256(source) == original

    def inspect(src):
        target = src.with_suffix(".json")
        invoke(check, [src, target], target, src.stem)
        return read_json(target.read_bytes())

    before, after = inspect(source), inspect(dest)
    assert before["window"]["mesh"] == before["other"]["mesh"] == after["other"]["mesh"]
    assert after["window"]["mesh"] != after["other"]["mesh"]
    for key in rules:
        before[key]["vertices"] = new[key]["vertices"]
        before[key]["mesh"] = after[key]["mesh"]
        assert after[key]["linked"] and after[key]["material"] == "manual"
        assert sorted(after[key]["uv"]) == ["Atlas", "Bake"]
    assert before == after


    # Single precision at x=6 collapses this face despite sub-micrometre
    # coordinate error. No part of the batch may be published.
    for point in new["wall"]["vertices"]:
        if point[0] > 6:
            point[0] = 6.00000004
    original_candidate = req["candidate"]
    req["candidate"] = scene(pin, "thin.json", *new.values())
    thin = run(req, 1)
    assert thin["counts"]["resize"] == 3
    rejected, bad = tmp_path/"collapsed.blend", tmp_path/"thin-plan.json"
    write_json(bad, thin)
    with pytest.raises(BlenderRunError):
        invoke(script, [source, rejected, "--report", bad, "--sha256", file_sha256(bad)], rejected, "thin")
    assert "collapsed or inverted face" in (tmp_path/"thin.log").read_text()
    assert not rejected.exists() and file_sha256(source) == original
    # Restore the original request so that the retained evidence is replayable.
    req["candidate"] = original_candidate
    pin("request.json", req)
