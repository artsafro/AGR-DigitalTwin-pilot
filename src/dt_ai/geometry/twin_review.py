"""Pattern: new-case. Read-only comparison of identified parts in a shared metre frame."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from html import escape
from itertools import product
from math import floor

import numpy as np
import shapely as sh

from dt_ai.core.io import digest, json_bytes
from dt_ai.geometry import facade, recognition, spatial_match


@dataclass
class Part:
    kind: str
    points: np.ndarray
    faces: list
    materials: list
    aperture: tuple | None = None  # opening envelope, host frame and depth, not a glass mesh

    @property
    def bounds(self):
        return np.array([self.points.min(0), self.points.max(0)])

    def prototype(self):
        # Preserve face boundaries, winding and material assignments. Translation only.
        local = (self.points - self.bounds[0]).round(9)
        local[local == 0] = 0
        shapes = []
        for face, material in zip(self.faces, self.materials, strict=True):
            coords = local[face].tolist()
            start = coords.index(min(coords))
            shapes.append([material, coords[start:] + coords[:start]])
        x, y, z = np.ptp(local, axis=0)
        recipe = dict(kind=self.kind + (":aperture" if self.aperture else ""), x_m=float(x), y_m=float(y), z_m=float(z),
                      material=sorted(set(self.materials)))
        data = dict(recipe=recipe, faces=sorted(shapes))
        if self.aperture:
            basis, depth = self.aperture
            data.update(host_depth_m=depth, basis=basis.tolist())
        return digest(json_bytes(data)), data


def label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError("expected nonempty component label")
    return value


def mesh(kind, vertices, faces, materials):
    if not all(isinstance(data, list) for data in (vertices, faces, materials)):
        raise ValueError("expected mesh arrays")
    points = np.array([[facade.number(v) for v in row] for row in vertices])
    if points.shape[1:] != (3,) or not faces or len(materials) != len(faces):
        raise ValueError("incomplete XYZ mesh or material assignments")
    used = set()
    for f in faces:
        if (not isinstance(f, list) or len(f) not in (3, 4) or
                any(type(i) is not int or not 0 <= i < len(points) for i in f) or len(set(f)) != len(f)):
            raise ValueError("expected triangle or quad indices")
        used.update(f)
        coords = points[f] - points[f[0]]
        normal = np.cross(coords[1], coords[2])
        if len(set(map(tuple, points[f]))) != len(f) or np.linalg.norm(normal) <= 1e-14:
            raise ValueError("degenerate mesh face")
        if len(f) == 4:
            flat = np.delete(coords, np.abs(normal).argmax(), axis=1)
            if (abs(coords[3] @ normal) > 1e-7 * np.linalg.norm(normal)
                    or not sh.Polygon(flat).is_valid):
                raise ValueError("triangulate nonplanar or invalid quads first")
    if len(used) != len(points):
        raise ValueError("unused vertices")
    return Part(label(kind), points, faces, list(map(label, materials)))


def panels(rows, materials=None):
    roles = {"wall": "wall", "reveal": "reveal"}
    if materials is not None:
        if (materials.keys() != roles.keys()
                or any(type(v) is not int or not 1 <= v <= 35 for v in materials.values())):
            raise ValueError("invalid wall and reveal material IDs")
        roles = {key: f"ID_{value:02d}" for key, value in materials.items()}
    for row in rows:
        facade.grid(row)
        basis, origin = facade.axes(row["outward"]), np.array(row["origin_m"])
        v, faces, ids, _ = facade._wall(row, roles)
        name = label(row["id"])
        yield name, mesh("wall", (np.asarray(v) @ basis + origin).tolist(), faces, ids)
        for op in row["openings"]:
            x, z, r, t = op["rect_m"]
            points = np.array([[x, 0, z], [r, 0, z], [r, 0, t], [x, 0, t]]) @ basis + origin
            yield name + "/" + label(op["id"]), Part(label(op["kind"]), points, [[0, 1, 2, 3]],
                                                     ["aperture"], (basis, row["size_m"][1]))


def _surface(part):
    # Count geometric edges, since FBX may split vertices at UV and material seams.
    edges = Counter()
    areas = defaultdict(float)
    moments = defaultdict(lambda: np.zeros(3))
    for face, material in zip(part.faces, part.materials, strict=True):
        xyz = part.points[face]
        keys = list(map(tuple, xyz))
        edges.update(tuple(sorted(pair)) for pair in zip(keys, keys[1:] + keys[:1]))
        # Signed fan contributions also handle simple concave planar quads.
        normals = np.cross(xyz[1:-1] - xyz[0], xyz[2:] - xyz[0])
        total = normals.sum(axis=0)
        weights = normals @ total / (2 * np.linalg.norm(total))
        areas[material] += float(weights.sum())
        moments[material] += weights @ ((xyz[0] + xyz[1:-1] + xyz[2:]) / 3)
    return (all(v == 2 for v in edges.values()), dict(areas),
            {k: moments[k] / areas[k] for k in areas})


def _surface_check(a, b, tolerance, flags):
    closed, areas, centres = _surface(a)
    if a is b:
        other_closed, other_areas, other_centres = closed, areas, centres
    else:
        other_closed, other_areas, other_centres = _surface(b)
    if closed != other_closed:
        flags.append("closure")
    if areas.keys() != other_areas.keys():
        flags.append("material_labels")
    deltas = {}
    for key in sorted(areas.keys() & other_areas.keys()):
        delta = float(np.abs(centres[key] - other_centres[key]).max()) * 1000
        deltas[key] = delta
        if (delta > tolerance + 1e-8 or
                abs(areas[key] ** .5 - other_areas[key] ** .5) * 1000 > 2 * tolerance + 1e-8):
            flags.append("surface:" + key)
    return dict(closed=[closed, other_closed], reference_m2=areas, candidate_m2=other_areas,
                centroid_delta_mm=deltas)


def _project(part, axes, *, splits=None):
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


def _view_key(a, b):
    """Two exact local meshes, retaining their displacement, face order and winding.

    Only reuse metrics on rectilinear geometry. Intersections of sloping edges
    may round differently after translation. No snap to the QA tolerance.
    """
    if max(len(a.faces), len(b.faces)) > 128:
        return None
    origin = np.floor(a.points[0])
    key = []
    for part in (a, b):
        local = part.points - origin
        if not np.array_equal(local + origin, part.points):
            return None
        # A diagonal or an inclined face takes the full projection path.
        for face in part.faces:
            xyz = local[face]
            if np.any(np.count_nonzero(xyz - xyz[[-1, *range(len(face)-1)]], axis=1) > 1):
                return None
        key.append((local.tobytes(), tuple(map(tuple, part.faces))))
    return tuple(key)


def _envelope(ref, other):
    # The source opening constrains the outer extent, not sash topology or glass placement.
    basis, depth = ref.aperture
    local = (other.points - ref.points[0]) @ basis.T
    x, y, z = local.min(0)
    r, back, t = local.max(0)
    box = np.array([[x, 0, z], [r, 0, z], [r, 0, t], [x, 0, t]]) @ basis + ref.points[0]
    return Part(other.kind, box, ref.faces, ref.materials), max(0., -y, back - depth)


def _diagram(row, views, frame):
    svg = []
    low, high = frame
    scale = 270 / max(high - low)
    for title, axes, layers in views:
        x, y = low[list(axes)]
        w, h = (high - low)[list(axes)] * scale
        paths = []
        for color, region in zip(("#cbd5e1", "#dc2626", "#0284c7"), layers, strict=True):
            for polygon in sh.get_parts(region):
                if polygon.geom_type != "Polygon" or polygon.is_empty:
                    continue
                path = ""
                for ring in (polygon.exterior, *polygon.interiors):
                    path += "M" + " ".join(f"{(u-x)*scale:.6f},{h-(v-y)*scale:.6f}" for u, v in ring.coords) + "Z"
                paths.append(f'<path fill="{color}" fill-rule="evenodd" d="{path}"/>')
        view = row["views"][title]
        areas = f'−{view["missing_m2"]:.6g} / +{view["extra_m2"]:.6g} m²'
        svg.append(f'<figure><figcaption>{title} · {areas}</figcaption><svg viewBox="-5 -5 {w+10} {h+10}">'
                   + "".join(paths) + "</svg></figure>")
    flags = ", ".join(row["flags"]) or "within limits"
    scope = row.get("scope", row["candidate_kind"] or row["source_kind"])
    delta = f' · max bound shift {row["bounds_error_mm"]:.5g} mm' if "bounds_error_mm" in row else ""
    if "elevation" in row:
        elevation = row["elevation"]
        delta += (f' · elevation missing {elevation["missing_m2"]:.6g} m²'
                  f' · overlap {elevation["overlap_m2"]:.6g} m²')
    title = row["id"]
    if "correspondence" in row:
        ids = row["correspondence"]
        target = " + ".join(ids["candidate_ids"]) if "candidate_ids" in ids else ids["candidate_id"]
        title = (ids["reference_id"] or "—") + " → " + (target or "—")
    return (f'<article><h3>{escape(title)} · {escape(flags)}</h3><p>{escape(scope)}{delta}</p>'
            f'<section>{"".join(svg)}</section></article>')


class _LocalLibrary:
    """Bound the optional analogue search when every part has a distinct recipe."""

    def __init__(self, inventory, tolerance):
        self.inventory = inventory
        self.tolerance = tolerance
        self.side = tolerance / 1000 + 1e-8
        self.bins = defaultdict(list)
        for token, entry in inventory.items():
            recipe = entry["recipe"]
            self.bins[recipe["kind"], self._cell(recipe)].append(token)

    def _cell(self, recipe):
        return tuple(floor(recipe[k] / self.side) for k in ("x_m", "y_m", "z_m"))

    def rank(self, token, recipe):
        if token in self.inventory:
            nearby = {token: self.inventory[token]}
        else:
            nearby = {}
            x, y, z = self._cell(recipe)
            for i, j, k in product((-1, 0, 1), repeat=3):
                keys = self.bins.get((recipe["kind"], (x+i, y+j, z+k)), ())
                if len(nearby) + len(keys) > spatial_match.MAX_NEIGHBOURS:
                    return dict(status="crowded", candidates=[])
                nearby.update((key, self.inventory[key]) for key in keys)
            nearby = {key: entry for key, entry in nearby.items()
                      if all(round(abs(entry["recipe"][field] - recipe[field]) * 1000, 5) <= self.tolerance
                             for field in ("x_m", "y_m", "z_m"))}
        return recognition.rank(recipe, nearby, token=token, tolerance_mm=self.tolerance)


def _prototype(part, cache):
    # Translation-only cache key uses unrounded coordinates and original face order.
    if cache is None or part.aperture or len(part.faces) > 64:
        return part.prototype()
    key = (part.kind, (part.points - part.points.min(0)).tobytes(),
           tuple(map(tuple, part.faces)), tuple(part.materials))
    if key not in cache:
        if len(cache) >= 256:
            return part.prototype()
        cache[key] = part.prototype()
    return cache[key]


def compare(reference, candidate, library, tolerance_mm, render=False, *, matching="id",
            alignment="none", assemblies=False, facade_depth_mm=0):
    tolerance = recognition.tolerance(tolerance_mm)
    metadata, assembled = {}, {}
    if type(assemblies) is not bool or alignment not in ("none", "auto"):
        raise ValueError("expected boolean assemblies and alignment none or auto")
    if (assemblies or alignment == "auto") and matching != "spatial":
        raise ValueError("alignment and assemblies require spatial matching")
    depth = recognition.tolerance(facade_depth_mm)
    if depth > 250 or (depth and not assemblies):
        raise ValueError("facade depth requires assemblies and at most 250 mm")
    if alignment == "auto":
        from dt_ai.geometry.twin_alignment import register
        candidate, metadata["alignment"] = register(reference, candidate)
    if assemblies:
        from dt_ai.geometry.twin_assemblies import collect
        original = candidate
        candidate, assembled, metadata["assembly_search"] = collect(reference, candidate, tolerance, depth)
    if matching == "spatial":
        pairs, metadata["matching"] = spatial_match.pair(reference, candidate)
        if assemblies:
            if any(k in assembled and ref != assembled[k]["reference_id"] for ref, k, _ in pairs):
                # Never hide a member inside a contested group.
                candidate, assembled = original, {}
                metadata["assembly_search"] = "conflict"
                pairs, metadata["matching"] = spatial_match.pair(reference, candidate)
            metadata["assemblies"] = assembled
    elif matching == "id":
        pairs = ((name, name, None) for name in sorted(reference.keys() | candidate.keys()))
    else:
        raise ValueError("expected matching id or spatial")
    cache = {} if matching == "spatial" else None
    inventory, groups = {}, defaultdict(list)
    by_shape, matches = defaultdict(set), {}
    infer = any(part.kind == "unclassified" for part in candidate.values())
    for name, part in sorted(library.items()):
        token, prototype = _prototype(part, cache)
        inventory[token] = {"recipe": prototype["recipe"]}
        groups[token].append(name)
        if infer and part.kind != "unclassified" and not part.aperture:
            by_shape[digest(json_bytes(prototype["faces"]))].add(part.kind)
    index = _LocalLibrary(inventory, tolerance) if matching == "spatial" else None
    rows, diagrams = [], []
    view_cache = {}
    used = set(reference)
    for ref_id, candidate_id, evidence in pairs:
        a, b = reference.get(ref_id), candidate.get(candidate_id)
        name = ref_id or candidate_id
        if ref_id is None:
            while name in used:
                name = "extra/" + name
            used.add(name)
        row = dict(id=name, source_kind=a.kind if a else None, candidate_kind=b.kind if b else None)
        flags = []
        if evidence:
            row["correspondence"] = evidence
        if candidate_id in assembled:
            group = assembled[candidate_id]
            evidence.update(candidate_ids=group["member_ids"], assembly_method=group["method"])
            row["kind_source"] = "assembly_members"
            if "elevation" in group:
                row.update(scope="facade-elevation", elevation=group["elevation"], kind_source="reference_host")
            if any(kind not in (a.kind, "unclassified") for kind in group["member_kinds"]):
                flags.append("assembly_type")
            if group["method"] not in ("same-faces", "planar-diagonal"):
                flags.append("assembly_review")
        if b:
            token, data = _prototype(b, cache)
            if b.kind == "unclassified" and not flags:
                kinds = by_shape[digest(json_bytes(data["faces"]))]
                if len(kinds) == 1:
                    b = replace(b, kind=next(iter(kinds)))
                    token, data = _prototype(b, cache)
                    row.update(candidate_kind=b.kind, kind_source="unique_library_shape")
                else:
                    flags.append("ambiguous_kind" if kinds else "unknown_kind")
            if candidate_id in assembled and flags:
                match = dict(status="unverified", candidates=[])
            else:
                if token not in matches:
                    matches[token] = (index.rank(token, data["recipe"]) if index else
                                      recognition.rank(data["recipe"], inventory, token=token, tolerance_mm=tolerance))
                match = matches[token]
            row.update(type_id=token, origin_m=b.bounds[0].tolist(), recipe=data["recipe"], match=match)
        if not a or not b:
            flags.append(evidence["status"] if evidence else ("missing" if a else "extra"))
        elif a.kind != b.kind:
            flags.append("kind")
        if a and b and a.aperture and not b.aperture:
            b, spill = _envelope(a, b)
            row.update(scope="opening-envelope", outside_host_mm=spill * 1000)
            if spill * 1000 > tolerance + 1e-8:
                flags.append("outside_host")
        elif a and b and b.aperture and not a.aperture:
            raise ValueError("use the opening envelope on the reference side")
        identical = bool(evidence and a and b and a.faces == b.faces and a.materials == b.materials
                         and np.array_equal(a.points, b.points))
        if a and b:
            error = float(np.abs(a.bounds - b.bounds).max() * 1000)
            row["bounds_error_mm"] = error
            if error > tolerance + 1e-8:
                flags.append("bounds")
            if a.aperture and b.aperture:
                if (abs(a.aperture[1] - b.aperture[1]) * 1000 > tolerance + 1e-8
                        or not np.allclose(a.aperture[0], b.aperture[0], rtol=0, atol=1e-9)):
                    flags.append("host")
            if not a.aperture:
                row["surfaces"] = _surface_check(a, a if identical else b, tolerance, flags)
        # For general quads validation of one dominant plane does not prove
        # validity in every projection. Keep the checks with or without HTML.
        trivial = identical and not render and (all(len(face) == 3 for face in a.faces)
                                               or np.any(np.ptp(a.points, axis=0) == 0))
        key = _view_key(a, b) if evidence and a and b and not trivial and not render else None
        cached = view_cache.get(key)
        row["views"] = {}
        views = []
        for title, axes in [("XZ", (0, 2)), ("YZ", (1, 2)), ("XY", (0, 1))]:
            if cached:
                metrics = cached[title]
                row["views"][title] = metrics.copy()
                if metrics["boundary_mm"] > tolerance + 1e-8:
                    flags.append(title)
                continue
            if trivial:
                row["views"][title] = dict(missing_m2=0., extra_m2=0., boundary_mm=0.)
                continue
            left = _project(a, axes) if a else sh.Polygon()
            if alignment == "auto" and b:
                splits = []
                right = _project(b, axes, splits=splits)
                if splits:
                    row.setdefault("triangulated_views", {})[title] = splits
            else:
                right = _project(b, axes) if b else sh.Polygon()
            minus, plus = left - right, right - left
            distance = None
            if a and b:
                # For an edge-on plate retain its projected line even if its area is zero.
                edges = [sh.MultiPoint(part.points[:, axes]).convex_hull if region.is_empty else region.boundary
                         for part, region in ((a, left), (b, right))]
                distance = float(sh.hausdorff_distance(*edges)) * 1000
            if distance is not None and distance > tolerance + 1e-8:
                flags.append(title)
            row["views"][title] = dict(missing_m2=minus.area, extra_m2=plus.area, boundary_mm=distance)
            if render:
                views.append((title, axes, (left & right, minus, plus)))
        if key is not None and not cached and len(view_cache) < 256:
            view_cache[key] = row["views"]
        row["flags"] = flags
        rows.append(row)
        if render:
            frame = np.vstack([part.points for part in (a, b) if part])
            diagrams.append(_diagram(row, views, (frame.min(0), frame.max(0))))
    note = ""
    confirm = metadata.get("assembly_search") in ("crowded", "conflict")
    if "alignment" in metadata:
        fit = metadata["alignment"]
        confirm = confirm or fit["requires_confirmation"]
        xyz = ", ".join(f"{v:.8g}" for v in fit["translation_m"])
        note = (f'<p>Candidate → reference · yaw {fit["yaw_deg"]:.8g}° · translation ({xyz}) m · '
                f'{fit["support"]} landmarks · residual ≤ {fit["max_residual_mm"]:.5g} mm</p>')
        if fit["requires_confirmation"]:
            note += "<strong>Confirm the proposed transform before interpreting aligned differences.</strong>"
    if metadata.get("assembly_search") in ("crowded", "conflict"):
        note += "<strong>Assembly search inconclusive. Showing individual parts.</strong>"
    html = ('<!doctype html><meta charset="utf-8"><title>AGR · Twin review</title>'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<style>body{font:16px system-ui;margin:auto;padding:4%;max-width:1060px;color:#152838;background:#f4f7fa}'
            'article{background:white;padding:1em;border-radius:14px;margin:20px 0;break-inside:avoid}'
            'h3{margin:0;overflow-wrap:anywhere}section{display:flex;flex-wrap:wrap}figure{flex:1 1 210px;margin:10px}'
            'figcaption{color:#334155;font-size:14px;text-align:center;padding-bottom:10px}'
            'svg{width:100%;height:230px}</style><h1>AGR · Twin review</h1>'
            f'<p>Selected components {len(rows)} · flagged {sum(bool(r["flags"]) for r in rows)} · '
            f'tolerance {tolerance:g} mm</p>'
            '<p>Grey = shared · <b style="color:#dc2626">red = missing</b> · '
            '<b style="color:#0284c7">blue = extra</b>. Local scale per part. Advisory only.</p>'
            + note + "".join(diagrams))
    return dict(status="review" if confirm or any(row["flags"] for row in rows) else "within_limits",
                tolerance_mm=tolerance, components=rows, prototypes=dict(groups), recipes=inventory, **metadata), html
