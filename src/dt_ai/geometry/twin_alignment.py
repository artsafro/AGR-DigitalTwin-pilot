"""Pattern: new-case. Estimate a single rigid candidate-to-reference transform, with Z up."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from itertools import combinations, product
from math import atan2, cos, degrees, floor, sin

import numpy as np
import shapely as sh

# Registration evidence must be tighter than the usual review tolerance.
FIT_M = .002
# Include roundoff at the same boundary in both the spatial index and exact checks.
_FIT_BOUND_M = FIT_M + 1e-12
MIN_BASE_M = .25
MAX_SEEDS = 32


def _landmark(part):
    """Centre and yaw-invariant dimensions of a minimum-area horizontal rectangle."""
    low, high = part.bounds
    base = (low + high) / 2
    hull = sh.MultiPoint(part.points[:, :2] - base[:2]).minimum_rotated_rectangle
    ring = np.asarray(hull.exterior.coords if hull.geom_type == "Polygon" else hull.coords)
    if len(ring) < 2:
        return None
    sides = np.linalg.norm(np.diff(ring, axis=0), axis=1)
    base[:2] += np.asarray(hull.centroid.coords[0])
    return base, (float(max(sides)), float(min(sides)) if len(sides) > 1 else 0., float(high[2]-low[2]))


def _proposals(reference, candidate):
    bins = defaultdict(list)
    for name, part in candidate.items():
        if part.aperture:
            continue
        landmark = _landmark(part)
        if landmark is not None:
            centre, size = landmark
            bins[tuple(floor(v / _FIT_BOUND_M) for v in size)].append((name, centre, size))
    proposals = defaultdict(list)
    for source, part in reference.items():
        if part.aperture:
            continue
        landmark = _landmark(part)
        if landmark is None:
            continue
        point, dims = landmark
        x, y, z = (floor(v / _FIT_BOUND_M) for v in dims)
        hits = []
        for i, j, k in product((-1, 0, 1), repeat=3):
            bucket = bins.get((x+i, y+j, z+k), ())
            if len(bucket) > 256:
                hits = []
                break
            for target, centre, size in bucket:
                kinds = {part.kind, candidate[target].kind}
                if len(kinds) > 1 and "unclassified" not in kinds:
                    continue
                if max(abs(a-b) for a, b in zip(size, dims, strict=True)) <= _FIT_BOUND_M:
                    hits.append((target, centre))
            if len(hits) > 1:
                break
        if len(hits) == 1:
            name, point_b = hits[0]
            proposals[name].append((source, name, point, point_b))
    return sorted((v[0] for v in proposals.values() if len(v) == 1), key=lambda v: tuple(v[2]))


def _unique(reference, candidate):
    reverse = {(source, target) for target, source, *_ in _proposals(candidate, reference)}
    return [r for r in _proposals(reference, candidate) if r[:2] in reverse]


def _fit(a, b):
    """Least squares for row vectors. No scale, pitch, roll or reflection."""
    x, y = a.mean(0), b.mean(0)
    u, v = (a-x)[:, :2], (b-y)[:, :2]
    angle = atan2(float(v[:, 0] @ u[:, 1] - v[:, 1] @ u[:, 0]), float((u*v).sum()))
    c, s = cos(angle), sin(angle)
    rotation = np.array([[c, s, 0.], [-s, c, 0.], [0., 0., 1.]])
    return rotation, x - y @ rotation, angle


def register(reference, candidate):
    """Only distinct physical parts can anchor the solve. Openings remain checks."""
    anchors = _unique(reference, candidate)
    if len(anchors) < 3:
        raise ValueError("alignment needs three or more unique physical landmarks")
    a = np.array([r[2] for r in anchors])
    b = np.array([r[3] for r in anchors])
    # Bound the hypotheses, evaluate each against every landmark.
    seeds = np.linspace(0, len(a)-1, min(MAX_SEEDS, len(a)), dtype=int)
    best, support, tie = None, 0, False
    for i, j in combinations(seeds, 2):
        if np.linalg.norm(a[i, :2] - a[j, :2]) < MIN_BASE_M:
            continue
        rot, offset, _ = _fit(a[[i, j]], b[[i, j]])
        mask = np.linalg.norm(b @ rot + offset - a, axis=1) <= _FIT_BOUND_M
        count = int(mask.sum())
        if count > support:
            best, support, tie = mask, count, False
        elif count == support and not np.array_equal(mask, best):
            tie = True
    if tie or support < 3 or support * 3 < 2 * len(a):
        raise ValueError("no unique rigid alignment with two-thirds support")
    for points in (a[best], b[best]):
        centred = points[:, :2] - points[:, :2].mean(0)
        if np.linalg.svd(centred, compute_uv=False)[1] < MIN_BASE_M:
            raise ValueError("alignment needs well separated non-collinear XY landmarks")
    rotation, shift, angle = _fit(a[best], b[best])
    errors = np.linalg.norm(b @ rotation + shift - a, axis=1)
    if not np.array_equal(errors <= _FIT_BOUND_M, best):
        raise ValueError("unstable alignment inlier set")
    matrix = np.eye(4)
    matrix[:3, :3], matrix[:3, 3] = rotation.T, shift
    aligned = {}
    for name, part in candidate.items():
        aperture = part.aperture
        if aperture:
            basis, depth = aperture
            aperture = (basis @ rotation, depth)
        aligned[name] = replace(part, points=part.points @ rotation + shift, aperture=aperture)
    report = dict(mode="rigid-z", candidate_to_reference=matrix.tolist(), yaw_deg=degrees(angle),
                  translation_m=shift.tolist(), requires_confirmation=not np.array_equal(matrix, np.eye(4)),
                  support=support, fit_limit_mm=FIT_M*1000, max_residual_mm=float(errors[best].max()*1000),
                  landmarks=[dict(reference_id=r[0], candidate_id=r[1], used=bool(best[i]),
                                  raw_offset_m=(b[i]-a[i]).tolist(), residual_mm=float(errors[i]*1000))
                             for i, r in enumerate(anchors)])
    return aligned, report
