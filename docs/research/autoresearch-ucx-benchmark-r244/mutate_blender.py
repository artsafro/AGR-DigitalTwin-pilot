"""R241's matched FBX re-export seam, with a presence-only removal control."""
import sys
from pathlib import Path

import bpy

src, dst, mode = sys.argv[sys.argv.index("--") + 1:]
if Path(dst).exists() or mode not in {"null", "remove"}:
    raise ValueError((dst, mode))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=src, use_image_search=False)
ucx = [obj for obj in bpy.data.objects if obj.type == "MESH" and obj.name.upper().startswith("UCX_")]
if not ucx:
    raise ValueError("AC08 positive trigger missing")
if mode == "remove":
    for obj in ucx:
        bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.export_scene.fbx(filepath=dst, use_selection=False, object_types={"MESH", "EMPTY"},
                         apply_unit_scale=True, bake_space_transform=False, mesh_smooth_type="FACE")
