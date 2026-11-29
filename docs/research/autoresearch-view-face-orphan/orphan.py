"""#185 size-orphan filter: drop drawn inserts that no model element on any candidate face can explain by size.

Metadata-free: uses only the drawn extent (w, h) and the projected model point sizes; no block, family or view names.
Rows smaller than ``min_extent`` pass through unchanged (the frozen decide drops them itself).
"""

from bisect import bisect_left


class SizeOrphanFilter:
    def __init__(self, faces, *, min_extent, size_tol):
        self.min_extent = min_extent
        self.size_tol = size_tol
        sizes = sorted({(mw, mh) for points in faces.values() for (_, _, mw, mh) in points})
        self._w = [s[0] for s in sizes]
        self._sizes = sizes
        self._cache = {}

    def explained(self, w, h):
        key = (w, h)
        if key not in self._cache:
            i = bisect_left(self._w, w - self.size_tol)
            hit = False
            while i < len(self._sizes) and self._sizes[i][0] <= w + self.size_tol:
                if abs(self._sizes[i][1] - h) <= self.size_tol:
                    hit = True
                    break
                i += 1
            self._cache[key] = hit
        return self._cache[key]

    def split(self, rows):
        """Return (kept rows in original order, dropped rows)."""
        kept, dropped = [], []
        for r in rows:
            small = r["w"] < self.min_extent or r["h"] < self.min_extent
            (kept if small or self.explained(r["w"], r["h"]) else dropped).append(r)
        return kept, dropped
