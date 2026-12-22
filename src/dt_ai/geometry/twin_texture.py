"""Pattern: new-case. Preserve physical repeat on a declared dedicated VPM diffuse tile."""
from math import dist, isfinite

from dt_ai.geometry.uv import edge_densities, validate_uv


def _rectangle(points):
    origin, a, b, c = points
    u = [x-y for x, y in zip(a, origin)]
    v = [x-y for x, y in zip(c, origin)]
    return (min(dist(origin, a), dist(origin, c)) > 1e-9
            and abs(sum(x*y for x, y in zip(u, v))) <= 1e-7*dist(origin, a)*dist(origin, c)
            and all(abs(x-y-z) < 1e-7 for x, y, z in zip(b, a, v)))


def adapt(before, after, surface, limits):
    """Keep the first UV, both edge directions and the original pixels per metre."""
    if not isinstance(surface, dict) or set(surface) != {"tile", "size", "layer", "uv"}:
        return None
    size, tile, layer, source = (surface[k] for k in ("size", "tile", "layer", "uv"))
    if (type(size) is not int or size not in limits["sizes"] or type(tile) is not int
            or not isinstance(layer, str) or not layer or not isinstance(source, list) or len(source) != 4
            or any(not isinstance(p, list) or len(p) != 2 or
                   any(type(v) not in (float, int) or not isfinite(v) for v in p) for p in source)):
        return None
    padding = limits["padding"][str(size)]
    if not (validate_uv(source, tile, size, padding) and all(map(_rectangle, (source, before, after)))):
        return None
    origin = source[0]
    sides = []
    for i in (1, 3):
        ratio = dist(after[0], after[i]) / dist(before[0], before[i])
        sides.append([(x-y)*ratio for x, y in zip(source[i], origin)])
    target = [[x + i*u + j*v for x, u, v in zip(origin, *sides)]
              for i, j in ((0,0), (1,0), (1,1), (0,1))]
    if not validate_uv(target, tile, size, padding):
        return None
    previous = edge_densities(before, source, size)
    current = edge_densities(after, target, size)
    if any(not limits["min"] <= v <= limits["max"] for v in previous+current):
        return None
    if any(abs(x-y) > .001 for x, y in zip(previous, current)):
        return None
    return dict(strategy="vpm-repeat", layer=layer, tile=tile, size=size, target_uv=target,
                before_px_m=previous, after_px_m=current, limits=limits)


def propose(old, new, surface):
    from twinqa.profiles import load_profiles

    if len(old.faces) != 1 or len(old.faces[0]) != 4 or old.kind not in ("panel", "wall", "floor", "facade"):
        return None
    profile = load_profiles().vpm
    textures = profile["textures"]
    band = profile["uv"]["diffuse_density_px_per_m"]
    limits = dict(sizes=textures["allowed_square_sizes_px"],
                  padding={str(k): v for k, v in textures["padding_px_min"].items()},
                  min=band["min"], max=band["max"])
    face = old.faces[0]
    return adapt(old.points[face].tolist(), new.points[face].tolist(), surface, limits)


def check_readback(points, actual, proposal):
    if any(actual[k] != proposal[k] for k in ("layer", "tile", "size")):
        return False
    limits, size = proposal["limits"], actual["size"]
    uv = actual["uv"]
    if not validate_uv(uv, actual["tile"], size, limits["padding"][str(size)]):
        return False
    if any(dist(p, q)*size > .001 for p, q in zip(uv, proposal["target_uv"], strict=True)):
        return False
    return all(limits["min"] <= value <= limits["max"] and abs(value-reference) <= .01
               for value, reference in zip(edge_densities(points, uv, size), proposal["before_px_m"], strict=True))
