"""Pattern: new-case. Rebuild selected elevations as diagnostic AGR mesh dumps.

Panel coordinates are X along the facade, Y into the wall and Z up, in metres.
The opening schedule is measured. Frame layout is an explicit draft parameter.
"""

from __future__ import annotations

from collections import Counter
from functools import partial
import math

import numpy as np


def number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f"expected finite number, got {value!r}")
    return float(value)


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
    # Blender stores vertex positions as float32. Reject collapsed facets before export.
    rounded = points.astype(np.float32).astype(float)
    if not np.isfinite(points).all() or np.max(abs(rounded - points)) > 0.001:
        raise ValueError("mesh loses over 1 mm of precision, set mesh_origin_m near the building")
    for positions in (points, rounded):
        a, b, c = positions[triangles].transpose(1, 0, 2)
        if np.any(np.linalg.norm(np.cross(b - a, c - a), axis=1) <= 1e-14):
            raise ValueError(f"degenerate triangle after placement in {name}")
    return dict(
        name=name,
        vertices=points.tolist(),
        polygons=polygons,
        polygon_sizes=list(map(len, polygons)),
        triangles=triangles,
        material_ids=materials,
    )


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


def _projections(items, panel, index, basis, pos):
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
        if kind not in ("balcony_slab", "cornice"):
            raise ValueError("unknown projection kind")
        a, b, c, d = map(number, item["rect_m"])
        depth, mid = number(item["depth_m"]), item["material"]
        if a >= c or b >= d or depth <= 0 or type(mid) is not int or not 1 <= mid <= 35:
            raise ValueError("invalid projection dimensions or material")
        patch = sh.box(a, b, c, d)
        if not available.covers(patch):
            raise ValueError("projection outside wall or overlaps an opening or another projection")
        available = available.difference(patch)
        ring = [(a, b), (c, b), (c, d), (a, d)]
        vertices = [(x, y, z) for y in (-depth, 0) for x, z in ring]
        faces = [[0, 1, 2, 3], [7, 6, 5, 4]]
        for k in range(4):
            nxt = (k + 1) % 4
            faces.append([k, k + 4, nxt + 4, nxt])
        yield _mesh(f"{kind}_{index}_{j}", vertices, faces, [mid] * len(faces), basis, pos)


def build(panels, cfg, standard, *, run=None):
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
        pos = pos - offset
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
            if op["kind"] != "window":
                continue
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
                    pos + np.array([x, inset, z]) @ basis,
                )
            )
        meshes.extend(_projections(items, panel, "{index}", basis, pos))
        return meshes, dict(id=panel["id"], net_area_m2=area, volume_m3=float(volume), panes=panes)

    meshes, checks = [], []
    for i, panel in enumerate(panels):
        name = panel["id"]
        layout = _layout(overrides[name]) if name in overrides else defaults
        items = projections.get(name, [])
        if run is None or not run.active:
            parts, check = make_panel(panel, layout, items)
        else:
            inputs = [panel, layout, items, mat, offset.tolist(), variant, compact, standard]
            parts, check = run.cached("panel", name, inputs, (__file__, core.__file__),
                                      partial(make_panel, panel, layout, items))
        for part in parts:
            part["name"] = part["name"].format(index=i)
        meshes.extend(parts)
        checks.append(check)
    return dict(source="facade-review", units="m", meshes=meshes, helpers=[]), checks
