"""Pattern: new-case. Conservative one-to-one correspondences in a shared metre frame.

Names never participate in scoring. A single pass preserves each side's original
runner-up, so a collision cannot be resolved by consuming a different row first.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import product
from math import dist, floor, inf


RADIUS_M = 0.5
# Include roundoff at the same boundary in both the spatial index and exact checks.
_SEARCH_M = RADIUS_M + 1e-12
MARGIN_M = 0.002
MAX_NEIGHBOURS = 256
_OFFSETS = tuple(product((-1, 0, 1), repeat=3))


@dataclass
class _Choice:
    nearest: str | None = None
    score: float = inf
    second: float = inf
    crowded: bool = False

    def add(self, name, score):
        if score < self.score:
            self.second = self.score
            self.score, self.nearest = score, name
        elif score < self.second:
            self.second = score

    def clear(self):
        return not self.crowded and self.nearest is not None and self.second - self.score > MARGIN_M + 1e-12

    def reason(self, absent):
        if self.crowded:
            return "crowded"
        if self.nearest is None:
            return absent
        return "conflict" if self.clear() else "ambiguous"


def _cell(point):
    return tuple(floor(x / _SEARCH_M) for x in point)


def _descriptor(part):
    lo, hi = part.bounds
    return tuple((lo + hi) * .5), tuple(hi - lo)


def _score(a, b, left, right):
    if a.kind != b.kind and "unclassified" not in (a.kind, b.kind):
        return None
    if b.aperture and not a.aperture:
        return None
    position, spans = left
    other, sizes = right
    if dist(position, other) > _SEARCH_M:
        return None
    if a.aperture and not b.aperture:
        # An opening constrains the outer width and height. A model has physical depth.
        basis, depth = a.aperture
        local = (b.points - a.points[0]) @ basis.T
        expected = (a.points[2] - a.points[0]) @ basis.T
        low, high = local.min(0), local.max(0)
        mid = (low + high) * .5
        position, other = (.5 * expected[0], 0., .5 * expected[2]), (
            mid[0], max(0., -low[1], high[1] - depth), mid[2])
        spans, sizes = (expected[0], expected[2]), (high[0] - low[0], high[2] - low[2])
    shift = dist(position, other)
    change = max(abs(x - y) for x, y in zip(spans, sizes, strict=True))
    if shift > _SEARCH_M or change > _SEARCH_M:
        return None
    return shift + .5 * change


def pair(reference, candidate):
    """Return ordered (reference ID, candidate ID, evidence) rows and search counters."""
    table = defaultdict(list)
    targets = {}
    for key, part in candidate.items():
        targets[key] = _descriptor(part)
        table[_cell(targets[key][0])].append(key)
    left = {key: _Choice() for key in reference}
    right = {key: _Choice() for key in candidate}
    examined = feasible = 0
    crowded_cells = set()
    for key, a in reference.items():
        desc = _descriptor(a)
        origin = _cell(desc[0])
        cells = [(origin[0]+x, origin[1]+y, origin[2]+z) for x, y, z in _OFFSETS]
        if sum(len(table.get(cell, ())) for cell in cells) > MAX_NEIGHBOURS:
            left[key].crowded = True
            crowded_cells.update(cells)
            continue
        for cell in cells:
            for name in table.get(cell, ()):
                examined += 1
                score = _score(a, candidate[name], desc, targets[name])
                if score is not None:
                    feasible += 1
                    left[key].add(name, score)
                    right[name].add(key, score)
    # All candidates in an unexamined neighbourhood remain uncertain, including
    # those another component might otherwise claim as its unique best match.
    for cell in crowded_cells:
        for name in table.get(cell, ()):
            right[name].crowded = True
    taken = set()
    rows = []
    for key, choice in sorted(left.items()):
        name = choice.nearest
        if choice.clear() and right[name].clear() and right[name].nearest == key:
            taken.add(name)
            rows.append((key, name, dict(status="paired", score_mm=choice.score * 1000)))
        else:
            rows.append((key, None, dict(status=choice.reason("missing"))))
    for name in sorted(right.keys() - taken):
        rows.append((None, name, dict(status=right[name].reason("extra"))))
    for ref, cand, evidence in rows:
        evidence.update(reference_id=ref, candidate_id=cand)
    return rows, dict(mode="spatial", radius_mm=1000 * RADIUS_M, margin_mm=1000 * MARGIN_M,
                      max_neighbours=MAX_NEIGHBOURS, examined=examined, feasible=feasible,
                      paired=len(taken), unpaired_reference=len(left)-len(taken),
                      unpaired_candidate=len(right)-len(taken))
