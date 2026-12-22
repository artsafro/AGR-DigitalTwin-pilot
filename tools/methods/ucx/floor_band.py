"""Candidate convex prisms for a single OKS floor with a verified constant exterior plan.

Not a default `agr ucx` method. The caller owns section/height provenance and R01.
The search minimizes piece count on each declared parallel cut grid; it is not
an unconstrained optimal convex decomposition.
"""
from __future__ import annotations

import math

from shapely.affinity import rotate
from shapely.geometry import Polygon, box


def partition_band(
    footprint: Polygon, *, tolerance: float, gap: float = 0.004,
    step: float = 0.05, angles: tuple[float, ...] = (0.0, 90.0),
) -> list[Polygon]:
    """Try one hull, then the fewest gap-separated slabs on the tested grids.

    A candidate must be entirely inside the outward footprint buffer. The
    polygonal buffer under-approximates the Euclidean round buffer. Candidate
    hulls are nested as the right cut moves right, and shrinking a slab at the
    left cannot make it infeasible. Thus the farthest feasible cut chosen on a
    fixed grid gives a minimum-count path on that grid.
    """
    if (not isinstance(footprint, Polygon) or footprint.is_empty or not footprint.is_valid
            or footprint.interiors or not math.isfinite(footprint.area)):
        raise ValueError("Expected one valid hole-free exterior section")
    if (not all(math.isfinite(v) for v in (tolerance, gap, step, *angles))
            or tolerance <= 0 or not 0.002 <= gap <= 0.01 or step <= gap or not angles):
        raise ValueError("Invalid floor-band search parameters")
    single = footprint.convex_hull
    if isinstance(single, Polygon) and footprint.buffer(tolerance).covers(single):
        return [single]
    best: list[Polygon] | None = None
    for angle in angles:
        local = rotate(footprint, -angle, origin=(0, 0))
        allowed = local.buffer(tolerance)
        x0, y0, x1, y1 = local.bounds
        grid = [x0, *(x0 + i * step for i in range(1, math.ceil((x1 - x0) / step))
                      if x0 + i * step < x1 - gap / 2), x1]

        def candidate(i: int, j: int):
            low = grid[i] + (gap / 2 if i else 0)
            high = grid[j] - (gap / 2 if j < len(grid) - 1 else 0)
            return local.intersection(box(low, y0, high, y1)).convex_hull

        i, pieces = 0, []
        while i < len(grid) - 1:
            lo, hi = i + 1, len(grid)
            while lo < hi:
                mid = (lo + hi) // 2
                if allowed.covers(candidate(i, mid)):
                    lo = mid + 1
                else:
                    hi = mid
            j = lo - 1
            if j == i:
                break
            hull = candidate(i, j)
            if not isinstance(hull, Polygon) or hull.is_empty:
                break
            pieces.append(hull)
            i = j
        if i == len(grid) - 1 and (best is None or len(pieces) < len(best)):
            best = [rotate(p, angle, origin=(0, 0)) for p in pieces]
    if best is None:
        raise ValueError("No convex floor-band partition found on the tested cut grids")
    return best
