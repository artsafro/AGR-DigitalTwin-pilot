"""DEC-06 section dimensions for explicitly scoped facade strips (new-case)."""
from __future__ import annotations

from collections import Counter
import hashlib
import json

import numpy as np
from shapely.geometry import LineString, MultiPoint, Polygon

from tools.methods.body.contours import section_segments

TOL_M = 0.0006  # source coordinate / support-plane comparison budget, not a gap rule
THRESHOLD_MM = 50
SEARCH_M = 2.0  # maximum search along the seed normal, not evidence of locality


def _axes(center, ring):
    sides = np.roll(ring, -1, axis=0) - ring
    lengths = np.linalg.norm(sides, axis=1)
    unit = sides / lengths[:, None]
    projection = np.clip(np.sum((center - ring) * unit, axis=1), 0, lengths)
    distances = np.linalg.norm(ring + unit * projection[:, None] - center, axis=1)
    i = int(distances.argmin())
    tangent = unit[i]
    return np.column_stack((tangent, [tangent[1], -tangent[0]])), i


def _id(ids, normal, plane):
    # Identity is scoped by the source file hash in the report. Multiple
    # coplanar objects can witness a single plane at the five stations.
    key = [ids, np.round(normal, 5).tolist(), round(float(plane), 4)]
    return 'F-' + hashlib.sha256(json.dumps(key).encode()).hexdigest()[:16]


def _hits(lines, stations, limit):
    for u in stations:
        candidates = []
        for a, b, name in lines:
            if abs(a[0] - b[0]) < 1e-8 or not min(a[0], b[0]) - 1e-8 <= u <= max(a[0], b[0]) + 1e-8:
                continue
            v = a[1] + (u - a[0]) * (b[1] - a[1]) / (b[0] - a[0])
            if abs(v) <= limit:
                candidates.append((v, a, b, name))
        yield candidates


def _section(z, strip, walls, blockers, center, axes, refined=False):
    result = dict(z_m=z, support=None, projection_mm=None, air_gap_mm=None)
    profile = np.asarray(section_segments(strip, z))
    if not profile.size:
        return dict(result, reason='missing_strip_section')
    profile = (profile - center) @ axes
    low, high = profile.reshape(-1, 2).min(axis=0), profile.reshape(-1, 2).max(axis=0)
    context = [(a, b, name) for name, mesh in walls
               for a, b in (np.asarray(section_segments(mesh, z)).reshape(-1, 2, 2) - center) @ axes]
    stations = [low[0] - .002, low[0] + .001, (high[0] + low[0]) / 2, high[0] - .001, high[0] + .002]
    sets = list(_hits(context, stations, SEARCH_M))
    if not all(sets):
        return dict(result, reason='missing_support', diagnostic={'hit_stations': [bool(s) for s in sets]})
    winners = [max(s, key=lambda h: h[0]) for s in sets]
    evidence = {'station_object_ids': [h[3] for h in winners],
                'station_depths_mm': [float(h[0] * 1000) for h in winners]}
    _, a, b, _ = winners[2]
    tangent = (b - a) / np.linalg.norm(b - a)
    if tangent[0] < 0:
        tangent = -tangent
    normal = np.array([-tangent[1], tangent[0]])
    if not refined and abs(normal[0]) > .001:
        if normal[1] < .7:
            return dict(result, reason='side_face', diagnostic=evidence)
        # After reprojecting a plausible facade face, a newly selected return
        # is evidence that the shoulder/centre support changed, not the seed.
        return _section(z, strip, walls, blockers, center, axes @ np.column_stack((tangent, normal)), True)
    if abs(normal[0]) > .001 or np.ptp([h[0] for h in winners]) > TOL_M:
        return dict(result, reason='stepped_support', diagnostic=evidence)
    for (_, a2, b2, _) in winners:
        edge = (b2 - a2) / np.linalg.norm(b2 - a2)
        if abs(float(edge @ normal)) > .001:
            return dict(result, reason='stepped_support', diagnostic=evidence)
    points = (profile - a) @ np.column_stack((tangent, normal))
    front, rear = points[:, :, 1].max(), points[:, :, 1].min()
    world_normal = axes @ normal
    plane = float((center + axes @ a) @ world_normal)
    ids = sorted({h[3] for h in winners})
    support = dict(id=_id(ids, world_normal, plane), object_ids=ids, normal_xy=world_normal.tolist(),
                   plane_m=plane, reason='outermost_coherent_face_at_strip_and_shoulders')
    evidence.update(candidate_support=support, candidate_projection_mm=float(front * 1000),
                    candidate_signed_rear_mm=float(rear * 1000))
    if front < -TOL_M:
        return dict(result, reason='behind_plane', diagnostic=evidence)
    footprint = MultiPoint(profile.reshape(-1, 2)).convex_hull
    distance, nearest_id = min((footprint.distance(LineString([p, q])), name) for p, q, name in context)
    if rear > distance + TOL_M:
        evidence.update(nearest_distance_mm=distance * 1000, nearest_object_id=nearest_id)
        return dict(result, reason='competing_reference', diagnostic=evidence)
    obstacles = [(p, q, name) for name, mesh in blockers
                 for p, q in (np.asarray(section_segments(mesh, z)).reshape(-1, 2, 2) - center) @ axes]
    for hits, winner in zip(_hits(obstacles, stations, SEARCH_M), winners):
        for v, _, _, name in hits:
            if winner[0] + TOL_M < v < high[1] + TOL_M:
                return dict(result, reason='intervening_object', diagnostic=dict(evidence, obstacle_id=name))
    return dict(result, support=support, reason='measured', projection_mm=float(front * 1000),
                signed_rear_mm=float(rear * 1000), air_gap_mm=float(max(0., rear) * 1000),
                section_mm=(points * 1000).tolist())


def section_disposition(sections):
    for reason in ('side_face', 'stepped_support', 'missing_strip_section', 'missing_support',
                   'intervening_object', 'behind_plane', 'competing_reference'):
        if any(s['reason'] == reason for s in sections):
            return reason
    if not sections:
        return 'missing_strip_section'
    datum = sections[0]['support']
    for section in sections[1:]:
        support = section['support']
        if (np.linalg.norm(np.subtract(datum['normal_xy'], support['normal_xy'])) > .001
                or abs(datum['plane_m'] - support['plane_m']) > TOL_M):
            return 'vertical_support_change'
    if all(s['air_gap_mm'] > 1000 * TOL_M for s in sections):
        return 'detached'
    if any(s['air_gap_mm'] > 1000 * TOL_M for s in sections):
        return 'mixed_gap'
    largest = max(abs(s['projection_mm']) for s in sections)
    return 'threshold_review' if abs(largest - THRESHOLD_MM) <= 1000 * TOL_M else 'attached_review'


def measure(strips, cladding, blockers, ring):
    """Sample horizontal bands in world metres. Outputs are review dispositions, not bake commands."""
    ring = np.asarray(ring, dtype=float)
    if (ring.ndim != 2 or ring.shape[1] != 2 or len(ring) < 3 or not np.all(np.isfinite(ring))
            or np.any(np.all(ring == np.roll(ring, 1, axis=0), axis=1))):
        raise ValueError('Expected finite ring vertices without repeated closing point')
    polygon = Polygon(ring)
    if not polygon.is_valid or not polygon.exterior.is_ccw:
        raise ValueError('Expected a valid counterclockwise outer facade ring')
    context = []
    for group in (cladding, blockers):
        context.append([(name, mesh, mesh.min(axis=(0, 1))[:2], mesh.max(axis=(0, 1))[:2])
                        for name, mesh in sorted(group.items())])
    rows = []
    for name, mesh in sorted(strips.items()):
        lo, hi = mesh.min(axis=(0, 1)), mesh.max(axis=(0, 1))
        center = (lo[:2] + hi[:2]) / 2
        axes, seed = _axes(center, ring)
        walls, other = [[(n, tris) for n, tris, a, b in group
                         if np.all(center >= a - SEARCH_M - .2) and np.all(center <= b + SEARCH_M + .2)]
                        for group in context]
        # Suppress source float noise in level identity; record this as a
        # sampled schedule, not a continuity certificate for arbitrary meshes.
        levels = {round(float(z), 4) for _, tris in walls for z in np.unique(tris[:, :, 2])
                  if lo[2] + TOL_M < z < hi[2] - TOL_M}
        levels = sorted(levels | {float(lo[2]), float(hi[2])})
        sections = [_section((a + b) / 2, mesh, walls, other, center, axes)
                    for a, b in zip(levels, levels[1:]) if b - a > TOL_M]
        reason = section_disposition(sections)
        rows.append(dict(id=name, height_mm=round(float(hi[2] - lo[2]) * 1000, 2),
                         xy_m=center.tolist(), seed_ring_edge=seed, sections=sections, reason=reason))
    return rows


def summarize(rows):
    return {'height_counts': dict(Counter(str(r['height_mm']) for r in rows)),
            'reasons': dict(Counter(r['reason'] for r in rows)), 'bake_count': 0}
