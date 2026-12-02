"""Blender helper for R241: re-export an FBX, optionally deleting one face of the first UCX mesh (open hull).

Pattern: new-case: docs/research/autoresearch-ucx-benchmark-r241/mutate_blender.py - R241 known-bad/parity controls.

blender -b --factory-startup --python-exit-code 1 --python mutate_blender.py -- IN.fbx OUT.fbx null|open_face
"""
import sys

import bmesh
import bpy

src, dst, mode = sys.argv[sys.argv.index("--") + 1:][:3]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=src, use_image_search=False)
ucx = sorted(o.name for o in bpy.data.objects if o.type == "MESH" and o.name.upper().startswith("UCX_"))
if not ucx:
    raise SystemExit("no UCX mesh")
if mode == "open_face":
    obj = bpy.data.objects[ucx[0]]
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[0]], context="FACES_ONLY")
    bm.to_mesh(obj.data)
    bm.free()
    print("R241 deleted face 0 of", ucx[0])
elif mode != "null":
    raise SystemExit(f"unknown mode {mode}")
bpy.ops.export_scene.fbx(filepath=dst, use_selection=False, object_types={"MESH", "EMPTY"},
                         apply_unit_scale=True, bake_space_transform=False, mesh_smooth_type="FACE")
