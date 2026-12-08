"""new-case: smoothing-group rule for MAF/NPM meshes - which edges are hard, which faces share a group (#2252).

Pure Python (no bpy, no pymxs) so the same rule runs in Blender (tools/blender/assign_smoothing.py), in the
Max readback and in the tests.

Rule ("crease chains"), on the welded mesh:
  * dihedral <= smooth_below_deg            -> smooth (near-coplanar, dense curves);
  * dihedral >  hard_above_deg              -> hard (box corners, caps);
  * in between the edge belongs to a crease (the boundary between two near-planar patches). A patch with two
    creases of similar angle, parallel axes and the same rotation sense is a curve *segment* of width w (the
    distance between its two crease lines). Segments that share a crease and have similar widths
    (ratio <= width_ratio) form a chain; a chain of >= min_segments segments is a sampled curve (arch,
    cylinder, rounded edge) and all its creases are smooth. Everything else in the band is a deliberate crease
    (single chamfer, a seat meeting a back) and stays hard.

Angle mode (baseline, Blender "smooth by angle" / Max auto smooth): hard iff dihedral > angle.
Only manifold edges (exactly two faces) are classified; boundary, non-manifold and degenerate-face edges are
returned in a drop list with the reason, never silently counted.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math

Edge = tuple[int, int]
ANGLE_EPS = 1e-6  # degrees; float noise of a computed dihedral never crosses a threshold it sits on


@dataclass(frozen=True)
class RuleParams:
    smooth_below_deg: float = 20.0
    hard_above_deg: float = 50.0
    coplanar_deg: float = 1.0
    angle_tol_deg: float = 8.0
    axis_tol_deg: float = 25.0
    width_ratio: float = 2.0
    min_segments: int = 2
    weld: float = 1e-5

    def validate(self) -> None:
        for key, value in asdict(self).items():
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                raise ValueError(f"RuleParams.{key} must be a finite number, got {value!r}")
        if not 0 < self.coplanar_deg <= self.smooth_below_deg <= self.hard_above_deg < 180:
            raise ValueError("need 0 < coplanar_deg <= smooth_below_deg <= hard_above_deg < 180")
        if self.angle_tol_deg <= 0 or self.axis_tol_deg <= 0 or self.width_ratio < 1 or self.weld < 0:
            raise ValueError("angle_tol_deg, axis_tol_deg > 0, width_ratio >= 1, weld >= 0 required")
        if int(self.min_segments) != self.min_segments or self.min_segments < 1:
            raise ValueError("min_segments must be an integer >= 1")


# ---------------------------------------------------------------- vector helpers
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _len(a):
    return math.sqrt(_dot(a, a))


def _unit(a):
    n = _len(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 0 else None


def _angle(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, _dot(a, b)))))


class _UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.p[b] = a


# ---------------------------------------------------------------- mesh topology
def validate_mesh(verts, faces) -> None:
    if not faces:
        raise ValueError("mesh has no faces")
    for i, v in enumerate(verts):
        if len(v) != 3 or not all(isinstance(c, (int, float)) and math.isfinite(c) for c in v):
            raise ValueError(f"vertex {i} is not a finite 3D point: {v!r}")
    n = len(verts)
    for i, f in enumerate(faces):
        if len(f) < 3:
            raise ValueError(f"face {i} has fewer than 3 vertices")
        for k in f:
            if not isinstance(k, int) or not 0 <= k < n:
                raise ValueError(f"face {i} references missing vertex {k!r}")


def weld(verts, faces, tol: float = 1e-5):
    """Merge vertices closer than tol (grid hashing); returns (verts, faces, old->new index map)."""
    validate_mesh(verts, faces)
    if tol <= 0:
        remap = list(range(len(verts)))
        return [tuple(map(float, v)) for v in verts], [tuple(f) for f in faces], remap
    cell = {}
    out, remap = [], []
    for v in verts:
        key = tuple(int(math.floor(c / tol)) for c in v)
        hit = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in cell.get((key[0] + dx, key[1] + dy, key[2] + dz), ()):
                        if _len(_sub(out[j], v)) <= tol:
                            hit = j
                            break
                    if hit is not None:
                        break
                if hit is not None:
                    break
            if hit is not None:
                break
        if hit is None:
            hit = len(out)
            out.append(tuple(map(float, v)))
            cell.setdefault(key, []).append(hit)
        remap.append(hit)
    new_faces = []
    for f in faces:
        g = []
        for k in f:
            r = remap[k]
            if not g or g[-1] != r:
                g.append(r)
        if len(g) > 1 and g[0] == g[-1]:
            g.pop()
        new_faces.append(tuple(g))
    return out, new_faces, remap


def edge_key(a: int, b: int) -> Edge:
    return (a, b) if a < b else (b, a)


def face_edges(face):
    return [edge_key(face[i], face[(i + 1) % len(face)]) for i in range(len(face))]


def face_normal(verts, face):
    """Newell normal (unit) and area; (None, 0.0) for degenerate faces."""
    nx = ny = nz = 0.0
    for i in range(len(face)):
        a, b = verts[face[i]], verts[face[(i + 1) % len(face)]]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    area = 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)
    return (_unit((nx, ny, nz)) if area > 1e-14 else None), area


def topology(verts, faces):
    """Manifold edges -> (f0, f1) and the drop list {edge: reason}."""
    ef = {}
    for fi, f in enumerate(faces):
        for e in face_edges(f):
            if e[0] != e[1]:
                ef.setdefault(e, []).append(fi)
    normals = [face_normal(verts, f)[0] if len(f) >= 3 else None for f in faces]
    manifold, dropped = {}, {}
    for e, fs in ef.items():
        if len(fs) == 1:
            dropped[e] = "boundary"
        elif len(fs) > 2:
            dropped[e] = "non-manifold"
        elif normals[fs[0]] is None or normals[fs[1]] is None:
            dropped[e] = "degenerate-face"
        else:
            manifold[e] = (fs[0], fs[1])
    return manifold, dropped, normals


def dihedral(normals, pair) -> float:
    return _angle(normals[pair[0]], normals[pair[1]])


# ---------------------------------------------------------------- classifiers
def classify_angle(verts, faces, angle_deg: float):
    """Baseline: hard iff dihedral > angle_deg (exactly at the threshold stays smooth, like Blender)."""
    if not isinstance(angle_deg, (int, float)) or not math.isfinite(angle_deg) or not 0 < angle_deg < 180:
        raise ValueError(f"angle_deg must be finite in (0, 180), got {angle_deg!r}")
    validate_mesh(verts, faces)
    manifold, dropped, normals = topology(verts, faces)
    hard = {e for e, pr in manifold.items() if dihedral(normals, pr) > angle_deg + ANGLE_EPS}
    return hard, {"classified": len(manifold), "dropped": dropped}


@dataclass(frozen=True)
class MemberParams:
    """Member rule fitted on Artem's NPM truth (groundel_npm_v002, DEV split). Face width = the farthest
    face vertex from the edge line; an edge is in a thin member when the wider of its two faces is narrow."""
    smooth_below_deg: float = 30.0   # every edge up to this is smooth
    hard_above_deg: float = 40.0     # thick parts: hard above this
    thin_width_m: float = 0.08       # wider face <= this -> thin member
    thin_hard_deg: float = 70.0      # thin members: hard above this (round 4..12-gon tubes stay smooth)
    bent_width_m: float = 0.05       # bent members up to this width are fully smooth ...
    width_ratio_min: float = 0.8     # ... when both faces have similar width (tube sides, not flat-bar edges)
    bend_min_deg: float = 1.0        # ... and a face turns along the member by (bend_min, bend_max) deg
    bend_max_deg: float = 45.0
    bend_ignore_deg: float = 60.0    # other creases of the faces at or above this are not bends
    weld: float = 1e-5
    transverse_bent_width_m: float = 0.06  # 0 disables the round 6 transverse witness
    thick_curve_max_deg: float = 45.0      # 0 disables the round 6 thick curve exception
    open_post_width_m: float = 0.06       # 0 disables the uncapped straight-post exception

    def validate(self) -> None:
        for key, value in asdict(self).items():
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                raise ValueError(f"MemberParams.{key} must be a finite number, got {value!r}")
        if not 0 < self.smooth_below_deg <= self.hard_above_deg < 180 or not 0 < self.thin_hard_deg < 180:
            raise ValueError("need 0 < smooth_below_deg <= hard_above_deg < 180 and 0 < thin_hard_deg < 180")
        if self.thin_width_m < 0 or self.bent_width_m < 0 or self.weld < 0:
            raise ValueError("thin_width_m, bent_width_m, weld must be >= 0")
        if not 0 <= self.width_ratio_min <= 1:
            raise ValueError("width_ratio_min must be in [0, 1]")
        if not 0 <= self.bend_min_deg < self.bend_max_deg <= self.bend_ignore_deg < 180:
            raise ValueError("need 0 <= bend_min_deg < bend_max_deg <= bend_ignore_deg < 180")
        if self.transverse_bent_width_m < 0 or not 0 <= self.thick_curve_max_deg <= 61:
            raise ValueError("need transverse_bent_width_m >= 0 and thick_curve_max_deg in [0, 61]")
        if self.open_post_width_m < 0:
            raise ValueError("open_post_width_m must be >= 0")


def face_width(verts, face, edge) -> float:
    """Largest distance of a face vertex from the edge line (strip width across the edge)."""
    a = verts[edge[0]]
    d = _sub(verts[edge[1]], a)
    length = _len(d)
    if length <= 1e-12:
        return 0.0
    return max(_len(_cross(_sub(verts[k], a), d)) / length for k in face)


def _has_transverse_bend(verts, edge, pair, face_e, manifold, angles):
    """Look for a turn across the member, including across one coplanar triangulation diagonal."""
    axis = _unit(_sub(verts[edge[1]], verts[edge[0]]))
    if axis is None:
        return False
    for f in pair:
        neighbors = set(face_e[f])
        for x in face_e[f]:
            if angles[x] <= 1:
                i, j = manifold[x]
                neighbors.update(face_e[j if i == f else i])
        for x in neighbors:
            if x != edge and 5 < angles[x] < 50 and (edge[0] in x or edge[1] in x):
                direction = _unit(_sub(verts[x[1]], verts[x[0]]))
                if direction is not None and abs(_dot(axis, direction)) < 0.75:
                    return True
    return False


def _open_post_rails(verts, hard, angles, dropped, max_width):
    """Recognize complete open square sleeves, not capped bars or partial strips."""
    if not max_width or not dropped or not hard:
        return set()
    connected = _UF(len(verts))
    all_edges = angles.keys() | dropped.keys()
    for a, b in all_edges:
        connected.union(a, b)

    components = {}
    for edge in all_edges:
        components.setdefault(connected.find(edge[0]), []).append(edge)

    smooth = set()
    for edges in components.values():
        vertices = {v for edge in edges for v in edge}
        if len(vertices) != 8:
            continue
        rims = {edge for edge in edges if dropped.get(edge) == "boundary"}
        rails = sorted(edge for edge in edges if 85 < angles.get(edge, 0) < 95)
        if (len(rims) != 8 or len(rails) != 4 or {v for edge in rails for v in edge} != vertices
                or not hard.issuperset(rails)
                or any(edge not in rims and edge not in rails and angles.get(edge, 180) > 1 for edge in edges)):
            continue

        def vector(edge):
            a, b = edge
            return _sub(verts[b], verts[a])

        widths = [_len(vector(edge)) for edge in rims]
        width = max(widths)
        if not 0 < width < max_width or min(widths) < 0.9 * width:
            continue
        axis = vector(rails[0])
        length = _len(axis)
        # A short stand is distinct from the much longer open uprights in the accepted cohort.
        if not 8 * width < length < 16 * width:
            continue
        mapping = {}
        for a, b in rails:
            d = vector((a, b))
            if _dot(axis, d) < 0:
                a, b, d = b, a, _mul(d, -1)
            if _len(_sub(d, axis)) > 0.05 * width:
                break
            mapping[a] = b
        if len(mapping) != 4:
            continue
        first_rim = {e for e in rims if all(v in mapping for v in e)}
        if (len(first_rim) == 4 and all(sum(v in e for e in first_rim) == 2 for v in mapping)
                and rims - first_rim == {edge_key(mapping[a], mapping[b]) for a, b in first_rim}
                and all(abs(_dot(axis, vector(e))) < 0.05 * width * length for e in first_rim)):
            smooth.update(rails)
    return smooth


def classify_member(verts, faces, params: MemberParams | None = None):
    """Hard edges by dihedral, section width and bend; preserve supported thick curves as well."""
    p = params or MemberParams()
    p.validate()
    validate_mesh(verts, faces)
    manifold, dropped, normals = topology(verts, faces)
    angle = {e: dihedral(normals, pr) for e, pr in manifold.items()}
    face_e = {}
    for e, (i, j) in manifold.items():
        face_e.setdefault(i, []).append(e)
        face_e.setdefault(j, []).append(e)
    hard, kinds = set(), {"smooth_angle": 0, "bent_member": 0, "thin": 0, "thick": 0}
    thick_candidates = set()
    for e, (i, j) in manifold.items():
        a = angle[e]
        if a <= p.smooth_below_deg + ANGLE_EPS:
            kinds["smooth_angle"] += 1
            continue
        w1, w2 = face_width(verts, faces[i], e), face_width(verts, faces[j], e)
        wmax, wmin = max(w1, w2), min(w1, w2)
        bend = max((angle[x] for f in (i, j) for x in face_e[f] if x != e and angle[x] < p.bend_ignore_deg),
                   default=0.0)
        if (wmax <= p.bent_width_m and wmax > 0 and wmin / wmax >= p.width_ratio_min
                and p.bend_min_deg < bend < p.bend_max_deg):
            kinds["bent_member"] += 1
            continue
        if wmax <= p.thin_width_m:
            kinds["thin"] += 1
            if a > p.thin_hard_deg + ANGLE_EPS:
                if (0 < wmax <= p.transverse_bent_width_m and wmin >= 0.7 * wmax
                        and _len(_sub(verts[e[1]], verts[e[0]])) > 2 * wmax
                        and _has_transverse_bend(verts, e, (i, j), face_e, manifold, angle)):
                    continue
                hard.add(e)
        else:
            kinds["thick"] += 1
            if a > p.hard_above_deg + ANGLE_EPS:
                hard.add(e)
                if a <= p.thick_curve_max_deg + ANGLE_EPS:
                    thick_candidates.add(e)
    if thick_candidates:
        chain_hard, _ = classify_rule(verts, faces, RuleParams(hard_above_deg=61.0))
        hard.difference_update(thick_candidates - chain_hard)
    hard.difference_update(_open_post_rails(verts, hard, angle, dropped, p.open_post_width_m))
    return hard, {"classified": len(manifold), "dropped": dropped, "kinds": kinds}


def classify_rule(verts, faces, params: RuleParams | None = None):
    """Crease-chain rule (see module docstring); returns (hard edge set, info)."""
    p = params or RuleParams()
    p.validate()
    validate_mesh(verts, faces)
    manifold, dropped, normals = topology(verts, faces)
    angle = {e: dihedral(normals, pr) for e, pr in manifold.items()}

    # near-planar patches
    uf = _UF(len(faces))
    for e, pr in manifold.items():
        if angle[e] <= p.coplanar_deg:
            uf.union(*pr)
    patch_n = {}
    for fi, f in enumerate(faces):
        n, area = face_normal(verts, f)
        if n is None:
            continue
        r = uf.find(fi)
        patch_n[r] = _add(patch_n.get(r, (0.0, 0.0, 0.0)), _mul(n, area))
    patch_n = {k: _unit(v) or (0.0, 0.0, 1.0) for k, v in patch_n.items()}

    hard, smooth = set(), set()
    creases = {}  # (pa, pb) -> non-coplanar edges up to hard_above (chains may pass through smooth ones)
    for e, (f0, f1) in manifold.items():
        a = angle[e]
        if a <= p.coplanar_deg:
            smooth.add(e)
        elif a > p.hard_above_deg + ANGLE_EPS:
            hard.add(e)
        else:
            pa, pb = uf.find(f0), uf.find(f1)
            creases.setdefault(edge_key(pa, pb), []).append(e)

    # crease geometry: mean angle, a point on the crease line, direction
    cinfo = {}
    for key, edges in creases.items():
        ref, direc, mid = None, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        for e in edges:
            d = _sub(verts[e[1]], verts[e[0]])
            if ref is None:
                ref = d
            direc = _add(direc, d if _dot(d, ref) >= 0 else _mul(d, -1))
            mid = _add(mid, _mul(_add(verts[e[0]], verts[e[1]]), 0.5))
        cinfo[key] = {"angle": sum(angle[e] for e in edges) / len(edges),
                      "mid": _mul(mid, 1.0 / len(edges)), "dir": _unit(direc)}

    by_patch = {}
    for key in creases:
        by_patch.setdefault(key[0], []).append(key)
        by_patch.setdefault(key[1], []).append(key)

    cos_axis = math.cos(math.radians(p.axis_tol_deg))
    nodes = []  # (patch, crease1, crease2, width, angle)
    for patch, ks in by_patch.items():
        n_p = patch_n[patch]
        for i in range(len(ks)):
            for j in range(i + 1, len(ks)):
                c1, c2 = ks[i], ks[j]
                a = c1[0] if c1[1] == patch else c1[1]
                b = c2[0] if c2[1] == patch else c2[1]
                if a == b:
                    continue
                if abs(cinfo[c1]["angle"] - cinfo[c2]["angle"]) > p.angle_tol_deg:
                    continue
                ax1, ax2 = _unit(_cross(patch_n[a], n_p)), _unit(_cross(n_p, patch_n[b]))
                if ax1 is None or ax2 is None or _dot(ax1, ax2) < cos_axis:
                    continue
                d = _sub(cinfo[c2]["mid"], cinfo[c1]["mid"])
                w = _len(_sub(d, _mul(ax1, _dot(d, ax1))))
                if w <= 1e-9:
                    continue
                nodes.append((patch, c1, c2, w, 0.5 * (cinfo[c1]["angle"] + cinfo[c2]["angle"])))

    nuf = _UF(len(nodes))
    by_crease = {}
    for i, nd in enumerate(nodes):
        by_crease.setdefault(nd[1], []).append(i)
        by_crease.setdefault(nd[2], []).append(i)
    for ids in by_crease.values():
        for x in range(len(ids)):
            for y in range(x + 1, len(ids)):
                n1, n2 = nodes[ids[x]], nodes[ids[y]]
                if n1[0] == n2[0]:
                    continue
                if max(n1[3], n2[3]) / min(n1[3], n2[3]) > p.width_ratio:
                    continue
                if abs(n1[4] - n2[4]) > p.angle_tol_deg:
                    continue
                nuf.union(ids[x], ids[y])
    comp = {}
    for i in range(len(nodes)):
        comp.setdefault(nuf.find(i), []).append(i)
    curve_creases = set()
    chains = []
    for ids in comp.values():
        if len(ids) >= p.min_segments:
            ks = {nodes[i][1] for i in ids} | {nodes[i][2] for i in ids}
            curve_creases |= ks
            chains.append(len(ids))
    for key, edges in creases.items():
        if key in curve_creases:
            smooth.update(edges)
            continue
        for e in edges:
            (smooth if angle[e] <= p.smooth_below_deg + ANGLE_EPS else hard).add(e)
    info = {"classified": len(manifold), "dropped": dropped, "creases": len(creases),
            "curve_creases": len(curve_creases), "chains": sorted(chains, reverse=True), "params": asdict(p)}
    return hard, info


# ---------------------------------------------------------------- smoothing groups
def smoothing_groups(faces, hard_edges, manifold):
    """Max/FBX smoothing-group bitmasks: faces joined by smooth edges share one bit; neighbours across a hard
    edge never share a bit. Returns (groups, unrepresentable hard edges inside one smooth region)."""
    uf = _UF(len(faces))
    for e, (f0, f1) in manifold.items():
        if e not in hard_edges:
            uf.union(f0, f1)
    adj = {}
    unrep = []
    for e in hard_edges:
        if e not in manifold:
            continue
        f0, f1 = manifold[e]
        r0, r1 = uf.find(f0), uf.find(f1)
        if r0 == r1:
            unrep.append(e)
            continue
        adj.setdefault(r0, set()).add(r1)
        adj.setdefault(r1, set()).add(r0)
    roots = sorted({uf.find(i) for i in range(len(faces))}, key=lambda r: -len(adj.get(r, ())))
    colour = {}
    for r in roots:
        used = {colour[o] for o in adj.get(r, ()) if o in colour}
        c = next((k for k in range(32) if k not in used), None)
        if c is None:
            raise ValueError("more than 32 smoothing groups needed around one region")
        colour[r] = c
    return [1 << colour[uf.find(i)] for i in range(len(faces))], sorted(unrep)


def close_hard_edges(faces, hard_edges, manifold):
    """Smoothing groups can only express hard edges that separate two smooth regions. Smooth every hard edge
    lying inside one region (repeat: merging regions can open more) and return (closed hard set, opened list)."""
    hard = {e for e in hard_edges if e in manifold}
    opened = []
    while True:
        uf = _UF(len(faces))
        for e, (f0, f1) in manifold.items():
            if e not in hard:
                uf.union(f0, f1)
        inner = [e for e in hard if uf.find(manifold[e][0]) == uf.find(manifold[e][1])]
        if not inner:
            return hard, sorted(opened)
        hard.difference_update(inner)
        opened.extend(inner)


def hard_edges_from_groups(groups, manifold):
    """Edges whose two faces share no smoothing bit (a face with group 0 is flat: all its edges hard)."""
    if any(not isinstance(g, int) or g < 0 for g in groups):
        raise ValueError("smoothing groups must be non-negative integers")
    return {e for e, (f0, f1) in manifold.items() if (groups[f0] & groups[f1]) == 0}


# ---------------------------------------------------------------- metric
def edge_metric(pred_hard, truth_hard, universe):
    """Hard-edge precision/recall/F1 and per-edge agreement over the classified edge universe."""
    universe = set(universe)
    if not universe:
        raise ValueError("empty edge universe: nothing to score")
    stray = (set(pred_hard) | set(truth_hard)) - universe
    if stray:
        raise ValueError(f"{len(stray)} hard edges outside the scored universe, e.g. {sorted(stray)[:3]}")
    pred, truth = set(pred_hard), set(truth_hard)
    tp, fp, fn = len(pred & truth), len(pred - truth), len(truth - pred)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"edges": len(universe), "tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall,
            "f1": f1, "agreement": 1 - (fp + fn) / len(universe)}
