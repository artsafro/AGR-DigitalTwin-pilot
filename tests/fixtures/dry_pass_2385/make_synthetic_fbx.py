"""new-case: Blender side of the #2385 dry pass fixture: build named boxes from a JSON spec and export one FBX.

Run: blender -b --factory-startup --python make_synthetic_fbx.py -- SPEC.json OUT.fbx
"""
import json
import sys

import bpy

spec, out = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
for obj in json.load(open(spec, encoding="utf-8")):
    (x0, y0), _, (x1, y1), _ = obj["hull"]
    z0, z1 = obj["z"]
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    cube = bpy.context.active_object
    cube.scale = (x1 - x0, y1 - y0, z1 - z0)
    cube.name = cube.data.name = obj["name"]
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
bpy.ops.export_scene.fbx(filepath=out, use_selection=False, apply_unit_scale=True)
