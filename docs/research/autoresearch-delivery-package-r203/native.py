"""Fresh Blender extraction of the skirt operands (#202 shape) plus #203 step controls."""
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


def box_controls():
    """#202 controls, unchanged: clean / missing_side / duplicate_top."""
    verts = [(0, 0, 0), (4, 0, 0), (4, 4, 0), (0, 4, 0)]
    verts += [(x, y, -1.25) for x, y, _ in verts]
    top = [(0, 1, 2), (0, 2, 3)]
    sides = []
    for a in range(4):
        b = (a + 1) % 4
        sides.extend([(b, a, a + 4), (b, a + 4, b + 4)])
    yield "clean", verts, top + sides
    yield "missing_side", verts, top + sides[2:]
    yield "duplicate_top", verts, top + sides + [top[0]]


def step_controls():
    """8x4 m plot; riser along y=2 tapering to 0 at x=1, 4, 7 (0.3 m at x=2.5, 5.5); skirt 1.25 m."""
    v = [(0, 0, 0), (8, 0, 0), (8, 2, 0), (8, 4, 0), (0, 4, 0), (0, 2, 0),  # 0-5 outer ring
         (1, 2, 0), (2.5, 2, 0), (4, 2, 0), (5.5, 2, 0), (7, 2, 0),          # 6-10 riser top / tapers
         (2.5, 2, -0.3), (5.5, 2, -0.3)]                                     # 11-12 riser bottom
    ring = [0, 1, 2, 3, 4, 5]
    v += [(x, y, z - 1.25) for x, y, z in (v[i] for i in ring)]             # 13-18 skirt bottom
    upper = (5, 6, 7, 8, 9, 10, 2, 3, 4)
    lower = (0, 1, 2, 10, 12, 8, 11, 6, 5)
    risers = [(6, 7, 11), (7, 8, 11), (8, 9, 12), (9, 10, 12)]
    skirt = []
    for k, a in enumerate(ring):
        b = ring[(k + 1) % len(ring)]
        skirt.append((b, a, 13 + k, 13 + (k + 1) % len(ring)))
    yield "step_clean", v, [upper, lower] + risers + skirt
    yield "step_missing_side", v, [upper, lower] + risers + skirt[1:]   # drop side y=0
    yield "step_open_riser", v, [upper, lower] + risers[:1] + risers[2:] + skirt


def controls():
    for name, verts, polys in [*box_controls(), *step_controls()]:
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
