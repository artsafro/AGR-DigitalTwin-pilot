"""new-case: Shared standard-library course-grid geometry for Max and offline tools.

Work in metres, preserve source face IDs and keep the repeat fixed.
These candidates still require a separate texture and export review.
"""
from __future__ import annotations

from collections import defaultdict
import math

from .facadeatlas_core import frame
from .uvlayout_core import tri_normal


def audit_corners(rows, *, anisotropy_limit):
    """Audit plain source-face rows; retain every face, never infer seam permission.

    Keys: object (str), face (0-based int), vertices (unique source indices),
    xyz (metres in corresponding order). Additional intake fields are retained
    by the caller. Analyse connected closed disk links, including reflex angles.
    """
    k = anisotropy_limit
    if isinstance(k, bool) or not isinstance(k, (float, int)) or not math.isfinite(k) or k < 1:
        raise ValueError('anisotropy_limit must be finite and >= 1')
    if not isinstance(rows, list) or not rows:
        raise ValueError('empty source-face rows')
    seen, coords, incident = set(), {}, defaultdict(list)
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get('object'), str) or not r['object']:
            raise ValueError('missing source object')
        obj, face = r['object'], r.get('face')
        if isinstance(face, bool) or not isinstance(face, int) or face < 0:
            raise ValueError(f'{obj}: invalid source face {face!r}')
        key = (obj, face)
        if key in seen:
            raise ValueError(f'duplicate source face {key}')
        seen.add(key)
        ids, xyz = r.get('vertices'), r.get('xyz')
        if not isinstance(ids, list) or not isinstance(xyz, list) or len(ids) < 3 or len(ids) != len(xyz):
            raise ValueError(f'{key}: partial vertices/xyz')
        if any(isinstance(i, bool) or not isinstance(i, int) or i < 0 for i in ids) or len(set(ids)) != len(ids):
            raise ValueError(f'{key}: invalid source vertex indices')
        for i, p in zip(ids, xyz):
            if not isinstance(p, list) or len(p) != 3 or any(
                isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) for v in p
            ):
                raise ValueError(f'{key}: non-finite/partial xyz')
            vk = (obj, i)
            if vk in coords and p != coords[vk]:
                raise ValueError(f'{key}: inconsistent source vertex {i}')
            coords[vk] = p
            incident[vk].append(r)
        if tri_normal(xyz, [0, 1, 2])[0] is None:
            raise ValueError(f'{key}: degenerate face')
        for j, p in enumerate(xyz):
            if math.dist(p, xyz[(j+1) % len(xyz)]) == 0:
                raise ValueError(f'{key}: zero length edge')
    result = []
    for (obj, vi), faces in sorted(incident.items()):
        if len(faces) < 3:
            continue
        faces = sorted(faces, key=lambda r: r['face'])
        neighbors = []
        for r in faces:
            j = r['vertices'].index(vi)
            neighbors.append({r['vertices'][j-1], r['vertices'][(j+1) % len(r['vertices'])]})
        # A closed disk link is one connected cycle, regardless of valence.
        # Trihedral corners subdivided into 4+ polygons retain the same defect.
        radial_counts = defaultdict(int)
        for ns in neighbors:
            for n in ns:
                radial_counts[n] += 1
        if any(n != 2 for n in radial_counts.values()):
            continue
        adjacent = {i: {j for j in range(len(faces)) if j != i and neighbors[i] & neighbors[j]}
                    for i in range(len(faces))}
        if any(len(ns) != 2 for ns in adjacent.values()):
            continue
        visited, queue = {0}, [0]
        for i in queue:
            for j in adjacent[i] - visited:
                visited.add(j)
                queue.append(j)
        if len(visited) != len(faces):
            continue
        angle_budget = len(faces) * math.degrees(2 * math.asin((k - 1) / (k + 1)))
        angles, lengths = [], []
        for r in faces:
            j = r['vertices'].index(vi)
            p = r['xyz'][j]
            a = [x-y for x, y in zip(r['xyz'][j-1], p)]
            b = [x-y for x, y in zip(r['xyz'][(j+1) % len(r['xyz'])], p)]
            la, lb = math.hypot(*a), math.hypot(*b)
            angle = math.degrees(math.acos(max(-1, min(1, sum(x*y for x, y in zip(a,b))/(la*lb)))))
            fr = frame(r['xyz'])
            if fr is None:
                raise ValueError(f'{obj, r["face"]}: unsupported zero polygon normal')
            n = fr[2]
            cross = (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
            if sum(x*y for x,y in zip(cross,n)) > 0:
                angle = 360-angle  # reflex polygon corner, not the smaller angle
            angles.append(angle)
            lengths.extend([la, lb])
        defect = abs(360 - sum(angles))
        if defect > angle_budget:
            result.append({'object': obj, 'vertex': vi, 'faces': [r['face'] for r in faces],
                           'xyz': coords[(obj, vi)], 'angles_deg': angles, 'angle_sum_deg': sum(angles),
                           'defect_deg': defect, 'max_angle_change_deg': angle_budget,
                           'shortest_incident_edge_m': min(lengths)})
    return {'status': 'needs_seam_policy' if result else 'incomplete', 'passed': False,
            'face_count': len(rows), 'covered_faces': [[r['object'], r['face']] for r in rows],
            'dropped_faces': [], 'corners': result, 'anisotropy_limit': k,
            'limitations': ['closed disk links only; no open/nonmanifold fan certificate', 'not a course phase/panel mask/packing certificate',
                            'no seam exceptions have been approved by this tool']}


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be finite and positive')


def build_chart(rows, *, seam_edges, repeat_m, texel_px_m, z0_m, tolerance_px=0.1):
    """Project each planar face rigidly, propagate translation at complete edges.

    `seam_edges` is an explicit list of {object, vertices:[a,b], faces:[a,b],
    mode:horizontal_phase|all_phase}. horizontal_phase preserves vertical courses;
    all_phase is only for caller-authorized thin returns. Indices are source IDs.
    Every other shared edge is measured at both endpoints; conflicts are reported,
    never silently converted into seams. Partial/vertex contacts need further QA.
    """
    for name, value in [('repeat_m', repeat_m), ('texel_px_m', texel_px_m), ('tolerance_px', tolerance_px)]:
        _positive(value, name)
    if isinstance(z0_m, bool) or not isinstance(z0_m, (int, float)) or not math.isfinite(z0_m):
        raise ValueError('z0_m must be finite')
    audit_corners(rows, anisotropy_limit=1.02)
    if not isinstance(seam_edges, list):
        raise ValueError('seam_edges must be an explicit list')
    by_key = {(r['object'], r['face']): r for r in rows}
    raw, edge_users = {}, defaultdict(list)
    for key, r in sorted(by_key.items()):
        n, _ = tri_normal(r['xyz'], [0, 1, 2])
        h = math.hypot(n[0], n[1])
        if h > 0.01:
            t = (-n[1]/h, n[0]/h, 0.0)
            v = (-n[2]*t[1], n[2]*t[0], h)
        else:
            t, _v, n = frame(r['xyz'])
            v = (n[1]*t[2]-n[2]*t[1], n[2]*t[0]-n[0]*t[2], n[0]*t[1]-n[1]*t[0])
        raw[key] = [[_dot(p, t), _dot((p[0], p[1], p[2]-z0_m), v)] for p in r['xyz']]
        for j, a in enumerate(r['vertices']):
            b = r['vertices'][(j+1) % len(r['vertices'])]
            edge_users[(key[0], tuple(sorted((a, b))))].append(key)
    if any(len(users) > 2 for users in edge_users.values()):
        e = next(e for e, users in edge_users.items() if len(users) > 2)
        raise ValueError(f'nonmanifold source edge {e}')
    seams = {}
    for s in seam_edges:
        if not isinstance(s, dict) or set(s) != {'object', 'vertices', 'faces', 'mode'}:
            raise ValueError(f'unsupported seam entry {s!r}')
        obj, ids, fs, mode = s['object'], s['vertices'], s['faces'], s['mode']
        if not isinstance(obj, str) or not obj or any(
            not isinstance(xs, list) or len(xs) != 2 or len(set(xs)) != 2 or
            any(type(x) is not int or x < 0 for x in xs) for xs in [ids, fs]
        ) or mode not in ['horizontal_phase', 'all_phase']:
            raise ValueError(f'invalid seam entry {s!r}')
        edge = (obj, tuple(sorted(ids)))
        if edge in seams:
            raise ValueError(f'duplicate seam {edge}')
        if set(edge_users.get(edge, [])) != {(obj, f) for f in fs}:
            raise ValueError(f'unmapped seam edge/faces {s!r}')
        seams[edge] = s
    adj = defaultdict(list)
    for edge, users in sorted(edge_users.items()):
        if len(users) != 2 or edge in seams:
            continue
        a, b = users
        vi = edge[1][0]
        ia, ib = by_key[a]['vertices'].index(vi), by_key[b]['vertices'].index(vi)
        delta = [raw[a][ia][k]-raw[b][ib][k] for k in range(2)]
        adj[a].append((b, delta))
        adj[b].append((a, [-d for d in delta]))
    offsets, component = {}, {}
    for root in sorted(by_key):
        if root in offsets:
            continue
        # Common global metre anchor; do not snap vertices to raster or face edges.
        offsets[root] = [0.0, 0.0]
        queue = [root]
        for a in queue:
            component[a] = list(root)
            for b, delta in adj[a]:
                if b not in offsets:
                    offsets[b] = [offsets[a][k]+delta[k] for k in range(2)]
                    queue.append(b)
    chart = {key: [[p[k]+offsets[key][k] for k in range(2)] for p in points]
             for key, points in raw.items()}
    samples, breaks = [], []
    for edge, users in sorted(edge_users.items()):
        if len(users) != 2:
            continue
        a, b = users
        diffs = []
        for vi in edge[1]:
            pa = chart[a][by_key[a]['vertices'].index(vi)]
            pb = chart[b][by_key[b]['vertices'].index(vi)]
            diffs.append([abs((pa[k]-pb[k]+repeat_m/2) % repeat_m-repeat_m/2)*texel_px_m for k in range(2)])
        u, v = [max(p[k] for p in diffs) for k in range(2)]
        record = {'object': edge[0], 'vertices': list(edge[1]), 'faces': [a[1], b[1]],
                  'horizontal_residual_px': u, 'vertical_residual_px': v}
        if edge in seams:
            record['mode'] = seams[edge]['mode']
            breaks.append(record)
        else:
            samples.append(record)
    conflicts = [s for s in samples if max(s['horizontal_residual_px'], s['vertical_residual_px']) > tolerance_px]
    conflicts += [s for s in breaks if s['mode'] == 'horizontal_phase' and s['vertical_residual_px'] > tolerance_px]
    return {'status': 'chart_conflict' if conflicts else 'chart_constructed', 'passed': False,
            'faces': [{'object': k[0], 'face': k[1], 'chart_m': chart[k], 'component': component[k]}
                      for k in sorted(by_key)], 'dropped_faces': [],
            'seams': breaks, 'continuous_edges': samples, 'conflicts': conflicts,
            'max_continuous_residual_px': max((max(s['horizontal_residual_px'], s['vertical_residual_px']) for s in samples), default=0.0),
            'repeat_m': repeat_m, 'texel_px_m': texel_px_m, 'z0_m': z0_m,
            'limitations': ['complete source edges only; no partial-edge or vertex-only certificate',
                            'no panel masks, bitmap equivalence, packing or exported UV QA']}


def fold_chart(faces, *, repeat_m, texel_px_m, tile_px, border_px):
    """Fold each source face by whole periods into a shared brick field.

    Keep metre offsets until conversion to UV. A contained result is NOT a fit
    certificate: incompatible panel masks can still make this placement invalid.
    """
    for name, value in [('repeat_m',repeat_m),('texel_px_m',texel_px_m),('border_px',border_px)]:
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0:
            raise ValueError(f'{name} must be finite and positive')
    if not 512 <= texel_px_m <= 1706:
        raise ValueError('texel_px_m outside legal 512..1706')
    if type(tile_px) is not int or tile_px not in (2048,4096):
        raise ValueError('tile_px must be 2048 or 4096')
    if border_px*2 >= tile_px:
        raise ValueError('border_px leaves no usable tile')
    if not isinstance(faces,list) or not faces:
        raise ValueError('faces must be nonempty')
    seen=set(); result=[]; unplaced=[]
    for f in faces:
        if not isinstance(f,dict) or not {'object','face','chart_m'} <= set(f):
            raise ValueError('partial face')
        key=(f['object'],f['face'])
        if not isinstance(key[0],str) or not key[0] or type(key[1]) is not int or key[1]<0:
            raise ValueError(f'invalid face key {key}')
        if key in seen:
            raise ValueError(f'duplicate face {key}')
        seen.add(key)
        points=f['chart_m']
        if not isinstance(points,list) or len(points)<3 or any(
            not isinstance(p,list) or len(p)!=2 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) for x in p)
            for p in points):
            raise ValueError(f'invalid chart_m {key}')
        # Translation-invariant shoelace: large world origins must not cancel area.
        q=[[p[k]-points[0][k] for k in (0,1)] for p in points]
        area=abs(sum(q[i][0]*q[(i+1)%len(q)][1]-q[(i+1)%len(q)][0]*q[i][1] for i in range(len(q))))/2
        if area<=1e-12:
            raise ValueError(f'degenerate chart_m {key}')
        lo=[min(p[k] for p in points) for k in (0,1)]
        shift=[-math.floor(x/repeat_m)*repeat_m for x in lo]
        px=[[border_px+(p[k]+shift[k])*texel_px_m for k in (0,1)] for p in points]
        extent=[(max(p[k] for p in points)-lo[k])*texel_px_m for k in (0,1)]
        if any(p[k] < border_px-1e-9 or p[k] > tile_px-border_px+1e-9 for p in px for k in (0,1)):
            unplaced.append(list(key))
        result.append({'object':key[0],'face':key[1],'translation_m':shift,
                       'required_extent_px':extent,'uv':[[x/tile_px for x in p] for p in px]})
    return {'status':'fold_overflow' if unplaced else 'fold_contained_masks_unchecked',
            'passed':False,'faces':result,'unplaced':unplaced,'dropped_faces':[],
            'repeat_m':repeat_m,'texel_px_m':texel_px_m,'tile_px':tile_px,'border_px':border_px,
            'limitations':['joint mask equivalence, all-map sampling and padding unchecked',
                           'canonical fold only; overflow is not an impossibility proof']}
