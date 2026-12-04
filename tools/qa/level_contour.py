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


def _zones(mesh):
    flat = (mesh.high - mesh.low < GRID_M) & (mesh.plan_area > GRID_M**2)
    groups, group_ids = np.unique(np.rint(mesh.high[flat] / EVENT_M) * EVENT_M, return_inverse=True)
    triangles = mesh.tris[flat]
    covered = Polygon()
    zones = []
    for i in reversed(range(len(groups))):
        surface = _surface(triangles[group_ids == i, :, :2])
        surface = sh.union_all(_polygons(surface), grid_size=GRID_M)
        visible = sh.difference(surface, covered, grid_size=GRID_M)
        covered = sh.union(covered, surface, grid_size=GRID_M)
        for part in sorted(_polygons(visible), key=lambda p: p.bounds):
            if part.area < 0.5:
                continue
            xy = tuple(part.representative_point().coords[0])
            top = mesh.roof_hits(xy)
            if top is not None and abs(top - groups[i]) <= EVENT_M:
                zones.append(xy)
    return zones


def measure(source, model, *, limits=Limits(), gap_m=0.0, typical_scope=None,
            section_levels=None, roof_points=None):
    """Compare in a registered frame. Optional explicit source-witnessed plan.

    An explicit typical scope `(z_min,z_max)` never certifies roof/full body.
    `section_levels` and `roof_points`, when provided, must come from the source
    plan, never the candidate. A gap allowance approximates only outer closure.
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
        points = _zones(ref) if roof_points is None else list(roof_points)
    zones = []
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
        zones.append(dict(xy_m=list(xy), source_top_m=a, model_top_m=b, abs_dz_m=dz,
                          status='pass' if dz is not None and dz < limits.max_roof_dz_m else 'fail'))
    failed = (any(row['status'] != 'pass' for row in levels + zones)
              or (typical_scope is None and not zones))
    return dict(schema='oks-level-contour/1', status='fail' if failed else 'pass',
                scope=('typical_only' if typical_scope is not None else 'body'), scope_m=typical_scope,
                level_selection='source_mesh' if section_levels is None else 'source_witness',
                limits=asdict(limits), gap_m=gap_m, min_outline_area_m2=MIN_OUTLINE_AREA_M2,
                levels=levels, roof_zones=zones,
                max_abs_dz_m=max((r['abs_dz_m'] for r in zones if r['abs_dz_m'] is not None), default=None),
                roof_status=('out_of_scope' if typical_scope else 'pass' if zones and
                             all(r['status'] == 'pass' for r in zones) else 'fail'))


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
