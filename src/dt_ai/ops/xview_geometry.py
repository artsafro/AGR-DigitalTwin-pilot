"""new-case: xView tolerances, vertex pairing and polygon triangulation shared by both engines."""
from dataclasses import dataclass

import numpy as np

VERTEX_M = 0.002            # xView Overlapping Vertices tolerance, Artem's production value [#370]
FACE_M = 0.005              # xView Overlapping Faces tolerance, Artem's production value [#370]
PARALLEL_COS_MIN = 0.9999   # xView near-parallel limit, measured in Max 2026.3 (0.810 deg yes, 0.815 deg no)
AREA_EPS_M2 = 1e-12         # a triangle with no more area has no plane


@dataclass(frozen=True)
class XviewTolerance:
    vertex_m: float = VERTEX_M
    face_m: float = FACE_M
    parallel_cos_min: float = PARALLEL_COS_MIN

    def validate(self) -> "XviewTolerance":
        for k in ("vertex_m", "face_m", "parallel_cos_min"):
            x = getattr(self, k)
            if not isinstance(x, (int, float)) or not np.isfinite(x) or x < 0:
                raise ValueError(f"{k} must be a finite number >= 0, got {x!r}")
        if not 0 < self.parallel_cos_min <= 1:
            raise ValueError(f"parallel_cos_min must be in (0, 1], got {self.parallel_cos_min!r}")
        return self


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def vertex_pairs(v: np.ndarray, r: float) -> tuple:
    """(a, b, d) 0-based index pairs a < b with |v[a] - v[b]| <= r: grid hash of cell r, 14 half-neighbour cells."""
    n = len(v)
    if n < 2:
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0)
    cell = max(r, 1e-9)
    k = np.floor((v - v.min(0)) / cell).astype(np.int64) + 1
    dims = k.max(0) + 2
    code = (k[:, 0] * dims[1] + k[:, 1]) * dims[2] + k[:, 2]
    order = np.argsort(code, kind="stable")
    sc = code[order]
    offs = [(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1) if (a, b, c) > (0, 0, 0)]
    out_a, out_b = [], []
    for o in [(0, 0, 0)] + offs:
        nb = sc + (o[0] * dims[1] + o[1]) * dims[2] + o[2]
        lo = np.searchsorted(sc, nb, "left")
        hi = np.searchsorted(sc, nb, "right")
        if o == (0, 0, 0):
            lo = np.maximum(lo, np.arange(n) + 1)
        cnt = np.maximum(hi - lo, 0)
        if not cnt.sum():
            continue
        src = np.repeat(np.arange(n), cnt)
        dst = np.repeat(lo - np.cumsum(cnt) + cnt, cnt) + np.arange(cnt.sum())
        out_a.append(order[src])
        out_b.append(order[dst])
    if not out_a:
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0)
    a, b = np.concatenate(out_a), np.concatenate(out_b)
    d = np.linalg.norm(v[a] - v[b], axis=1)
    keep = d <= r
    a, b, d = a[keep], b[keep], d[keep]
    a, b = np.minimum(a, b), np.maximum(a, b)
    s = np.lexsort((b, a))
    return a[s], b[s], d[s]


def _simple(q: np.ndarray, eps: float) -> bool:
    """No two non-adjacent edges of the closed 2D polygon `q` touch or cross."""
    n = len(q)

    def orient(a, b, c):
        d = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(d) <= eps else (1 if d > 0 else -1)

    def on(a, b, c):
        return min(a[0], b[0]) - 1e-15 <= c[0] <= max(a[0], b[0]) + 1e-15 and \
            min(a[1], b[1]) - 1e-15 <= c[1] <= max(a[1], b[1]) + 1e-15

    for i in range(n):
        p1, p2 = q[i], q[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            p3, p4 = q[j], q[(j + 1) % n]
            o1, o2, o3, o4 = orient(p1, p2, p3), orient(p1, p2, p4), orient(p3, p4, p1), orient(p3, p4, p2)
            if o1 != o2 and o3 != o4 and 0 not in (o1, o2, o3, o4):
                return False
            if (o1 == 0 and on(p1, p2, p3)) or (o2 == 0 and on(p1, p2, p4)) or \
                    (o3 == 0 and on(p3, p4, p1)) or (o4 == 0 and on(p3, p4, p2)):
                return False
    return True


def _polygon_triangles(k: int, f: tuple, v: np.ndarray) -> list:
    """Triangles covering exactly polygon `f` (projected on its Newell plane).

    Convex polygon: fan from the first vertex (the triangulation the v014 Max parity was measured with). Concave:
    ear clipping, so no triangle covers area outside the polygon whatever the first vertex or the winding.
    Self-intersecting polygon: ValueError (unsupported, never a guessed cover). Zero-area polygon: fan (all its
    triangles have no area and take part in the vertex check only).
    """
    if len(f) == 3:
        return [f]
    fan = [(f[0], f[m], f[m + 1]) for m in range(1, len(f) - 1)]
    p = v[list(f)]
    nrm = np.cross(p, np.roll(p, -1, axis=0)).sum(0)            # Newell, 2 x area vector
    ax = int(np.argmax(np.abs(nrm)))
    fan_area = sum(np.linalg.norm(np.cross(v[b] - v[a], v[c] - v[a])) / 2 for a, b, c in fan)
    if abs(nrm[ax]) / 2 <= AREA_EPS_M2:
        if fan_area > AREA_EPS_M2:
            raise ValueError(f"face {k}: self-intersecting polygon (no plane area) is not supported")
        return fan
    q = p[:, [i for i in range(3) if i != ax]]
    if (q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]).sum() < 0:
        q = q[:, ::-1]                                            # counter-clockwise in 2D
    q = q - q.mean(0)
    scale = max(float(np.abs(q).max()), 1e-12)
    eps = 1e-12 * scale * scale

    def cross(o, a, b):
        return (q[a, 0] - q[o, 0]) * (q[b, 1] - q[o, 1]) - (q[a, 1] - q[o, 1]) * (q[b, 0] - q[o, 0])

    n = len(f)
    if not _simple(q, eps):
        raise ValueError(f"face {k}: self-intersecting polygon is not supported")
    if all(cross(i, (i + 1) % n, (i + 2) % n) >= -eps for i in range(n)):
        return fan
    idx, out = list(range(n)), []
    while len(idx) > 3:
        m = len(idx)
        ear = None
        for e in range(m):
            a, b, c = idx[e - 1], idx[e], idx[(e + 1) % m]
            if cross(a, b, c) <= eps:
                continue
            if not any(cross(a, b, x) >= -eps and cross(b, c, x) >= -eps and cross(c, a, x) >= -eps
                       for x in idx if x not in (a, b, c) and not any((q[x] == q[y]).all() for y in (a, b, c))):
                ear = e
                break
        if ear is None:                                           # collinear corner: drop it, area unchanged
            ear = next((e for e in range(m) if abs(cross(idx[e - 1], idx[e], idx[(e + 1) % m])) <= eps), None)
            if ear is None:
                raise ValueError(f"face {k}: polygon could not be triangulated")
        out.append((idx[ear - 1], idx[ear], idx[(ear + 1) % m]))
        idx.pop(ear)
    out.append(tuple(idx))
    if any(cross(a, b, c) < -eps for a, b, c in out):
        raise ValueError(f"face {k}: polygon could not be triangulated")
    return [tuple(f[i] for i in t) for t in out]
