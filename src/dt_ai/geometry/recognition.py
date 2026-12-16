"""Read a straight elevation in its measured basis. Geometry, never object labels, determines type."""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import shapely as sh

from dt_ai.geometry import components, facade

# Remove Blender float32 noise at building-local coordinates. No nearest-size snapping.
DIGITS = 5
EPS = 2e-5
# Pilot search radius only. This never changes placement, topology or reusable identity.
SEARCH_MM = 10.0


def tolerance(value):
    mm = facade.number(value)
    if mm < 0:
        raise ValueError("negative survey tolerance")
    return mm


def rank(recipe, inventory, *, token=None, tolerance_mm=SEARCH_MM):
    """Same-kind suggestions only. Unknown fields stay unknown. No automatic substitution."""
    limit = tolerance(tolerance_mm)
    candidates = []
    for key, entry in inventory.items():
        other = entry["recipe"]
        if other["kind"] != recipe["kind"]:
            continue
        differences = [k for k in ("rows", "columns", "slats", "material", "standard_sha256")
                       if k in recipe and recipe[k] != other.get(k)]
        delta = {}
        for field, value in recipe.items():
            if not field.endswith("_m"):
                continue
            target = facade.number(other[field])
            if target < 0 or value < 0:
                raise ValueError("negative library or observed dimension")
            delta[field] = round(1000 * (target - value), 5)
        candidates.append(dict(type_id=key, delta_mm=delta, different=differences,
                               max_error_mm=max(map(abs, delta.values()))))
    candidates.sort(key=lambda c: (c["type_id"] != token, len(c["different"]),
                                   c["max_error_mm"], c["type_id"]))
    if not candidates:
        return dict(status="no_candidate", candidates=[])
    best = candidates[0]
    if token in inventory:
        status = "exact"
    elif best["different"]:
        status = "incompatible"
    elif best["max_error_mm"] > limit:
        status = "distant"
    elif len(candidates) > 1 and not candidates[1]["different"] and (
            candidates[1]["max_error_mm"] == best["max_error_mm"]):
        status = "ambiguous"
    else:
        status = "review"
    return dict(status=status, candidates=candidates[:3])


def _surfaces(faces):
    """Unions per coordinate plane, independent of triangulation and winding."""
    groups = defaultdict(list)
    for tri in faces:
        axes = np.flatnonzero(np.ptp(tri, axis=0) < EPS)
        if len(axes) != 1:
            raise ValueError("non-orthogonal or degenerate component")
        axis = int(axes[0])
        poly = sh.Polygon(np.delete(tri, axis, axis=1))
        if not poly.is_valid or poly.area <= 0:
            raise ValueError("invalid face")
        groups[axis, round(float(tri[0, axis]), DIGITS)].append(poly)
    planes = {}
    for key, polygons in groups.items():
        union = sh.union_all(polygons)
        if abs(union.area - sum(x.area for x in polygons)) > 1e-7:
            raise ValueError("overlapping source faces")
        planes[key] = union
    return planes


def _bounds(mesh, origin, basis):
    t = np.asarray(mesh["triangles_m"], dtype=float)
    if t.ndim != 3 or t.shape[1:] != (3, 3) or not len(t) or not np.isfinite(t).all():
        raise ValueError("invalid triangle coordinates")
    if len(t) != len(mesh["materials"]):
        raise ValueError("incomplete material assignments")
    t = np.round((t - origin) @ basis.T, DIGITS)
    lo, hi = t.min(axis=(0, 1)), t.max(axis=(0, 1))
    return lo, hi, t


def _rect(bounds):
    lo, hi, _ = bounds
    return [float(lo[0]), float(lo[2]), float(hi[0]), float(hi[2])]


def _window(bounds, row):
    lo, hi, t = bounds
    if lo[1] < 0 or hi[1] > row["reveal_m"] + EPS:
        raise ValueError("window outside reveal")
    front = _surfaces(t).get((1, float(lo[1])))
    if not isinstance(front, sh.Polygon) or not front.interiors:
        raise ValueError("cannot prove frame division from face geometry")
    cells = [sh.Polygon(hole) for hole in front.interiors]
    if any(abs(cell.envelope.area - cell.area) > 1e-7 for cell in cells):
        raise ValueError("nonrectangular clear light")
    xs = {(cell.bounds[0], cell.bounds[2]) for cell in cells}
    zs = {(cell.bounds[1], cell.bounds[3]) for cell in cells}
    if len(xs) * len(zs) != len(cells):
        raise ValueError("irregular window division")
    return dict(columns=len(xs), rows=len(zs), inset_m=float(lo[1]))


def _box(bounds):
    lo, hi, faces = bounds
    surfaces = _surfaces(faces)
    if len(surfaces) != 6 or np.any(hi - lo <= EPS):
        raise ValueError("attachment is not a closed box")
    for axis in range(3):
        rect = sh.box(*np.delete(lo, axis), *np.delete(hi, axis))
        for level in (lo[axis], hi[axis]):
            face = surfaces.get((axis, float(level)))
            if face is None or face.symmetric_difference(rect).area > 1e-7:
                raise ValueError("partial box or unsupported profile")


def _assemblies(boxes):
    """Join touching solids. A partial cage must not become separate decorative elements."""
    ids = sorted(boxes)
    tree = sh.STRtree([sh.box(*_rect(boxes[i])) for i in ids])
    left = set(ids)
    for seed in ids:
        if seed not in left:
            continue
        left.remove(seed)
        group = [seed]
        for idx in group:
            lo, hi, _ = boxes[idx]
            for j in tree.query(sh.box(*_rect(boxes[idx])).buffer(EPS)):
                other = ids[j]
                if other in left:
                    low, high, _ = boxes[other]
                    if low[1] <= hi[1] + EPS and high[1] >= lo[1] - EPS:
                        left.remove(other)
                        group.append(other)
        yield sorted(group)


def _attachment(group, boxes, openings, materials):
    ids = {mid for name in group for mid in materials[name]}
    if len(ids) != 1 or any(k is not None and (type(k) is not int or not 1 <= k <= 35) for k in ids):
        raise ValueError("attachment requires one known AGR material")
    lo = np.min([boxes[i][0] for i in group], axis=0)
    hi = np.max([boxes[i][1] for i in group], axis=0)
    if abs(hi[1]) > EPS:
        raise ValueError("detached projection")
    w, depth, h = hi - lo
    item = dict(material=ids.pop(), rect_m=_rect((lo, hi, None)), depth_m=float(-lo[1]))
    if len(group) > 1:
        base = [boxes[i] for i in group if abs(boxes[i][0][2]-lo[2]) <= EPS]
        if len(group) < 4 or len(base) != 1:
            raise ValueError("unknown multipart attachment")
        item.update(kind="basket", slats=len(group)-3,
                    thickness_m=round(float(base[0][1][2] - lo[2]), DIGITS))
        # Each slat must map unambiguously to a different slot. A missing member
        # must not be explained away by stretching the pitch of all the others.
        t, count = item["thickness_m"], item["slats"]
        pitch = (h - t) / count
        slats = sorted((boxes[i][0][2]-lo[2], boxes[i][1][2]-lo[2]) for i in group
                       if boxes[i][0][2] > lo[2]+t+EPS)
        if (len(slats) != count or any(abs(z-j*pitch) >= pitch/2
                                       for j, (z, _) in enumerate(slats, 1))
                or any(a[1] > b[0]+EPS for a, b in zip(slats, slats[1:]))):
            raise ValueError("ambiguous or overlapping basket members")
    elif h > w and h > depth:
        item.update(kind="decor")
    else:
        # A single thin horizontal plate is meaningful only relative to a measured opening.
        relations = []
        for a, b, c, d in openings:
            if lo[0] <= a + EPS and hi[0] >= c - EPS and w > h:
                if 0 <= lo[2] - d <= h + EPS:
                    relations.append("cornice")
                if 0 <= b - hi[2] <= h + EPS and depth > h:
                    relations.append("balcony_slab")
        if len(relations) != 1:
            raise ValueError("ambiguous horizontal projection")
        item["kind"] = relations[0]
    return item


def _verify_shapes(plan, sources, bounds, origin, basis, materials):
    """Reconstruct and compare all surfaces, including every slat and internal window plane."""
    local, labels = defaultdict(list), defaultdict(list)
    for mesh in components._place(plan, representatives=False):
        xyz = (np.asarray(mesh["vertices"]) - origin) @ basis.T
        labels[mesh["target"]].extend(mesh["material_ids"])
        local[mesh["target"]].extend(np.round(xyz[mesh["triangles"]], DIGITS))
    errors = {}
    for index, names in enumerate(sources):
        worst = 0.0
        # Separate solids can have coincident contact faces. Compare one solid at a time.
        if len(names) == 1 and len(set(labels[index])) > 1 and None not in materials[names[0]]:
            name, = names
            # Equal polygons with swapped material assignments must never count as exact matches.
            ids = np.array(materials[name], dtype=object)
            expected_ids = np.asarray(labels[index])
            if set(ids) != set(expected_ids):
                raise ValueError("unknown or changed window materials")
            pairs = [(bounds[name][2][ids == mid], np.asarray(local[index])[expected_ids == mid])
                     for mid in sorted(set(ids))]
        else:
            pairs = _part_pairs(plan, index, names, bounds, local[index])
        for source, generated in pairs:
            a, b = _surfaces(source), _surfaces(generated)
            if len(a) != len(b):
                raise ValueError(f"plane count changed: {names[0]}")
            for (axis, x), (direction, y) in zip(sorted(a), sorted(b), strict=True):
                first, second = a[axis, x], b[direction, y]
                if axis != direction:
                    raise ValueError(f"plane orientation changed: {names[0]}")
                error = max(abs(x-y), first.boundary.hausdorff_distance(second.boundary))
                # A matching outline alone does not prove coverage of the interior.
                radius = max(EPS, error) + 1e-10
                if not first.buffer(radius).covers(second) or not second.buffer(radius).covers(first):
                    raise ValueError(f"surface coverage changed: {names[0]}")
                worst = max(worst, error)
        if worst > EPS + 1e-10:
            errors[index] = round(worst * 1000, 5)
    return errors


def _part_pairs(plan, index, names, bounds, triangles):
    actual = sorted([bounds[n][2] for n in names], key=lambda t: tuple(t.min(axis=(0, 1))))
    sample = plan["samples"][plan["targets"][index]["type_id"]]
    sizes = [sum(len(f)-2 for f in part["faces"]) for part in sample["parts"]]
    expected = np.split(np.asarray(triangles), np.cumsum(sizes)[:-1])
    expected.sort(key=lambda t: tuple(t.min(axis=(0, 1))))
    return zip(actual, expected, strict=True)


def recognize(scene, measurements, side, standard, library=None, *, tolerance_mm=SEARCH_MM):
    """Recover an explicit review spec from a single measured band of world-metre meshes."""
    limit = tolerance(tolerance_mm)
    if scene["units"] != "m":
        raise ValueError("expected world metres")
    lo, hi, length, origin, basis, station = facade.elevation_frame(measurements, side)
    rows = [r for r in measurements["openings"] if r["side"] == side]
    openings = [[r["s0"]-station, r["bottom_m"]-lo, r["s1"]-station, r["top_m"]-lo] for r in rows]
    bounds, materials, skipped, boxes, windows = {}, {}, [], {}, {}
    for mesh in scene["meshes"]:
        name = mesh["source"]
        if not name or name in bounds:
            raise ValueError("missing or duplicate mesh identity")
        bounds[name] = _bounds(mesh, origin, basis)
        low, high, _ = bounds[name]
        materials[name] = mesh["materials"]
        if (high[0] <= 0 or low[0] >= length or high[2] <= 0 or low[2] >= hi-lo
                or (low[1] >= -EPS and high[1] > max((r["reveal_m"] for r in rows), default=0)+EPS)):
            skipped.append(name)
            continue
        if low[1] < -EPS:
            _box(bounds[name])
            boxes[name] = bounds[name]
        else:
            matches = [i for i, rect in enumerate(openings)
                       if np.allclose(_rect(bounds[name]), rect, atol=EPS, rtol=0)]
            if len(matches) != 1 or matches[0] in windows:
                raise ValueError(f"ambiguous or unmeasured window: {name}")
            windows[matches[0]] = name
    if not rows or len(windows) != len(rows):
        raise ValueError("missing window geometry")
    layouts = {row["window"]: _window(bounds[windows[i]], row) for i, row in enumerate(rows)}
    groups = list(_assemblies(boxes))
    groups.sort(key=lambda g: tuple(np.min([boxes[n][0] for n in g], axis=0)))
    items = [_attachment(g, boxes, openings, materials) for g in groups]
    spec = dict(side=side, layouts=layouts, cornice=None, attachments=items)
    # The geometry generator needs a working slot even for a colourless cuboid.
    # This scratch value cannot enter a proposed spec, library match or accepted copy.
    geometry = dict(spec, attachments=[dict(item, material=1) if item["material"] is None else item
                                       for item in items])
    plan = components.classify(measurements, geometry, standard, library)
    sources = [[windows[i]] for i in range(len(rows))] + groups
    errors = _verify_shapes(plan, sources, bounds, origin, basis, materials)
    inventory = components._inventory(library)
    matches, target_types, missing = {}, [], []
    deviations = []
    for index, (target, names) in enumerate(zip(plan["targets"], sources, strict=True)):
        token = key = target["type_id"]
        recipe = plan["samples"][token]["recipe"].copy()
        if any(None in materials[name] for name in names):
            missing.extend(names)
            recipe.pop("material", None)
            key = components.digest(dict(unverified_material=recipe))
            token = None
        if index in errors:
            # An irregular instance must never inherit its prototype's exact match.
            key = components.digest(dict(prototype=key, observed=[bounds[n][2].tolist() for n in names]))
            deviations.append(dict(target=index, sources=names, max_surface_error_mm=errors[index],
                                   within_tolerance=errors[index] <= limit))
            token = None
        if key not in matches:
            match = rank(recipe, inventory, token=token, tolerance_mm=limit)
            if index in errors and errors[index] > limit:
                match["status"] = "outside_tolerance"
            matches[key] = dict(recipe=recipe, **match)
        target_types.append(key)
    return dict(spec=spec, tolerance_mm=limit, deviations=deviations, matches=matches, sources=sources, skipped=skipped,
                missing_materials=missing, target_types=target_types)
