"""Blender helper for R245: locate model surface points over D134 R12/R13 and class them (OBSERVE, no writes but JSON).

Pattern: new-case: docs/research/autoresearch-ucx-benchmark-r245/locate_blender.py - R245 D134 localisation probe.

blender -b --factory-startup --python-exit-code 1 --python locate_blender.py -- IN.fbx OUT.json [drop_largest_hull]

Contract: docs/research/autoresearch-ucx-benchmark-r245.md. Model = every non-`UCX_` mesh, UCX = `UCX_*` meshes, world
space. Samples area-weighted (seed 245, spacing 0.2 m, cap 300 000). Distance 0 inside any hull (face planes oriented
away from the hull centroid), else BVH nearest on all UCX triangles. Thickness = first model hit along the reversed
face normal (offset 1e-4 m); <= 0.05 m is `thin_R04`.
"""
import json
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

SEED, SPACING, CAP = 245, 0.2, 300_000
THIN_M, EPS_IN, RAY_OFF = 0.05, 1e-6, 1e-4
PED_H, PED_TOL, OKS_TOL = 6.0, 0.30, 1.0  # ucx_build.main_tolerance_report [D134]
BANDS = (1.0, 2.0, 5.0)

args = sys.argv[sys.argv.index("--") + 1:]
src, dst = args[0], args[1]
mode = args[2] if len(args) > 2 else "none"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=src, use_image_search=False)
dg = bpy.context.evaluated_depsgraph_get()


def tris_of(obj):
    me = obj.evaluated_get(dg).to_mesh()
    me.calc_loop_triangles()
    mw = np.array(obj.matrix_world)
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    t = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", t)
    obj.evaluated_get(dg).to_mesh_clear()
    return co, t.reshape(-1, 3)


model, hulls = [], []
for o in sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name):
    v, t = tris_of(o)
    (hulls if o.name.upper().startswith("UCX_") else model).append((o.name, v, t))


def hull_volume(v, t):
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    return abs(float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6.0)


dropped = None
if mode == "drop_largest_hull":
    i = int(np.argmax([hull_volume(v, t) for _, v, t in hulls]))
    dropped = {"name": hulls[i][0], "volume_m3": round(hull_volume(hulls[i][1], hulls[i][2]), 3)}
    hulls.pop(i)
elif mode != "none":
    raise SystemExit(f"unknown mode {mode}")

out = {"input": src, "mode": mode, "dropped": dropped, "hulls": len(hulls),
       "model_meshes": {n: int(len(t)) for n, _, t in model}}
if not hulls:
    out["status"] = "not_exercised: no UCX hull"
    json.dump(out, open(dst, "w", encoding="utf-8"), indent=1)
    sys.exit(0)

# model triangles (world), mesh index per triangle, welded vertex ids for islands
mv, mt, mmesh = [], [], []
off = 0
for k, (_, v, t) in enumerate(model):
    mv.append(v)
    mt.append(t + off)
    mmesh.append(np.full(len(t), k))
    off += len(v)
V, T, M = np.concatenate(mv), np.concatenate(mt), np.concatenate(mmesh)
key = np.round(V / 1e-4).astype(np.int64)
_, weld = np.unique(key, axis=0, return_inverse=True)
weld = weld.ravel()
parent = np.arange(weld.max() + 1)


def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


for a, b, c in weld[T]:
    ra, rb, rc = find(a), find(b), find(c)
    parent[rb] = ra
    parent[find(rc)] = ra
tri_island = np.array([find(x) for x in weld[T[:, 0]]])

A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
cr = np.cross(B - A, C - A)
area = 0.5 * np.linalg.norm(cr, axis=1)
ok = area > 1e-12
nrm = np.zeros_like(cr)
nrm[ok] = cr[ok] / (2 * area[ok])[:, None]
n = int(min(CAP, max(1000, area.sum() / SPACING ** 2)))
rng = np.random.default_rng(SEED)
ti = rng.choice(len(T), size=n, p=area / area.sum())
r1, r2 = rng.random(n), rng.random(n)
s = np.sqrt(r1)
P = (1 - s)[:, None] * A[ti] + (s * (1 - r2))[:, None] * B[ti] + (s * r2)[:, None] * C[ti]
N = nrm[ti]

# inside any hull
inside = np.zeros(n, bool)
ut_v, ut_t = [], []
uoff = 0
for _, v, t in hulls:
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    fn = np.cross(b - a, c - a)
    ln = np.linalg.norm(fn, axis=1)
    good = ln > 1e-12
    fn, a = fn[good] / ln[good][:, None], a[good]
    cen = v.mean(axis=0)
    flip = np.einsum("ij,ij->i", fn, cen - a) > 0
    fn[flip] *= -1
    lo, hi = v.min(0) - 1e-6, v.max(0) + 1e-6
    cand = np.flatnonzero(~inside & (P >= lo).all(1) & (P <= hi).all(1))
    if len(cand):
        d = np.einsum("pfk,fk->pf", P[cand][:, None, :] - a[None], fn)
        inside[cand[(d <= EPS_IN).all(1)]] = True
    ut_v.append(v)
    ut_t.append(t + uoff)
    uoff += len(v)
ubvh = BVHTree.FromPolygons([tuple(x) for x in np.concatenate(ut_v)], [tuple(x) for x in np.concatenate(ut_t)])
mbvh = BVHTree.FromPolygons([tuple(x) for x in V], [tuple(x) for x in T])

dist = np.zeros(n)
for i in np.flatnonzero(~inside):
    hit = ubvh.find_nearest(Vector(P[i]))
    dist[i] = hit[3] if hit[0] is not None else np.inf

zmin = float(P[:, 2].min())
ped = P[:, 2] < zmin + PED_H
lim = np.where(ped, PED_TOL, OKS_TOL)
over = np.flatnonzero(dist > lim + 1e-9)


def ray(i, sign):
    d = Vector(N[i] * sign)
    h = mbvh.ray_cast(Vector(P[i]) + d * RAY_OFF, d, THIN_M)
    return h[3] is not None


thin = np.array([ray(i, -1.0) for i in over], bool)
thin_plus = np.array([ray(i, 1.0) for i in over], bool)
names = [nm for nm, _, _ in model]
glass = np.array(["glass" in names[M[ti[i]]].lower() for i in over], bool)
cls = np.where(thin, "thin_R04", np.where(glass, "glass", "thick"))
mlo = V.min(0)


def counts(mask):
    return {c: int(((cls == c) & mask).sum()) for c in ("thin_R04", "glass", "thick")}


dov = dist[over]
# added after the KPP1 smoke run (not frozen, diagnostic only): height of over-points vs the UCX z range
uz = np.concatenate(ut_v)[:, 2]
uzmin, uzmax = float(uz.min()), float(uz.max())
zo = P[over, 2]
hband = np.where(zo < uzmin - 1e-3, "below_ucx_bottom", np.where(zo > uzmax + 1e-3, "above_ucx_top", "within_ucx_z"))
over_by_height = {h: counts(hband == h) for h in ("below_ucx_bottom", "within_ucx_z", "above_ucx_top")}
# added after the series (exploratory, post-hoc, not a result): over-points below the model zero level z = 0
over_below_z0 = counts(zo < 0.0)
bands = {}
edges = (0.0,) + BANDS + (np.inf,)
for lo_, hi_ in zip(edges[:-1], edges[1:]):
    m = (dov > lo_) & (dov <= hi_)
    bands[f"{lo_:g}-{hi_:g}"] = counts(m)
isl = tri_island[ti[over]]
top = []
for u, c in sorted(zip(*np.unique(isl, return_counts=True)), key=lambda x: -x[1])[:5]:
    tm = tri_island == u
    iv = V[np.unique(T[tm])]
    m = isl == u
    top.append({"over_points": int(c), "classes": counts(m), "max_m": round(float(dov[m].max()), 3),
                "mesh": sorted({names[k] for k in np.unique(M[tm])}),
                "bbox_centre_rel_m": [round(float(x), 2) for x in (iv.min(0) + iv.max(0)) / 2 - mlo],
                "bbox_size_m": [round(float(x), 3) for x in iv.max(0) - iv.min(0)],
                "z_range_rel_ucx_bottom_m": [round(float(iv[:, 2].min()) - uzmin, 3),
                                             round(float(iv[:, 2].max()) - uzmin, 3)],
                "heights": {h: int(((hband == h) & m).sum()) for h in ("below_ucx_bottom", "within_ucx_z",
                                                                        "above_ucx_top")},
                "island_area_m2": round(float(area[tm].sum()), 3)})
out.update({
    "status": "ok", "samples": n, "spacing_m": SPACING, "inside": int(inside.sum()),
    "max_m": round(float(dist.max()), 4), "zmin_samples": round(zmin, 4),
    "pedestrian_max_m": round(float(dist[ped].max()), 4) if ped.any() else None,
    "other_max_m": round(float(dist[~ped].max()), 4) if (~ped).any() else None,
    "over": int(len(over)), "over_share": round(len(over) / n, 6),
    "over_by_class": counts(np.ones(len(over), bool)),
    "over_by_zone": {"pedestrian": counts(ped[over]), "other": counts(~ped[over])},
    "over_by_band_m": bands,
    "ucx_z_m": [round(uzmin, 4), round(uzmax, 4)], "over_by_height": over_by_height, "over_below_z0": over_below_z0,
    "max_by_class_m": {c: (round(float(dov[cls == c].max()), 4) if (cls == c).any() else None)
                       for c in ("thin_R04", "glass", "thick")},
    "sensitivity_thin_plus_normal": int((thin_plus & ~thin).sum()),
    "islands_over": int(len(np.unique(isl))), "top_islands": top,
})
json.dump(out, open(dst, "w", encoding="utf-8"), indent=1)
print("R245", src, out["over"], out["over_by_class"], out["max_m"])
