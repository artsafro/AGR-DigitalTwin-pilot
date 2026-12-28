"""Pattern: new-case. Rebuild selected elevations as diagnostic AGR mesh dumps.

Panel coordinates are X along the facade, Y into the wall and Z up, in metres.
The opening schedule is measured. Frame layout is an explicit draft parameter.
"""

from __future__ import annotations

from collections import Counter
from functools import partial
import json
import math

import numpy as np

from dt_ai.geometry import assemblies
from dt_ai.geometry.assemblies import number, projection_box


def axes(outward):
    if not isinstance(outward, list) or len(outward) != 2:
        raise ValueError("expected outward XY unit vector")
    x, y = map(number, outward)
    if abs(math.hypot(x, y) - 1) > 1e-8:
        raise ValueError("expected outward XY unit vector")
    return np.array([[-y, x, 0.0], [-x, -y, 0.0], [0.0, 0.0, 1.0]])


def _mesh(name, verts, polygons, ids, basis, origin):
    triangles, materials = [], []
    for face, mid in zip(polygons, ids, strict=True):
        for i in range(1, len(face) - 1):
            triangles.append([face[0], face[i], face[i + 1]])
            materials.append(mid)
    points = np.asarray(verts) @ basis + origin
    _validate_points(points, triangles, name)
    return dict(
        name=name,
        vertices=points.tolist(),
        polygons=polygons,
        polygon_sizes=list(map(len, polygons)),
        triangles=triangles,
        material_ids=materials,
    )


def _validate_points(points, triangles, name, *, stored=None):
    # Blender stores vertex positions as float32. Reject collapsed facets before export.
    # An expanded FBX rounds final positions. A linked object rounds each operand first.
    representations = [points, points.astype(np.float32).astype(float)]
    if stored is not None:
        representations.append(stored.astype(float))
    for positions in representations:
        if not np.isfinite(positions).all() or (positions is not points and np.max(abs(positions - points)) > 0.001):
            raise ValueError("mesh loses over 1 mm of precision, set mesh_origin_m near the building")
        a, b, c = np.moveaxis(positions[..., triangles, :], -2, 0)
        if np.any(np.linalg.norm(np.cross(b - a, c - a), axis=-1) <= 1e-14):
            raise ValueError(f"degenerate triangle after placement in {name}")


def grid(panel):
    axes(panel["outward"])
    origin = panel["origin_m"]
    if not isinstance(origin, list) or len(origin) != 3:
        raise ValueError("expected XYZ origin")
    for value in origin:
        number(value)
    width, depth, height = map(number, panel["size_m"])
    if min(width, depth, height) <= 0:
        raise ValueError("nonpositive wall dimensions")
    xs, zs = {0.0, width}, {0.0, height}
    holes = []
    for op in panel["openings"]:
        a, b, c, d = map(number, op["rect_m"])
        if not (0 < a < c < width and 0 <= b < d < height):
            raise ValueError(f"opening {op['id']} outside panel or touching its end or top")
        xs.update((a, c))
        zs.update((b, d))
        holes.append((a, b, c, d))
    if len(xs) * len(zs) > 300_000:
        raise ValueError("split elevation into smaller panels before gridding")
    xs, zs = sorted(xs), sorted(zs)
    xi = {v: i for i, v in enumerate(xs)}
    zi = {v: i for i, v in enumerate(zs)}
    filled = np.ones((len(xs) - 1, len(zs) - 1), dtype=bool)
    for a, b, c, d in holes:
        region = filled[xi[a] : xi[c], zi[b] : zi[d]]
        if not region.all():
            raise ValueError("overlapping openings")
        region[:] = False
    area = width * height - math.fsum((c - a) * (d - b) for a, b, c, d in holes)
    if "profiles_m" in panel:
        _profile_sections(panel)
    return xs, zs, filled, area


def _check_edges(faces):
    edges = Counter((a, b) for f in faces for a, b in zip(f, f[1:] + f[:1]))
    if any(count != 1 or edges[b, a] != 1 for (a, b), count in edges.items()):
        raise ValueError("non-manifold wall or touching corners")


def valley(profiles, size):
    """One re-entrant roof corner. The missing height is the smaller of two linear drops."""
    width, depth, height = size
    for side, profile in enumerate(profiles):
        if len(profile) != 5 or len(profiles[1 - side]) != 4:
            continue
        for high in (0.0, width):
            far = width - high
            middle = [(x, z) for x, z in profile if 0 < x < width and 0 < z < height]
            if len(middle) != 1:
                continue
            x, z = middle[0]
            expected = {(0.0, 0.0), (width, 0.0), (high, height), (x, z), (far, z)}
            rectangle = {(0.0, 0.0), (width, 0.0), (0.0, height), (width, height)}
            if set(map(tuple, profile)) != expected or set(map(tuple, profiles[1 - side])) != rectangle:
                continue
            run = abs(high - x)
            volume = width * height * depth - (height - z) * depth * (width / 2 - run / 6)
            a, b, c = ((high, height), side), ((x, z), side), ((far, z), side)
            d, e = ((far, height), 1 - side), ((high, height), 1 - side)
            faces = [[a, b, e], [b, c, d, e]]
            if bool(side) != (high != 0):
                faces = [face[::-1] for face in faces]
            return volume, faces, (side, high, run, height - z)
    raise ValueError("unsupported concave transition")


def _profile_sections(panel):
    """Return finished skins and analytic volume. Unequal skins define a convex loft."""
    import shapely as sh

    front, back = [sh.Polygon(points) for points in panel["profiles_m"]]
    depth = panel["size_m"][1]
    if any(not p.is_valid or p.area <= 0 for p in (front, back)):
        raise ValueError("invalid elevation")
    if not front.equals(back):
        if panel["openings"]:
            raise ValueError("unequal skins require unperforated profiles")
        if any(not p.equals(p.convex_hull) for p in (front, back)):
            return front, back, valley(panel["profiles_m"], panel["size_m"])[0]
        a, b = [np.asarray(p.exterior.coords[:-1]) for p in (front, back)]
        if len(a) * len(b) > 10000:
            raise ValueError("too many loft vertices")
        mid = sh.MultiPoint(((a[:, None] + b[None, :]) / 2).reshape(-1, 2)).convex_hull
        volume = depth * (front.area + 4 * mid.area + back.area) / 6
        return front, back, volume
    net = front
    for opening in panel["openings"]:
        cut = sh.box(*opening["rect_m"])
        if not net.covers(cut):
            raise ValueError("opening crosses elevation profile")
        net = net.difference(cut)
    if net.geom_type != "Polygon" or not net.is_valid:
        raise ValueError("openings split elevation")
    return net, net, depth * net.area


def profile_volume(*, profiles_m, openings, size_m):
    """Analytic net volume in cubic metres, including the effect of declared openings."""
    return _profile_sections(dict(profiles_m=profiles_m, openings=openings, size_m=size_m))[2]


def check_loft_points(*, skins, depth_m, vertices, tolerance_m):
    """Reject points beyond a supporting plane of two convex wall skins."""
    import shapely

    rings = [list(shapely.orient_polygons(p).exterior.coords[:-1]) for p in skins]
    if max(map(len, rings)) > 100:
        raise ValueError("too many loft vertices")
    for face in _loft_sides(rings):
        a, b, c = [np.array([x, depth_m * side, z]) for (x, z), side in face[:3]]
        normal = np.cross(b - a, c - a)
        if np.any((vertices - a) @ normal > tolerance_m * np.linalg.norm(normal)):
            raise ValueError("point outside wall profile")


def _loft_sides(rings):
    """Match each directed edge to the supporting point or edge on the opposite face."""
    for side in (0, 1):
        ring, other = rings[side], rings[1 - side]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            x, z = a
            dx, dz = b[0] - x, b[1] - z
            distance = [((u - x) * dz - (v - z) * dx) / math.hypot(dx, dz) for u, v in other]
            top = max(distance)
            support = [p for p, d in zip(other, distance) if top - d < 1e-9]
            if len(support) > 2:
                raise ValueError("ambiguous loft edge")
            if len(support) == 2 and side:
                continue
            support.sort(key=lambda p: p[0] * dx + p[1] * dz)
            face = [(a, side), *((p, 1 - side) for p in support), (b, side)]
            yield face[::-1] if side else face


def _profile_wall(panel, materials):
    import shapely as sh

    front, back, _ = _profile_sections(panel)
    depth = panel["size_m"][1]
    vertices, index, faces, ids = [], {}, [], []

    def add(points, role="wall"):
        face = []
        for (x, z), side in points:
            point = (x, depth * side, z)
            if point not in index:
                index[point] = len(vertices)
                vertices.append(point)
            face.append(index[point])
        faces.append(face)
        ids.append(materials[role])

    for side, p in enumerate((front, back)):
        for tri in sh.constrained_delaunay_triangles(p).geoms:
            coords = list(sh.orient_polygons(tri, exterior_cw=bool(side)).exterior.coords[:-1])
            add([(pt, side) for pt in coords])
    if front.equals(back):
        gross = sh.Polygon(panel["profiles_m"][0])
        oriented = sh.orient_polygons(front)
        for ring in [oriented.exterior, *oriented.interiors]:
            for a, b in zip(ring.coords, ring.coords[1:]):
                role = "wall" if gross.boundary.covers(sh.LineString([a, b])) else "reveal"
                add([(a, 0), (a, 1), (b, 1), (b, 0)], role)
    else:
        rings = [list(sh.orient_polygons(p).exterior.coords[:-1]) for p in (front, back)]
        concave = any(not p.equals(p.convex_hull) for p in (front, back))
        for face in _loft_sides(rings):
            if not concave or any(point[1] == 0 for point, side in face):
                add(face)
        if concave:
            for face in valley(panel["profiles_m"], panel["size_m"])[1]:
                add(face)
    _check_edges(faces)
    return vertices, faces, ids, front.area


def _wall(panel, materials, compact=False):
    xs, zs, filled, area = grid(panel)
    if "profiles_m" in panel:
        return _profile_wall(panel, materials)
    if compact and panel["openings"]:
        # Keep grid validation. Triangulate the two perforated skins before assigning UVs.
        w, _, h = panel["size_m"]
        ring = [(0, 0), (w, 0), (w, h), (0, h)]
        return _profile_wall(dict(panel, profiles_m=[ring, ring]), materials)
    depth = panel["size_m"][1]
    vertices, lookup, faces, ids = [], {}, [], []

    def vertex(x, y, z):
        point = x, y, z
        if point not in lookup:
            lookup[point] = len(vertices)
            vertices.append(point)
        return lookup[point]

    for i, j in zip(*np.nonzero(filled)):
        x0, x1, z0, z1 = xs[i], xs[i + 1], zs[j], zs[j + 1]
        ring = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
        front, back = [[vertex(x, y, z) for x, z in ring] for y in (0.0, depth)]
        faces.extend((front, back[::-1]))
        ids.extend([materials["wall"]] * 2)
        for k, (u, v) in enumerate(((i, j - 1), (i + 1, j), (i, j + 1), (i - 1, j))):
            outer = not (0 <= u < filled.shape[0] and 0 <= v < filled.shape[1])
            if outer or not filled[u, v]:
                end = (k + 1) % 4
                faces.append([front[k], back[k], back[end], front[end]])
                ids.append(materials["wall" if outer else "reveal"])
    _check_edges(faces)
    return vertices, faces, ids, area


def _frame(core, standard, width, height, columns, rows, variant):
    entry = core.draft_entry({"w": width, "h": height}, standard)
    family = standard["families"][entry["family"]]
    margin, bar = family["face_m"], family["impost_m"]

    def spans(length, n):
        clear = (length - 2 * margin - (n - 1) * bar) / n
        if clear < standard["criteria"]["min_glass_side_m"]:
            raise ValueError("window subdivision leaves a pane below the library minimum")
        for i in range(n):
            start = margin + i * (clear + bar)
            yield start, start + clear

    entry.update(
        id="draft",
        width_m=width,
        height_m=height,
        sections=columns,
        transoms=rows - 1,
        panes_m=[[a, b, c, d] for a, c in spans(width, columns) for b, d in spans(height, rows)],
    )
    result = core.build_type(entry, standard, {"variant": variant})
    if (
        result["status"] != "ok"
        or result["dropped_fields"]
        or len(result["parts"]["glass"]) != (columns * rows if variant == "vpm" else 0)
    ):
        raise ValueError(f"window rejected by library: {result['why']}")
    return result


def _layout(win):
    if not isinstance(win, dict) or set(win) != {"columns", "rows", "inset_m"}:
        raise ValueError("expected columns, rows and inset_m")
    cols, rows, inset = win["columns"], win["rows"], number(win["inset_m"])
    if inset < 0 or any(type(n) is not int or not 1 <= n <= 32 for n in (cols, rows)):
        raise ValueError("invalid frame inset or subdivision")
    return cols, rows, inset


def projection_slots(items, panel, *, kinds=('balcony_slab', 'cornice')):
    """Explicit rectangular attachments. Test their full contact area on the outer skin."""
    import shapely as sh

    if not isinstance(items, list):
        raise ValueError("expected a list of projections")
    if not items:
        return
    width, _, height = panel["size_m"]
    skin = sh.Polygon(panel["profiles_m"][0]) if "profiles_m" in panel else sh.box(0, 0, width, height)
    occupied = sh.union_all([sh.box(*op["rect_m"]) for op in panel["openings"]])
    available = skin.difference(occupied)
    for j, item in enumerate(items):
        if not isinstance(item, dict) or set(item) != {"kind", "rect_m", "depth_m", "material"}:
            raise ValueError("expected kind, rect_m, depth_m and material")
        kind = item["kind"]
        if kind not in kinds:
            raise ValueError("unknown projection kind")
        a, b, c, d = map(number, item["rect_m"])
        depth, mid = number(item["depth_m"]), item["material"]
        if a >= c or b >= d or depth <= 0 or type(mid) is not int or not 1 <= mid <= 35:
            raise ValueError("invalid projection dimensions or material")
        patch = sh.box(a, b, c, d)
        if not available.covers(patch):
            raise ValueError("projection outside wall or overlaps an opening or another projection")
        available = available.difference(patch)
        yield j, kind, (a, b, c, d), depth, mid


def _projections(items, panel, index, basis, pos):
    for j, kind, rect, depth, mid in projection_slots(items, panel):
        box = projection_box(rect, depth, mid)
        yield _mesh(f"{kind}_{index}_{j}", box["verts"], box["faces"], box["mat_ids"], basis, pos)


def build(panels, cfg, standard, *, run=None, instances=False):
    """Rebuild each panel independently. Keep source IDs in the schedule, never in output paths."""
    from adapters.max.agr_tools import windowgen_core as core

    variant = cfg.get("variant", "vpm")
    if variant not in ("npm", "vpm"):
        raise ValueError("expected npm or vpm window variant")
    compact = cfg.get("compact", False)
    if type(compact) is not bool or (compact and variant != "npm"):
        raise ValueError("compact requires an NPM variant and a boolean")
    projections = cfg.get("projections", {})
    if not isinstance(projections, dict) or set(projections) - {p["id"] for p in panels}:
        raise ValueError("unknown panel projection")
    mat = cfg["materials"]
    overrides = cfg.get("panel_windows", {})
    if not isinstance(overrides, dict) or set(overrides) - {p["id"] for p in panels}:
        raise ValueError("unknown panel window override")
    defaults = _layout(cfg["windows"])
    if (
        not isinstance(mat, dict)
        or set(mat) != {"wall", "reveal"}
        or any(type(v) is not int or not 1 <= v <= 35 for v in mat.values())
    ):
        raise ValueError("wall and reveal require working material IDs 1-35")
    offset = cfg.get("mesh_origin_m", [0, 0, 0])
    if not isinstance(offset, list) or len(offset) != 3:
        raise ValueError("expected XYZ mesh origin")
    offset = np.asarray(list(map(number, offset)))
    types = {}

    def make_panel(panel, layout, items):
        # Keep the cached part names independent of the current panel ordering.
        meshes = []
        cols, rows, inset = layout
        basis = axes(panel["outward"])
        pos = np.asarray(list(map(number, panel["origin_m"])))
        if pos.shape != (3,):
            raise ValueError("expected XYZ origin")
        verts, faces, ids, area = _wall(panel, mat, compact)
        pos = np.zeros(3) if instances else pos - offset
        wall = _mesh("wall_{index}", verts, faces, ids, basis, pos)
        meshes.append(wall)
        # Verify the actual transformed output triangles against the analytic cut area.
        a, b, c = (np.asarray(wall["vertices"]) - pos)[wall["triangles"]].transpose(1, 0, 2)
        volume = np.einsum("ij,ij->", a, np.cross(b, c)) / 6
        expected = _profile_sections(panel)[2] if "profiles_m" in panel else area * panel["size_m"][1]
        if not math.isclose(volume, expected, rel_tol=1e-7, abs_tol=1e-9):
            raise ValueError("wall volume mismatch")
        panes = 0
        for j, op in enumerate(panel["openings"]):
            if op["kind"] == "assembly":
                if "assembly" not in op:
                    raise ValueError("missing assembly recipe")
                x, z, right, top = op["rect_m"]
                recipe = op["assembly"]
                key = ("assembly", right-x, top-z, panel["size_m"][1],
                       json.dumps(recipe, sort_keys=True, allow_nan=False))
                if key not in types:
                    types[key] = assemblies.generate(recipe, right-x, top-z, panel["size_m"][1])
                part = types[key]
                anchor = [x, 0, z]
                mesh = _mesh(f"{recipe['kind']}_{{index}}_{j}", part["verts"], part["faces"],
                             part["mat_ids"], basis, pos if instances else pos + anchor @ basis)
                if instances:
                    mesh["anchor"] = anchor
                meshes.append(mesh)
                panes += part["panes"]
                continue
            if "assembly" in op:
                raise ValueError("assembly recipe requires kind=assembly")
            if op["kind"] in ("door", "void"):
                continue
            if op["kind"] != "window":
                raise ValueError(f"unknown opening kind: {op['kind']}")
            x, z, right, top = op["rect_m"]
            key = right - x, top - z, cols, rows
            if key not in types:
                types[key] = _frame(core, standard, *key, variant)
            frame = types[key]
            if inset + frame["depth_m"] > panel["size_m"][1] + 1e-8:
                raise ValueError("frame exceeds wall depth")
            panes += len(frame["parts"]["glass"])
            meshes.append(
                _mesh(
                    f"window_{{index}}_{j}",
                    frame["verts"],
                    frame["faces"],
                    frame["mat_ids"],
                    basis,
                    pos if instances else pos + np.array([x, inset, z]) @ basis,
                )
            )
            if instances:
                meshes[-1]["anchor"] = [x, inset, z]
        meshes.extend(_projections(items, panel, "{index}", basis, pos))
        check = dict(id=panel["id"], net_area_m2=area, volume_m3=float(volume), panes=panes)
        if instances:
            check["expected"] = expected
        return meshes, check

    if instances:
        return _instances(panels, offset, defaults, overrides, projections, make_panel)

    meshes, checks = [], []
    for i, panel in enumerate(panels):
        name = panel["id"]
        layout = _layout(overrides[name]) if name in overrides else defaults
        items = projections.get(name, [])
        if run is None or not run.active:
            parts, check = make_panel(panel, layout, items)
        else:
            inputs = [panel, layout, items, mat, offset.tolist(), variant, compact, standard]
            parts, check = run.cached("panel", name, inputs, (__file__, core.__file__, assemblies.__file__),
                                      partial(make_panel, panel, layout, items))
        for part in parts:
            part["name"] = part["name"].format(index=i)
        meshes.extend(parts)
        checks.append(check)
    return dict(source="facade-review", units="m", meshes=meshes, helpers=[]), checks


def elevation_frame(report, side):
    """Measured wall-local coordinate system, X along, Y inwards, Z up."""
    ring = np.array([[number(x), number(y)] for x, y in report["contour_xy_m"]])
    if type(side) is not int or not 0 <= side < len(ring):
        raise ValueError("invalid elevation side")
    lo, hi = map(number, report["floor_m"])
    edges = np.roll(ring, -1, axis=0) - ring
    lengths = np.linalg.norm(edges, axis=1)
    length = float(lengths[side])
    if length <= 0 or hi <= lo:
        raise ValueError("empty elevation")
    tangent = edges[side] / length
    basis = axes([float(tangent[1]), float(-tangent[0])])
    origin = np.array([*ring[side], lo])
    station = float(lengths[:side].sum())
    return lo, hi, length, origin, basis, station


def measured_panel(report, side, layouts, *, cornice=None):
    """Validate one band once, before building either study meshes or first pieces."""
    if (report["schema"] != "agr-body-measurement/1" or report["unmatched_windows"]
            or report["unmatched_wall_openings"] or report["unmeasured_aperture_spans"]
            or report["matched"] != report["window_count"] or len(report["openings"]) != report["matched"]):
        raise ValueError("incomplete wall measurement")
    if len({r["window"] for r in report["openings"]}) != report["matched"]:
        raise ValueError("repeated source reference")
    rows = [r for r in report["openings"] if r["side"] == side]
    if not rows or len(rows) != len(layouts) or {r["window"] for r in rows} != set(layouts):
        raise ValueError("each measured window on the side needs its own layout")
    lo, hi, length, origin, basis, station = elevation_frame(report, side)
    tangent = basis[0, :2]
    openings, items, seats = [], [], []
    if cornice is not None:
        extension, clearance, height, projection = map(number, cornice)
        if min(extension, clearance) < 0 or min(height, projection) <= 0:
            raise ValueError("invalid cornice dimensions")
    for row in rows:
        name = row["window"]
        left, right = (number(row[k]) - station for k in ("s0", "s1"))
        bottom, top = (number(row[k]) - lo for k in ("bottom_m", "top_m"))
        # Reject recessed, screened or irregular returns instead of snapping them to the facade.
        jambs = origin[:2] + np.outer([left, right], tangent)
        depth = number(row["reveal_m"])
        if (set(row["source_face_depths_m"]) != {"head", "sill", "left_jamb", "right_jamb"}
                or len(row["screened_by_return_m"]) != 2
                or np.shape(row["jambs_world_xy_m"]) != (2, 2)
                or not np.allclose(jambs, row["jambs_world_xy_m"], atol=1e-6, rtol=0)
                or not np.allclose(basis[1, :2], row["inward_xy"], atol=1e-6, rtol=0)
                or any(abs(number(v)) > 1e-6 for v in row["screened_by_return_m"])
                or any(abs(number(v) - depth) > 1e-6 for v in row["source_face_depths_m"].values())
                or abs(right - left - number(row["width_m"])) > 1e-6
                or abs(top - bottom - number(row["height_m"])) > 1e-6):
            raise ValueError(f"irregular or inconsistent measurement for {name}")
        openings.append(dict(id=name, rect_m=[left, bottom, right, top]))
        if cornice is not None:
            base = top + clearance
            items.append(dict(kind="cornice", rect_m=[left - extension, base, right + extension, base + height],
                              depth_m=projection, material=3))
        cols, lines, inset = _layout(layouts[name])
        # Remove sub-micron station subtraction noise without resizing between families.
        key = (round(right - left, 6), round(top - bottom, 6), cols, lines)
        pos = origin + np.array([left, inset, bottom]) @ basis
        seats.append((name, key, inset, depth, pos))
    panel = dict(outward=(-basis[1, :2]).tolist(), origin_m=origin.tolist(),
                 size_m=[length, max(r["reveal_m"] for r in rows), hi - lo], openings=openings)
    grid(panel)
    return panel, basis, origin, seats, items


def measured_study(report, side, layouts, standard, *, cornice=None):
    """Draft VPM frames on one measured straight elevation. Never replace or replicate the body.

    Each reference must have an explicit layout. Optional cornice dimensions are
    [extension per end, clearance above head, height, projection], in metres.
    This pure diagnostic has no approval, placement or project-writing authority.
    """
    from adapters.max.agr_tools import windowgen_core as core

    panel, basis, origin, seats, items = measured_panel(report, side, layouts, cornice=cornice)
    frames, meshes, schedule = {}, [], []
    for index, (name, key, inset, depth, pos) in enumerate(seats):
        if key not in frames:
            frames[key] = _frame(core, standard, *key, "vpm")
        frame = frames[key]
        if inset + frame["depth_m"] > depth + 1e-8:
            raise ValueError("frame exceeds measured reveal")
        meshes.append(_mesh(f"window_{side}_{index}", frame["verts"], frame["faces"],
                            frame["mat_ids"], basis, pos))
        schedule.append(dict(source=name, mesh=meshes[-1]["name"], type_key=key, inset_m=inset,
                             panes=len(frame["parts"]["glass"])))
    meshes.extend(_projections(items, panel, side, basis, origin))
    return dict(source="measured-facade-study", units="m", meshes=meshes, schedule=schedule,
                type_count=len(frames), status="diagnostic_only")


def _template(panel, layout, items):
    """Identity, pose and numbering belong to objects. Shape inputs are never rounded."""
    local = dict(panel, id="", origin_m=[0, 0, 0], outward=[0, -1],
                 openings=[dict(op, id="") for op in panel["openings"]])
    return local, json.dumps([local, layout, items], sort_keys=True, allow_nan=False)


def template_keys(panels, cfg):
    """Use the same panel equivalence as the instanced builder for scheduling."""
    layouts, projections = cfg.get("panel_windows", {}), cfg.get("projections", {})
    for panel in panels:
        name = panel["id"]
        layout = _layout(layouts.get(name, cfg["windows"]))
        yield _template(panel, layout, projections.get(name, []))[1]


def _instances(panels, offset, defaults, overrides, projections, make_panel):
    """Build local templates once. Group only exact input matches within this invocation."""
    templates, types, meshes, objects, checks = {}, {}, [], [], []
    for index, panel in enumerate(panels):
        name = panel["id"]
        basis = axes(panel["outward"])
        origin = panel["origin_m"]
        if not isinstance(origin, list) or len(origin) != 3:
            raise ValueError("expected XYZ origin")
        pos = np.array(list(map(number, origin))) - offset
        layout = _layout(overrides[name]) if name in overrides else defaults
        items = projections.get(name, [])
        local, key = _template(panel, layout, items)
        if key not in templates:
            parts, check = make_panel(local, layout, items)
            placement = []
            for part in parts:
                label, anchor = part.pop("name"), part.pop("anchor", None)
                shape = json.dumps(part, sort_keys=True, allow_nan=False)
                if shape not in types:
                    types[shape] = len(meshes)
                    meshes.append(part)
                placement.append((label, types[shape], anchor))
            templates[key] = placement, check
        placement, check = templates[key]
        checks.append(dict(check, id=name))
        rotation = basis.tolist()
        for label, mesh, anchor in placement:
            location = pos if anchor is None else pos + np.asarray(anchor) @ basis
            objects.append(dict(name=label.format(index=index), panel=index, mesh=mesh,
                                location=location.tolist(), basis=rotation))
    scene = dict(source="facade-instances/1", units="m", meshes=meshes, objects=objects,
                 panel_types=len(templates))
    _check_instances(scene, checks)
    return scene, checks


def _check_instances(scene, checks):
    # A valid local mesh may collapse at a distant origin. Check every occurrence in bounded batches.
    groups = [[] for _ in scene["meshes"]]
    for obj in scene["objects"]:
        groups[obj["mesh"]].append(obj)
    for mesh, group in zip(scene["meshes"], groups, strict=True):
        vertices = np.asarray(mesh["vertices"])
        triangles = np.asarray(mesh["triangles"])
        step = max(1, min(256, 65536 // len(triangles)))
        for start in range(0, len(group), step):
            chunk = group[start:start+step]
            pose = np.asarray([obj["basis"] for obj in chunk])
            origin = np.asarray([obj["location"] for obj in chunk])[:, None]
            points = vertices @ pose + origin
            # Blender rounds the mesh, rotation and location separately before applying the pose.
            stored = vertices.astype(np.float32) @ pose.astype(np.float32) + origin.astype(np.float32)
            _validate_points(points, triangles, chunk[0]["name"], stored=stored)
            if any(obj["name"].startswith("wall_") for obj in chunk):
                a, b, c = np.moveaxis((points-origin)[:, triangles], -2, 0)
                volumes = np.einsum("nij,nij->n", a, np.cross(b, c)) / 6
                for obj, volume in zip(chunk, volumes, strict=True):
                    if obj["name"].startswith("wall_"):
                        check = checks[obj["panel"]]
                        if not math.isclose(volume, check.pop("expected"), rel_tol=1e-7, abs_tol=1e-9):
                            raise ValueError("wall volume mismatch")
                        check["volume_m3"] = float(volume)


def expand_instances(scene):
    """Materialize in original order only for consumers requiring world-space meshes."""
    vertices = [np.asarray(mesh["vertices"]) for mesh in scene["meshes"]]
    for obj in scene["objects"]:
        index = obj["mesh"]
        points = vertices[index] @ obj["basis"] + obj["location"]
        yield dict(scene["meshes"][index], name=obj["name"], vertices=points.tolist())
