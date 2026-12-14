"""Pattern: new-case. Read explicit IFC wall selections in project coordinates, without name heuristics."""

from __future__ import annotations

import math

import ifcopenshell
import ifcopenshell.geom
from ifcopenshell.util import shape, unit
import numpy as np
import shapely

from dt_ai.geometry.facade import axes

TOL = 1e-5  # metres, tessellation and coordinate roundoff only


def _solid(settings, item, scale, basis):
    """Check the wall frame before using projected extents. Sloped and curved surfaces stop."""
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
    if np.any(magnitude <= 1e-14) or np.any(np.abs(normals).max(axis=1) < magnitude * (1 - 1e-10)):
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
        if item is None or len(item.FillsVoids) != 1 or not (item.is_a("IfcWindow") or item.is_a("IfcDoor")):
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
    lo, hi, volume, vertices, triangles = _solid(settings, wall, scale, basis)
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
    gross = width * height * depth
    net = gross - depth * sum((x1 - x) * (z1 - z) for x, z, x1, z1 in (h["rect_m"] for h in holes))
    if not any(math.isclose(volume, v, rel_tol=1e-6) for v in (gross, net)):
        raise ValueError(f"unsupported wall profile at #{wall.id()}")
    if np.any(np.minimum(abs(vertices[:, 1] - lo[1]), abs(vertices[:, 1] - hi[1])) > TOL):
        raise ValueError(f"wall contains intermediate depth at #{wall.id()}")
    _check_skins(vertices - lo, triangles, hi - lo, holes)
    return dict(
        id=wall.GlobalId,
        origin_m=(lo @ basis).tolist(),
        outward=config["outward"],
        size_m=(hi - lo).tolist(),
        openings=sorted(holes, key=lambda h: h["rect_m"]),
    )


def read_panels(path, request, report):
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
    if not request:
        return []
    missing = set(request["panels"]) - walls.keys()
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
    return [_panel(settings, walls[key], scale, config) for key, config in request["panels"].items()]
