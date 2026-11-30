"""Autoresearch #207 post-hoc (OBSERVE, after the frozen series): classify the readback soft edges > 40 deg that
remain after the step. Pattern: n/a | new-case: research diagnostic.
  blender -b --factory-startup -noaudio --python posthoc_r207.py -- <state.fbx> <out.json>
For each welded edge the readback rule (twinqa.geometry.maf_surface.surface_facts, weld 1e-5 m, world frame) counts
as soft with dihedral > 40 deg, record whether Blender sees one topological edge (shared by both faces) or two
separate edges at the same position (a weld-only seam), the Blender sharp flag and the dihedral.
"""
import json
import math
import sys
from collections import Counter, defaultdict

import bpy

ANGLE = 40.0


def newell(pts):
    nx = ny = nz = 0.0
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return nx, ny, nz


def ang(a, b):
    la, lb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    if not la or not lb:
        return 0.0
    c = max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b)) / (la * lb)))
    return math.degrees(math.acos(c))


def main():
    src, out = sys.argv[sys.argv.index("--") + 1:][:2]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=src)
    o = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_GroundEl"))
    me = o.data
    mw = o.matrix_world
    rot = mw.to_3x3().inverted_safe().transposed()
    coords = [tuple(mw @ v.co) for v in me.vertices]
    cn = [tuple((rot @ c.vector).normalized()) for c in me.corner_normals]
    table, weld = {}, []
    for c in coords:
        weld.append(table.setdefault(tuple(round(x / 1e-5) for x in c), len(table)))
    polys = [list(p.vertices) for p in me.polygons]
    fn = [newell([coords[j] for j in p]) for p in polys]
    edges = defaultdict(list)
    for fi, p in enumerate(polys):
        if sum(x * x for x in fn[fi]) <= 1e-24:
            continue
        for k in range(len(p)):
            a, b = weld[p[k]], weld[p[(k + 1) % len(p)]]
            if a != b:
                edges[(min(a, b), max(a, b))].append((fi, a, b, k, p[k], p[(k + 1) % len(p)]))
    bl_edges = {tuple(sorted(e.vertices)): e for e in me.edges}
    rows = []
    for key, occ in edges.items():
        if len(occ) != 2 or occ[0][0] == occ[1][0]:
            continue
        (f0, s0, e0, c0, v00, v01), (f1, s1, e1, c1, v10, v11) = occ
        same = (s0, e0) == (s1, e1)

        def corner(face, cs, vertex, start):
            p = me.polygons[face]
            idx = cs if vertex == start else (cs + 1) % p.loop_total
            return cn[p.loop_start + idx]
        split = any(ang(corner(f0, c0, v, s0), corner(f1, c1, v, s1)) > 1.0 for v in key)
        if split:
            continue
        nb = fn[f1] if not same else tuple(-x for x in fn[f1])
        d = ang(fn[f0], nb)
        if d <= ANGLE + 1e-6:
            continue
        e0b = bl_edges.get(tuple(sorted((v00, v01))))
        e1b = bl_edges.get(tuple(sorted((v10, v11))))
        topo = e0b is not None and e0b is e1b
        bl = ang(tuple(me.polygons[f0].normal), tuple(-x for x in me.polygons[f1].normal) if same
                 else tuple(me.polygons[f1].normal))
        rows.append({"dihedral": round(d, 3), "blender_face_angle": round(bl, 3), "topological": topo,
                     "sharp": bool(e0b.use_edge_sharp) if topo else None, "inconsistent": same,
                     "faces": [f0, f1]})
    cls = Counter(("topological" if r["topological"] else "weld_seam") + ("_sharp" if r["sharp"] else "")
                  + ("_inconsistent" if r["inconsistent"] else "") for r in rows)
    bands = Counter("<=45" if r["dihedral"] <= 45 else "<=90" if r["dihedral"] <= 90 else "<179" if r["dihedral"] < 179
                    else ">=179" for r in rows)
    res = {"src": src, "soft_over_40": len(rows), "classes": dict(cls), "dihedral_bands": dict(bands),
           "blender_angle_le_40": sum(r["blender_face_angle"] <= ANGLE for r in rows),
           "max": max((r["dihedral"] for r in rows), default=None), "sample": rows[:20]}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    print("R207-POSTHOC", json.dumps({k: res[k] for k in ("soft_over_40", "classes", "dihedral_bands", "blender_angle_le_40", "max")}))


main()
