"""Pattern: new-case. Compare the elevation of a flat host and its detailed members."""
from dataclasses import replace

import numpy as np
import shapely as sh


def project(part, axes, *, splits=None):
    xy = part.points[:, axes]
    polygons = []
    for index, face in enumerate(part.faces):
        points = xy[face]
        poly = sh.Polygon(points)
        if splits is not None and len(face) == 4 and not poly.is_valid and poly.convex_hull.area > 1e-14:
            # A valid face viewed nearly edge-on can fold in 2D after an FBX
            # round trip and rotation. Only tessellate a narrow, convex 3D quad.
            xyz = part.points[face]
            normal = np.cross(xyz[1] - xyz[0], xyz[2] - xyz[0])
            dominant = sh.Polygon(np.delete(xyz, abs(normal).argmax(), axis=1))
            width_bound = 2 * poly.convex_hull.area / np.ptp(points, axis=0).max()
            if (width_bound > 1e-5 or not dominant.is_valid or not dominant.equals(dominant.convex_hull)):
                raise ValueError("invalid projection, triangulate the mesh")
            for tri in ([0, 1, 2], [0, 2, 3]):
                triangle = sh.Polygon(points[tri])
                if triangle.area > 1e-14:
                    polygons.append(triangle)
            splits.append(index)
        elif poly.area > 1e-14:
            if not poly.is_valid:
                raise ValueError("invalid projection, triangulate the mesh")
            polygons.append(poly)
    return sh.union_all(polygons)


def frame(part, depth):
    """Enclose a vertical panel between two parallel planes, in world metres."""
    if not depth or part.aperture or part.kind not in ("wall", "panel", "window", "facade"):
        return None
    pivot = part.points[0]
    offsets = part.points - pivot
    lengths = np.linalg.norm(offsets[:, :2], axis=1)
    span = lengths.max()
    if span < 1e-6:
        return None
    x, y = offsets[lengths.argmax(), :2] / span
    basis = np.array([[x, y, 0], [-y, x, 0], [0, 0, 1]])
    local = offsets @ basis.T
    if abs(local[:, 1]).max() > 1e-7:
        return None
    low, high = local.min(0), local.max(0)
    low[1], high[1] = -depth, depth
    origin = pivot + low @ basis
    corners = part.points + np.array([[-depth], [depth]])[:, None] * basis[1]
    return origin, basis, high-low, corners.min((0, 1)), corners.max((0, 1))


def elevation(host, members, header):
    """Measure projected union, not the sum of overlapping material areas."""
    origin, basis, high, _, _ = header

    def outline(part):
        local = (part.points - origin) @ basis.T
        return project(replace(part, points=local), (0, 2), splits=[])

    expected = outline(host)
    regions = [outline(p) for p in members]
    union = sh.union_all(regions)
    if not expected.area or not union.area or not expected.intersects(union):
        return None
    depths = np.concatenate([(p.points - origin) @ basis[1] for p in members]) - high[1]/2
    return dict(reference_m2=expected.area, covered_m2=(expected & union).area,
                missing_m2=(expected - union).area, extra_m2=(union - expected).area,
                overlap_m2=max(0., sum(r.area for r in regions) - union.area),
                max_offset_mm=float(abs(depths).max() * 1000))
