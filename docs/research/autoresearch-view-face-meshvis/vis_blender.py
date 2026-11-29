"""#183 Blender 4.4 sidecar: per-object mesh visibility of the KPP1 Revit-FBX groups on four faces (ray grid).

Usage: blender -b --factory-startup --python vis_blender.py -- --src <fbx dir> --census <census dir> --out <json>
       blender -b --factory-startup --python vis_blender.py -- --selftest --out <json>
Contract: docs/research/autoresearch-view-face-meshvis.md (candidate MV). Face az: n = (cos az, sin az), viewer at +n,
u = p . (-sin az, cos az). Rays along -n from 50 mm cell centres over the projected bbox of all objects; first hit wins.
"""
import json
import math
import os
import sys
import time
from collections import defaultdict

GROUPS = ["curtain", "floors", "generic", "openings", "roofs", "stairs_rails_equip", "walls_ext"]
FACES = [0, 90, 180, 270]
STEP = 0.05  # m
FRONT = 1.0  # m in front of the max depth


def visibility(objects, step=STEP, faces=FACES):
    """objects: list of (verts [(x,y,z)], polys [[i,..]]) in world metres. Returns hits[obj][face_index], rays per face."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    verts, polys, owner = [], [], []
    for k, (vs, ps) in enumerate(objects):
        base = len(verts)
        verts.extend(vs)
        for p in ps:
            polys.append([base + i for i in p])
            owner.append(k)
    tree = BVHTree.FromPolygons(verts, polys, all_triangles=False, epsilon=0.0)
    hits = [[0] * len(faces) for _ in objects]
    rays = []
    zs = [v[2] for v in verts]
    z0, z1 = min(zs), max(zs)
    for fi, az in enumerate(faces):
        nx, ny = math.cos(math.radians(az)), math.sin(math.radians(az))
        rx, ry = -ny, nx
        us = [x * rx + y * ry for x, y, _ in verts]
        ds = [x * nx + y * ny for x, y, _ in verts]
        u0, u1, dfront = min(us), max(us), max(ds) + FRONT
        nu, nz = max(1, math.ceil((u1 - u0) / step)), max(1, math.ceil((z1 - z0) / step))
        direction = Vector((-nx, -ny, 0.0))
        for i in range(nu):
            u = u0 + (i + 0.5) * step
            ox, oy = u * rx + dfront * nx, u * ry + dfront * ny
            for j in range(nz):
                _, _, idx, _ = tree.ray_cast(Vector((ox, oy, z0 + (j + 0.5) * step)), direction)
                if idx is not None:
                    hits[owner[idx]][fi] += 1
        rays.append(nu * nz)
    return hits, rays


def box(x0, y0, z0, x1, y1, z1):
    vs = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    ps = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return vs, ps


def merge(*parts):
    vs, ps = [], []
    for pv, pp in parts:
        ps.extend([[len(vs) + i for i in p] for p in pp])
        vs.extend(pv)
    return vs, ps


def selftest():
    """Synthetic witnesses, face az=0 (viewer at +x). Returns named hit counts on face 0."""
    objs = {
        "solid_wall": box(1.0, 0.0, 0.0, 1.2, 4.0, 3.0),          # front wall over y 0..4
        "behind_solid": box(0.0, 1.0, 1.0, 0.5, 2.0, 2.0),       # fully behind solid wall
        "holed_wall": merge(box(1.0, 5.0, 0.0, 1.2, 6.0, 3.0),   # ONE object with a 1 m hole y 6..7:
                            box(1.0, 7.0, 0.0, 1.2, 8.0, 3.0)),  # its bbox covers the centre behind (PV hides)
        "behind_hole": box(0.0, 5.5, 1.0, 0.5, 7.5, 2.0),
        "big_front": box(1.0, 9.0, 0.0, 1.2, 13.0, 3.0),
        "sliver": box(0.0, 12.95, 1.0, 0.5, 13.05, 2.0),        # 50 mm column visible beside big_front edge at y 13
        "behind_big": box(0.0, 10.0, 1.0, 0.5, 11.0, 2.0),
        "edge_on": ([(1.5, 14.0, 0.0), (0.5, 14.0, 0.0), (0.5, 14.0, 3.0), (1.5, 14.0, 3.0)], [[0, 1, 2, 3]]),
        "beside_edge_on": box(0.0, 14.1, 1.0, 0.5, 15.0, 2.0),
    }
    names = list(objs)
    hits, rays = visibility([objs[k] for k in names], faces=[0])
    return {"hits": {k: hits[i][0] for i, k in enumerate(names)}, "rays": rays}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    opt = {a: argv[i + 1] for i, a in enumerate(argv) if a.startswith("--") and i + 1 < len(argv)}
    if "--selftest" in argv:
        with open(opt["--out"], "w", encoding="utf-8") as f:
            json.dump(selftest(), f, sort_keys=True)
        print("SELFTEST ok")
        return
    import bpy
    from mathutils import Vector

    t0 = time.perf_counter()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objects, rows = [], []
    for g in GROUPS:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=os.path.join(opt["--src"], g + ".fbx"))
        census = json.load(open(os.path.join(opt["--census"], g + ".objects.json"), encoding="utf-8-sig"))
        free = defaultdict(list)
        for idx, r in enumerate(census):
            free[(tuple(r["min"]) + tuple(r["max"]), r["tris"])].append(idx)
        new = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
        for o in new:
            mw = o.matrix_world
            ws = [mw @ Vector(c) for c in o.bound_box]
            key = (tuple(round(min(w[i] for w in ws), 4) for i in range(3))
                   + tuple(round(max(w[i] for w in ws), 4) for i in range(3)),
                   sum(len(p.vertices) - 2 for p in o.data.polygons))
            if not free.get(key):
                raise SystemExit(f"MAPFAIL {g} {o.name} {key}")
            rows.append((g, free[key].pop(0)))
            objects.append(([tuple(mw @ v.co) for v in o.data.vertices], [list(p.vertices) for p in o.data.polygons]))
        left = sum(len(v) for v in free.values())
        if left:
            raise SystemExit(f"MAPFAIL {g} {left} census rows without an FBX object")
    t_import = time.perf_counter() - t0
    hits, rays = visibility(objects)
    out = {g: {} for g in GROUPS}
    for (g, idx), h in zip(rows, hits):
        out[g][str(idx)] = h
    result = {"hits": out, "rays": rays, "objects": len(objects), "step_m": STEP,
              "import_s": round(t_import, 3), "total_s": round(time.perf_counter() - t0, 3),
              "blender": bpy.app.version_string}
    with open(opt["--out"], "w", encoding="utf-8") as f:
        json.dump(result, f, sort_keys=True)
    print("VIS", len(objects), rays, result["total_s"])


main()
