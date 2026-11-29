"""OBSERVE-only elevation vote seam."""

import math
from collections import defaultdict
from statistics import median


def unique_vote(drawn, model, tol_pos, size_ok, *, legacy, bin_mm, size_tol):
    if not size_ok:
        return legacy(drawn, model, tol_pos, size_ok)
    bins = defaultdict(list)
    eligible = []
    for i, (x, y, w, h) in enumerate(drawn):
        offsets = [(u - x, z - y) for u, z, mw, mh in model
                   if abs(w - mw) <= size_tol and abs(h - mh) <= size_tol]
        eligible.append(offsets)
        for dx, dy in offsets:
            bins[math.floor(dx / bin_mm), math.floor(dy / bin_mm)].append((i, dx, dy))
    if not bins:
        return None, set()

    def neighbors(k):
        return (b for a in range(-1, 2) for c in range(-1, 2)
                for b in bins.get((k[0] + a, k[1] + c), ()))

    best = max(sorted(bins), key=lambda k: len({i for i, _, _ in neighbors(k)}))
    cx, cy = ((k + 0.5) * bin_mm for k in best)
    closest = {}
    for i, dx, dy in neighbors(best):
        key = ((dx - cx) ** 2 + (dy - cy) ** 2, dx, dy)
        if i not in closest or key < closest[i]:
            closest[i] = key
    tx, ty = (median(v[j] for v in closest.values()) for j in (1, 2))
    return (tx, ty), {i for i, offsets in enumerate(eligible)
                      if any(abs(dx - tx) <= tol_pos and abs(dy - ty) <= tol_pos for dx, dy in offsets)}
