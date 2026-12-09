"""Pattern: n/a | new-case: #2229 OKS NPM trail gates from the Sokolniki cold run.

Three fail-closed gates of `routes/npm-oks.md`:

* ``closure``   (step 3c, between 3i and 5): check that body openings are closed before NPM derivation.
  Openings are the facade boundary loops of the mesh (welded at 1 mm; T-junction edges split before cancellation; a chain through
  one vertex twice split) whose neighbouring faces lie outside the loop (a hole, not an island), plus any explicit
  ``--openings`` list. A non-planar loop is split at its dominant plane (a door notch in an open bottom edge
  becomes an opening). Open chains and unresolved non-planar or sloped apertures fail as unclassified.
  Closed components, non-manifold edges and open components with a capped Euler deficit are unsupported:
  the existence of an unrelated boundary loop does not rule out a tunnel.
  Rays along the facade normal probe the aperture at interior scanline cell centres (at most 50 mm pitch
  in each scanline band/span),
  plus the centre of each explicitly listed opening. A face hit within ``--max-depth`` metres on either side
  closes that point. The report lists failing openings and gap witnesses; this sampled check is not proof of
  closure below its resolution.
* ``id-scheme`` (Gate 1 -> step 5) [D452]: the project's accepted ID scheme (no fixed template: the builder
  proposes the scheme from the project's finishes and window types, Artem accepts it) against the delivered
  faces. Every face label maps to exactly one scheme ID; a scheme ID with no faces is ``missing``, a label that
  carries two or more scheme IDs is ``merged``; the reveal ID area per opening is compared with the opening count.
* ``zip``       (step 6): every map the FBX materials reference is in the ZIP (member or embedded in the FBX);
  a ZIP with no map at all fails; with ``--atlas`` the ZIP maps must be the stage-5 atlas maps byte for byte and
  that atlas record must be ``passed: true``.

Faces JSON = the cold-run fingerprint format: {"faces": [{"label": str, "v": [[x, y, z], ...],
"uv": [u, v]?}]}; write it with ``blender -b --factory-startup --python tools/qa/oks_trail_gates.py -- faces
IN.fbx|IN.zip OUT.json`` (Blender 4.4 headless).

    python tools/qa/oks_trail_gates.py closure FACES.json [--openings O.json] [--max-depth 1.0] --out NEW.json
    python tools/qa/oks_trail_gates.py id-scheme SCHEME.json FACES.json --map MAP.json --openings-count N
                                       [--atlas npm_atlas.json] --out NEW.json
    python tools/qa/oks_trail_gates.py zip PACKAGE.zip [--atlas npm_atlas.json] --out NEW.json
    python tools/qa/oks_trail_gates.py delivery-facts PACKAGE.zip --member EXACT_OKS.fbx --out NEW.json

Exit 0 pass, 1 fail, 2 bad input (nothing written). The output must be a new path that is not an input.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import posixpath
import shutil
import sys
import zipfile
from bisect import bisect_left, bisect_right
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WELD_M = 1e-3  # vertex weld for boundary edges
PLANE_TOL_M = 0.05  # loop points within this of the loop plane = a facade opening
VERTICAL_NZ = 0.3  # |n_z| below this = a facade (vertical) plane
MIN_OPENING_M2 = 0.05  # smaller boundary loops are seam slits: listed, not gated
MAX_DEPTH_M = 1.0  # a closing face must be within this of the opening plane (reveal depth)
PROBE_STEP_M = 0.05  # max spacing across and between interior scanlines
MIN_REVEAL_M2_PER_OPENING = 0.1  # 0.6 x 0.6 m opening (perimeter 2.4 m) x 0.05 m reveal depth ~ 0.12 m2
MAP_EXT = (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".exr", ".dds", ".bmp", ".psd")


class GateInputError(ValueError):
    """Bad, empty, partial or unsupported gate input; the CLI exits 2 and writes nothing."""


# ----------------------------------------------------------------------------- vector helpers


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _newell(poly):
    n = [0.0, 0.0, 0.0]
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    ln = math.sqrt(_dot(n, n))
    return ((n[0] / ln, n[1] / ln, n[2] / ln) if ln > 1e-12 else (0.0, 0.0, 0.0)), 0.5 * ln


def _faces(data) -> list[list[tuple]]:
    if not isinstance(data, dict) or not isinstance(data.get("faces"), list) or not data["faces"]:
        raise GateInputError("faces JSON has no faces")
    out = []
    for i, f in enumerate(data["faces"]):
        try:
            poly = [tuple(float(c) for c in v) for v in f["v"]]
        except (KeyError, TypeError, ValueError) as exc:
            raise GateInputError(f"face {i}: bad vertices ({exc})") from exc
        if len(poly) < 3 or any(len(v) != 3 or not all(math.isfinite(c) for c in v) for v in poly):
            raise GateInputError(f"face {i}: fewer than 3 vertices or a NaN/inf coordinate")
        out.append(poly)
    return out


# ----------------------------------------------------------------------------- openings (boundary loops)


def _key(v):
    return (round(v[0] / WELD_M), round(v[1] / WELD_M), round(v[2] / WELD_M))


def _split_pinches(chain: list, owners: list) -> list[tuple[list, list]]:
    """Split a walked boundary chain at every vertex it visits twice (figure-8 / corner-touching openings)."""
    out, sk, so, where = [], [], [], {}
    for k, o in zip(chain, owners):
        if k in where:
            pos = where[k]
            out.append((sk[pos:], so[pos:]))
            for kk in sk[pos:]:
                where.pop(kk, None)
            del sk[pos:], so[pos:]
        where[k] = len(sk)
        sk.append(k)
        so.append(o)
    out.append((sk, so))
    return [(ks, os_) for ks, os_ in out if len(ks) >= 3]


def _conform_boundary(bnd: list, pos: dict, join_subedges) -> list:
    """Node coincident lines at existing endpoints, then cancel opposed subedges one for one.

    A partly covered edge retains its uncovered subsegment and its original owner. Dropping only
    the shorter edge would leave an open chain at the T-junction instead of a residual hole. Cancelled
    subedges connect their owners, just like exact shared edges.
    """
    lines = {}
    remaining = {}
    for a, b, fi in bnd:
        pa, pb = pos[a], pos[b]
        d = _sub(pb, pa)
        ln = math.sqrt(_dot(d, d))
        if ln < 1e-12:
            continue
        d = tuple(x / ln for x in d)
        sgn = 1
        for x in d:
            if abs(x) > 1e-9:
                sgn = 1 if x > 0 else -1
                break
        u = tuple(sgn * x for x in d)
        s0, s1 = _dot(pa, u), _dot(pb, u)
        off = _sub(pa, tuple(s0 * x for x in u))
        k = (tuple(round(x * 1e4) for x in u), tuple(round(x / WELD_M) for x in off))
        lines.setdefault(k, (u, []))[1].append((a, b, fi))
    for u, segs in lines.values():
        endpoints = sorted((_dot(pos[k], u), k) for k in {k for a, b, _ in segs for k in (a, b)})
        offsets = [s for s, _ in endpoints]
        for a, b, fi in segs:
            s0, s1 = _dot(pos[a], u), _dot(pos[b], u)
            lo, hi = sorted((s0, s1))
            pa, delta = pos[a], _sub(pos[b], pos[a])
            length = math.sqrt(_dot(delta, delta))
            middle = [k for _, k in endpoints[bisect_right(offsets, lo + 1e-9):bisect_left(offsets, hi - 1e-9)]
                      if math.hypot(*_cross(_sub(pos[k], pa), delta)) <= WELD_M * length]
            chain = [a, *(middle if s0 < s1 else reversed(middle)), b]
            for start, end in zip(chain, chain[1:]):
                opposite = remaining.get((end, start))
                if opposite:
                    join_subedges(fi, opposite.pop(), start, end)
                else:
                    remaining.setdefault((start, end), []).append(fi)
    return [(a, b, fi) for (a, b), owners in remaining.items() for fi in owners]


def _boundary_topology(faces: list[list[tuple]]) -> tuple[list[dict], list[dict]]:
    """Walk residual boundary chains and identify components with insufficient boundary evidence."""
    use, pos = {}, {}
    parent, size = list(range(len(faces))), [1] * len(faces)
    edge_counts = [0] * len(faces)
    face_keys = []

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def connect(a, b):
        a, b = root(a), root(b)
        if a != b:
            if size[a] < size[b]:
                a, b = b, a
            parent[b] = a
            size[a] += size[b]

    def join_subedges(a, b, start, end):
        edge_counts[a] += 1  # count a matched pair once, after splitting T-junctions
        face_keys[a].extend((start, end))
        connect(a, b)

    for fi, poly in enumerate(faces):
        ks = [_key(v) for v in poly]
        face_keys.append(ks)
        for v, k in zip(poly, ks):
            pos.setdefault(k, v)
        for a, b in zip(ks, ks[1:] + ks[:1]):
            if a == b:
                continue
            use.setdefault((min(a, b), max(a, b)), []).append((a, b, fi))
    bnd, non_manifold = [], []
    for owners in use.values():
        if len(owners) == 1:
            bnd.append(owners[0])
        else:
            first = owners[0][2]
            edge_counts[first] += 1
            for _, _, fi in owners[1:]:
                connect(first, fi)
            if len(owners) > 2:
                non_manifold.append(first)
    bnd = _conform_boundary(bnd, pos, join_subedges)
    open_roots = {root(fi) for _, _, fi in bnd}
    non_manifold_roots = {root(fi) for fi in non_manifold}
    nxt, incoming = {}, {}
    for eid, (a, b, fi) in enumerate(bnd):
        edge_counts[fi] += 1
        face_keys[fi].extend((a, b))
        nxt.setdefault(a, []).append((eid, b, fi))
        incoming[b] = incoming.get(b, 0) + 1
    loops, seen, cap_counts = [], set(), {}
    # Walk sources first so an unresolved chain is not broken at arbitrary interior vertices.
    for start in sorted(nxt, key=lambda k: (incoming.get(k, 0) >= len(nxt[k]), k)):
        for step, b0, f0 in nxt[start]:
            if step in seen:
                continue
            chain, owners, cur = [start], [f0], b0
            seen.add(step)
            while cur != start:
                edge = next((edge for edge in nxt.get(cur, ()) if edge[0] not in seen), None)
                if edge is None:
                    break
                eid, b, fi = edge
                seen.add(eid)
                chain.append(cur)
                owners.append(fi)
                cur = b
            if cur == start:
                for ks, os_ in _split_pinches(chain, owners):
                    loops.append({"points": [pos[k] for k in ks], "faces": os_, "closed": True})
                    ri = root(os_[0])
                    if all(root(fi) == ri for fi in os_):
                        cap_counts[ri] = cap_counts.get(ri, 0) + 1
            else:
                loops.append({"points": [pos[k] for k in chain + [cur]], "faces": owners, "closed": False})

    # Capping every residual loop raises V-E+F by one per cap. A genus-zero shell reaches 2;
    # a handle remains a deficit even if an unrelated face was removed from the body. Count all
    # topological loops here, including horizontal rims, before geometric classification.
    vertices, edges = {}, {}
    for fi, ks in enumerate(face_keys):
        ri = root(fi)
        if ri in open_roots and ri not in non_manifold_roots:
            vertices.setdefault(ri, set()).update(ks)
            edges[ri] = edges.get(ri, 0) + edge_counts[fi]
    handle_roots = {ri for ri, vs in vertices.items() if len(vs) - edges[ri] + size[ri] + cap_counts.get(ri, 0) < 2}

    unsupported = {}
    for fi, poly in enumerate(faces):
        ri = root(fi)
        if ri in non_manifold_roots:
            reason = "non-manifold component: more than two face edges share a welded edge"
        elif ri not in open_roots:
            reason = "closed component: boundary-loop closure cannot assess tunnels"
        elif ri in handle_roots:
            reason = "open component with a topological handle or unresolved topology: cannot assess tunnels"
        else:
            continue
        rec = unsupported.setdefault(ri, {"reason": reason, "first_face": fi, "face_count": size[ri],
                                          "bounds": [list(poly[0]), list(poly[0])]})
        lo, hi = rec["bounds"]
        for k in range(3):
            lo[k] = min(lo[k], *(v[k] for v in poly))
            hi[k] = max(hi[k], *(v[k] for v in poly))
    return loops, list(unsupported.values())


def boundary_loops(faces: list[list[tuple]]) -> list[dict]:
    """Boundary chains with points, owners per edge and a closed flag."""
    return _boundary_topology(faces)[0]


def _basis(n):
    t = (-n[1], n[0], 0.0)
    ln = math.hypot(t[0], t[1]) or 1.0
    return (t[0] / ln, t[1] / ln, 0.0), (0.0, 0.0, 1.0)


def _sample_interval(a, b, step):
    count = max(1, math.ceil((b - a) / step)) if step is not None else 1
    for i in range(count):
        yield a + (b - a) * ((i + 0.5) / count)


def _interior_points(p2: list[tuple], step):
    """Interior cell centres: subdivide each band, then each even-odd span, to at most step metres."""
    zs = sorted({q[1] for q in p2})
    for za, zb in zip(zs, zs[1:]):
        if zb - za < 1e-6:
            continue
        for zm in _sample_interval(za, zb, step):
            xs = []
            for a, b in zip(p2, p2[1:] + p2[:1]):
                if (a[1] - zm) * (b[1] - zm) < 0:
                    xs.append(a[0] + (zm - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
            xs.sort()
            for x0, x1 in zip(xs[0::2], xs[1::2]):
                if x1 - x0 > 1e-6:
                    for x in _sample_interval(x0, x1, step):
                        yield x, zm


def _dominant_plane(pts: list[tuple]):
    """(normal, d, inlier mask) of the plane through the most loop points (candidate normals: every
    non-degenerate corner of the loop and the axes); None when no plane holds three points."""
    cands, best = {}, None
    for i in range(len(pts)):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
        n = _cross(_sub(b, a), _sub(c, b))
        ln = math.sqrt(_dot(n, n))
        if ln > 1e-9:
            n = tuple(x / ln for x in n)
            if n[0] < 0 or (n[0] == 0 and (n[1] < 0 or (n[1] == 0 and n[2] < 0))):
                n = (-n[0], -n[1], -n[2])
            cands.setdefault(tuple(round(x, 4) for x in n), n)
    for n in (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0):
        cands.setdefault(n, n)
    for n in cands.values():
        ds = sorted(_dot(p, n) for p in pts)
        j = 0
        for i in range(len(ds)):
            while ds[i] - ds[j] > PLANE_TOL_M:  # +-tol/2 window: two faces of a thin bar are two planes
                j += 1
            if best is None or i - j + 1 > best[0]:
                best = (i - j + 1, n, 0.5 * (ds[i] + ds[j]))
    if best is None or best[0] < 3:
        return None
    _, n, d = best
    return n, d, [abs(_dot(p, n) - d) <= 0.5 * PLANE_TOL_M + 1e-9 for p in pts]


def _decompose(pts: list[tuple], owners: list) -> list[tuple[list, list]] | None:
    """Split a non-planar loop at its dominant plane: the on-plane remainder and every off-plane run closed by
    the chord between its on-plane neighbours (a door notch in an open bottom edge). None = not decomposable.
    Chord edges have owner None."""
    dom = _dominant_plane(pts)
    if dom is None:
        return None
    on = dom[2]
    if all(on) or sum(on) < 2:
        return None
    k0 = on.index(True)
    order = [(k0 + i) % len(pts) for i in range(len(pts))]  # walk from an on-plane vertex
    parts, rest_p, rest_o, run = [], [], [], None
    for j, idx in enumerate(order + [k0]):
        if on[idx]:
            if run is not None:  # close the run: on-plane start -> off-plane run -> this on-plane vertex
                parts.append(([pts[r] for r in run] + [pts[idx]], [owners[r] for r in run] + [None]))
                rest_o[-1] = None  # the remainder crosses the run by the chord
                run = None
            if j == len(order):
                break
            rest_p.append(pts[idx])
            rest_o.append(owners[idx])
        elif run is None:
            run = [order[j - 1], idx]  # order[0] = k0 is on-plane, so j >= 1 here
        else:
            run.append(idx)
    if len(rest_p) >= 3:
        parts.append((rest_p, rest_o))
    return parts


def _classify(pts, owners, faces, out, depth=0, probe_step=None):
    """Route one boundary loop into out['openings' | 'slits' | 'unclassified'] or drop it (island, zero-area
    seam, horizontal roof or base outline)."""
    n, area = _newell(pts)
    if area < 1e-9:
        return
    c = tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))
    if max(abs(_dot(_sub(p, c), n)) for p in pts) > PLANE_TOL_M:
        parts = _decompose(pts, owners) if depth == 0 else None
        if parts is None:
            out["unclassified"].append({"centre": [round(x, 4) for x in c], "points": len(pts),
                                        "area_m2": round(area, 4), "reason": "non-planar boundary loop",
                                        "source": "boundary_loop"})
            return
        for pp, oo in parts:
            _classify(pp, oo, faces, out, depth + 1, probe_step)
        return
    if math.hypot(n[0], n[1]) <= 1e-12:
        return  # preserve the horizontal roof/base rim exemption, not a blanket exemption for slopes
    sloped = abs(n[2]) >= VERTICAL_NZ - 1e-12  # keep the cutoff conservative under roundoff
    # orient the loop normal like the facade faces around it (outward); reveal-only loops keep Newell's
    if sum(_dot(_newell(faces[fi])[0], n) for fi in owners if fi is not None) < -1e-6:
        n = (-n[0], -n[1], -n[2])
    t, z = _basis(n)
    if sloped:
        z = _cross(n, t)  # use the plane itself, not a foreshortened elevation of a steeply tilted loop
    p2 = [(_dot(p, t), _dot(p, z)) for p in pts]
    signed = 0.5 * sum(p2[i][0] * p2[(i + 1) % len(p2)][1] - p2[(i + 1) % len(p2)][0] * p2[i][1]
                       for i in range(len(p2)))
    inside = owned = 0
    for i, fi in enumerate(owners):
        if fi is None:
            continue
        owned += 1
        a, b = p2[i], p2[(i + 1) % len(p2)]
        inward = (-(b[1] - a[1]), b[0] - a[0]) if signed > 0 else (b[1] - a[1], -(b[0] - a[0]))
        fc = tuple(sum(v[k] for v in faces[fi]) / len(faces[fi]) for k in range(3))
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        d = (_dot(fc, t) - mid[0], _dot(fc, z) - mid[1])
        ln = math.hypot(*inward) or 1.0
        if (d[0] * inward[0] + d[1] * inward[1]) / ln > 1e-4:
            inside += 1
    if inside * 2 > owned:
        return  # island: the faces bounding this loop lie inside it
    if sloped:
        out["unclassified"].append({"centre": [round(x, 4) for x in c], "points": len(pts),
                                    "area_m2": round(area, 4), "reason": "sloped aperture boundary loop",
                                    "vertices": pts, "source": "boundary_loop"})
        return
    ts, zs = [q[0] for q in p2], [q[1] for q in p2]
    plane_d = _dot(n, c)
    # 2D (t, z) back onto the loop plane: P = t*T + z*Z + s*n with dot(P, n) = plane_d (T is normal to n)
    step = probe_step if area >= MIN_OPENING_M2 else None
    probes = [[pt * t[k] + pz * z[k] + (plane_d - pz * n[2]) * n[k] for k in range(3)]
              for pt, pz in _interior_points(p2, step)]
    rec = {"centre": [round(x, 4) for x in c], "normal": [round(x, 4) for x in n],
           "width_m": round(max(ts) - min(ts), 4), "height_m": round(max(zs) - min(zs), 4),
           "area_m2": round(area, 4), "plane_d": round(plane_d, 4),
           "source": "boundary_loop" if depth == 0 else "boundary_loop_notch",
           "rect_t": [round(min(ts), 4), round(max(ts), 4)], "rect_z": [round(min(zs), 4), round(max(zs), 4)],
           "probe_points": probes}
    (out["openings"] if area >= MIN_OPENING_M2 else out["slits"]).append(rec)


def facade_loops(faces: list[list[tuple]], *, probe_step=None) -> dict:
    """Classify mesh boundary loops and list unsupported components. A loop whose own faces lie inside
    it is an island (a loose patch), not an opening. A near-vertical aperture smaller than MIN_OPENING_M2
    is a seam slit. A non-planar loop is split at its dominant plane (a door notch in an open bottom edge
    becomes an opening); unresolved non-planar and sloped apertures are unclassified."""
    loops, unsupported = _boundary_topology(faces)
    out = {"openings": [], "slits": [], "unclassified": [], "unsupported_components": unsupported}
    for loop in loops:
        pts = loop["points"]
        if not loop["closed"]:
            centre = [round(sum(p[k] for p in pts) / len(pts), 4) for k in range(3)]
            out["unclassified"].append({"centre": centre, "points": len(pts), "vertices": pts,
                                        "reason": "open boundary chain", "source": "boundary_chain"})
        else:
            _classify(pts, loop["faces"], faces, out, probe_step=probe_step)
    return out


def facade_openings(faces: list[list[tuple]]) -> tuple[list[dict], list[dict]]:
    """(openings, slits): facade boundary loops that are holes (see facade_loops)."""
    r = facade_loops(faces)
    return r["openings"], r["slits"]


# ----------------------------------------------------------------------------- see-through probe


def _ray_tri(o, d, tri):
    """Moller-Trumbore: parameter t of the hit (any sign) or None."""
    e1, e2 = _sub(tri[1], tri[0]), _sub(tri[2], tri[0])
    p = _cross(d, e2)
    det = _dot(e1, p)
    if abs(det) < 1e-12:
        return None
    inv = 1.0 / det
    s = _sub(o, tri[0])
    u = _dot(s, p) * inv
    if u < -1e-9 or u > 1 + 1e-9:
        return None
    q = _cross(s, e1)
    v = _dot(d, q) * inv
    if v < -1e-9 or u + v > 1 + 1e-9:
        return None
    return _dot(e2, q) * inv


class _Grid:
    def __init__(self, faces, cell=1.0):
        self.cell, self.tris, self.grid = cell, [], {}
        for poly in faces:
            for i in range(1, len(poly) - 1):
                tri = (poly[0], poly[i], poly[i + 1])
                ti = len(self.tris)
                self.tris.append(tri)
                lo = [math.floor(min(v[k] for v in tri) / cell) for k in range(3)]
                hi = [math.floor(max(v[k] for v in tri) / cell) for k in range(3)]
                for x in range(lo[0], hi[0] + 1):
                    for y in range(lo[1], hi[1] + 1):
                        for zz in range(lo[2], hi[2] + 1):
                            self.grid.setdefault((x, y, zz), []).append(ti)

    def along(self, o, d, depth):
        ids, steps = set(), max(2, int(2 * depth / (self.cell / 10)) + 1)
        for i in range(steps + 1):
            s = -depth + 2 * depth * i / steps
            p = (o[0] + d[0] * s, o[1] + d[1] * s, o[2] + d[2] * s)
            ids.update(self.grid.get(tuple(math.floor(p[k] / self.cell) for k in range(3)), ()))
        return ids


def probe(grid: _Grid, centre, normal, depth: float):
    """Nearest |t| of a face crossing the opening axis within DEPTH of the opening plane, else None."""
    best = None
    for ti in grid.along(centre, normal, depth):
        t = _ray_tri(centre, normal, grid.tris[ti])
        if t is not None and abs(t) <= depth and (best is None or abs(t) < best):
            best = abs(t)
    return best


def closure_gate(fp: dict, openings: list[dict] | None = None, max_depth: float = MAX_DEPTH_M) -> dict:
    """Fail on see-through openings or when boundary-loop closure coverage is unsupported."""
    if not (isinstance(max_depth, (int, float)) and math.isfinite(max_depth) and max_depth > 0):
        raise GateInputError(f"max_depth must be a finite number > 0, got {max_depth!r}")
    faces = _faces(fp)
    loops = facade_loops(faces, probe_step=PROBE_STEP_M)
    found, slits, unclassified = loops["openings"], loops["slits"], loops["unclassified"]
    unsupported = loops["unsupported_components"]
    listed = []
    if openings is not None:
        if not isinstance(openings, list) or not openings:
            raise GateInputError("openings list is empty")
        for i, o in enumerate(openings):
            try:
                c = tuple(float(x) for x in o["centre"])
                n = tuple(float(x) for x in o["normal"])
            except (KeyError, TypeError, ValueError) as exc:
                raise GateInputError(f"opening {o.get('id', i) if isinstance(o, dict) else i}: {exc}") from exc
            ln = math.sqrt(_dot(n, n))
            if len(c) != 3 or len(n) != 3 or not all(map(math.isfinite, c + n)) or ln < 1e-9:
                raise GateInputError(f"opening {o.get('id', i)}: centre/normal not 3 finite numbers")
            listed.append({"id": o.get("id", i), "centre": list(c), "normal": [x / ln for x in n],
                           "source": "listed", "probe_points": [list(c)]})
    grid = _Grid(faces)
    through, closed = [], 0
    for o in found + listed:
        pts = o.get("probe_points") or []
        if not pts:  # no provably interior point: it cannot be shown closed
            through.append(dict(o, see_through_at=[], reason="no interior probe point"))
            continue
        open_at = [p for p in pts if probe(grid, p, o["normal"], max_depth) is None]
        if open_at:
            through.append(dict(o, see_through_at=open_at))
        else:
            closed += 1
    return {"gate": "closure", "status": "fail" if through or unclassified or unsupported else "pass",
            "openings": len(found) + len(listed), "from_boundary_loops": len(found), "listed": len(listed),
            "closed": closed, "through_holes": through, "unclassified_loops": unclassified,
            "unsupported_components": unsupported,
            "slits_not_gated": len(slits),
            "limits": {"max_depth_m": max_depth, "min_opening_m2": MIN_OPENING_M2, "weld_m": WELD_M,
                       "plane_tol_m": PLANE_TOL_M, "probe_step_m": PROBE_STEP_M}}


# ----------------------------------------------------------------------------- per-project ID scheme [D452]


def _scheme_ids(scheme) -> dict:
    if not isinstance(scheme, dict) or not isinstance(scheme.get("ids"), list) or not scheme["ids"]:
        raise GateInputError("ID scheme has no 'ids' list")
    acc = scheme.get("accepted")
    if not isinstance(acc, dict) or not str(acc.get("by") or "").strip() or not str(acc.get("ref") or "").strip():
        raise GateInputError("ID scheme is not accepted: 'accepted' needs 'by' and 'ref' (Gate 1) [D452]")
    ids = {}
    for row in scheme["ids"]:
        if not isinstance(row, dict) or isinstance(row.get("id"), bool) or not isinstance(row.get("id"), int):
            raise GateInputError(f"scheme row without an integer id: {row!r}")
        if row["id"] in ids:
            raise GateInputError(f"scheme id {row['id']} listed twice")
        if not str(row.get("finish") or "").strip():
            raise GateInputError(f"scheme id {row['id']} has no finish")
        ids[row["id"]] = row
    return ids


def face_labels(fp: dict, atlas: dict | None) -> list[str]:
    """Material name, or the atlas region holding the face's UV centroid (single-material NPM)."""
    regions = (atlas or {}).get("finishes") or {}
    out = []
    for i, f in enumerate(fp["faces"]):
        label = str(f.get("label", ""))
        if regions and f.get("uv") is not None:
            u, v = f["uv"]
            hit = [n for n, r in regions.items()
                   if r["u0"] - 1e-6 <= u <= r["u0"] + r["size"] + 1e-6 and r["v0"] - 1e-6 <= v <= r["v0"] + r["size"] + 1e-6]
            label = hit[0] if hit else f"UV_OUTSIDE:{label}"
        out.append(label)
    return out


def id_scheme_gate(scheme: dict, fp: dict, id_map: dict, openings_count: int, atlas: dict | None = None,
                   min_reveal: float = MIN_REVEAL_M2_PER_OPENING) -> dict:
    """Delivered faces against the ACCEPTED project scheme: missing / merged IDs and reveal area per opening."""
    ids = _scheme_ids(scheme)
    faces = _faces(fp)
    if not isinstance(id_map, dict) or not id_map:
        raise GateInputError("label -> scheme ID map is empty")
    if isinstance(openings_count, bool) or not isinstance(openings_count, int) or openings_count < 0:
        raise GateInputError(f"openings_count must be an integer >= 0, got {openings_count!r}")
    labels = face_labels(fp, atlas)
    norm = {}
    for label, v in id_map.items():
        vals = v if isinstance(v, list) else [v]
        if not vals or any(isinstance(x, bool) or not isinstance(x, int) for x in vals):
            raise GateInputError(f"map entry {label!r}: scheme IDs must be integers, got {v!r}")
        unknown = [x for x in vals if x not in ids]
        if unknown:
            raise GateInputError(f"map entry {label!r}: ID(s) {unknown} not in the accepted scheme")
        norm[label] = sorted(set(vals))
    unmapped = sorted({lb for lb in labels if lb not in norm})
    if unmapped:
        raise GateInputError(f"face label(s) with no scheme ID: {unmapped[:20]}")
    area = {i: 0.0 for i in ids}
    label_area = {}
    for poly, label in zip(faces, labels):
        a = _newell(poly)[1]
        label_area[label] = label_area.get(label, 0.0) + a
        if len(norm[label]) == 1:
            area[norm[label][0]] += a
    merged = [{"label": lb, "ids": v, "area_m2": round(label_area.get(lb, 0.0), 3)}
              for lb, v in sorted(norm.items()) if len(v) > 1 and label_area.get(lb, 0.0) > 0]
    merged_ids = {i for m in merged for i in m["ids"]}
    missing = sorted(i for i, a in area.items() if a <= 0 and i not in merged_ids)
    reveal_ids = sorted(i for i, r in ids.items() if r.get("kind") == "reveal")
    checks = [
        {"check": "scheme_ids_present", "status": "fail" if missing else "pass", "value": missing,
         "limit": "every accepted scheme ID has faces of its own"},
        {"check": "scheme_ids_not_merged", "status": "fail" if merged else "pass", "value": merged,
         "limit": "one scheme ID per label (atlas cell / material)"},
    ]
    if openings_count == 0:
        checks.append({"check": "reveal_area_per_opening", "status": "pass", "value": "no openings",
                       "limit": "n/a"})
    elif not reveal_ids:
        checks.append({"check": "reveal_area_per_opening", "status": "fail",
                       "value": "accepted scheme has no reveal ID; reveal loss is not measurable",
                       "limit": "reveals as their own ID (orchestrator default) [D452]"})
    else:
        ra = sum(area[i] for i in reveal_ids)
        per = ra / openings_count
        checks.append({"check": "reveal_area_per_opening", "status": "pass" if per >= min_reveal else "fail",
                       "value": {"reveal_ids": reveal_ids, "reveal_area_m2": round(ra, 3),
                                 "openings": openings_count, "per_opening_m2": round(per, 4)},
                       "limit": f">= {min_reveal} m2 per opening"})
    fails = [c for c in checks if c["status"] != "pass"]
    return {"gate": "id_scheme", "status": "fail" if fails else "pass",
            "first_failing": fails[0]["check"] if fails else None, "checks": checks,
            "scheme_ids": len(ids), "area_m2": {str(i): round(a, 3) for i, a in area.items()}}


# ----------------------------------------------------------------------------- ZIP completeness


def _fbxmaps():
    spec = importlib.util.spec_from_file_location("agr_tools_fbxmaps_core",
                                                  ROOT / "adapters/max/agr_tools/fbxmaps_core.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def zip_gate(zip_path, atlas: dict | None = None, *, member: str | None = None) -> dict:
    """Every map an FBX in the ZIP references is in the ZIP (member or embedded); no maps at all fails."""
    core = _fbxmaps()
    try:
        zf = zipfile.ZipFile(zip_path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise GateInputError(f"not a readable ZIP: {zip_path} ({exc})") from exc
    with zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        fbx = [n for n in names if n.lower().endswith(".fbx") and (member is None or n == member)]
        if not fbx:
            raise GateInputError(f"ZIP has no FBX member: {zip_path}")
        members = {posixpath.basename(n).lower(): n for n in names if n.lower().endswith(MAP_EXT)}
        refs, embedded, content = [], {}, {}
        for n in fbx:
            data = zf.read(n)
            try:
                doc = core.read_material_maps(data)
            except (ValueError, IndexError, KeyError) as exc:
                raise GateInputError(f"{n}: unreadable FBX ({exc})") from exc
            if member is not None and doc["conflicts"]:
                raise GateInputError(f"{n}: {'; '.join(doc['conflicts'])}")
            for mat, rows in doc["materials"].items():
                for r in rows:
                    refs.append({"fbx": n, "material": mat, "channel": r["channel"], "file": r["file"]})
            embedded.update(doc["embedded"])
        for k, n in members.items():
            content[k] = hashlib.sha256(zf.read(n)).hexdigest()
    missing = sorted({(r["file"] or "<empty>") for r in refs
                      if not r["file"] or (r["file"].lower() not in members and r["file"].lower() not in embedded)})
    checks = [{"check": "maps_referenced_present", "status": "fail" if missing else "pass", "value": missing,
               "limit": "every referenced map is a ZIP member or embedded in the FBX"},
              {"check": "maps_exist", "status": "pass" if (members or embedded) and refs else "fail",
               "value": {"members": sorted(members), "embedded": sorted(embedded), "references": len(refs)},
               "limit": "an NPM package carries its atlas maps (an FBX-only ZIP fails)"}]
    if atlas is not None:
        maps = atlas.get("maps") if isinstance(atlas, dict) else None
        if not isinstance(maps, dict) or not maps:
            raise GateInputError("atlas record has no 'maps'")
        bad = []
        for role, m in sorted(maps.items()):
            f = str(m.get("file") or "").lower()
            if f in members:
                if content[f] != m.get("sha256"):
                    bad.append(f"{m.get('file')}: ZIP member differs from the atlas")
            elif f not in embedded:
                bad.append(f"{m.get('file')}: atlas map ({role}) not in the ZIP")
        checks.append({"check": "atlas_maps_in_zip", "status": "fail" if bad else "pass", "value": bad,
                       "limit": "the stage-5 atlas maps are the packaged maps"})
        checks.append({"check": "atlas_passed", "status": "pass" if atlas.get("passed") is True else "fail",
                       "value": {"status": atlas.get("status"), "passed": atlas.get("passed")},
                       "limit": "the packaged atlas record is passed: true"})
    fails = [c for c in checks if c["status"] != "pass"]
    return {"gate": "zip", "status": "fail" if fails else "pass", "first_failing": fails[0]["check"] if fails else None,
            "checks": checks, "zip": str(zip_path)}


# ----------------------------------------------------------------------------- Blender faces dump


def blender_faces(src: str, out: str):  # pragma: no cover - runs inside Blender
    import tempfile

    _require_new_output(out, [src])
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = src
    if src.lower().endswith(".zip"):
        with zipfile.ZipFile(src) as z:
            member = next(n for n in z.namelist() if n.lower().endswith(".fbx"))
            path = z.extract(member, tempfile.mkdtemp())
    if bpy.ops.import_scene.fbx(filepath=path, use_image_search=False) != {"FINISHED"}:
        raise GateInputError(f"FBX import did not finish: {src}")
    faces = []
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        m, mw, uv = o.data, o.matrix_world, o.data.uv_layers.active
        mats = [s.material.name if s.material else "-" for s in o.material_slots]
        verts = [tuple(round(c, 5) for c in (mw @ v.co)) for v in m.vertices]
        for p in m.polygons:
            rec = {"label": mats[p.material_index] if p.material_index < len(mats) else "-",
                   "v": [verts[i] for i in p.vertices]}
            if uv is not None:
                pts = [uv.data[li].uv for li in p.loop_indices]
                rec["uv"] = [round(sum(q[0] for q in pts) / len(pts), 6), round(sum(q[1] for q in pts) / len(pts), 6)]
            faces.append(rec)
    _write_new_json(out, {"source": src, "faces": faces}, separators=(",", ":"))
    print(f"faces {src}: {len(faces)}")


# ----------------------------------------------------------------------------- CLI


def _same(a, b) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _require_new_output(out, inputs):
    if os.path.lexists(out) or any(_same(out, p) for p in inputs):
        raise GateInputError(f"output {out} exists or is an input")


def _write_new_json(out, data, **options):
    text = json.dumps(data, **options)
    try:
        # The output may have become a hardlink to an input since preflight.
        with Path(out).open("x", encoding="utf-8") as stream:
            stream.write(text)
    except OSError as exc:
        raise GateInputError(f"cannot write new output {out}: {exc}") from exc


def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GateInputError(f"{p}: {exc}") from exc


def _sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _finite_json(data):
    def number(token):
        value = float(token)
        if not math.isfinite(value):
            raise GateInputError(f"non-finite JSON number: {token}")
        return value

    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise GateInputError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(data.decode("utf-8"), parse_float=number, parse_constant=number,
                      object_pairs_hook=object_pairs)


def _stage_delivery_member(package, member, output):
    """No archive path becomes a filesystem path. Do not guess an OKS from ZIP order."""
    stem = member.lower().removesuffix(".fbx")
    if not member.lower().endswith(".fbx") or stem.endswith(("_ground", "_light")):
        raise GateInputError(f"expected an OKS FBX member, got {member!r}")
    with zipfile.ZipFile(package) as archive:
        names = set()
        for info in archive.infolist():
            name = info.filename
            if (name != info.orig_filename or not name or any(c in name for c in "/\\:")
                    or name.rstrip(" .") != name or name.casefold() in names):
                raise GateInputError(f"non-flat or ambiguous ZIP member: {info.orig_filename!r}")
            names.add(name.casefold())
        if member not in archive.namelist():
            raise GateInputError(f"missing exact ZIP member: {member!r}")
        with archive.open(member) as stream, output.open("xb") as staged:
            header = stream.read(23)
            if header != b"Kaydara FBX Binary  \x00\x1a\x00":
                raise GateInputError(f"empty or unsupported binary FBX: {member!r}")
            staged.write(header)
            shutil.copyfileobj(stream, staged)


def _measure_delivery(args, staged_zip, fbx, digest, work, records, reasons):
    from dt_ai.core.blender_runner import BlenderRunError, run_blender
    from dt_ai.ops import xview_gate

    def answer(ok, **detail):
        return {"answer": "yes" if ok is True else "no" if ok is False else "unknown", **detail}

    facts = {}
    fp = None
    try:
        faces_path = work / "faces.json"
        fp = run_blender(Path(__file__).resolve(), ["faces", fbx, faces_path], executable=args.blender,
                         output_json=faces_path, log_path=work / "faces.log")
        facts["readback_ok"] = answer(True, faces=len(_faces(fp)))
    except (BlenderRunError, GateInputError) as exc:
        facts["readback_ok"] = answer(False, reason=str(exc))
        fp = None
    if fp is None:
        facts["openings_closed"] = answer(None, reason="no valid face readback")
    else:
        listed_error = reasons.get("openings") if args.openings else None
        try:
            closure = closure_gate(fp, records.get("openings"))
        except GateInputError as exc:
            # Missing listed coverage cannot mask an independently detected through-hole.
            listed_error = str(exc)
            closure = closure_gate(fp)
        holes = closure["through_holes"]
        closed = closure["status"] == "pass"
        facts["openings_closed"] = answer(
            None if closed and listed_error else closed, openings=closure["openings"], closed=closure["closed"],
            through_holes=len(holes), unclassified=len(closure["unclassified_loops"]),
            unsupported_components=closure["unsupported_components"],
            slits_not_gated=closure["slits_not_gated"], limits=closure["limits"],
            example=next((h["see_through_at"][0] for h in holes if h["see_through_at"]), None),
            listed_openings_error=listed_error)

    atlas = records.get("atlas")
    try:
        if atlas is not None and (not isinstance(atlas, dict) or type(atlas.get("passed")) is not bool):
            raise GateInputError("atlas record needs a boolean passed field")
        checks = {c["check"]: c for c in zip_gate(staged_zip, atlas, member=args.member)["checks"]}
        for key in ("maps_exist", "maps_referenced_present", "atlas_maps_in_zip", "atlas_passed"):
            row = checks.get(key)
            facts[key] = (answer(row["status"] == "pass", value=row["value"]) if row else
                          answer(None, reason=reasons["atlas"]))
    except (ValueError, TypeError, AttributeError, OSError, zipfile.BadZipFile, RuntimeError) as exc:
        for key in ("maps_exist", "maps_referenced_present", "atlas_maps_in_zip", "atlas_passed"):
            facts[key] = answer(None, reason=str(exc))

    scheme = records.get("scheme")
    facts["accepted_id_scheme_present"] = answer(None, reason=reasons.get("scheme", "no accepted scheme"))
    if scheme is not None:
        try:
            facts["accepted_id_scheme_present"] = answer(True, ids=len(_scheme_ids(scheme)))
        except GateInputError as exc:
            facts["accepted_id_scheme_present"] = answer(False, reason=str(exc))
    prerequisites = [reasons[k] for k in ("map", "atlas") if k in reasons and (k == "map" or args.atlas)]
    if fp is None or not isinstance(scheme, dict) or args.openings_count is None:
        prerequisites.append("requires valid face readback, accepted scheme and --openings-count")
        facts["id_scheme_matches"] = answer(None, reason="; ".join(prerequisites))
    elif prerequisites or facts["accepted_id_scheme_present"]["answer"] != "yes":
        facts["id_scheme_matches"] = answer(None, reason="; ".join(prerequisites) or "scheme not accepted")
    else:
        try:
            ids = id_scheme_gate(scheme, fp, records["map"], args.openings_count, atlas)
            facts["id_scheme_matches"] = answer(ids["status"] == "pass", checks=ids["checks"])
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            facts["id_scheme_matches"] = answer(None, reason=str(exc))

    try:
        xv = xview_gate.run(fbx, work / "xview.json", profile="NPM", blender=args.blender, timeout=900)
        totals = xv["totals"]
        counts = [totals[k] for k in ("vertex_pairs", "face_pairs", "bowtie_vertices", "parts_without_faces")]
        if (xv["input"]["sha256"] != digest or not isinstance(xv["parts"], list) or not xv["parts"]
                or any(type(n) is not int or n < 0 for n in counts) or xv["passed"] is not (not any(counts))):
            raise GateInputError("partial, stale or contradictory xView evidence")
        facts["xview_clean"] = answer(xv["passed"], totals=totals)
    except (BlenderRunError, ValueError, KeyError, TypeError, OSError) as exc:
        facts["xview_clean"] = answer(None, reason=str(exc))
    return facts


def delivery_facts(args):
    """Observe the exact selected NPM OKS ZIP member; never declare delivery accepted."""
    from dt_ai.core.blender_runner import temporary_workspace

    package = Path(args.package).absolute()
    records, identities, reasons = {}, {}, {}
    seen = [package]
    for key in ("openings", "scheme", "map", "atlas"):
        name = getattr(args, key)
        if name is None:
            reasons[key] = f"no --{key} input"
            continue
        path = Path(name).absolute()
        if any(_same(path, p) for p in seen):
            raise GateInputError(f"duplicate input for --{key}: {path}")
        seen.append(path)
        data = path.read_bytes()
        identities[key] = {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}
        try:
            records[key] = _finite_json(data)
            if records[key] is None:
                del records[key]
                raise GateInputError("null input")
        except ValueError as exc:
            reasons[key] = f"{path}: {exc}"
    with temporary_workspace("oks-delivery-", directory=Path(args.out).absolute().parent) as directory:
        work = Path(directory)
        staged_zip, fbx = work / "package.zip", work / "delivery.fbx"
        shutil.copyfile(package, staged_zip)
        package_digest = _sha256_file(staged_zip)
        _stage_delivery_member(staged_zip, args.member, fbx)
        digest = _sha256_file(fbx)
        facts = _measure_delivery(args, staged_zip, fbx, digest, work, records, reasons)
        snapshots = {str(package): package_digest, str(staged_zip): package_digest, str(fbx): digest}
        snapshots.update((row["path"], row["sha256"]) for row in identities.values())
        for path, expected in snapshots.items():
            if _sha256_file(path) != expected:
                raise GateInputError(f"input changed during readback: {path}")
    status = "pass" if all(f["answer"] == "yes" for f in facts.values()) else "fail"
    return {"gate": "delivery-facts", "schema_version": 1, "status": status,
            "package": str(package), "package_sha256": package_digest, "member": args.member,
            "fbx_sha256": digest, "facts": facts, "inputs": identities}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    if argv and argv[0] == "faces":
        try:
            if len(argv) != 3:
                raise GateInputError("usage: faces IN.fbx|IN.zip NEW.json")
            blender_faces(argv[1], argv[2])
        except GateInputError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        return 0
    ap = argparse.ArgumentParser(prog="oks_trail_gates", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("closure")
    c.add_argument("faces")
    c.add_argument("--openings")
    c.add_argument("--max-depth", type=float, default=MAX_DEPTH_M)
    c.add_argument("--out", required=True)
    s = sub.add_parser("id-scheme")
    s.add_argument("scheme")
    s.add_argument("faces")
    s.add_argument("--map", required=True)
    s.add_argument("--openings-count", type=int, required=True)
    s.add_argument("--atlas")
    s.add_argument("--out", required=True)
    z = sub.add_parser("zip")
    z.add_argument("package")
    z.add_argument("--atlas")
    z.add_argument("--out", required=True)
    d = sub.add_parser("delivery-facts")
    d.add_argument("package")
    d.add_argument("--member", required=True)
    for key in ("atlas", "scheme", "map", "openings", "blender"):
        d.add_argument(f"--{key}")
    d.add_argument("--openings-count", type=int)
    d.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    inputs = [p for p in (getattr(a, k, None) for k in ("faces", "openings", "scheme", "map", "atlas", "package")) if p]
    try:
        _require_new_output(a.out, inputs)
        if a.cmd == "closure":
            res = closure_gate(_read_json(a.faces), _read_json(a.openings) if a.openings else None, a.max_depth)
        elif a.cmd == "id-scheme":
            res = id_scheme_gate(_read_json(a.scheme), _read_json(a.faces), _read_json(a.map), a.openings_count,
                                 _read_json(a.atlas) if a.atlas else None)
        elif a.cmd == "zip":
            res = zip_gate(a.package, _read_json(a.atlas) if a.atlas else None)
        else:
            _require_new_output(a.out, [a.blender] if a.blender else [])
            res = delivery_facts(a)
        _write_new_json(a.out, res, indent=1, ensure_ascii=False, allow_nan=False)
    except (ValueError, OSError, zipfile.BadZipFile, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"{res['gate']}: {res['status']}")
    return 0 if res["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
