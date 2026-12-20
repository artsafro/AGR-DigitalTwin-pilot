"""Pattern: new-case. Compare linear UV traces along shared indexed edges."""

from __future__ import annotations

import math
from numbers import Integral, Real

import numpy as np


def _sequence(value):
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if not isinstance(value, (list, tuple)):
        raise ValueError("expected a sequence")
    return value


def _number(value):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("expected a number")
    try:
        if math.isfinite(value):
            return float(value)
    except OverflowError:
        pass
    raise ValueError("expected a finite number")


def _vertex_ids(face):
    ids = _sequence(face)
    if any(isinstance(i, bool) or not isinstance(i, Integral) or i < 0 for i in ids):
        raise ValueError("expected nonnegative vertex indices")
    if len(set(ids)) != len(ids):
        raise ValueError("repeated vertex index")
    return list(map(int, ids))


def edge_uses(faces):
    """Map sorted vertex pairs to (face, corner at first vertex, corner at second)."""
    uses = {}
    for i, row in enumerate(_sequence(faces)):
        face = _vertex_ids(row)
        if len(face) < 3:
            raise ValueError("expected polygon faces")
        for j, a in enumerate(face):
            k = (j + 1) % len(face)
            b = face[k]
            if a < b:
                uses.setdefault((a, b), []).append((i, j, k))
            else:
                uses.setdefault((b, a), []).append((i, k, j))
    return uses


def repeat_pair(period):
    if period is None:
        return (None, None)
    periods = tuple(_number(p) for p in _sequence(period))
    if len(periods) != 2 or min(periods) <= 0:
        raise ValueError("expected positive UV periods")
    return periods


def _peak(a, b, period):
    """Largest absolute phase difference on an edge with endpoint offsets a, b."""
    if period is None:
        return max(abs(a), abs(b))
    # Different winding numbers force a half-period crossing between endpoints,
    # even when both endpoints agree exactly modulo the period.
    if round(_number(a / period)) != round(_number(b / period)):
        return period / 2
    return max(abs(math.remainder(a, period)), abs(math.remainder(b, period)))


def phase_report(faces, uv, tex_px, *, materials=None, seams=(), period=None, tolerance_px=0.5):
    """Compare both UV axes on shared edges of a square map in pixels.

    Faces contain shared vertex indices, uv contains a pair per polygon corner.
    Different materials and explicit seam vertex pairs are exempt. Supply a UV
    period pair only for genuinely repeating patterns. No coincident-point weld.
    This is a diagnostic on the checked edges, not a delivery threshold.
    """
    if isinstance(tex_px, bool) or not isinstance(tex_px, Integral) or tex_px <= 0:
        raise ValueError("expected a positive integer texture size")
    size = _number(tex_px)
    tolerance = _number(tolerance_px)
    if tolerance < 0:
        raise ValueError("negative tolerance")
    periods = repeat_pair(period)
    faces = _sequence(faces)
    uses = edge_uses(faces)
    excluded = set()
    for pair in _sequence(seams):
        key = tuple(sorted(_vertex_ids(pair)))
        if key not in uses or len(uses[key]) != 2:
            raise ValueError("expected a seam on a shared edge")
        excluded.add(key)
    if materials is not None:
        materials = _sequence(materials)
        if len(materials) != len(faces) or any(
            isinstance(m, bool)
            or not isinstance(m, (str, Integral))
            or (isinstance(m, str) and not m.strip())
            for m in materials
        ):
            raise ValueError("expected one material ID per face")
    points = []
    for face, row in zip(faces, _sequence(uv), strict=True):
        corners = []
        for pair in _sequence(row):
            u, v = _sequence(pair)
            corners.append((_number(u), _number(v)))
        if len(corners) != len(face):
            raise ValueError("expected UVs for every polygon corner")
        points.append(corners)

    counts = dict(checked_edges=0, boundary_edges=0, material_edges=0, seam_edges=0, nonmanifold_edges=0)
    maximum = 0.0
    defects = []
    for edge, rows in uses.items():
        if len(rows) != 2:
            counts["boundary_edges" if len(rows) == 1 else "nonmanifold_edges"] += 1
            continue
        (i, a, b), (j, c, d) = rows
        if edge in excluded:
            counts["seam_edges"] += 1
            continue
        if materials is not None and materials[i] != materials[j]:
            counts["material_edges"] += 1
            continue
        counts["checked_edges"] += 1
        gaps = []
        for axis, p in enumerate(periods):
            start = points[i][a][axis] - points[j][c][axis]
            end = points[i][b][axis] - points[j][d][axis]
            gaps.append(_number(size * _peak(start, end, p)))
        gap = max(gaps)
        maximum = max(maximum, gap)
        if gap > tolerance:
            defects.append(dict(edge=list(edge), faces=[i, j], gap_px=gap, axes_px=gaps))
    status = "pass" if counts["checked_edges"] else "not_run"
    if defects or counts["nonmanifold_edges"]:
        status = "review"
    return dict(status=status, **counts, max_gap_px=maximum, defects=defects)
