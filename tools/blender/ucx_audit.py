"""UCX collision audit of a delivered VPM FBX in an isolated factory Blender process.

    blender --background --factory-startup --python-exit-code 1 \
        --python tools/blender/ucx_audit.py -- <model.fbx> <report.json> [samples]

Exit 0 audit completed (pair measurements may be partial), 2 readback failed (report written),
4 refused: missing arguments or the report path aliases the model (same path or same file via
a link) -- nothing is written.

Measures (does not judge, never writes the source): per UCX piece kind (box_aabb /
box_oriented / convex / custom), triangles, size; naming against reg p.34 §4.2; pairwise
overlap / touch / gap against the 2 mm - 1 cm band (reg p.36 §13.4, [D098]) for neighbours; Main coverage: area-weighted points
on the Main surface either inside a UCX piece or at a distance from the nearest piece
(reg p.36 §13.5 tolerances 0.3 m / 1 m), and the reverse distance from UCX surface to the
Main surface (collision standing in the air). Geometry helpers: src/twinqa/geometry/ucx_audit.py.

Pair coverage: candidate_pairs counts the AABB prefilter; neighbour_pairs and the gap/overlap
statistics count only measured neighbours. unmeasured_pairs counts candidates without a
measurement; unmeasured lists both names and the rejected hulls with their reasons.
Do not interpret zero measured overlaps with unmeasured candidates as a clean audit.

Solid figures (#2210): inside_ucx, main_to_ucx, by_height, the exposed-UCX share and the AABB
volume_m3 assume closed convex hulls. solid_measurability lists the hulls the welded-hull contract
(hull_unmeasurable_reason) accepts and rejects. With any rejected hull those figures are null with
solid_unmeasured / volume_unmeasured naming every rejected hull and its reason;
partial_measurable_hulls repeats them over the accepted hulls only and is labelled partial.
main_to_ucx_surface is a surface-only distance to the nearest UCX triangle (no inside test) for every
hull. All of it is raw measurement, never a delivery acceptance.
"""
import importlib.util
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("ucx_audit", ROOT / "src/twinqa/geometry/ucx_audit.py")
ua = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ua)

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(args) < 2:
    print("UCX_AUDIT refused: usage -- <model.fbx> <report.json> [samples]", file=sys.stderr)
    sys.exit(4)
# guard before bpy and before every write (the failure report too): the JSON must never replace the model
_alias = ua.output_alias_reason(args[0], args[1])
if _alias:
    print(f"UCX_AUDIT refused: {_alias}; nothing written", file=sys.stderr)
    sys.exit(4)
source, out = Path(args[0]).resolve(), Path(args[1]).resolve()

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

SAMPLES = int(args[2]) if len(args) > 2 else 20000
BANDS = (0.01, 0.3, 1.0)  # covered / pedestrian-zone tolerance / other OKS tolerance (reg p.36 §13.5)


def world_mesh(obj):
    me = obj.data
    me.calc_loop_triangles()
    mw = obj.matrix_world
    verts = [tuple(mw @ v.co) for v in me.vertices]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    return verts, tris


def tri_area(a, b, c):
    return ((Vector(b) - Vector(a)).cross(Vector(c) - Vector(a))).length / 2


def sample_surface(verts, tris, n, rng):
    areas = [tri_area(verts[a], verts[b], verts[c]) for a, b, c in tris]
    total = sum(areas)
    if total <= 0:
        return [], 0.0
    cum, acc = [], 0.0
    for x in areas:
        acc += x
        cum.append(acc)
    pts = []
    import bisect
    for _ in range(n):
        i = min(bisect.bisect_left(cum, rng.random() * total), len(tris) - 1)
        a, b, c = (Vector(verts[k]) for k in tris[i])
        r1, r2 = rng.random(), rng.random()
        if r1 + r2 > 1:
            r1, r2 = 1 - r1, 1 - r2
        pts.append(a + (b - a) * r1 + (c - a) * r2)
    return pts, total


def pct(values, q):
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(math.ceil(q * len(s))) - 1)]


def dist_stats(d):
    if not d:
        return None
    fin = [x for x in d if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)]
    mapped = [x if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else math.inf for x in d]

    def _val(v, r):
        return round(v, r) if isinstance(v, (int, float)) and math.isfinite(v) else None

    return {
        "n": len(d),
        **{f"le_{b}m": round(sum(x <= b for x in fin) / len(d), 4) for b in BANDS},
        "p50_m": _val(pct(mapped, 0.5), 3),
        "p95_m": _val(pct(mapped, 0.95), 3),
        "max_m": _val(max(mapped), 3),
    }


def union(subset):
    """Triangles of `subset` in one list and their BVH; None for no piece."""
    if not subset:
        return None
    all_v, all_t = [], []
    for p in subset:
        v, t = p["_hull"]
        off = len(all_v)
        all_v += v
        all_t += [(a + off, b + off, c + off) for a, b, c in t]
    return all_v, all_t, BVHTree.FromPolygons(all_v, all_t)


def solid_coverage(pts, subset, ucx):
    """Main samples -> union of `subset`: 0 inside a hull, else the nearest-triangle distance.

    The inside test assumes closed convex hulls; callers pass only hulls the welded-hull contract accepts.
    """
    d, dz = [], {"z_lt_0": [], "z_0_6": [], "z_ge_6": []}
    for q in pts:
        inside = any(p["_b"][0][0] - 1e-6 <= q.x <= p["_b"][1][0] + 1e-6 and p["_b"][0][1] - 1e-6 <= q.y <= p["_b"][1][1] + 1e-6
                     and p["_b"][0][2] - 1e-6 <= q.z <= p["_b"][1][2] + 1e-6 and ua.inside_convex(tuple(q), *p["_hull"], tol=1e-4)
                     for p in subset)
        if inside:
            x = 0.0
        elif ucx is not None:
            hit = ucx[2].find_nearest(q)
            x = hit[3] if hit[0] is not None else math.inf
        else:
            x = math.inf
        d.append(x)
        dz["z_lt_0" if q.z < 0 else "z_0_6" if q.z < 6 else "z_ge_6"].append(x)
    return {"inside_ucx": round(sum(x == 0 for x in d) / len(d), 4) if d else None,
            "main_to_ucx": dist_stats(d), "by_height": {k: dist_stats(x) for k, x in dz.items()}}


def exposure(subset, ucx, target_bvh, rng):
    """UCX surface of `subset` not in contact with another hull of `subset` -> target surface distance."""
    up, _ = sample_surface(ucx[0], ucx[1], SAMPLES // 2, rng)

    def contact(q, tol=0.02):
        # on a face that touches / nearly touches another piece (internal joint, not exposed);
        # a point lies on its own piece's surface, so "inside within tol" holds for >= 2 pieces
        hits = 0
        for p in subset:
            lo, hi = p["_b"]
            if all(lo[i] - tol <= q[i] <= hi[i] + tol for i in range(3)) and ua.inside_convex(tuple(q), *p["_hull"], tol=tol):
                hits += 1
                if hits > 1:
                    return True
        return False
    exposed = [q for q in up if not contact(q)]
    back = [target_bvh.find_nearest(q)[3] for q in exposed]
    return {"ucx_exposed_share": round(len(exposed) / len(up), 4) if up else None,
            "ucx_exposed_to_surface": dist_stats(back)}


report = {"source": str(source), "blender": bpy.app.version_string, "readback_ok": False,
          "scope": "UCX measurement only; not a delivery verdict", "samples": SAMPLES}
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(source), use_image_search=False)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    ucx_objs = [o for o in meshes if o.name.upper().startswith("UCX")]
    other = [o for o in meshes if o not in ucx_objs]
    mains = [o for o in other if o.name.endswith("_Main")]
    grounds = [o for o in other if o.name.endswith("_Ground")]
    report["meshes"] = {o.name: len(world_mesh(o)[1]) for o in other}
    model_tris = sum(report["meshes"].values())
    ucx_tris = 0
    pieces = []
    for o in sorted(ucx_objs, key=lambda o: o.name):
        v, t = world_mesh(o)
        ucx_tris += len(t)
        c = ua.classify(v, t)
        wv, wt = ua.weld(v, t)
        lo, hi = ua.bounds(wv)
        size = [hi[i] - lo[i] for i in range(3)]
        pieces.append({"name": o.name, **c, "slots": len(o.material_slots), "uv": len(o.data.uv_layers),
                       "pair_unmeasurable_reason": ua.hull_unmeasurable_reason(wv, wt),
                       "lo": [round(x, 4) for x in lo], "hi": [round(x, 4) for x in hi],
                       "size": [round(x, 4) for x in size], "faces_hvt": ua.face_signature(v, t), "_hull": (wv, wt), "_b": (lo, hi)})
    # Solid figures (inside-convex tests, volume) only on hulls the welded-hull contract accepts (#2210).
    rejected = {p["name"]: p["pair_unmeasurable_reason"] for p in pieces if p["pair_unmeasurable_reason"]}
    solid = [p for p in pieces if not p["pair_unmeasurable_reason"]]
    report["solid_measurability"] = {
        "contract": "twinqa.geometry.ucx_audit.hull_unmeasurable_reason on the welded hull",
        "complete": not rejected, "measurable": [p["name"] for p in solid], "rejected": rejected}

    def aabb_m3(subset):
        return round(sum(p["size"][0] * p["size"][1] * p["size"][2] for p in subset), 1)
    report["ucx"] = {
        "count": len(pieces), "triangles": ucx_tris, "model_triangles_excl_ucx": model_tris,
        "limit_D012": ua.ucx_triangle_limit(model_tris),
        "kinds": {k: sum(p["kind"] == k for p in pieces) for k in ("box_aabb", "box_oriented", "convex", "custom")},
        "tris_per_piece": {str(k): sum(p["tris"] == k for p in pieces) for k in sorted({p["tris"] for p in pieces})},
        "faces_hvt": {f"{k[0]}-{k[1]}-{k[2]}": n for k, n in sorted(
            {tuple(p["faces_hvt"]): sum(tuple(q["faces_hvt"]) == tuple(p["faces_hvt"]) for q in pieces) for p in pieces}.items(),
            key=lambda kv: -kv[1])},
        "with_slots": sum(p["slots"] > 0 for p in pieces), "with_uv": sum(p["uv"] > 0 for p in pieces),
        "min_dim_hist": {
            "lt_0.05": sum(min(p["size"]) < 0.05 for p in pieces),
            "0.05-0.3": sum(0.05 <= min(p["size"]) < 0.3 for p in pieces),
            "0.3-1": sum(0.3 <= min(p["size"]) < 1 for p in pieces),
            "ge_1": sum(min(p["size"]) >= 1 for p in pieces)},
        "volume_m3": None if rejected else aabb_m3(pieces),
    }
    if rejected:
        report["ucx"]["volume_unmeasured"] = {
            "reason": "not measured: UCX hull(s) rejected by the welded-hull contract", "rejected": rejected,
            "partial_measurable_m3": aabb_m3(solid) if solid else None,
            "partial_scope": "measurable hulls only; not the volume of the UCX set"}
    report["naming"] = ua.name_report([p["name"] for p in pieces], mains[0].name if mains else "")
    report["targets"] = {"main": [o.name for o in mains], "ground": [o.name for o in grounds],
                         "ucx_ground_pieces": report["naming"]["Ground"]["count"]}
    # Candidate neighbours (AABB gap <= NEIGHBOUR_M); only measurable hulls enter SAT.
    rel = {"overlap": [], "touch": [], "below_band": [], "in_band": [], "wide": [], "apart": []}
    unmeasured = []
    for i, a in enumerate(pieces):
        for b in pieces[i + 1:]:
            if ua.bbox_gap(a["_b"], b["_b"]) > ua.NEIGHBOUR_M:
                continue
            rejected = {p["name"]: p["pair_unmeasurable_reason"] for p in (a, b) if p["pair_unmeasurable_reason"]}
            if rejected:
                unmeasured.append({"a": a["name"], "b": b["name"], "rejected": rejected})
                continue
            cls, gap, pen = ua.pair_relation(a["_hull"], b["_hull"])
            rel[cls].append((a["name"][-3:], b["name"][-3:], round(gap * 1000, 2), round(pen * 1000, 2)))
    gaps = [g for cls in ("touch", "below_band", "in_band", "wide") for (_, _, g, _) in rel[cls]]
    report["pairs"] = {
        "candidate_pairs": sum(map(len, rel.values())) + len(unmeasured),
        "unmeasured_pairs": len(unmeasured),
        "unmeasured": unmeasured,
        "neighbour_pairs": sum(len(v) for k, v in rel.items() if k != "apart"),
        **{k: len(v) for k, v in rel.items() if k != "apart"},
        "overlap_max_pen_mm": max((p for *_, p in rel["overlap"]), default=None if unmeasured else 0.0),
        "overlap_examples": sorted(rel["overlap"], key=lambda r: -r[3])[:10],
        "gap_mm_min": min(gaps, default=None), "gap_mm_p50": pct(gaps, 0.5),
        "gap_mm_hist": {"0": sum(g < 0.2 for g in gaps), "0.2-2": sum(0.2 <= g <= 2.0 for g in gaps),
                        "2-10": sum(2.0 < g <= 10 for g in gaps), "10-100": sum(g > 10 for g in gaps)},
    }
    # coverage: Main surface -> UCX, UCX surface -> Main
    rng = random.Random(165)
    all_ucx = union(pieces)
    solid_ucx = union(solid) if solid and rejected else all_ucx
    for target in mains + grounds:
        v, t = world_mesh(target)
        pts, area = sample_surface(v, t, SAMPLES, rng)
        cov = {"surface_area_m2": round(area, 1)}
        if not pieces:
            cov["coverage_note"] = "no UCX pieces; distances unavailable/null; no compliance verdict"
        if not rejected:
            cov.update(solid_coverage(pts, pieces, all_ucx))
        else:  # an inside test on a rejected hull is not a measurement: no share, no 0 m
            cov.update({"inside_ucx": None, "main_to_ucx": None, "by_height": None, "solid_unmeasured": {
                "reason": "not measured: UCX hull(s) rejected by the welded-hull contract; "
                          "solid coverage of the union is incomplete", "rejected": rejected}})
        if pieces:
            bvh = BVHTree.FromPolygons(v, t)
            if not rejected:
                cov.update(exposure(pieces, all_ucx, bvh, rng))
            else:
                cov.update({"ucx_exposed_share": None, "ucx_exposed_to_surface": None})
                cov["partial_measurable_hulls"] = None if not solid else {
                    "partial": True, "hulls": [p["name"] for p in solid], "excluded": rejected,
                    "scope": "measurable hulls only; rejected hulls left out; not the coverage of the UCX set",
                    **solid_coverage(pts, solid, solid_ucx), **exposure(solid, solid_ucx, bvh, rng)}
            # ordinary surface diagnostic: distance to the nearest UCX triangle, no inside test (open hulls too)
            surf = [h[3] if h[0] is not None else math.inf for h in map(all_ucx[2].find_nearest, pts)]
            cov["main_to_ucx_surface"] = {"surface_only": True, **(dist_stats(surf) or {"n": 0})}
        report.setdefault("coverage", {})[target.name] = cov
    for p in pieces:
        del p["_hull"], p["_b"]
    report["pieces"] = pieces
    report["readback_ok"] = True
except Exception as exc:  # report, never hide
    import traceback
    report["error"] = f"{type(exc).__name__}: {exc}"
    report["traceback"] = traceback.format_exc()
_alias = ua.output_alias_reason(source, out)  # re-check: a link may have appeared during the run
if _alias:
    print(f"UCX_AUDIT refused: {_alias}; nothing written", file=sys.stderr)
    sys.exit(4)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")
print("UCX_AUDIT", report["readback_ok"], report.get("error", ""))
sys.exit(0 if report["readback_ok"] else 2)
