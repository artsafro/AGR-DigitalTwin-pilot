"""Pattern: new-case. Monotone world-axis dimensions shared by the planner and Blender."""
from math import dist, isfinite, isclose

AXES = ("x", "y", "z")


def rules(value, known):
    if not isinstance(value, dict) or value.keys() - known:
        raise ValueError("expected parametric rules keyed by known component IDs")
    for spec in value.values():
        if (not isinstance(spec, dict) or spec.keys() != {"axes", "uv"} or spec["uv"] not in ("preserve", "auto")):
            raise ValueError("resize needs explicit axes and UV preserve or auto")
        axes = spec["axes"]
        if (not isinstance(axes, list) or not axes or any(k not in AXES for k in axes)
                or len(axes) != len(set(axes))):
            raise ValueError("expected distinct world axes x, y or z")
    return value


def _rectangle(points):
    # A piecewise stretch can bend sloping edges. Restrict it to orthogonal
    # rectangular cells for which the original planar surface is retained.
    if len(points) != 4:
        return False
    spans = [len(set(axis)) for axis in zip(*points)]
    return sorted(spans) == [1, 2, 2] and all(
        sum(x != y for x, y in zip(a, b)) == 1 for a, b in zip(points, points[1:] + points[:1]))


def _area(points, face):
    origin = points[face[0]]
    xyz = [[x-y for x, y in zip(points[i], origin)] for i in face[1:]]
    return [sum(a[i]*b[j] - b[i]*a[j] for a, b in zip(xyz, xyz[1:]))
            for i, j in ((1, 2), (2, 0), (0, 1))]


def consistent(before, after, faces):
    for face in faces:
        if len({tuple(after[i]) for i in face}) != len(face):
            return False
        normal = _area(before, face)
        updated = _area(after, face)
        if not sum(x*y for x, y in zip(normal, updated)) > 0:
            return False
    return True


def describe(before, after, faces, allowed):
    """Return measured stations. Reject mirrors, shear, collapsed intervals and unapproved axes."""
    axes = {}
    segmented = False
    for i, key in enumerate(AXES):
        pairs = sorted(set((a[i], b[i]) for a, b in zip(before, after, strict=True)))
        if all(x == y for x, y in pairs):
            continue
        if key not in allowed or len(pairs) < 2:
            return None
        if any(x >= nx or y >= ny for (x, y), (nx, ny) in zip(pairs, pairs[1:])):
            return None
        (a, b), (c, d) = pairs[0], pairs[-1]
        scale = (d-b)/(c-a)
        if not isfinite(scale) or scale <= 0:
            return None
        if any(not isclose((x-a)*scale, y-b, abs_tol=1e-9, rel_tol=0) for x, y in pairs):
            segmented = True
        axes[key] = [list(pair) for pair in pairs]
    if not axes or not consistent(before, after, faces):
        return None
    lo, hi = float("inf"), 0.
    for face in faces:
        if segmented and not _rectangle([before[i] for i in face]):
            return None
        for i, j in zip(face, face[1:] + face[:1]):
            old, new = dist(before[i], before[j]), dist(after[i], after[j])
            if min(old, new) <= 1e-9:
                return None
            lo, hi = min(lo, old/new), max(hi, old/new)
    return dict(axes=axes, uv="preserve", segmented=segmented, edge_density_ratio=[lo, hi])


def targets(points, faces, spec):
    """Revalidate the exact station table against the current mesh before editing."""
    maps = spec["axes"]
    if not maps or maps.keys() - set(AXES):
        raise ValueError("invalid resize axes")
    tables = {}
    for key, pairs in maps.items():
        if any(type(v) not in (int, float) or not isfinite(v) for pair in pairs for v in pair):
            raise ValueError("invalid resize station")
        tables[key] = dict(pairs)
    result = [[tables[key][v] if key in tables else v for key, v in zip(AXES, p)] for p in points]
    if describe(points, result, faces, maps) != spec:
        raise ValueError("inconsistent resize plan")
    return result
