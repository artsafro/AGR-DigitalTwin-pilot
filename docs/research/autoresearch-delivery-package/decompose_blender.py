"""Round 197 (OBSERVE), Blender side: split the official V004 count into intra/inter-component pairs.

Imports one FBX exactly as tools/blender/fbx_readback.py does (factory settings, default
import_scene.fbx, world coordinates, BVHTree.FromPolygons(epsilon=0) self-overlap pairs) and calls
the unchanged twinqa.geometry.topology.count_defects twice per render mesh:
  total = count_defects(coords, polys, edges, candidate_pairs=all BVH pairs)   == official readback
  intra = count_defects(coords, polys, edges, candidate_pairs=pairs inside one component)
Components are polygon groups connected through shared 0.002 m tolerance clusters. Every other
counter (duplicates, isolated, zero-length) is identical in both calls, so
inter = total.self_intersections - intra.self_intersections are the pairs whose two polygons
lie in different pieces: no repair that edits each piece on its own can remove them.

Control (in memory only): --inject appends a copy of the largest component shifted along x
by half its width (+ 3 tol) through itself; expected: inter rises, intra unchanged.

usage: blender --background --factory-startup --python decompose_blender.py -- model.fbx out.json [--inject]
"""
import importlib.util
import json
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("regulatory_topology", ROOT / "src/twinqa/geometry/topology.py")
topology = importlib.util.module_from_spec(spec)
spec.loader.exec_module(topology)
import numpy as np  # noqa: E402  (Blender's bundled numpy, as in the readback)

TOL = topology.TOL_M
args = sys.argv[sys.argv.index("--") + 1:]
source, out = Path(args[0]).resolve(), Path(args[1])
do_inject = "--inject" in args[2:]
if out.exists() or out.resolve() == source:
    raise SystemExit(f"refuse: {out} exists or aliases the input")


def components(coords, polys):
    cl = topology._cluster_ids(np.asarray(coords, dtype=np.float64), TOL)
    parent = list(range(len(polys)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner = {}
    for p, poly in enumerate(polys):
        for v in poly:
            c = int(cl[v])
            if c in owner:
                a, b = find(owner[c]), find(p)
                if a != b:
                    parent[max(a, b)] = min(a, b)
            else:
                owner[c] = p
    return [find(p) for p in range(len(polys))]


def split(coords, polys, edges):
    tree = BVHTree.FromPolygons([Vector(c) for c in coords], polys, epsilon=0.0)
    pairs = [(int(a), int(b)) for a, b in (tree.overlap(tree) or []) if a != b]
    comp = components(coords, polys)
    intra_pairs = [(a, b) for a, b in pairs if comp[a] == comp[b]]
    total = topology.count_defects(coords, polys, edges, candidate_pairs=pairs)
    intra = topology.count_defects(coords, polys, edges, candidate_pairs=intra_pairs)
    si_t, si_i = total["self_intersections"], intra["self_intersections"]
    # A repair that edits each piece on its own can at best remove duplicates and intra pairs:
    # what it must leave is the inter-piece crossings. Conversely, separating/uniting pieces
    # without touching their insides leaves duplicates + intra pairs.
    best_local = si_t - si_i
    rest = total["duplicates_and_self_intersections"] - best_local
    return {"polygons": len(polys), "vertices": len(coords), "components": len(set(comp)),
            "bvh_pairs": len(pairs), "bvh_pairs_intra": len(intra_pairs),
            "total": total, "intra_self_intersections": si_i, "inter_self_intersections": si_t - si_i,
            "inter_share": round((si_t - si_i) / si_t, 6) if si_t else None,
            "best_component_local_total": best_local, "remaining_if_only_inter_removed": rest}, comp


def inject(coords, polys, edges, comp):
    sizes = {}
    for c in comp:
        sizes[c] = sizes.get(c, 0) + 1
    big = max(sizes, key=sizes.get)
    idx = [p for p, c in enumerate(comp) if c == big]
    used = sorted({v for p in idx for v in polys[p]})
    remap = {v: i + len(coords) for i, v in enumerate(used)}
    xs = [coords[v][0] for v in used]
    dx = (max(xs) - min(xs)) / 2 + 3 * TOL
    new_coords = coords + [[coords[v][0] + dx, coords[v][1], coords[v][2]] for v in used]
    new_polys = polys + [[remap[v] for v in polys[p]] for p in idx]
    used_set = set(used)
    new_edges = edges + [(remap[a], remap[b]) for a, b in edges if a in used_set and b in used_set]
    return new_coords, new_polys, new_edges


report = {"source": str(source), "blender": bpy.app.version_string, "meshes": []}
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(source), use_image_search=False)
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or obj.name.startswith("UCX_"):
            continue
        t0 = time.perf_counter()
        mesh = obj.data
        world = [obj.matrix_world @ v.co for v in mesh.vertices]
        coords = [[float(p.x), float(p.y), float(p.z)] for p in world]
        polys = [list(p.vertices) for p in mesh.polygons]
        edges = [tuple(int(i) for i in e.vertices) for e in mesh.edges]
        row, comp = split(coords, polys, edges)
        row["name"] = obj.name
        if do_inject and len(set(comp)) > 1:
            row["inject"], _ = split(*inject(coords, polys, edges, comp))
        row["wall_s"] = round(time.perf_counter() - t0, 3)
        report["meshes"].append(row)
except Exception as exc:  # report, never hide
    report["error"] = f"{type(exc).__name__}: {exc}"
out.write_text(json.dumps(report, indent=1), encoding="utf-8")
