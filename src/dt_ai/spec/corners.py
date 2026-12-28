"""new-case: shared section turns and fitted wall corners in metres."""
import numpy as np


SIMPLIFY_M = 0.0005       # numeric noise only; kinks and arcs are decided by angle below
ARC_TURN_MAX_DEG = 22.0   # arc tessellation turns at most this per vertex (a quarter in >= 5 chords);
                          # the circle fit and wall tangency below decide, not this gate
ARC_MIN_VERTICES = 3
ARC_MIN_TURN_DEG = 20.0
ARC_FIT_M = 0.005         # arc points and both walls must fit one circle within 5 mm + 0.5 % of r
ARC_FIT_SHARE = 0.005


def _turns(pts):
    """Signed turn in degrees (left positive) at every vertex of a closed ring."""
    d1 = pts - np.roll(pts, 1, axis=0)
    d2 = np.roll(pts, -1, axis=0) - pts
    return np.degrees(np.arctan2(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0], (d1 * d2).sum(axis=1)))


def _line_cross(p1, p2, q1, q2):
    d, e = p2 - p1, q2 - q1
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-12:
        return None
    t = ((q1[0] - p1[0]) * e[1] - (q1[1] - p1[1]) * e[0]) / den
    return p1 + t * d


def _line_distance(c, p1, p2):
    d = p2 - p1
    return abs(d[0] * (c[1] - p1[1]) - d[1] * (c[0] - p1[0])) / float(np.linalg.norm(d))


def _circle(pts):
    """Least-squares (Kasa) circle through the points: centre and radius."""
    a = np.column_stack([2 * pts[:, 0], 2 * pts[:, 1], np.ones(len(pts))])
    cx, cy, c = np.linalg.lstsq(a, (pts ** 2).sum(axis=1), rcond=None)[0]
    return np.array([cx, cy]), float(np.sqrt(c + cx * cx + cy * cy))


def _arc_corner(pts, run, before, after):
    """Corner point and radius when the run is a circular arc tangent to both neighbouring walls."""
    corner = _line_cross(pts[before], pts[run[0]], pts[run[-1]], pts[after])
    if corner is None:
        return None
    centre, r = _circle(pts[run])
    tol = ARC_FIT_M + ARC_FIT_SHARE * r
    off_circle = np.abs(np.linalg.norm(pts[run] - centre, axis=1) - r).max()
    tangent = (abs(_line_distance(centre, pts[before], pts[run[0]]) - r) <= tol and
               abs(_line_distance(centre, pts[run[-1]], pts[after]) - r) <= tol)
    return (corner, r) if off_circle <= tol and tangent else None


def rounded_corners(pts):
    """Replace a tessellated arc between two straight walls by the corner point with its radius,
    only when the points fit a circle tangent to both walls (faceted corners stay facets).
    Returns a list of (xy, r or None)."""
    pts = pts[np.abs(_turns(pts)) >= 0.05]   # collinear section points (triangle diagonals) split arcs
    n = len(pts)
    turn = _turns(pts)
    arc = np.abs(turn) <= ARC_TURN_MAX_DEG
    if arc.all() or not arc.any():
        return [(p, None) for p in pts]
    start = int(np.flatnonzero(~arc)[0])
    order = [(start + k) % n for k in range(n)]
    out, k = [], 0
    while k < n:
        i = order[k]
        if not arc[i]:
            out.append((pts[i], None))
            k += 1
            continue
        run = [i]
        while k + len(run) < n and arc[order[k + len(run)]] and np.sign(turn[order[k + len(run)]]) == np.sign(turn[i]):
            run.append(order[k + len(run)])
        found = None
        if len(run) >= ARC_MIN_VERTICES and abs(turn[run].sum()) >= ARC_MIN_TURN_DEG:
            found = _arc_corner(pts, run, (run[0] - 1) % n, (run[-1] + 1) % n)
        if found is None:
            out.extend((pts[j], None) for j in run)
        else:
            out.append(found)
        k += len(run)
    return out
