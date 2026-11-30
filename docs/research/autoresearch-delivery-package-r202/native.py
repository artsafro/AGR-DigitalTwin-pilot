"""Fresh Blender extraction of only the three production skirt operands."""
import json
import sys
from pathlib import Path

import bpy


def shape(obj):
    return {"name": obj.name, "face_geometry": {
        "vertices": [list(obj.matrix_world @ v.co) for v in obj.data.vertices],
        "polygons": [list(p.vertices) for p in obj.data.polygons],
        "polygon_material": [obj.material_slots[p.material_index].material.name
                             if p.material_index < len(obj.material_slots)
                             and obj.material_slots[p.material_index].material else None
                             for p in obj.data.polygons],
    }}


def controls():
    verts = [(0, 0, 0), (4, 0, 0), (4, 4, 0), (0, 4, 0)]
    verts += [(x, y, -1.25) for x, y, _ in verts]
    top = [(0, 1, 2), (0, 2, 3)]
    sides = []
    for a in range(4):
        b = (a + 1) % 4
        sides.extend([(b, a, a + 4), (b, a + 4, b + 4)])
    for name, polys in [("clean", top + sides), ("missing_side", top + sides[2:]),
                        ("duplicate_top", top + sides + [top[0]])]:
        data = bpy.data.meshes.new(name)
        data.from_pydata(verts, [], polys)
        obj = bpy.data.objects.new(name + "_Ground", data)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.update()
        yield shape(obj)


source, dest = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
if source == "controls":
    rows = list(controls())
else:
    bpy.ops.import_scene.fbx(filepath=source, use_image_search=False)
    rows = [shape(obj) for obj in bpy.context.scene.objects
            if obj.type == "MESH" and obj.name.endswith("_Ground") and not obj.name.startswith("UCX_")]
if not rows:
    raise ValueError("No Ground operand")
with Path(dest).open("x", encoding="utf-8") as out:
    json.dump({"blender": bpy.app.version_string, "meshes": rows}, out, allow_nan=False)
