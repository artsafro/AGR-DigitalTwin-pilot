"""Read a single extrudable band from world-metre source wall triangles.

Pattern: n/a | new-case: wall face coverage and reveal geometry drive a lattice plan;
window reference meshes identify measured apertures, never size them.
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, box
from shapely.geometry.polygon import orient

from tools.methods.body.body_lattice import validate_plan
from tools.methods.body.contours import section_segments

GRID = 0.0001  # metre coordinates after float32 FBX import
PLANE = 0.0006
CAP_LIMIT = 0.001
SECTION_LIMIT = 0.005
SECTION_CLOSE = .5  # #1619 BM-01, only in the explicitly scheduled reconstruction
SECTION_JOG = .06   # #1619 BM-08/09, not an aperture tolerance
SECTION_SAMPLE = .002  # at most 1 mm from a sample along a section edge


def _mesh(data, label):
    array = np.asarray(data, dtype=float)
    if (array.ndim != 3 or array.shape[1:] != (3, 3) or not len(array)
            or not np.isfinite(array).all()):
        raise ValueError(f"{label}: expected nonempty finite world-space triangles")
    return array


def _union(coords):
    polygons = [Polygon(triangle) for triangle in coords]
    return shapely.union_all([p for p in polygons if p.area > GRID ** 2], grid_size=GRID)


def _cap(wall, z):
    faces = abs(wall[:, :, 2] - z).max(axis=1) < PLANE
    surface = _union(wall[faces, :, :2])
    if surface.geom_type != "Polygon" or surface.is_empty or not surface.interiors:
        raise ValueError(f"Wall caps at {z:.4f} m do not establish a closed exterior envelope")
    # Heal only import-resolution seams, not architectural gaps or setbacks.
    joined = surface.buffer(PLANE, join_style="mitre").buffer(-PLANE, join_style="mitre")
    if joined.geom_type != "Polygon" or not joined.interiors:
        raise ValueError(f"Unsupported wall cap at {z:.4f} m")
    ring = Polygon(joined.exterior).simplify(PLANE)
    if ring.is_empty or not ring.is_valid:
        raise ValueError(f"Invalid outer contour at {z:.4f} m")
    return orient(ring)


def _reveal(tangent, inward, lo, hi):
    """Read contiguous face depth at three interior stations; a missing/split face is not a default."""
    faces = [Polygon(p) for p in np.stack((tangent, inward), axis=-1)]
    depths = []
    for f in (.15, .5, .85):
        station = lo + f * (hi - lo)
        line = LineString([(station, -PLANE), (station, 1)])
        intervals = sorted((part.bounds[1], part.bounds[3]) for face in faces if face.area > GRID ** 2
                           for part in shapely.get_parts(face.intersection(line))
                           if part.geom_type == "LineString" and not part.is_empty)
        if not intervals or abs(intervals[0][0]) >= PLANE:
            raise ValueError("Missing contiguous wall reveal")
        end = intervals[0][1]
        for start, stop in intervals[1:]:
            if start - end >= GRID:
                break
            end = max(end, stop)
        depths.append(end)
    if not np.isfinite(depths).all() or min(depths) <= PLANE or max(depths) >= 1 or np.ptp(depths) >= PLANE:
        raise ValueError(f"Unsupported variable wall reveal: {depths}")
    return round(float(np.median(depths)), 4)


def _depths(along, inward, heights, left, right, sill, head, length):
    depths = {}
    for key, level in (("head", head), ("sill", sill)):
        mask = abs(heights - level).max(axis=1) < PLANE
        depths[key] = _reveal(along[mask], inward[mask], left, right)
    mask = abs(heights - head).max(axis=1) < PLANE
    coverage = _union(np.stack((along[mask], inward[mask]), axis=-1))
    depth = depths["head"] / 2
    lo, _, hi, _ = coverage.bounds
    runs = [part.bounds for part in shapely.get_parts(coverage.intersection(LineString([(lo - 1, depth),
                                                                                      (hi + 1, depth)])))
            if part.geom_type == "LineString" and part.bounds[0] <= left + PLANE and part.bounds[2] >= right - PLANE]
    if len(runs) != 1:
        raise ValueError("Head does not establish unique physical jambs")
    bounds = runs[0][0], runs[0][2]
    for key, outer, physical, end, sign in zip(("left_jamb", "right_jamb"), (left, right), bounds,
                                               (0, length), (1, -1)):
        mask = abs(along - physical).max(axis=1) < PLANE
        depths[key] = _reveal(heights[mask], inward[mask], sill, head)
        delta = (outer - physical) * sign
        if abs(delta) >= PLANE:
            if delta < 0 or abs(end - outer) >= PLANE:
                raise ValueError("Unexplained width change at the wall return")
            mask = abs(along - outer).max(axis=1) < PLANE
            _reveal(heights[mask], -inward[mask], sill, head)
    return depths, [round(left - bounds[0], 4), round(bounds[1] - right, 4)]


def _read_voids(walls, labels, names, ring, lo, hi):
    rows, nonplanar, station = [], [], 0.0
    z = walls[:, :, 2]
    for side, (a, b) in enumerate(zip(ring, np.roll(ring, -1, axis=0))):
        length = float(np.linalg.norm(b - a))
        if length <= PLANE:
            raise ValueError(f"Degenerate contour segment {side}")
        u = (b - a) / length
        n = np.array([-u[1], u[0]])
        local = walls[:, :, :2] - a
        along, inward = local @ u, local @ n
        on = ((abs(inward).max(axis=1) < PLANE) & (along.max(axis=1) > 0) & (along.min(axis=1) < length))
        face = _union(np.stack((along[on], z[on]), axis=-1))
        panel = box(0, lo, length, hi)
        for gap in shapely.get_parts(panel.difference(face)):
            if gap.geom_type != "Polygon" or gap.is_empty:
                continue
            left, sill, right, head = gap.bounds
            if gap.area < PLANE * gap.length:
                continue  # import precision strip, not a geometric aperture
            if sill <= lo + PLANE or head >= hi - PLANE:
                if sill <= lo + PLANE and head >= hi - PLANE:
                    # A chord of a curved cap can have no coplanar wall triangles. Its
                    # envelope is checked in section; no aperture can be read here.
                    nonplanar.append({"side": side, "from_m": station + left, "to_m": station + right})
                    continue
                raise ValueError(f"Side {side} has an unsupported aperture open to a band cap")
            if min(right - left, head - sill) <= 4 * PLANE or box(*gap.bounds).area - gap.area >= PLANE * gap.length:
                raise ValueError(f"Side {side} has an unsupported nonrectangular or sub-resolution aperture")
            touches = (on & (along.max(axis=1) >= left - PLANE) & (along.min(axis=1) <= right + PLANE)
                       & (z.min(axis=1) <= head + PLANE) & (z.max(axis=1) >= sill - PLANE))
            try:
                depths, shifts = _depths(along, inward, z, left, right, sill, head, length)
            except ValueError as exc:
                raise ValueError(f"Side {side}, S={station + left:.4f}, Z={sill:.4f}: {exc}") from exc
            rows.append(({
                "side": side, "s0": station + left, "s1": station + right,
                "bottom_m": sill, "top_m": head, "width_m": right - left, "height_m": head - sill,
                "sill_m": sill - lo, "reveal_m": min(depths.values()), "source_face_depths_m": depths,
                "jambs_world_xy_m": [(a + left * u).tolist(), (a + right * u).tolist()],
                "tangent_xy": u.tolist(), "inward_xy": n.tolist(),
                "screened_by_return_m": shifts, "wall_faces_from": [names[i] for i in np.unique(labels[touches])],
            }, a, u, n, left, right))
        station += length
    return rows, nonplanar


def _section_distance(source, target):
    coords = shapely.get_coordinates(shapely.segmentize(source, SECTION_SAMPLE))
    _, distances = target.query_nearest(shapely.points(coords), return_distance=True, all_matches=False)
    return float(np.max(distances))


def _check_restored_section(ring, level, section, scheduled):
    cross = shapely.multilinestrings(section)
    cross_index = shapely.STRtree(cross.geoms)
    # Node the unclosed source linework at import precision, without the large
    # reconstruction buffer. A bounded interior room does not establish an
    # exterior when the source still has wall lines outside that room.
    noded = shapely.union_all(cross.geoms, grid_size=GRID)
    source = shapely.union_all(shapely.get_parts(shapely.polygonize(shapely.get_parts(noded))))
    outline = Polygon(source.exterior) if isinstance(source, Polygon) and source.covers(ring.representative_point()) else None
    if outline is not None and not outline.buffer(PLANE).covers(noded):
        outline = None

    def status(geometry):
        return "scheduled" if scheduled.covers(geometry) else "unscheduled"

    fills, gaps = [], []
    if outline is not None:
        edge_index = shapely.STRtree([LineString((a, b)) for a, b in zip(ring.exterior.coords, ring.exterior.coords[1:])])
        for patch in shapely.get_parts(ring.difference(outline)):
            # Record even tiny real additions; import-grid slivers alone are excluded.
            if patch.geom_type == "Polygon" and patch.area > GRID ** 2:
                fills.append({"status": status(patch), "bounds_xy_m": list(patch.bounds),
                              "area_m2": patch.area,
                              "max_depth_mm": 1000 * _section_distance(patch.boundary, edge_index)})
    # Open sections have no trustworthy fill depth. Report every unsupported
    # interval of the rebuilt ring, including the middle of a bridged edge.
    for gap in shapely.get_parts(ring.exterior.difference(cross.buffer(PLANE))):
        if gap.geom_type == "LineString" and gap.length > GRID:
            gaps.append({"status": status(gap), "xy_m": list(gap.coords),
                         "length_m": gap.length, "max_source_distance_mm": 1000 * _section_distance(gap, cross_index)})
    distance = max([_section_distance(ring.exterior, cross_index), *(row["max_depth_mm"] / 1000 for row in fills)])
    return {"height_m": level, "source_segments": len(section), "max_source_edge_distance_m": distance,
            "source_outline_closed": outline is not None, "contour_fills": fills, "unsupported_contour_spans": gaps}


def _section_ring(walls, schedule, z0, z1):
    if not isinstance(schedule, dict) or set(schedule) != {"levels_m", "closure_polygons_xy_m"}:
        raise ValueError("Expected explicit section levels and closure polygons")
    levels, closures = schedule["levels_m"], schedule["closure_polygons_xy_m"]
    if (not isinstance(levels, list) or len(levels) < 2 or not all(
            type(z) in (int, float) and math.isfinite(z) and z0 + PLANE < z < z1 - PLANE for z in levels
            ) or any(b - a <= PLANE for a, b in zip(levels, levels[1:])) or not isinstance(closures, list)):
        raise ValueError("Invalid section schedule: expected distinct increasing interior levels")
    lines = [section_segments(walls, z) for z in levels]
    if not all(lines):
        raise ValueError("Missing source triangles at a scheduled section")
    strips = [LineString(s).buffer(.05, cap_style="flat") for section in lines for s in section]
    blob = shapely.union_all(strips).buffer(SECTION_CLOSE, join_style="mitre")
    # Unlike the historical largest-island shortcut, do not silently drop disconnected wall sections.
    if blob.geom_type != "Polygon" or not blob.interiors:
        raise ValueError("Scheduled source sections do not support one enclosed outer contour")
    ring = Polygon(blob.exterior).buffer(-SECTION_CLOSE - .05, join_style="mitre").simplify(SECTION_JOG)
    if ring.geom_type != "Polygon" or ring.is_empty:
        raise ValueError("Invalid contour after section closing")
    fills = []
    for i, row in enumerate(closures):
        xy = np.asarray(row, dtype=float)
        if xy.ndim != 2 or xy.shape[1] != 2 or len(xy) < 3 or not np.isfinite(xy).all():
            raise ValueError(f"Invalid scheduled closure {i}")
        fill = Polygon(xy)
        if not fill.is_valid or fill.distance(ring.exterior) >= SECTION_JOG:
            raise ValueError(f"Scheduled closure {i} is invalid or remote from the source ring")
        fills.append(fill)
    if fills:
        joined = shapely.union_all([ring, *fills]).buffer(.005, join_style="mitre").buffer(-.005, join_style="mitre")
        if joined.geom_type != "Polygon" or joined.is_empty:
            raise ValueError("Scheduled closures do not form one exterior")
        ring = Polygon(joined.exterior).simplify(SECTION_JOG)
    scheduled = shapely.union_all(fills).buffer(GRID)
    sampled = [_check_restored_section(ring, level, section, scheduled) for level, section in zip(levels, lines)]
    return orient(ring), sampled


def _section_voids(walls, labels, names, ring, lo, hi):
    """Use only enclosed holes in original coplanar faces, never gaps in the restored contour."""
    rows, unsupported, station = [], [], 0.
    z = walls[:, :, 2]
    for side, (a, b) in enumerate(zip(ring, np.roll(ring, -1, axis=0))):
        length = float(np.linalg.norm(b - a))
        if length <= PLANE:
            raise ValueError(f"Degenerate contour segment {side}")
        u = (b - a) / length
        n = np.array([-u[1], u[0]])
        xy = walls[:, :, :2] - a
        along, inward = xy @ u, xy @ n
        offset = inward.mean(axis=1)
        visible = (np.ptp(inward, axis=1) < PLANE) & (abs(offset) < SECTION_JOG) & (
            (along.max(axis=1) > 0) & (along.min(axis=1) < length))
        offsets = sorted(set(np.round(offset[visible] / GRID)), key=lambda x: (abs(x), x))
        side_holes = []
        if not offsets:
            unsupported.append({"side": side, "reason": "no_coplanar_source_face"})
        for key in offsets:
            d = key * GRID
            on = visible & (abs(inward - d).max(axis=1) < PLANE)
            faces = _union(np.stack((along[on], z[on]), axis=-1))
            for face in shapely.get_parts(faces):
                if face.geom_type != "Polygon":
                    continue
                for interior in face.interiors:
                    hole = Polygon(interior)
                    left, sill, right, head = hole.bounds
                    if head <= lo or sill >= hi or right <= 0 or left >= length or hole.area < PLANE * hole.length:
                        continue
                    if any(max(abs(x - y) for x, y in zip(hole.bounds, old)) < 2 * PLANE for old in side_holes):
                        continue
                    side_holes.append(hole.bounds)
                    reason = None
                    if (left <= PLANE or right >= length - PLANE or sill < lo - PLANE or head >= hi - PLANE
                            or min(right - left, head - sill) <= 4 * PLANE
                            or box(*hole.bounds).area - hole.area >= PLANE * hole.length):
                        reason = "aperture_not_rectangular_or_within_one_band_side"
                    try:
                        if reason is None:
                            depths, shifts = _depths(along, inward - d, z, left, right, sill, head, length)
                    except ValueError as exc:
                        reason = str(exc)
                    if reason is not None:
                        unsupported.append({"side": side, "bounds_wall_m": list(hole.bounds), "reason": reason})
                        continue
                    bottom = lo if abs(sill - lo) < PLANE else sill
                    touches = (on & (along.max(axis=1) >= left - PLANE) & (along.min(axis=1) <= right + PLANE)
                               & (z.min(axis=1) <= head + PLANE) & (z.max(axis=1) >= sill - PLANE))
                    rows.append(({
                        "side": side, "s0": station + left, "s1": station + right,
                        "bottom_m": bottom, "top_m": head, "width_m": right - left, "height_m": head - sill,
                        "sill_m": sill - lo, "source_sill_z_m": sill, "reveal_m": min(depths.values()),
                        "source_face_depths_m": depths, "source_plane_offset_m": float(d),
                        "jambs_world_xy_m": [(a + q * u + d * n).tolist() for q in (left, right)],
                        "tangent_xy": u.tolist(), "inward_xy": n.tolist(), "screened_by_return_m": shifts,
                        "wall_faces_from": [names[i] for i in np.unique(labels[touches])],
                    }, a, u, n, left, right))
        station += length
    return rows, unsupported


def measure(wall_meshes, window_meshes, z0, z1, *, section_schedule=None):
    """Measure wall geometry first, associate references geometrically and report both orphan directions."""
    if not (math.isfinite(z0) and math.isfinite(z1) and z1 - z0 > 4 * PLANE):
        raise ValueError("Invalid floor band: expected increasing finite metre levels")
    names = sorted(wall_meshes)
    if not names or not window_meshes or wall_meshes.keys() & window_meshes.keys():
        raise ValueError("Expected nonempty, disjoint wall and window inventories")
    chunks = [_mesh(wall_meshes[name], name) for name in names]
    walls = np.concatenate(chunks)
    labels = np.repeat(np.arange(len(chunks)), [len(c) for c in chunks])
    restored = section_schedule is not None
    if restored:
        base, checks = _section_ring(walls, section_schedule, z0, z1)
        cap_error = None
    else:
        checks = []
        if abs(float(walls[:, :, 2].min()) - z0) >= PLANE or abs(float(walls[:, :, 2].max()) - z1) >= PLANE:
            raise ValueError("Wall geometry does not match the requested band caps; provide a band split")
        base, top = _cap(walls, z0), _cap(walls, z1)
        cap_error = base.exterior.hausdorff_distance(top.exterior)
        if cap_error >= CAP_LIMIT:
            raise ValueError(f"Wall-band caps disagree by {cap_error * 1000:.3f} mm; one extruded band is unsupported")
    ring = np.array(base.exterior.coords[:-1])
    windows = sorted(window_meshes)
    # Centre is a matching hint only. No reference mesh supplies any of the aperture dimensions.
    hints = np.array([np.unique(_mesh(window_meshes[name], name).reshape(-1, 3), axis=0).mean(axis=0)
                      for name in windows])
    read_voids = _section_voids if restored else _read_voids
    voids, nonplanar = read_voids(walls, labels, names, ring, z0, z1)
    if not voids:
        raise ValueError("No physical wall apertures found")
    candidates = []
    for row, a, u, n, left, right in voids:
        relative = hints[:, :2] - a
        station = relative @ u
        candidates.append(np.flatnonzero((station > left) & (station < right) & (abs(relative @ n) < 1)
                                          & (hints[:, 2] > row["bottom_m"]) & (hints[:, 2] < row["top_m"])).tolist())
    matched, unlinked, used = [], [], set()
    for (row, *_), ids in zip(voids, candidates):
        if len(ids) == 1 and sum(ids[0] in group for group in candidates) == 1:
            used.add(ids[0])
            row["window"] = windows[ids[0]]
            matched.append(row)
        else:
            unlinked.append(dict(row, reason="ambiguous_reference" if ids else "no_reference",
                                 candidate_windows=[windows[i] for i in ids]))
    unmatched = [{"window": name, "reason": "ambiguous_wall_opening" if any(i in ids for ids in candidates)
                  else "no_measured_wall_opening"} for i, name in enumerate(windows) if i not in used]
    if not matched:
        raise ValueError(f"No wall aperture could be matched: {unmatched}")
    all_rows = [entry[0] for entry in voids]
    # Check the spandrels and a cut through the aperture band. Do not count the
    # designed voids as missing source contour. This remains a sampled metric.

    first_sill = min(row["bottom_m"] for row in all_rows)
    last_head = max(row["top_m"] for row in all_rows)
    next_point = np.roll(ring, -1, axis=0)
    lengths = np.linalg.norm(next_point - ring, axis=1)
    midpoints = np.cumsum(lengths) - lengths / 2
    for z in (() if restored else ((z0 + first_sill) / 2, (first_sill + last_head) / 2, (last_head + z1) / 2)):
        solid = np.ones(len(ring), dtype=bool)
        for row in all_rows:
            if row["bottom_m"] < z < row["top_m"]:
                solid &= (midpoints < row["s0"]) | (midpoints > row["s1"])
        lines = section_segments(walls, z)
        if not lines or not solid.any():
            raise ValueError(f"No testable outer-wall section at Z={z:.4f} m")
        cross = shapely.multilinestrings(lines)
        points = shapely.points((ring[solid] + next_point[solid]) / 2)
        distance = float(np.max(shapely.distance(points, cross)))
        if not math.isfinite(distance) or distance >= SECTION_LIMIT:
            raise ValueError(f"Missing or displaced exterior wall support at Z={z:.4f} m ({distance} m)")
        checks.append({"height_m": z, "tested_side_midpoints": int(solid.sum()), "max_source_edge_distance_m": distance})
    matched.sort(key=lambda row: row["s0"])
    levels = sorted({z0, *(row[key] for row in matched for key in ("bottom_m", "top_m"))})
    xy = ring.tolist()
    plan = {"z0": z0, "step": z1 - z0, "floors": 1, "materials": {"WALL_A": [.55, .60, .66]},
            "loops": [value - z0 for value in levels],
            "rings": [{"xy": xy, "cuts": [row[key] for row in matched for key in ("s0", "s1")]}],
            "windows": [[0, row["s0"], row["s1"], levels.index(row["bottom_m"]),
                         levels.index(row["top_m"]), row["reveal_m"]] for row in matched]}
    validate_plan(plan)
    report = {"schema": "agr-body-measurement/1", "window_count": len(windows), "matched": len(matched),
              "openings": matched, "unmatched_windows": unmatched, "unmatched_wall_openings": unlinked,
              "contour_xy_m": xy, "wall_names": names, "levels_m": [*levels, z1],
              "contour_deviation_mm": 1000 * max(cap_error or 0, *(r["max_source_edge_distance_m"] for r in checks)),
              "cap_deviation_mm": None if restored else 1000 * cap_error, "section_checks": checks,
              "unmeasured_aperture_spans": nonplanar}
    if restored:
        report["section_reconstruction"] = section_schedule
    return plan, report
