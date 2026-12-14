"""Pattern: new-case. Suggest external IFC walls and measure reviewed panels in project coordinates."""

from __future__ import annotations

import math

import ifcopenshell
import ifcopenshell.geom
from ifcopenshell.util import shape, unit
import numpy as np
import shapely

from dt_ai.geometry.facade import axes

TOL = 1e-5  # metres, tessellation and coordinate roundoff only


def _solid(settings, item, scale, basis, *, wall=False):
    """Measure in the panel basis. Openings must be cuboids and wall profiles are checked separately."""
    product = ifcopenshell.geom.create_shape(settings, item)
    if not product:
        raise ValueError(f"missing IFC geometry at #{item.id()}")
    geom = product.geometry
    vertices = shape.get_vertices(geom) @ basis.T * scale
    triangles = shape.get_faces(geom)
    if not len(triangles) or not np.isfinite(vertices).all():
        raise ValueError(f"missing solid geometry at #{item.id()}")
    a, b, c = vertices[triangles].transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    magnitude = np.linalg.norm(normals, axis=1)
    if np.any(magnitude <= 1e-14) or (
        not wall and np.any(np.abs(normals).max(axis=1) < magnitude * (1 - 1e-10))
    ):
        raise ValueError(f"not a rectangular wall frame at #{item.id()}")
    lo, hi = vertices.min(axis=0), vertices.max(axis=0)
    # Translate first to keep georeferenced coordinates out of triple products.
    volume = abs(np.einsum("ij,ij->", a - lo, normals)) / 6
    if not np.isfinite(volume) or min(hi - lo) <= TOL or volume <= 0:
        raise ValueError(f"invalid volume at #{item.id()}")
    return lo, hi, volume, vertices, triangles.copy()


def _opening(settings, opening, scale, basis, origin, depth):
    lo, hi, volume, _, _ = _solid(settings, opening, scale, basis)
    size = hi - lo
    if not math.isclose(volume, float(size.prod()), rel_tol=1e-6):
        raise ValueError(f"nonrectangular opening #{opening.id()}")
    lo, hi = lo - origin, hi - origin
    if lo[1] > TOL or hi[1] < depth - TOL:
        raise ValueError(f"detached or partial opening #{opening.id()}")
    rect = [0.0 if abs(v) < TOL else float(v) for v in (lo[0], lo[2], hi[0], hi[2])]
    result = dict(id=opening.GlobalId, kind="void", rect_m=rect)
    fills = opening.HasFillings
    if fills:
        if len(fills) != 1:
            raise ValueError("ambiguous opening filling")
        item = fills[0].RelatedBuildingElement
        if item is None:
            raise ValueError("missing filling element")
        if len(item.FillsVoids) != 1 or not (item.is_a("IfcWindow") or item.is_a("IfcDoor")):
            raise ValueError(f"unsupported or shared filling #{item.id()}")
        for value, measured in ((item.OverallWidth, size[0]), (item.OverallHeight, size[2])):
            if value is not None and not math.isclose(value * scale, measured, abs_tol=0.001):
                raise ValueError(f"nominal size disagrees with opening at #{item.id()}")
        product = ifcopenshell.geom.create_shape(settings, item)
        if not product:
            raise ValueError(f"missing filling geometry at #{item.id()}")
        points = shape.get_vertices(product.geometry) @ basis.T * scale - origin
        if not len(points) or not np.isfinite(points).all():
            raise ValueError("invalid filling geometry")
        lower, upper = points.min(0), points.max(0)
        # Trim may project beyond the skins. Verify the opening plane and depth overlap.
        if (
            lower[1] >= depth
            or upper[1] <= 0
            or not np.allclose([lower[[0, 2]], upper[[0, 2]]], [lo[[0, 2]], hi[[0, 2]]], atol=0.001, rtol=0)
        ):
            raise ValueError(f"displaced or mismatched filling at #{item.id()}")
        result.update(kind="window" if item.is_a("IfcWindow") else "door", fill_id=item.GlobalId)
    return result


def _check_skins(vertices, triangles, size, holes):
    """Both faces must match the same gross or net profile, including cut locations."""
    width, depth, height = size
    full = shapely.box(0, 0, width, height)
    cuts = shapely.union_all([shapely.box(*h["rect_m"]) for h in holes])
    possible = [full, full.difference(cuts)]
    faces = vertices[triangles]
    for y in (0.0, depth):
        skin = faces[np.all(abs(faces[:, :, 1] - y) <= TOL, axis=1)]
        actual = shapely.union_all(shapely.polygons(skin[:, :, [0, 2]]))
        possible = [p for p in possible if p.symmetric_difference(actual).area <= TOL * p.length]
        if not possible:
            raise ValueError("wall skin disagrees with declared openings")


def _panel(settings, wall, scale, config):
    if not isinstance(config, dict) or set(config) != {"outward"}:
        raise ValueError("IFC selection needs the outward normal of each wall")
    basis = axes(config["outward"])
    lo, hi, volume, vertices, triangles = _solid(settings, wall, scale, basis, wall=True)
    width, depth, height = hi - lo
    if width <= depth:
        raise ValueError("expected a facade normal across the wall thickness")
    holes = []
    for rel in wall.HasOpenings:
        opening = rel.RelatedOpeningElement
        if opening is None or not opening.is_a("IfcOpeningElement") or len(opening.VoidsElements) != 1:
            raise ValueError(f"ambiguous opening host #{rel.id()}")
        holes.append(_opening(settings, opening, scale, basis, lo, depth))
    # Revit can bake voids into the BRep already. Only a full prism or that same
    # prism with every declared cut is representable. Check both skins as well.
    profile = _profiles(vertices - lo, triangles, hi - lo, holes, volume)
    gross = width * height * depth
    net = gross - depth * sum((x1 - x) * (z1 - z) for x, z, x1, z1 in (h["rect_m"] for h in holes))
    if not profile and not any(math.isclose(volume, v, rel_tol=1e-6) for v in (gross, net)):
        raise ValueError(f"unsupported wall profile at #{wall.id()}")
    return dict(
        **profile,
        id=wall.GlobalId,
        origin_m=(lo @ basis).tolist(),
        outward=config["outward"],
        size_m=(hi - lo).tolist(),
        openings=sorted(holes, key=lambda h: h["rect_m"]),
    )


def _profiles(vertices, triangles, size, holes, volume):
    """Measure both elevation contours. Never substitute the bounding box for sloping ends."""
    from dt_ai.geometry.facade import _profile_sections

    width, depth, height = size
    interior = np.minimum(abs(vertices[:, 1]), abs(vertices[:, 1] - depth)) > TOL
    skins = []
    faces = vertices[triangles]
    for y in (0.0, depth):
        plane = faces[np.all(abs(faces[:, :, 1] - y) <= TOL, axis=1)]
        skin = shapely.union_all(shapely.polygons(plane[:, :, [0, 2]]))
        if skin.geom_type != "Polygon" or not skin.is_valid:
            raise ValueError("missing continuous wall skin")
        skins.append(skin)
    full = shapely.box(0, 0, width, height)
    cuts = shapely.union_all([shapely.box(*h["rect_m"]) for h in holes])
    if all(
        min(p.symmetric_difference(target).area for target in (full, full.difference(cuts)))
        <= TOL * full.length
        for p in skins
    ):
        if interior.any():
            raise ValueError("wall contains intermediate depth")
        _check_skins(vertices, triangles, size, holes)
        return {}
    if any(p.interiors for p in skins):
        raise ValueError("unverified cut on profiled wall")
    # RVT tessellation can add points inside planar facets, with sub-micrometre rounding.
    skins = [shapely.remove_repeated_points(p.simplify(1e-6), 1e-8) for p in skins]
    skins = [
        p.convex_hull if p.boundary.hausdorff_distance(p.convex_hull.boundary) < 1e-6 else p for p in skins
    ]

    def snap(value, limit):
        if abs(value - limit) < 1e-8:
            return float(limit)
        return 0.0 if abs(value) < 1e-8 else value

    profiles = [[[snap(x, width), snap(z, height)] for x, z in p.exterior.coords[:-1]] for p in skins]
    if not skins[0].equals(skins[1]) and any(not p.equals(p.convex_hull) for p in skins):
        from dt_ai.geometry.facade import valley

        _, _, (side, high, run, drop) = valley(profiles, size)
        x, y, z = vertices.T
        expected_top = height - drop * np.minimum(abs(x - high) / run, abs(y - depth * (1 - side)) / depth)
        if np.any(z > expected_top + TOL):
            raise ValueError("wall exceeds valley profile")
    elif interior.any():
        from dt_ai.geometry.facade import _loft_sides

        if holes or any(not p.equals(p.convex_hull) for p in skins):
            raise ValueError("ambiguous wall depth")
        rings = [list(shapely.orient_polygons(p).exterior.coords[:-1]) for p in skins]
        if max(map(len, rings)) > 100:
            raise ValueError("too many loft vertices")
        for face in _loft_sides(rings):
            a, b, c = [np.array([x, depth * side, z]) for (x, z), side in face[:3]]
            normal = np.cross(b - a, c - a)
            if np.any((vertices - a) @ normal > TOL * np.linalg.norm(normal)):
                raise ValueError("point outside wall profile")
    probe = dict(profiles_m=profiles, openings=holes, size_m=size)
    _, _, expected = _profile_sections(probe)
    if not math.isclose(volume, expected + cuts.area * depth, rel_tol=1e-6, abs_tol=1e-9):
        raise ValueError("profile differs from source volume")
    return dict(profiles_m=profiles)


def _recognize(settings, walls, scale, report):
    """Propose external panels only on a closed wall plan at a common base height."""
    levels = {}
    raw = {}
    unselected = {}
    for key, wall in walls.items():
        try:
            product = ifcopenshell.geom.create_shape(settings, wall)
            if not product:
                raise ValueError("missing geometry")
            pts = shape.get_vertices(product.geometry) * scale
            if not len(pts) or not np.isfinite(pts).all():
                raise ValueError("invalid geometry")
            raw[key] = shapely.MultiPoint(pts[:, :2]).convex_hull
            plan = shapely.set_precision(raw[key], TOL)
            if plan.geom_type != "Polygon" or plan.is_empty:
                raise ValueError("degenerate footprint")
            levels.setdefault(round(float(pts[:, 2].min()), 4), {})[key] = plan
        except (ValueError, RuntimeError) as exc:
            unselected[key] = str(exc)
    proposals = {}
    for group in levels.values():
        merged = shapely.union_all(list(group.values()))
        outside = shapely.union_all([p.exterior for p in shapely.get_parts(merged) if p.interiors]).buffer(
            2 * TOL
        )
        for key, plan in group.items():
            unselected[key] = "interior or open plan"
            if outside.is_empty:
                continue
            coords = list(shapely.orient_polygons(plan).exterior.coords)
            edges = [shapely.LineString([a, b]) for a, b in zip(coords, coords[1:])]
            exposed = [line for line in edges if line.intersection(outside).length > plan.length / 4]
            if len(exposed) != 1:
                continue
            (x, z), (u, v) = exposed[0].coords
            n = [(v - z) / exposed[0].length, (x - u) / exposed[0].length]
            # Use the unsnapped edge orientation to avoid rotating long walls by a grid step.
            ring = list(shapely.orient_polygons(raw[key]).exterior.coords)
            direction = max(
                ((u - x, v - z) for (x, z), (u, v) in zip(ring, ring[1:])),
                key=lambda d: d[1] * n[0] - d[0] * n[1],
            )
            length = math.hypot(*direction)
            config = {"outward": [direction[1] / length, -direction[0] / length]}
            try:
                _panel(settings, walls[key], scale, config)
            except (ValueError, RuntimeError) as exc:
                unselected[key] = str(exc)
                continue
            proposals[key] = config
            del unselected[key]
    report["recognition"] = dict(method="closed plan exterior", unselected=unselected)
    return proposals


def read_panels(path, request, report, recognize=False):
    try:
        model = ifcopenshell.open(str(path))
    except ifcopenshell.Error as exc:
        raise ValueError(f"invalid IFC: {exc}") from exc
    if len(model.by_type("IfcProject")) != 1:
        raise ValueError("expected one IfcProject")
    context = model.by_type("IfcProject")[0].UnitsInContext
    if not context:
        raise ValueError("missing IFC units")
    units = [u for u in context.Units if getattr(u, "UnitType", None) == "LENGTHUNIT"]
    if len(units) != 1 or not units[0].is_a("IfcSIUnit") or units[0].Name != "METRE":
        raise ValueError("expected one SI length unit")
    scale = unit.calculate_unit_scale(model)
    walls = {}
    seen = set()
    for item in model.by_type("IfcElement"):
        if not item.GlobalId or not item.GlobalId.strip() or item.GlobalId in seen:
            raise ValueError("missing or duplicate IFC element GlobalId")
        seen.add(item.GlobalId)
        if item.is_a("IfcWall"):
            walls[item.GlobalId] = item
    report["inventory"] = dict(
        schema=model.schema,
        unit_m=scale,
        ifcopenshell=ifcopenshell.version,
        walls=[dict(id=k, name=v.Name, openings=len(v.HasOpenings)) for k, v in walls.items()],
    )
    report["inventory"]["storeys"] = [
        dict(id=w.GlobalId, name=w.Name, elevation_m=w.Elevation * scale if w.Elevation is not None else None)
        for w in model.by_type("IfcBuildingStorey")
    ]
    report["inventory"]["spaces"] = []
    for space in model.by_type("IfcSpace"):
        storeys = [
            rel.RelatingObject.GlobalId
            for rel in space.Decomposes
            if rel.RelatingObject and rel.RelatingObject.is_a("IfcBuildingStorey")
        ]
        report["inventory"]["spaces"].append(dict(id=space.GlobalId, name=space.Name, storey_ids=storeys))
    if not request and not recognize:
        return []
    missing = set(request["panels"]) - walls.keys() if request else set()
    if missing:
        raise ValueError(f"unknown IFC wall IDs: {sorted(missing)}")
    for opening in model.by_type("IfcOpeningElement"):
        if len(opening.VoidsElements) != 1:
            raise ValueError("missing or ambiguous opening host")
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    settings.set("disable-opening-subtractions", True)
    # Request native coordinates explicitly. A project library can change the
    # kernel's default unit choice independently of IfcProject.UnitsInContext.
    settings.set("convert-back-units", True)
    if recognize:
        return _recognize(settings, walls, scale, report)
    from ifcopenshell.util.element import get_container

    result = []
    for key, config in request["panels"].items():
        panel = _panel(settings, walls[key], scale, config)
        storey = get_container(walls[key], ifc_class="IfcBuildingStorey")
        if storey:
            panel["storey_id"] = storey.GlobalId
        result.append(panel)
    return result
