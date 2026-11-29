"""Wall-plane seating of axis-aligned Main UCX boxes [D441] (#2115).

Pattern: new-case: shrink-only post-pass that moves exposed box faces onto the main wall / roof plane, letting
model protrusions stand out of the collision within R12 / R13 (Codex K11 / K12, Alina's skill), numpy only.

Input: boxes `lo`, `hi` (K, 3) in the facade frame (before the gap shrink), coverage points `pts` (N, 3) in the
same frame (surface samples and mesh vertices) and the model bottom `ground_z`.

Per box, per exposed face (+x, -x, +y, -y, top; a bottom is never moved, a face in contact with another box -
another box's opposite face within 2 cm and overlapping it - is never moved): the face's depth map (front-most
coverage point per 0.1 m column, as seen from outside the face) gives candidate planes in 2 cm bins. The main plane
is the bin with the most columns; the face moves onto it when it holds more columns than the current face plane
and the move keeps every nearby coverage point p within its limit: m2u_new(p) <= max(lim(p) - margin, m2u_old(p))
(m2u = distance to the nearest box: this one or a neighbour), lim = 0.3 m below `ground_z` + 6 m (R12 pedestrian proxy, #2042 / #2053) and 1 m above
(R13) [D134]. Otherwise the next most frequent plane is tried (at most `tries`), else the face stays.

Guarantees (tests/test_ucx_wall_plane_2115.py): boxes only shrink (no new overlap, gap or blocked passage), every
box keeps `min_side`, and for every coverage point with model -> UCX distance <= 1 m before seating that distance
grows only up to its limit (a point farther than 1 m from every box already fails R13 and is not followed).
"""
from __future__ import annotations

import numpy as np

PED_H_M = 6.0  # R12 proxy: pedestrian zone = up to 6 m above the model bottom (#2042 / #2053 measurement)
PED_TOL_M = 0.30  # R12 [D134]
TOL_M = 1.0  # R13 [D134]
MARGIN_M = 0.01  # >= the later gap/2 shrink (sqrt(3) * 2 mm) plus float32 read-back
BIN_M = 0.02  # candidate plane bin
COL_M = 0.1  # depth-map column
CONTACT_M = 0.02  # ucx_audit contact rule: another piece within 2 cm
GRID_M = 1.0  # point bucket for the per-box neighbourhood lookup (#2115 case 10)
FACES = ((0, 1), (0, -1), (1, 1), (1, -1), (2, 1))  # (axis, outward sign); bottoms stay


def limit_m(z, ground_z: float) -> np.ndarray:
    """R12 / R13 model -> UCX limit per point: 0.3 m in the pedestrian proxy zone, else 1 m."""
    return np.where(np.asarray(z, float) < float(ground_z) + PED_H_M, PED_TOL_M, TOL_M)


def box_distance(p: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    """Exact distance of points (N, 3) to one box (0 inside)."""
    d = np.maximum(np.maximum(lo - p, 0.0), p - hi)
    return np.sqrt((d * d).sum(axis=1))


def _contacts(lo: np.ndarray, hi: np.ndarray, contact: float) -> np.ndarray:
    """(K, len(FACES)) True where another box's opposite face is within `contact` and overlaps this face."""
    k = len(lo)
    out = np.zeros((k, len(FACES)), bool)
    for f, (a, s) in enumerate(FACES):
        u, w = [x for x in range(3) if x != a]
        face = hi[:, a] if s > 0 else lo[:, a]
        other = lo[:, a] if s > 0 else hi[:, a]
        for i in range(k):
            near = np.abs(other - face[i]) <= contact
            near[i] = False
            if not near.any():
                continue
            ov_u = np.minimum(hi[near, u], hi[i, u]) - np.maximum(lo[near, u], lo[i, u])
            ov_w = np.minimum(hi[near, w], hi[i, w]) - np.maximum(lo[near, w], lo[i, w])
            out[i, f] = bool(((ov_u > 0) & (ov_w > 0)).any())
    return out


class _Grid:
    """Points bucketed in `cell` m cubes, sorted by bucket: `near(lo, hi)` gives the indices inside [lo, hi]."""

    def __init__(self, pts: np.ndarray, cell: float):
        self.cell = float(cell)
        self.org = pts.min(axis=0)
        ijk = np.floor((pts - self.org) / self.cell).astype(np.int64)
        self.n = ijk.max(axis=0) + 1
        key = (ijk[:, 0] * self.n[1] + ijk[:, 1]) * self.n[2] + ijk[:, 2]
        del ijk
        order = np.argsort(key, kind="stable")
        self.key, self.pts = key[order], pts[order]

    def near(self, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
        a = np.clip(np.floor((lo - self.org) / self.cell).astype(np.int64), 0, self.n - 1)
        b = np.clip(np.floor((hi - self.org) / self.cell).astype(np.int64), 0, self.n - 1)
        ii, jj = np.meshgrid(np.arange(a[0], b[0] + 1), np.arange(a[1], b[1] + 1), indexing="ij")
        col = (ii.ravel() * self.n[1] + jj.ravel()) * self.n[2]
        s = np.searchsorted(self.key, col + a[2], side="left")
        e = np.searchsorted(self.key, col + b[2], side="right")
        if not (e > s).any():
            return np.zeros(0, np.int64)
        idx = np.concatenate([np.arange(x, y) for x, y in zip(s, e) if y > x])
        p = self.pts[idx]
        return idx[np.all((p >= lo) & (p <= hi), axis=1)]


def _keeps(p, pl, old, new, lo, hi, nb, lo_i, hi_i) -> bool:
    """True when every point keeps min(new, other) <= max(pl, min(d_i, other)), other = nearest neighbour box.

    `old` = max(pl, d_i): a point with new <= old always keeps it, so neighbour distances are computed only for the
    rest (#2115: the all-points neighbour loop made case 10 take 19 min).
    """
    bad = new > old + 1e-9
    if not bad.any():
        return True
    q, dn = p[bad], new[bad]
    di = box_distance(q, lo_i, hi_i)
    other = np.full(len(q), np.inf)
    for j in nb:
        other = np.minimum(other, box_distance(q, lo[j], hi[j]))
    return bool((np.minimum(dn, other) <= np.maximum(pl[bad], np.minimum(di, other)) + 1e-9).all())


def _check(lo, hi, pts, ground_z):
    lo, hi, pts = (np.array(x, float) for x in (lo, hi, pts))
    if lo.ndim != 2 or lo.shape[1:] != (3,) or hi.shape != lo.shape or not len(lo):
        raise ValueError("seat_boxes: lo / hi must be equal non-empty (K, 3) arrays")
    if pts.ndim != 2 or pts.shape[1:] != (3,) or not len(pts):
        raise ValueError("seat_boxes: no coverage points: an empty model is not seated")
    if not (np.isfinite(lo).all() and np.isfinite(hi).all() and np.isfinite(pts).all()):
        raise ValueError("seat_boxes: non-finite box or point coordinate")
    if not np.isfinite(float(ground_z)):
        raise ValueError("seat_boxes: non-finite ground_z")
    if (hi <= lo).any():
        raise ValueError("seat_boxes: a box with lo >= hi")
    return lo, hi, pts


def seat_boxes(lo, hi, pts, *, ground_z: float, margin: float = MARGIN_M, min_side: float = 0.05,
               contact: float = CONTACT_M, tries: int = 4) -> tuple[np.ndarray, np.ndarray, dict]:
    """Seated copies of `lo`, `hi` and a report {faces, moved, contact, refused, max_move_m, moves}."""
    lo, hi, pts = _check(lo, hi, pts, ground_z)
    reach = TOL_M + 2 * margin
    grid = _Grid(pts, GRID_M)
    lim_all = limit_m(grid.pts[:, 2], ground_z) - margin
    touch = _contacts(lo, hi, contact)
    rep = {"faces": 0, "moved": 0, "contact": int(touch.sum()), "refused": 0, "max_move_m": 0.0,
           "rule": "D441: exposed side / top faces onto the main plane; model may stand out <= R12 0.3 m "
                   f"(< {PED_H_M:g} m above the model bottom) / R13 1 m"}
    for i in range(len(lo)):
        idx = grid.near(lo[i] - reach, hi[i] + reach)
        if not len(idx):
            continue
        p, pl = grid.pts[idx], lim_all[idx]
        # the other boxes near this one: a point covered by them does not depend on this box
        nb = np.all((lo <= hi[i] + 2 * reach) & (hi >= lo[i] - 2 * reach), axis=1)
        nb[i] = False
        nb = np.flatnonzero(nb)
        for f, (a, s) in enumerate(FACES):
            if touch[i, f]:
                continue
            rep["faces"] += 1
            inside = np.all((p >= lo[i] - 1e-6) & (p <= hi[i] + 1e-6), axis=1)
            if not inside.any():
                continue
            q = p[inside]
            face = hi[i, a] if s > 0 else lo[i, a]
            depth = np.maximum(0.0, s * (face - q[:, a]))
            u, w = [x for x in range(3) if x != a]
            # a point up to 1e-6 outside the box counts as inside: clip its column to 0 (case 04 IndexError)
            cu = np.maximum(np.floor((q[:, u] - lo[i, u]) / COL_M).astype(np.int64), 0)
            cw = np.maximum(np.floor((q[:, w] - lo[i, w]) / COL_M).astype(np.int64), 0)
            col = cu * (int(cw.max()) + 1) + cw
            front = np.full(int(col.max()) + 1, np.inf)
            np.minimum.at(front, col, depth)
            front = front[np.isfinite(front)]
            k = np.floor(front / BIN_M + 1e-9).astype(np.int64)
            counts = np.bincount(k)
            here = counts[0]
            room = (hi[i, a] - lo[i, a]) - min_side
            cands = [b for b in np.argsort(-counts[1:], kind="stable") + 1 if counts[b] > here][:tries]
            old = np.maximum(pl, box_distance(p, lo[i], hi[i])) if cands else None
            for b in cands:
                d = float(front[k == b].min())  # the plane through the plane's front-most column
                if not 0 < d <= room:
                    continue
                nlo, nhi = lo[i].copy(), hi[i].copy()
                if s > 0:
                    nhi[a] -= d
                else:
                    nlo[a] += d
                if _keeps(p, pl, old, box_distance(p, nlo, nhi), lo, hi, nb, lo[i], hi[i]):
                    lo[i], hi[i] = nlo, nhi
                    rep["moved"] += 1
                    rep["max_move_m"] = max(rep["max_move_m"], round(d, 4))
                    break
            else:
                if cands:
                    rep["refused"] += 1
    return lo, hi, rep
