"""Pattern: new-case. VPM glass in tile 1001 (UV-14). Read UV loops, including split UVs at shared vertices."""

import math

from twinqa.report import Finding
from twinqa.uv import EPS

_SAMPLE = 20


def _point(point, dim):
    return (
        isinstance(point, (list, tuple))
        and len(point) == dim
        and all(
            (type(x) is int and abs(x) <= 2**53) or (type(x) is float and math.isfinite(x)) for x in point
        )
    )


def _stretch(vertices, face, chart):
    """Largest/smallest singular value of UV -> world on a triangle, assuming square texels.

    The inverse UV determinant scales both columns equally, so it cancels in the ratio.
    Singular or missing maps have no finite ratio. Mirroring has its own V008 finding.
    """
    if (
        len(face) != 3
        or not isinstance(vertices, list)
        or any(type(i) is not int or not 0 <= i < len(vertices) or not _point(vertices[i], 3) for i in face)
    ):
        return None
    a, b, c = (vertices[i] for i in face)
    (u, v), (u1, v1), (u2, v2) = chart
    du, dv, s, t = u1 - u, v1 - v, u2 - u, v2 - v
    if du * t == dv * s:
        return None
    p = [x - z for x, z in zip(b, a)]
    q = [y - z for y, z in zip(c, a)]
    x = [t * i - dv * j for i, j in zip(p, q)]
    y = [du * j - s * i for i, j in zip(p, q)]
    area = math.hypot(*(x[i] * y[j] - x[j] * y[i] for i, j in ((1, 2), (2, 0), (0, 1))))
    if not area:
        return None
    # Largest eigenvalue of J^T J divided by the product of singular values.
    xx, xy, yy = sum(i * i for i in x), sum(i * j for i, j in zip(x, y)), sum(j * j for j in y)
    ratio = (xx + yy + math.hypot(xx - yy, 2 * xy)) / (2 * area)
    return max(1.0, ratio) if math.isfinite(ratio) else None


def glass_tile_finding(meshes, src):
    """A known violation takes precedence over incomplete evidence elsewhere."""
    glass = [m for m in meshes if m["name"].endswith(("MainGlass", "GroundGlass"))]
    if not glass:
        return None
    wrong, missing, outside = [], [], []
    count = 0
    stretch = dict(measured=0, skipped=0, max_ratio=None)
    for mesh in glass:
        name = mesh["name"]
        tiles = mesh.get("udim_tiles")
        if mesh.get("uv_outside_udim_grid") or (tiles is not None and tiles != [1001]):
            wrong.append(name)
        shape = mesh.get("face_geometry")
        if not isinstance(shape, dict):
            missing.append(name)
            continue
        faces = shape.get("polygons")
        charts = shape.get("polygon_uv")
        if not isinstance(charts, list) or not charts:
            missing.append(name)
            continue
        if not isinstance(faces, list):
            faces = []
        incomplete = (
            tiles is None or len(faces) != len(charts) or mesh.get("polygons", len(faces)) != len(faces)
        )
        for index, chart in enumerate(charts):
            if not isinstance(chart, list):
                incomplete = True
                continue
            face = faces[index] if index < len(faces) else None
            complete = isinstance(face, list) and len(face) == len(chart) and len(chart) >= 3
            for corner, pair in enumerate(chart):
                if not _point(pair, 2):
                    complete = False
                    continue
                if any(coord < -EPS or coord > 1 + EPS for coord in pair):
                    count += 1
                    if len(outside) < _SAMPLE:
                        outside.append(dict(mesh=name, polygon=index, corner=corner))
            if not complete:
                incomplete = True
                continue
            ratio = _stretch(shape.get("vertices"), face, chart)
            if ratio is None:
                stretch["skipped"] += 1
            else:
                stretch["measured"] += 1
                if ratio > (stretch["max_ratio"] or 0):
                    stretch.update(max_ratio=ratio, mesh=name, polygon=index)
        if incomplete:
            missing.append(name)
    data = dict(wrong_tiles=wrong, incomplete=missing, outside_count=count, outside=outside, stretch=stretch)
    if wrong or outside:
        status = "fail"
        observed = f"wrong tile or grid: {wrong}, {count} outside corner(s): {outside[:1]}"
    elif missing:
        status = "not_run"
        observed = f"incomplete glass UV evidence: {missing}"
    else:
        status = "pass"
        observed = f"{len(glass)} glass mesh(es), all corners in 1001"
    return Finding(
        "glass tile", status, f"{src}: {observed}", "glass only in UDIM 1001", [31, 32], src, data=data
    )
