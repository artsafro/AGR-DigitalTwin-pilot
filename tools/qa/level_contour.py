"""Measure OKS sections and roof elevations before delivery (#2264).

Pattern: n/a | new-case: independent per-level contour and exposed roof-zone readback.
Inputs are world-metre triangle arrays (N,3,3); no alignment, scaling, or candidate-
derived reference levels. This is an outer envelope check, not a wall-thickness,
opening closure, or roof surface continuity certificate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import Polygon


GRID_M = 0.0001
EVENT_M = 0.02
MIN_OUTLINE_AREA_M2 = 0.01
ROOF_Z_RESOLUTION_M = 1e-7
# Keep noding round-off at a different scale from the production XY grid.
ROOF_XY_ROUNDOFF_M = 1e-9


@dataclass(frozen=True)
class Limits:
    min_iou: float = 0.9
    max_hausdorff_m: float = 2.0
    max_roof_dz_m: float = 0.20

    def __post_init__(self):
        if not all(math.isfinite(v) for v in asdict(self).values()) or not (
            0 <= self.min_iou < 1 and self.max_hausdorff_m > 0 and self.max_roof_dz_m > 0
        ):
            raise ValueError('invalid contour limits')


def _triangles(value):
    arr = np.asarray(value, dtype=np.float64)
    if (arr.ndim != 3 or arr.shape[1:] != (3, 3) or not len(arr)
            or not np.isfinite(arr).all() or np.max(np.abs(arr)) > 1e7):
        raise ValueError('expected a nonempty finite (N,3,3) triangle array in metres')
    return arr


class Mesh:
    def __init__(self, triangles):
        self.tris = _triangles(triangles)
        heights = self.tris[:, :, 2]
        self.low, self.high = heights.min(axis=1), heights.max(axis=1)
        xy = self.tris[:, :, :2]
        self.xy_low, self.xy_high = xy.min(axis=1), xy.max(axis=1)
        u, v = xy[:, 1]-xy[:, 0], xy[:, 2]-xy[:, 0]
        self.plan_area = np.abs(u[:, 0]*v[:, 1] - u[:, 1]*v[:, 0]) / 2
        if self.high.max() <= self.low.min() or not np.any(self.plan_area > 0):
            raise ValueError('expected 3D building geometry with projected area')

    def cut(self, z):
        # Half-open at vertices. The caller places ordinary probes off event
        # planes, but a vertex or coplanar edge must not open a valid section.
        active = (self.low <= z) & (z < self.high)
        tris = self.tris[active]
        nxt = np.roll(tris, -1, axis=1)
        hit = (tris[:, :, 2] <= z) != (nxt[:, :, 2] <= z)
        if not hit.any():
            return np.empty((0, 2, 2))
        a, b = tris[hit], nxt[hit]
        f = (z - a[:, 2]) / (b[:, 2] - a[:, 2])
        xy = (a[:, :2] + f[:, None] * (b[:, :2] - a[:, :2])).reshape(-1, 2, 2)
        return xy

    def coplanar(self, z):
        mask = (np.abs(self.low-z) < GRID_M) & (np.abs(self.high-z) < GRID_M) & (self.plan_area > GRID_M**2)
        return self.tris[mask, :, :2]

    def roof_hits(self, xy):
        p = np.asarray(xy)
        hits = (self.xy_low <= p).all(axis=1) & (self.xy_high >= p).all(axis=1) & (self.plan_area > 0)
        t = self.tris[hits]
        a = t[:, 0]
        u, v = t[:, 1] - a, t[:, 2] - a
        q = p - a[:, :2]
        denom = u[:, 0]*v[:, 1] - u[:, 1]*v[:, 0]
        s = (q[:, 0]*v[:, 1] - q[:, 1]*v[:, 0]) / denom
        r = (u[:, 0]*q[:, 1] - u[:, 1]*q[:, 0]) / denom
        inside = (s >= -1e-9) & (r >= -1e-9) & (s+r <= 1+1e-9)
        heights = a[inside, 2] + s[inside]*u[inside, 2] + r[inside]*v[inside, 2]
        return float(max(heights)) if len(heights) else None


def _polygons(geom):
    return [p for p in sh.get_parts(geom) if p.geom_type == 'Polygon' and p.area > 0]


def _surface(xy):
    snapped = np.rint(xy / GRID_M)*GRID_M
    polys = sh.polygons(snapped)
    return sh.union_all(polys[sh.area(polys) > 0], grid_size=GRID_M)


def _outline(segments, gap_m, coplanar=None):
    segments = np.rint(segments / GRID_M) * GRID_M
    segments = segments[(segments[:, 0] != segments[:, 1]).any(axis=1)]
    reverse = (segments[:, 0, 0] > segments[:, 1, 0]) | (
        (segments[:, 0, 0] == segments[:, 1, 0]) & (segments[:, 0, 1] > segments[:, 1, 1]))
    segments[reverse] = segments[reverse, ::-1]
    lines = sh.linestrings(np.unique(segments, axis=0))
    network = sh.union_all(lines, grid_size=GRID_M)
    loops, cuts, dangles, bad = sh.polygonize_full(sh.get_parts(network))
    parts = _polygons(loops)
    if coplanar is not None and len(coplanar):
        parts.extend(_polygons(_surface(coplanar)))
    if gap_m and not network.is_empty:
        # Add outer contours only for closed enclosures formed by the same
        # section. Do not use bbox/hull or segments from other elevations.
        thick = sh.union_all(sh.buffer(lines, gap_m / 2, quad_segs=2, cap_style='square'))
        enclosures = [Polygon(p.exterior) for p in _polygons(thick) if len(p.interiors)]
        for p in enclosures:
            parts.extend(_polygons(p.buffer(-gap_m / 2, quad_segs=2, join_style='mitre')))
    raw = _polygons(sh.union_all([Polygon(p.exterior) for p in parts], grid_size=GRID_M))
    drops = sorted(p.area for p in raw if p.area < MIN_OUTLINE_AREA_M2)
    outline = sh.union_all([p for p in raw if p.area >= MIN_OUTLINE_AREA_M2], grid_size=GRID_M)
    unresolved = [cuts, dangles, bad]
    if gap_m == 0 and not outline.is_empty:
        outside = outline.buffer(GRID_M)
        unresolved = [g.difference(outside) for g in unresolved if not g.is_empty]
    return outline, sum(float(g.length) for g in unresolved), drops


def _similarity(ref, cand):
    both = ref.union(cand).area
    if not both:
        return None, None
    return (float(ref.intersection(cand).area / both),
            None if ref.is_empty or cand.is_empty else float(sh.hausdorff_distance(
                ref.boundary, cand.boundary, densify=0.25)))


def _loop_counts(ref, cand):
    # Maximum one-to-one positive-area overlap matching. A merged shape cannot
    # satisfy two reference loops; a split cannot masquerade as one loop.
    a, b = _polygons(ref), _polygons(cand)
    matches = {}
    index = sh.STRtree(b)
    overlaps = [[int(j) for j in sorted(index.query(p, predicate='intersects'))
                 if p.intersection(b[j]).area > 0] for p in a]

    def augment(i, visited):
        for j in overlaps[i]:
            if j not in visited:
                visited.add(j)
                if j not in matches or augment(matches[j], visited):
                    matches[j] = i
                    return True
        return False

    for i in range(len(a)):
        augment(i, set())
    return len(a)-len(matches), len(b)-len(matches)


def _plan(mesh, outline, scope):
    flat = (mesh.high - mesh.low < GRID_M) & (mesh.plan_area > GRID_M**2)
    z = np.rint(mesh.high[flat] / EVENT_M) * EVENT_M
    groups, group_ids = np.unique(z, return_inverse=True)
    areas = np.bincount(group_ids, weights=mesh.plan_area[flat], minlength=len(groups))
    bottom, top = scope or (float(mesh.low.min()), float(mesh.high.max()))
    if top - bottom <= EVENT_M:
        raise ValueError('measurement scope has no usable band')
    # Candidate event planes come from horizontal source face support only;
    # grid clustering prevents multitudes of equivalent floating-point heights.
    events = sorted({bottom, top, *(float(h) for h, a in zip(groups, areas)
                                     if bottom + EVENT_M < h < top - EVENT_M and a >= 0.5)})
    marked = [bottom]
    rows = {}
    for i, h in enumerate(events[1:-1], 1):
        delta = min(EVENT_M, (h-events[i-1])/4, (events[i+1]-h)/4)
        lo, hi = outline(h-delta)[0], outline(h+delta)[0]
        iou, dist = _similarity(lo, hi)
        if iou is None or iou < 0.96 or (dist is not None and dist > 0.35):
            marked.append(h)
            rows[h-delta] = ('below_transition', h)
            rows[h+delta] = ('above_transition', h)
    marked.append(top)
    for lo, hi in zip(marked, marked[1:]):
        rows[(lo+hi)/2] = ('typical_band', None)
    if scope is None:
        rows[top-min(EVENT_M, (top-marked[-2])/4)] = ('below_top', top)
    return rows


def _area_only(geom):
    """Fixed-grid overlay can emit collapsed point/line parts alongside area."""
    return geom if geom.geom_type in ('Polygon', 'MultiPolygon') else geom.buffer(0)


def _zones(mesh, *, grid_size=GRID_M, oblique=None):
    flat = (mesh.high - mesh.low < GRID_M) & (mesh.plan_area > GRID_M**2)
    groups, group_ids = np.unique(np.rint(mesh.high[flat] / GRID_M), return_inverse=True)
    triangles = mesh.tris[flat]
    covered = Polygon()
    zones = []
    order = np.argsort(group_ids, kind='stable')
    stops = np.cumsum(np.bincount(group_ids, minlength=len(groups)))
    if oblique is None:
        oblique = mesh.tris[(mesh.plan_area > 0) & ~flat]
    oblique_high = oblique[:, :, 2].max(axis=1)
    oblique_lo, oblique_hi = oblique[:, :, :2].min(axis=1), oblique[:, :, :2].max(axis=1)
    for start, end in reversed(list(zip(np.r_[0, stops[:-1]], stops))):
        group = triangles[order[start:end]]
        surface = (_area_only(_surface(group[:, :, :2])) if grid_size == GRID_M else
                   _projection_above(group, -np.inf, grid_size=grid_size))
        visible = _area_only(sh.difference(surface, covered, grid_size=grid_size))
        covered = _area_only(sh.union(covered, surface, grid_size=grid_size))
        if visible.area < 0.5:
            continue
        # Oblique faces above this flat group can conceal part of the zone.
        # Use its actual readback height, not the rounded bucket coordinate.
        top = float(group[:, :, 2].max())
        x0, y0, x1, y1 = visible.bounds
        cut = top + (GRID_M if grid_size == GRID_M else 0)
        above = ((oblique_high > cut) & (oblique_lo <= [x1, y1]).all(axis=1)
                 & (oblique_hi >= [x0, y0]).all(axis=1))
        if above.any():
            higher = _projection_above(oblique[above], cut, grid_size=grid_size)
            visible = _area_only(sh.difference(visible, higher, grid_size=grid_size))
        for part in sorted(_polygons(visible), key=lambda p: p.bounds):
            if part.area >= 0.5:
                zones.append((top, part))
    return zones


def _projection_above(triangles, z, *, grid_size=GRID_M):
    """Union of the XY projections of triangle pieces at or above Z."""
    triangles = triangles[np.any(triangles[:, :, 2] >= z, axis=1)]
    order = triangles[:, :, 2].argsort(axis=1)
    a, b, c = np.take_along_axis(triangles, order[:, :, None], axis=1).transpose(1, 0, 2)
    full = a[:, 2] >= z
    two = (a[:, 2] < z) & (b[:, 2] >= z)
    one = (b[:, 2] < z) & (c[:, 2] >= z)

    def crossing(lo, hi):
        f = (z - lo[:, 2]) / (hi[:, 2] - lo[:, 2])
        return lo[:, :2] + f[:, None] * (hi[:, :2] - lo[:, :2])

    parts = [sh.polygons(triangles[full, :, :2])]
    if two.any():
        parts.append(sh.polygons(np.stack((crossing(a[two], b[two]), b[two, :2], c[two, :2],
                                          crossing(a[two], c[two])), axis=1)))
    if one.any():
        parts.append(sh.polygons(np.stack((crossing(a[one], c[one]), crossing(b[one], c[one]),
                                          c[one, :2]), axis=1)))
    polys = np.concatenate(parts)
    return _area_only(sh.union_all(polys[sh.area(polys) > 0], grid_size=grid_size))


def _height_gradient(triangles):
    u, v = triangles[..., 1, :] - triangles[..., 0, :], triangles[..., 2, :] - triangles[..., 0, :]
    cross = u[..., 0]*v[..., 1] - u[..., 1]*v[..., 0]
    return np.stack((u[..., 2]*v[..., 1] - v[..., 2]*u[..., 1],
                     u[..., 0]*v[..., 2] - v[..., 0]*u[..., 2]), axis=-1) / cross[..., None]


def _relative_triangles(triangles, datum):
    """Subtract the affine source Z at each XY, retaining the projected triangles."""
    relative = triangles.copy()
    relative[:, :, 2] -= datum[0, 2] + (triangles[:, :, :2] - datum[0, :2]) @ _height_gradient(datum)
    return relative


def _clipped_heights(triangles, clipped):
    # Each height is affine: its extrema occur at clipped polygon vertices.
    xy, owners = sh.get_coordinates(clipped, return_index=True)
    a = triangles[owners, 0]
    u, v = triangles[owners, 1] - a, triangles[owners, 2] - a
    q = xy - a[:, :2]
    cross = u[:, 0]*v[:, 1] - u[:, 1]*v[:, 0]
    s = (q[:, 0]*v[:, 1] - q[:, 1]*v[:, 0]) / cross
    r = (u[:, 0]*q[:, 1] - u[:, 1]*q[:, 0]) / cross
    z = a[:, 2] + s*u[:, 2] + r*v[:, 2]
    heights = triangles[:, :, 2]
    return np.clip(z, heights.min(axis=1)[owners], heights.max(axis=1)[owners])


def _uncovered(footprint, cover, grid_size):
    missing = sh.difference(footprint, cover, grid_size=grid_size).area
    # Noding can leave round-off slivers where equivalent edges have different
    # subdivisions. Ignore only numerical XY residuals, not a strip at the
    # production grid width. Use the same rule at every Z cut.
    if (missing and grid_size == ROOF_XY_ROUNDOFF_M
            and footprint.difference(cover.buffer(2 * ROOF_XY_ROUNDOFF_M)).area == 0):
        return 0.0
    return float(missing)


def _min_top(footprint, triangles, low, high, grid_size):
    # The top is >= h everywhere iff the union of triangle pieces at or
    # above h covers the entire footprint. Retain the lower search endpoint.
    def covers(h):
        cover = _projection_above(triangles, h, grid_size=grid_size)
        return _uncovered(footprint, cover, grid_size) == 0

    if high - low > ROOF_Z_RESOLUTION_M and covers(high):
        return high
    while high - low > ROOF_Z_RESOLUTION_M:
        mid = (low + high) / 2
        if mid == low or mid == high:
            break
        if covers(mid):
            low = mid
        else:
            high = mid
    return low


class RoofEnvelope:
    """Projected triangle index for coverage and extrema, not sampled rays."""

    def __init__(self, mesh):
        projected = mesh.plan_area > 0
        self.tris = mesh.tris[projected]
        self.plans = sh.polygons(self.tris[:, :, :2])
        self.index = sh.STRtree(self.plans)
        self._plan_area = mesh.plan_area[projected]
        self._flat = (mesh.high - mesh.low)[projected] < GRID_M

    def _overlaps(self, footprint):
        return np.sort(self.index.query(footprint, predicate='intersects'))

    def _grid_usable(self, indices):
        # Rotated vertical faces can have nonzero area from floating-point
        # cancellation. Require at least a production grid cell of width.
        xy = self.tris[indices, :, :2]
        edges = xy - np.roll(xy, 1, axis=1)
        longest = np.linalg.norm(edges, axis=2).max(axis=1)
        return indices[self._flat[indices] | (2 * self._plan_area[indices] >= GRID_M * longest)]

    def sloped_indices(self):
        return self._grid_usable(np.flatnonzero(~self._flat))

    def sloped_zones(self, indices):
        """Visible source facets, excluding lower roof faces even within the same XY footprint."""
        visible = []
        for i in indices:
            datum = self.tris[i]
            footprint = self.plans[i]
            overlapping = self._grid_usable(self._overlaps(footprint))
            relative = _relative_triangles(self.tris[overlapping[overlapping != i]], datum)
            # Skip coplanar neighbours, then clip real plane crossings at equality.
            higher = relative[relative[:, :, 2].max(axis=1) > ROOF_Z_RESOLUTION_M]
            covered = _projection_above(higher, 0, grid_size=ROOF_XY_ROUNDOFF_M)
            exposed = _area_only(sh.difference(footprint, covered, grid_size=ROOF_XY_ROUNDOFF_M))
            visible.extend((datum, part) for part in _polygons(exposed))
        # Apply the existing 0.5 m² minimum to connected exposed roof area,
        # not individual triangles: changing tessellation must not erase a roof.
        components = [p for p in _polygons(_area_only(sh.union_all(
            [part for _, part in visible], grid_size=ROOF_XY_ROUNDOFF_M))) if p.area >= 0.5]
        index = sh.STRtree(components)
        return [(datum, part) for datum, part in visible
                if len(index.query(part.representative_point(), predicate='within'))]

    def zone(self, target, footprint, limit, *, datum=None, grid_size=GRID_M):
        indices = self._overlaps(footprint)
        if grid_size == ROOF_XY_ROUNDOFF_M:
            indices = self._grid_usable(indices)
        triangles, plans = self.tris[indices], self.plans[indices]
        clipped = sh.intersection(plans, footprint, grid_size=grid_size)
        # A triangle may overlap one arm of a concave zone and only touch
        # another. Discard isolated lines/points before polygon-only overlay
        # and before computing extrema for the occupied area.
        mixed = sh.get_type_id(clipped) == sh.GeometryType.GEOMETRYCOLLECTION
        clipped[mixed] = sh.buffer(clipped[mixed], 0)
        precise = grid_size == ROOF_XY_ROUNDOFF_M
        if precise:
            # Noding can attach a round-off spur to a genuine area component.
            # Remove narrow spurs, not just separate sliver polygons, before
            # taking affine extrema. Mitred corners preserve ordinary edges.
            core = sh.buffer(clipped, -2 * grid_size, join_style='mitre')
            clipped = sh.intersection(clipped, sh.buffer(core, 2 * grid_size, join_style='mitre'))
            clipped = np.array([_area_only(part) for part in clipped], dtype=object)
        interior = sh.area(clipped) > 0
        triangles = triangles[interior]
        clipped = clipped[interior]
        # Use the same projected triangles (and precision) at every height,
        # including the unrestricted cut. Union before clipping to the zone.
        cover = _projection_above(triangles, -np.inf, grid_size=grid_size) if precise else (
            _area_only(sh.union_all(clipped, grid_size=grid_size)))
        missing = _uncovered(footprint, cover, grid_size)
        low = high = dz = None
        reasons = []
        delta_high = None
        if len(triangles):
            z = _clipped_heights(triangles, clipped)
            high = float(z.max())
            delta_high = high - target
            if missing == 0:
                low = _min_top(footprint, triangles, float(z.min()), high, grid_size)
                dz = max(abs(delta_high), abs(low - target))
            if datum is not None:
                residual = _relative_triangles(triangles, datum)
                delta = _clipped_heights(residual, clipped)
                delta_high = float(delta.max())
                if missing == 0:
                    delta_low = _min_top(footprint, residual, float(delta.min()), delta_high, grid_size)
                    dz = max(abs(delta_high), abs(delta_low))
        if missing > 0 or dz is None:
            reasons.append('missing_roof_coverage')
        if ((dz is not None and limit - dz <= ROOF_Z_RESOLUTION_M)
                or (delta_high is not None and delta_high >= limit - ROOF_Z_RESOLUTION_M)):
            reasons.append('roof_height')
        return dict(xy_m=list(footprint.representative_point().coords[0]), source_top_m=target,
                    footprint_area_m2=float(footprint.area), missing_area_m2=missing,
                    model_top_m=high, model_min_top_m=low, abs_dz_m=dz,
                    reasons=reasons, status='fail' if reasons else 'pass')


def _roof_zones(ref, cand, limit):
    source_roof = RoofEnvelope(ref)
    slopes = source_roof.sloped_indices()
    origin = np.zeros(2)
    if len(slopes):
        # Keep the fine overlay grid near the source. Applying the same origin
        # to both meshes preserves registration and avoids cancellation in the
        # clipped coverage and height cuts at world-coordinate magnitudes.
        origin = ref.xy_low.min(axis=0)

        def local(mesh):
            triangles = mesh.tris.copy()
            triangles[:, :, :2] -= origin
            return Mesh(triangles)

        ref, cand = local(ref), local(cand)
        source_roof = RoofEnvelope(ref)
        slopes = source_roof.sloped_indices()
    model_roof = RoofEnvelope(cand)
    grid_size = ROOF_XY_ROUNDOFF_M if len(slopes) else GRID_M
    oblique = source_roof.tris[slopes] if len(slopes) else None
    zones = [model_roof.zone(z, part, limit, grid_size=grid_size)
             for z, part in _zones(ref, grid_size=grid_size, oblique=oblique)]
    for datum, part in source_roof.sloped_zones(slopes):
        source_top = float(_clipped_heights(datum[None], [part]).max())
        zones.append(model_roof.zone(source_top, part, limit, datum=datum, grid_size=grid_size))
    if len(slopes):
        for zone in zones:
            zone['xy_m'] = (np.asarray(zone['xy_m'], dtype=float) + origin).tolist()
    return zones


def _upper_envelope(ref, cand, limit):
    a, b = float(ref.high.max()), float(cand.high.max())
    plane = a - EVENT_M
    source_plan = _projection_above(ref.tris[ref.plan_area > 0], plane)
    model_plan = _projection_above(cand.tris[cand.plan_area > 0], plane)
    extra = sh.difference(model_plan, source_plan.buffer(GRID_M), grid_size=GRID_M)
    reasons = []
    if limit - (b - a) <= ROOF_Z_RESOLUTION_M:
        reasons.append('above_source_top')
    if extra.area > 0:
        reasons.append('outside_top_plan')
    return dict(source_top_m=a, model_top_m=b, extra_height_m=max(0.0, b-a),
                plan_cut_z_m=plane, outside_top_plan_m2=float(extra.area),
                reasons=reasons, status='fail' if reasons else 'pass')


def measure(source, model, *, limits=Limits(), gap_m=0.0, typical_scope=None,
            section_levels=None, roof_points=None):
    """Compare in a registered frame. Optional explicit source-witnessed plan.

    An explicit typical scope `(z_min,z_max)` never certifies roof/full body.
    `section_levels` and `roof_points`, when provided, must come from the source
    plan, never the candidate. Roof points supplement rather than replace zone
    coverage. A gap allowance approximates only outer closure.
    """
    if not math.isfinite(gap_m) or not 0 <= gap_m <= 6:
        raise ValueError('gap_m must be finite and in [0,6]')
    ref, cand = Mesh(source), Mesh(model)
    if typical_scope is not None:
        typical_scope = tuple(typical_scope)
        if (len(typical_scope) != 2 or not all(math.isfinite(z) for z in typical_scope)
                or typical_scope[0] >= typical_scope[1]):
            raise ValueError('expected two finite scope levels')
    cached = {}

    def outline(z):
        if z not in cached:
            cached[z] = _outline(ref.cut(z), gap_m, ref.coplanar(z))
        return cached[z]

    if section_levels is None:
        plan = _plan(ref, outline, typical_scope)
    else:
        levels = list(section_levels)
        if (not levels or not all(math.isfinite(z) for z in levels) or len(set(levels)) != len(levels)
                or (typical_scope is not None and not all(typical_scope[0] < z < typical_scope[1] for z in levels))):
            raise ValueError('section levels must be nonempty, finite, unique and within scope')
        plan = {z: ('source_witness', None) for z in levels}
    levels = []
    for z, (kind, event) in sorted(plan.items()):
        a, open_a, small_a = outline(z)
        b, open_b, small_b = _outline(cand.cut(z), gap_m, cand.coplanar(z))
        iou, dist = _similarity(a, b)
        missing, extra = _loop_counts(a, b)
        reasons = []
        if a.is_empty or b.is_empty:
            reasons.append('missing_outline')
        if missing or extra:
            reasons.append('loop_mismatch')
        if iou is None or not iou > limits.min_iou:
            reasons.append('iou')
        if dist is None or not dist < limits.max_hausdorff_m:
            reasons.append('hausdorff')
        if max(open_a, open_b) > GRID_M and gap_m == 0:
            reasons.append('open_section')
        levels.append(dict(z_m=z, kind=kind, event_z_m=event, iou=iou, hausdorff_m=dist,
                           missing_loops=missing, extra_loops=extra, open_source_m=open_a,
                           open_model_m=open_b, discarded_source_loops_m2=small_a,
                           discarded_model_loops_m2=small_b, reasons=reasons,
                           status='fail' if reasons else 'pass'))

    if typical_scope is not None:
        if roof_points is not None:
            raise ValueError('roof probes are outside typical-only scope')
        points = []
    else:
        points = [] if roof_points is None else list(roof_points)
    probes = []
    seen = set()
    for point in points:
        if len(point) != 2 or not all(math.isfinite(x) for x in point):
            raise ValueError('roof probes must be finite XY pairs')
        xy = tuple(float(x) for x in point)
        if xy in seen:
            raise ValueError(f'roof probes must be unique: {xy}')
        seen.add(xy)
        a, b = ref.roof_hits(xy), cand.roof_hits(xy)
        dz = None if a is None or b is None else abs(a-b)
        probes.append(dict(xy_m=list(xy), source_top_m=a, model_top_m=b, abs_dz_m=dz,
                           status='pass' if dz is not None and
                           limits.max_roof_dz_m - dz > ROOF_Z_RESOLUTION_M else 'fail'))
    zones, envelope = [], None
    roof_status = 'out_of_scope'
    if typical_scope is None:
        zones = _roof_zones(ref, cand, limits.max_roof_dz_m)
        envelope = _upper_envelope(ref, cand, limits.max_roof_dz_m)
        roof_status = 'pass' if zones and all(
            r['status'] == 'pass' for r in [*zones, *probes, envelope]) else 'fail'
    failed = any(row['status'] != 'pass' for row in levels) or roof_status == 'fail'
    return dict(schema='oks-level-contour/1', status='fail' if failed else 'pass',
                scope=('typical_only' if typical_scope is not None else 'body'), scope_m=typical_scope,
                level_selection='source_mesh' if section_levels is None else 'source_witness',
                limits=asdict(limits), gap_m=gap_m, min_outline_area_m2=MIN_OUTLINE_AREA_M2,
                levels=levels, roof_zones=zones, roof_probes=probes, roof_envelope=envelope,
                max_abs_dz_m=max((r['abs_dz_m'] for r in zones if r['abs_dz_m'] is not None), default=None),
                roof_status=roof_status)


def _digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('model', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--gap-m', type=float, default=0)
    parser.add_argument('--plan', type=Path, help='Optional source-witnessed levels and roof points JSON')
    args = parser.parse_args(argv)
    try:
        if args.out.exists() or args.out.is_symlink():
            raise ValueError('output already exists')
        if args.source.samefile(args.model):
            raise ValueError('source and model must be independent inputs')
        if any(p.suffix.lower() != '.npy' for p in (args.source, args.model)):
            raise ValueError('expected .npy world triangle readbacks')
        inputs = [args.source, args.model] + ([args.plan] if args.plan else [])
        if args.plan and any(args.plan.samefile(p) for p in (args.source, args.model)):
            raise ValueError('plan is also a geometry input')
        before = [_digest(p) for p in inputs]
        config = {}
        if args.plan:
            config = json.loads(args.plan.read_text(encoding='utf-8'))
            if not isinstance(config, dict) or set(config) - {'section_levels', 'roof_points', 'typical_scope',
                                                               'source_readback_sha256'}:
                raise ValueError('unsupported contour plan fields')
            if config.pop('source_readback_sha256', None) != before[0] or not config.get('section_levels'):
                raise ValueError('plan must bind the source readback and list the section levels')
        facts = measure(np.load(args.source, allow_pickle=False), np.load(args.model, allow_pickle=False),
                        gap_m=args.gap_m, **config)
        if before != [_digest(p) for p in inputs]:
            raise ValueError('input changed during measurement')
        facts.update(source_readback_sha256=before[0], model_readback_sha256=before[1])
        if args.plan:
            facts['plan_sha256'] = before[2]
        wire = json.dumps(facts, indent=2, allow_nan=False) + '\n'
        with args.out.open('x', encoding='utf-8') as stream:
            stream.write(wire)
        return 0 if facts['status'] == 'pass' else 1
    except (TypeError, ValueError, OSError, sh.GEOSException) as exc:
        parser.exit(2, f'level contour: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
