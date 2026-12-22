"""Pattern: new-case. Repeatable VPM diffuse tiles after a three-way resize."""
from copy import deepcopy
import os
from pathlib import Path

import pytest

from dt_ai.core.blender_runner import run_blender
from dt_ai.core.io import file_sha256, read_json, write_json
from test_staged_study import lab, plate, scene  # noqa: F401
from test_twin_revision import revision

RULE = {"p": dict(axes=["x"], uv="auto")}


def surface():
    return dict(layer="Diffuse", tile=1001, size=2048,
                uv=[[.125,.125], [.5,.125], [.5,.625], [.125,.625]])


@pytest.mark.parametrize("fault", ["none", "full", "mirrored", "unknown", "size", "density", "glass"])
def test_udim_policy(lab, fault):
    pin, run = lab
    a = [plate("anchor", 5), plate("p", width=.75)]
    b = [a[0], plate("p", width=2 if fault == "full" else 1.25)]
    c = deepcopy(a)
    tile = surface()
    if fault == "mirrored":
        tile["uv"].reverse()
    if fault == "size":
        tile["size"] = 1024
    if fault == "density":
        tile["uv"] = [[.125,.125],[.25,.125],[.25,.625],[.125,.625]]
    if fault == "glass":
        for data in (a,b,c):
            data[1]["kind"] = "glass"
    if fault != "unknown":
        c[1]["repeat_udim"] = tile
    report = run(revision(pin, a, b, c, parametric=RULE), 1)
    row = report["components"][1]
    if fault != "none":
        assert row["action"] == "texture_review" and report["unresolved"] == 1
        return
    assert row["action"] == "resize"
    assert row["resize"]["uv"] == "vpm-repeat"
    assert row["resize"]["edge_density_ratio"] == [1, 1]
    assert row["texture"]["preserved_uv_ratio"] == [.6, 1.]
    assert row["texture"]["target_uv"] == [[.125,.125],[.75,.125],[.75,.625],[.125,.625]]
    assert row["texture"]["before_px_m"] == row["texture"]["after_px_m"] == [1024]*4


CREATE = """
import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
img = bpy.data.images.new("repeat", 2048, 2048)
img.generated_type = 'COLOR_GRID'
mat = bpy.data.materials.new("repeat")
mat.use_nodes = True
tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
tex.image = img
mat.node_tree.links.new(tex.outputs[0],mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"])
mesh = bpy.data.meshes.new("panel")
mesh.from_pydata([(0,0,0),(.75,0,0),(.75,0,1),(0,0,1)],[],[(0,1,2,3)])
mesh.materials.append(mat)
uv = mesh.uv_layers.new(name="Diffuse")
for loop, st in zip(uv.data,[(.125,.125),(.5,.125),(.5,.625),(.125,.625)]):
    loop.uv = st
for x, key in [(0,"p"),(5,"anchor")]:
    obj = bpy.data.objects.new(key,mesh)
    bpy.context.collection.objects.link(obj)
    obj["agr_id"],obj["agr_kind"],obj["agr_repeat_udim"] = key,"panel",1001
    obj.location.x = x
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""


@pytest.mark.skipif(not os.environ.get("AGR_SCENE_BLENDER"), reason="requires configured Blender")
@pytest.mark.parametrize("relative", [False, True])
def test_adaptive_udim_copy(lab, tmp_path, relative):
    pin, run = lab
    script = Path(__file__).resolve().parents[1]/"tools/blender/twin_revision.py"
    source, target = tmp_path/"before.blend", tmp_path/"after.blend"
    create = tmp_path/"create.py"
    external = """
from pathlib import Path
img.filepath_raw = str(Path(sys.argv[-1]).with_name("repeat.png"))
img.file_format = "PNG"
img.save()
img = bpy.data.images.load(img.filepath_raw)
img.filepath = "//repeat.png"
"""
    create.write_text(CREATE.replace("tex.image = img", external + "tex.image = img") if relative else CREATE)

    def invoke(tool, args, dest, name):
        run_blender(tool, args, executable=os.environ["AGR_SCENE_BLENDER"], outputs=[dest],
                    log_path=tmp_path/(name+".log"))

    invoke(create, [source], source, "create")
    sha = file_sha256(source)
    local = tmp_path/"inputs/working.json"
    local.parent.mkdir(exist_ok=True)
    invoke(script, [source, local], local, "snapshot")
    before = read_json(local.read_bytes())["parts"]
    assert before[1]["repeat_udim"] == surface()
    updated = deepcopy(before)
    for p in updated[1]["vertices"]:
        if p[0]:
            p[0] = 1.25
    req = dict(frame="site", tolerance_mm=10, reference=scene(pin,"initial.json",*before),
               candidate=scene(pin,"next.json",*updated), parametric=RULE,
               working=dict(file=dict(path="inputs/working.json",sha256=file_sha256(local))))
    report = run(req, 1, tmp_path/"previews/report.html")
    path = tmp_path/"report.json"
    write_json(path, report)
    invoke(script, [source, target, "--report",path,"--sha256",file_sha256(path)], target, "apply")
    check = tmp_path/"after.json"
    invoke(script, [target, check], check, "reopen")
    updated[1]["repeat_udim"]["uv"] = [[.125,.125],[.75,.125],[.75,.625],[.125,.625]]
    assert read_json(check.read_bytes())["parts"] == updated
    assert file_sha256(source) == sha
    assert not list(tmp_path.glob(".agr-*"))
    if relative:
        probe = tmp_path/"probe.py"
        probe.write_text(PROBE)
        result = tmp_path/"probe.json"
        invoke(probe, [script, target, result], result, "probe")
        assert read_json(result.read_bytes()) == [True, False, False, False, False]


PROBE = """
import bpy, json, runpy, sys
from pathlib import Path
script, target, result = sys.argv[-3:]
adapter = runpy.run_path(script)
obj = adapter["load"](Path(target))["p"]
def accepts():
    return bool(adapter["repeat_surface"](obj))

tree = obj.material_slots[0].material.node_tree
surface = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL").inputs["Surface"]
shader = surface.links[0].from_node
tex = shader.inputs["Base Color"].links[0].from_node
assert tex.image.filepath == "//repeat.png"
states = [accepts()]
tex.mute = True
states.append(accepts())
tex.mute = False
second = tree.nodes.new("ShaderNodeTexImage")
second.image = tex.image
second.extension = "CLIP"
tree.links.new(second.outputs["Color"], shader.inputs["Roughness"])
states.append(accepts())
tree.nodes.remove(second)
tree.links.remove(surface.links[0])
states.append(accepts())
tree.links.new(tree.nodes.new("ShaderNodeBsdfDiffuse").outputs[0], surface)
states.append(accepts())
Path(result).write_text(json.dumps(states))
"""
