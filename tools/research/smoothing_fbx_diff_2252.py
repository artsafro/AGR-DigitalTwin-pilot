"""new-case: #2252 explain the blend -> delivery FBX sharp-edge count change (58 745 -> 60 895) by geometry.

Vertices of the FBX import are matched to the .blend vertices (nearest within TOL; world coordinates near
y = 17 600 m carry float32 noise of ~1 mm), then edges are compared as .blend index pairs.
  uv run python tools/research/smoothing_fbx_diff_2252.py BLEND_DUMP.jsonl FBX_DUMP.jsonl
(dumps from tools/blender/smoothing_truth_dump.py).
"""
import json
import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from dt_ai.geometry import smoothing_rule as sr  # noqa: E402

TOL = 0.003


def load(path):
    r = json.loads(Path(path).read_text(encoding="utf-8").splitlines()[0])
    v, f = r["verts"], [tuple(x) for x in r["faces"]]
    man, _dropped, normals = sr.topology(v, f)
    return {"v": v, "f": f, "sharp": {sr.edge_key(*e) for e in r["sharp_attr"]},
            "hard": {sr.edge_key(*e) for e in r["hard"]},
            "angle": {e: sr.dihedral(normals, pr) for e, pr in man.items()},
            "edges": {e for fc in f for e in sr.face_edges(fc)}}


def vertex_map(src, dst):
    grid = {}
    for i, p in enumerate(dst):
        grid.setdefault(tuple(int(math.floor(c / TOL)) for c in p), []).append(i)
    out = []
    for p in src:
        c = tuple(int(math.floor(x / TOL)) for x in p)
        best, bd = None, TOL
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in grid.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        d = math.dist(p, dst[j])
                        if d <= bd:
                            best, bd = j, d
        out.append(best)
    return out


def main(blend_dump, fbx_dump):
    b, x = load(blend_dump), load(fbx_dump)
    vm = vertex_map(x["v"], b["v"])
    unmatched = sum(1 for k in vm if k is None)

    def to_b(edges):
        return {sr.edge_key(vm[a], vm[c]) for a, c in edges if vm[a] is not None and vm[c] is not None}

    xs, xh, xe = to_b(x["sharp"]), to_b(x["hard"]), to_b(x["edges"])

    def cls(e):
        if e not in b["edges"]:
            return "edge not in .blend (new triangulation diagonal)"
        a = b["angle"].get(e)
        if a is None:
            return "boundary/non-manifold"
        return "coplanar <= 1 deg" if a <= 1 else "visible > 1 deg"

    extra, lost = xs - b["sharp"], b["sharp"] - xs
    out = {"blend": {"faces": len(b["f"]), "sharp_marked": len(b["sharp"]), "visibly_hard": len(b["hard"])},
           "fbx": {"faces": len(x["f"]), "sharp_marked": len(x["sharp"]), "visibly_hard": len(x["hard"]),
                   "vertices_unmatched": unmatched},
           "visibly_hard_only_blend": len(b["hard"] - xh), "visibly_hard_only_fbx": len(xh - b["hard"]),
           "sharp_only_fbx": {"count": len(extra), "classes": dict(Counter(cls(e) for e in extra)),
                              "visibly_hard_in_fbx": len(extra & xh)},
           "sharp_only_blend": {"count": len(lost), "classes": dict(Counter(cls(e) for e in lost))},
           "blend_sharp_not_visible": {"count": len(b["sharp"] - b["hard"]),
                                       "classes": dict(Counter(cls(e) for e in b["sharp"] - b["hard"]))},
           "fbx_edges_not_in_blend": len(xe - b["edges"])}
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
