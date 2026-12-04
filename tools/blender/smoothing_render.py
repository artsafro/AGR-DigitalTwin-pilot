"""new-case: #2252 Workbench renders of hard-edge sets (truth / baseline / tool) for the smoothing sheet.

  blender --background --factory-startup --python tools/blender/smoothing_render.py -- SPEC.json OUT_DIR

SPEC.json: [{"name", "verts", "faces", "sets": {label: [[a, b], ...hard edges]}}]. Every set renders the same
mesh from the same camera with studio light, all faces smooth-shaded and only the listed edges sharp, to
OUT_DIR/<index>_<label>.png (320 px, anti-aliasing off). OUT_DIR must not exist.
Optional item field `render: false` skips its PNGs; the native effective-edge arrays are always written.
"""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assign_smoothing import effective_hard  # noqa: E402

spec_path, out_dir = sys.argv[sys.argv.index("--") + 1:][:2]
OUT = Path(out_dir)
OUT.mkdir(parents=True, exist_ok=False)
spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x = scene.render.resolution_y = 320
scene.display.render_aa = "OFF"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "SINGLE"
scene.display.shading.single_color = (0.8, 0.8, 0.8)
scene.world = bpy.data.worlds.new("w")
cam_data = bpy.data.cameras.new("cam")
cam_data.type = "ORTHO"
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

readback = []
for i, item in enumerate(spec):
    verts = [Vector(v) for v in item["verts"]]
    lo = Vector([min(v[k] for v in verts) for k in range(3)])
    hi = Vector([max(v[k] for v in verts) for k in range(3)])
    centre, diag = (lo + hi) / 2, max((hi - lo).length, 1e-3)
    d = Vector((1.0, -1.3, 0.8)).normalized()
    cam.location = centre + d * diag * 3
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam_data.ortho_scale = diag * 1.05
    cam_data.clip_end = diag * 10
    result = {}
    for label, hard in item["sets"].items():
        me = bpy.data.meshes.new(f"m{i}_{label}")
        me.from_pydata(item["verts"], [], [list(f) for f in item["faces"]])
        me.update()
        hard_set = {tuple(sorted(e)) for e in hard}
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.edges.foreach_set("use_edge_sharp", [tuple(sorted(e.vertices)) in hard_set for e in me.edges])
        me.update()
        result[label] = sorted(effective_hard(me))
        if item.get("render", True):
            ob = bpy.data.objects.new(me.name, me)
            scene.collection.objects.link(ob)
            scene.render.filepath = str(OUT / f"{i:03d}_{label}.png")
            bpy.ops.render.render(write_still=True)
            bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(me)
    readback.append({"name": item["name"], "sets": result})
with (OUT / "effective_edges.json").open("x", encoding="utf-8") as fh:
    json.dump({"blender": bpy.app.version_string, "objects": readback}, fh)
print("AGR_RENDER_DONE", len(spec))
