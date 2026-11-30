"""Round 213 (OBSERVE), Blender side: V004 topology of the *_Ground mesh per material-class state.

Imports one FBX as tools/blender/fbx_readback.py does (factory settings, default import_scene.fbx, world
coordinates, mesh.edges, BVHTree.FromPolygons(epsilon=0) self-overlap pairs) and calls the unchanged
twinqa.geometry.topology.count_defects on:
  full     - every polygon (== official readback count, parity)
  terrain  - polygons whose material is not in MARKING_MATERIALS
  marking  - only the marking polygons
The BVH overlap pairs are pairwise polygon tests, so restricting the full-mesh pairs to a subset is exact.
Edges of a subset state = mesh edges whose two vertices are both used by the subset's polygons.

usage: blender --background --factory-startup --python blender_r213.py -- model.fbx out.json MATERIAL[,MATERIAL]
"""
import importlib.util
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("regulatory_topology", ROOT / "src/twinqa/geometry/topology.py")
topology = importlib.util.module_from_spec(spec)
spec.loader.exec_module(topology)

args = sys.argv[sys.argv.index("--") + 1:]
source, out, marking = Path(args[0]).resolve(), Path(args[1]), set(args[2].split(","))
if out.exists():
    raise SystemExit(f"refuse: {out} exists")


def state(coords, polys, edges, pairs, keep):
    used = sorted({v for p in keep for v in polys[p]})
    remap = {v: i for i, v in enumerate(used)}
    pidx = {p: i for i, p in enumerate(keep)}
    sub_polys = [[remap[v] for v in polys[p]] for p in keep]
    sub_edges = [(remap[a], remap[b]) for a, b in edges if a in remap and b in remap]
    sub_pairs = [(pidx[a], pidx[b]) for a, b in pairs if a in pidx and b in pidx]
    topo = topology.count_defects([coords[v] for v in used], sub_polys, sub_edges, candidate_pairs=sub_pairs)
    return {"polygons": len(keep), "vertices": len(used), "bvh_pairs": len(sub_pairs), "topology": topo}


report = {"source": str(source), "blender": bpy.app.version_string, "marking_materials": sorted(marking)}
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(source), use_image_search=False)
    ground = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.name.endswith("_Ground")]
    if len(ground) != 1:
        raise RuntimeError(f"expected one *_Ground mesh, got {[o.name for o in ground]}")
    obj = ground[0]
    mesh = obj.data
    coords = [[float(c) for c in (obj.matrix_world @ v.co)] for v in mesh.vertices]
    polys = [list(p.vertices) for p in mesh.polygons]
    edges = [tuple(int(i) for i in e.vertices) for e in mesh.edges]
    mats = [obj.material_slots[p.material_index].material.name
            if p.material_index < len(obj.material_slots) and obj.material_slots[p.material_index].material
            else None for p in mesh.polygons]
    tree = BVHTree.FromPolygons([Vector(c) for c in coords], polys, epsilon=0.0)
    pairs = [(int(a), int(b)) for a, b in (tree.overlap(tree) or []) if a != b]
    is_m = [m in marking for m in mats]
    all_p = list(range(len(polys)))
    report["mesh"] = obj.name
    report["marking_polygons"] = sum(is_m)
    report["pair_classes"] = {
        "terrain_terrain": sum(1 for a, b in pairs if not is_m[a] and not is_m[b]),
        "terrain_marking": sum(1 for a, b in pairs if is_m[a] != is_m[b]),
        "marking_marking": sum(1 for a, b in pairs if is_m[a] and is_m[b]),
    }
    report["states"] = {
        "full": state(coords, polys, edges, pairs, all_p),
        "terrain": state(coords, polys, edges, pairs, [p for p in all_p if not is_m[p]]),
        "marking": state(coords, polys, edges, pairs, [p for p in all_p if is_m[p]]),
    }
except Exception as exc:  # report, never hide
    report["error"] = f"{type(exc).__name__}: {exc}"
out.write_text(json.dumps(report, indent=1), encoding="utf-8")
