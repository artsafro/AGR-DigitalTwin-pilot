"""Truth-labelling aid (#187): orthographic workbench renders of the PSU275 FBX from the 4 frozen face azimuths.
Face az = outward normal (cos az, sin az); the camera sits on that side looking back (as in #181/#183).
blender -b --factory-startup --python render_faces.py -- --fbx <fbx> --outdir <dir>
"""
import math
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
opt = {a: argv[i + 1] for i, a in enumerate(argv) if a.startswith("--") and i + 1 < len(argv)}
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=opt["--fbx"])
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)])
hi = Vector([max(p[i] for p in pts) for i in range(3)])
mid = (lo + hi) / 2
size = max(hi - lo)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_cavity = True
scene.render.resolution_x, scene.render.resolution_y = 2400, 1400
cam = bpy.data.cameras.new("c")
cam.type = "ORTHO"
cam.ortho_scale = size * 1.05
cam.clip_end = size * 10
co = bpy.data.objects.new("c", cam)
scene.collection.objects.link(co)
scene.camera = co
world = bpy.data.worlds.new("w")
scene.world = world
for az in (0, 90, 180, 270):
    n = Vector((math.cos(math.radians(az)), math.sin(math.radians(az)), 0))
    co.location = mid + n * size * 2
    co.rotation_euler = (-n).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"{opt['--outdir']}/face{az:03d}.png"
    bpy.ops.render.render(write_still=True)
print("RENDER ok", [round(v, 2) for v in lo], [round(v, 2) for v in hi])
