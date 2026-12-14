"""Pattern: new-case. Rebuild selected rectangular elevations as diagnostic AGR mesh dumps.

Panel coordinates are X along the facade, Y into the wall and Z up, in metres.
The opening schedule is measured. Frame layout is an explicit draft parameter.
"""

from __future__ import annotations

from collections import Counter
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
        a, b, c, d = face
        triangles.extend([[a, b, c], [a, c, d]])
        materials.extend([mid, mid])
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
        polygon_sizes=[4] * len(polygons),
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
    return xs, zs, filled, area


def _wall(panel, materials):
    xs, zs, filled, area = grid(panel)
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
    edges = Counter((a, b) for f in faces for a, b in zip(f, f[1:] + f[:1]))
    if any(count != 1 or edges[b, a] != 1 for (a, b), count in edges.items()):
        raise ValueError("non-manifold wall or touching corners")
    return vertices, faces, ids, area


def _frame(core, standard, width, height, columns, rows):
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
    result = core.build_type(entry, standard, {"variant": "vpm"})
    if (
        result["status"] != "ok"
        or result["dropped_fields"]
        or len(result["parts"]["glass"]) != columns * rows
    ):
        raise ValueError(f"window rejected by library: {result['why']}")
    return result


def build(panels, cfg, standard):
    """Rebuild each panel independently. Keep source IDs in the schedule, never in output paths."""
    from adapters.max.agr_tools import windowgen_core as core

    mat, win = cfg["materials"], cfg["windows"]
    if set(mat) != {"wall", "reveal"} or any(type(v) is not int or not 1 <= v <= 35 for v in mat.values()):
        raise ValueError("wall and reveal require working material IDs 1-35")
    if set(win) != {"columns", "rows", "inset_m"}:
        raise ValueError("expected columns, rows and inset_m")
    cols, rows, inset = win["columns"], win["rows"], number(win["inset_m"])
    if inset < 0 or any(type(n) is not int or not 1 <= n <= 32 for n in (cols, rows)):
        raise ValueError("invalid frame inset or subdivision")
    offset = cfg.get("mesh_origin_m", [0, 0, 0])
    if not isinstance(offset, list) or len(offset) != 3:
        raise ValueError("expected XYZ mesh origin")
    offset = np.asarray(list(map(number, offset)))
    meshes, checks, types = [], [], {}
    for i, panel in enumerate(panels):
        basis = axes(panel["outward"])
        pos = np.asarray(list(map(number, panel["origin_m"])))
        if pos.shape != (3,):
            raise ValueError("expected XYZ origin")
        verts, faces, ids, area = _wall(panel, mat)
        pos = pos - offset
        wall = _mesh(f"wall_{i}", verts, faces, ids, basis, pos)
        meshes.append(wall)
        # Verify the actual transformed output triangles against the analytic cut area.
        a, b, c = (np.asarray(wall["vertices"]) - pos)[wall["triangles"]].transpose(1, 0, 2)
        volume = np.einsum("ij,ij->", a, np.cross(b, c)) / 6
        if not math.isclose(volume, area * panel["size_m"][1], rel_tol=1e-7, abs_tol=1e-9):
            raise ValueError("wall volume mismatch")
        panes = 0
        for j, op in enumerate(panel["openings"]):
            if op["kind"] != "window":
                continue
            x, z, right, top = op["rect_m"]
            key = right - x, top - z
            if key not in types:
                types[key] = _frame(core, standard, *key, cols, rows)
            frame = types[key]
            if inset + frame["depth_m"] > panel["size_m"][1] + 1e-8:
                raise ValueError("frame exceeds wall depth")
            panes += len(frame["parts"]["glass"])
            meshes.append(
                _mesh(
                    f"window_{i}_{j}",
                    frame["verts"],
                    frame["faces"],
                    frame["mat_ids"],
                    basis,
                    pos + np.array([x, inset, z]) @ basis,
                )
            )
        checks.append(dict(id=panel["id"], net_area_m2=area, volume_m3=float(volume), panes=panes))
    return dict(source="facade-review", units="m", meshes=meshes, helpers=[]), checks
