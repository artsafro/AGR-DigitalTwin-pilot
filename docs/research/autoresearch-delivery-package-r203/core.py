"""#203 read-only analysis of GND-03 ring refusals; production ``twinqa.scene`` is never modified.

``scan``     every ring-refusal witness of ``scene._boundary_rings`` (no early return).
``classify`` riser_closed / open_chain / no_common_face + an independent two-sided surface probe.
``c1_drop``  OBSERVE-only candidate: the unchanged production ``_skirt_perimeter_drop`` source
             executed with a hook that adds closed riser components to the surface and contracts
             zero-XY boundary edges before the unchanged planar ring walk.
"""
from collections import Counter, defaultdict
import inspect
import math

from twinqa import scene

TOL = scene._SKIRT_XY_TOL
EPS = scene._RING_TURN_EPS
UP = scene._SKIRT_UP_EPS
PROBE_M = 0.05


def _key(a, b):
    return (a, b) if a < b else (b, a)


def _xy_len(verts, a, b):
    return math.hypot(verts[b][0] - verts[a][0], verts[b][1] - verts[a][1])


def top_faces(shape):
    verts, polys = shape['vertices'], shape['polygons']
    materials = shape.get('polygon_material')
    top = set()
    for idx, p in enumerate(polys):
        nx, ny, nz = scene._polygon_normal(verts, p)
        if nz <= UP * math.hypot(nx, ny, nz):
            continue
        if materials is not None and str(materials[idx]).endswith('_Skirt'):
            continue
        top.add(idx)
    return top


def top_boundary(polys, top):
    count, directed = Counter(), {}
    for face in top:
        p = polys[face]
        for a, b in zip(p, p[1:] + p[:1]):
            count[_key(a, b)] += 1
            directed[_key(a, b)] = (a, b)
    return [directed[e] for e, c in count.items() if c == 1], count


def scan(verts, boundary):
    """All refusal witnesses of ``_boundary_rings`` by kind, in production iteration order."""
    out, in_deg = defaultdict(list), Counter()
    for a, b in boundary:
        out[a].append(b)
        in_deg[b] += 1
    kinds = defaultdict(list)
    for v in set(out) | set(in_deg):
        if len(out.get(v, ())) != in_deg.get(v, 0):
            kinds['imbalance'].append(v)

    def direction(v, w):
        dx, dy = verts[w][0] - verts[v][0], verts[w][1] - verts[v][1]
        return math.atan2(dy, dx) if (dx or dy) else None

    claims = Counter()
    for p, v in boundary:
        choices = out.get(v, [])
        if len(choices) == 1:
            claims[(v, choices[0])] += 1
            continue
        if not choices:
            continue
        back = direction(v, p)
        if back is None:
            kinds['zero_dir'].append((p, v, None))
            continue
        turns, bad = [], False
        for w in choices:
            ang = direction(v, w)
            if ang is None:
                kinds['zero_dir'].append((p, v, w))
                bad = True
                continue
            cw = (back - ang) % (2 * math.pi)
            if cw <= EPS or cw >= 2 * math.pi - EPS:
                kinds['overlap'].append((p, v, w))
                bad = True
                continue
            turns.append((cw, w))
        if bad or not turns:
            continue
        turns.sort()
        if len(turns) > 1 and turns[1][0] - turns[0][0] <= EPS:
            kinds['tie'].append((p, v, turns[0][1]))
            continue
        claims[(v, turns[0][1])] += 1
    kinds['claim'] = [e for e, n in claims.items() if n > 1]
    return dict(kinds)


def riser_components(verts, polys, top):
    """Label non-top faces by components joined across non-vertical edges; closed flag per component."""
    faces_by_edge = defaultdict(list)
    for face, p in enumerate(polys):
        for a, b in zip(p, p[1:] + p[:1]):
            faces_by_edge[_key(a, b)].append(face)
    label, closed = {}, []
    for seed in range(len(polys)):
        if seed in top or seed in label:
            continue
        cid = len(closed)
        label[seed] = cid
        stack, ok = [seed], True
        while stack:
            face = stack.pop()
            p = polys[face]
            nx, ny, nz = scene._polygon_normal(verts, p)
            if nz < -UP * math.hypot(nx, ny, nz):
                ok = False  # downward face (bottom cap): not a riser
            for a, b in zip(p, p[1:] + p[:1]):
                if _xy_len(verts, a, b) <= TOL:
                    continue  # vertical edges neither join nor close components
                incident = faces_by_edge[_key(a, b)]
                if len(incident) != 2 or incident[0] == incident[1]:
                    ok = False
                for other in incident:
                    if other != face and other not in top and other not in label:
                        label[other] = cid
                        stack.append(other)
        closed.append(ok)
    return label, closed, faces_by_edge


class TopIndex:
    """XY grid of top faces for vertical point probes (point-in-polygon in XY)."""

    def __init__(self, verts, polys, top, cell=1.0):
        self.verts, self.polys, self.cell = verts, polys, cell
        self.grid = defaultdict(list)
        for face in top:
            xs = [verts[i][0] for i in polys[face]]
            ys = [verts[i][1] for i in polys[face]]
            for cx in range(math.floor(min(xs) / cell), math.floor(max(xs) / cell) + 1):
                for cy in range(math.floor(min(ys) / cell), math.floor(max(ys) / cell) + 1):
                    self.grid[(cx, cy)].append(face)

    def hit(self, x, y):
        for face in self.grid.get((math.floor(x / self.cell), math.floor(y / self.cell)), ()):
            pts = [self.verts[i] for i in self.polys[face]]
            inside = False
            for (ax, ay, _), (bx, by, _) in zip(pts, pts[1:] + pts[:1]):
                if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                    inside = not inside
            if inside:
                return True
        return False


def classify(shape, top, kinds, label, closed, faces_by_edge, index):
    verts = shape['vertices']
    rows = []
    for p, v, w in kinds.get('overlap', []):
        pv = [f for f in faces_by_edge[_key(p, v)] if f not in top]
        vw = [f for f in faces_by_edge[_key(v, w)] if f not in top]
        common = sorted(set(pv) & set(vw))
        comps = {label[f] for f in pv} & {label[f] for f in vw}
        if common:
            cls = 'riser_closed' if any(closed[label[f]] for f in common) else 'open_chain'
        elif comps:
            cls = 'riser_closed' if any(closed[c] for c in comps) else 'open_chain'
        else:
            cls = 'no_common_face'
        a, b = (p, v) if _xy_len(verts, p, v) >= _xy_len(verts, v, w) else (v, w)
        mx, my = (verts[a][0] + verts[b][0]) / 2, (verts[a][1] + verts[b][1]) / 2
        length = _xy_len(verts, a, b)
        nx, ny = -(verts[b][1] - verts[a][1]) / length, (verts[b][0] - verts[a][0]) / length
        left = index.hit(mx + PROBE_M * nx, my + PROBE_M * ny)
        right = index.hit(mx - PROBE_M * nx, my - PROBE_M * ny)
        rows.append({'p': p, 'v': v, 'w': w, 'class': cls,
                     'probe': 'two_sided' if left and right else 'one_sided' if left or right else 'none',
                     'dz_m': round(abs(verts[p][2] - verts[w][2]), 6)})
    return rows


# --- C1: production source + hooks -------------------------------------------------------------

_SRC = inspect.getsource(scene._skirt_perimeter_drop)
_TOP_ANCHOR = "    if not top:\n        return \"unmeasurable\", None\n"
_RING_ANCHOR = "    rings = _boundary_rings(verts, boundary)\n"
assert _SRC.count(_TOP_ANCHOR) == 1 and _SRC.count(_RING_ANCHOR) == 1, 'production source drift'
_C1_SRC = (_SRC.replace('def _skirt_perimeter_drop(', 'def _r203_c1(', 1)
           .replace(_TOP_ANCHOR, "    top = _R203_EXTEND(verts, polys, top)\n" + _TOP_ANCHOR, 1)
           .replace(_RING_ANCHOR, "    rings = _R203_RINGS(verts, boundary)\n", 1))


def _extend(verts, polys, top):
    label, closed, _ = riser_components(verts, polys, top)
    return top | {f for f, c in label.items() if closed[c]}


def _rings(verts, boundary):
    parent = {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x

    flat = {(a, b) for a, b in boundary if _xy_len(verts, a, b) <= TOL}
    for a, b in flat:
        parent[find(a)] = find(b)
    mapped, back = [], {}
    for a, b in boundary:
        if (a, b) in flat:
            continue
        e = (find(a), find(b))
        if e in back:
            return None  # contraction merged two boundary edges: refuse
        back[e] = (a, b)
        mapped.append(e)
    rings = scene._boundary_rings(verts, mapped)
    return None if rings is None else [[back[e] for e in ring] for ring in rings]


def c1_drop(mesh, enabled=True):
    namespace = dict(vars(scene))
    namespace['_R203_EXTEND'] = _extend if enabled else (lambda verts, polys, top: top)
    namespace['_R203_RINGS'] = _rings if enabled else scene._boundary_rings
    exec(compile(_C1_SRC, '<r203-c1>', 'exec'), namespace)
    return namespace['_r203_c1'](mesh)


def analyse(mesh):
    shape = mesh['face_geometry']
    verts, polys = shape['vertices'], shape['polygons']
    top = top_faces(shape)
    boundary, _ = top_boundary(polys, top)
    kinds = scan(verts, boundary)
    label, closed, faces_by_edge = riser_components(verts, polys, top)
    rows = classify(shape, top, kinds, label, closed, faces_by_edge, TopIndex(verts, polys, top))
    return {
        'production': list(scene._skirt_perimeter_drop(mesh) or ()),
        'c1_identity': list(c1_drop(mesh, enabled=False) or ()),
        'c1': list(c1_drop(mesh) or ()),
        'witness_counts': {k: len(v) for k, v in kinds.items()},
        'first_overlap': list(kinds['overlap'][0]) if kinds.get('overlap') else None,
        'overlap_classes': dict(Counter(f"{r['class']}/{r['probe']}" for r in rows).most_common()),
        'closed_riser_faces': sum(1 for f, c in label.items() if closed[c]),
        'overlap_rows_head': rows[:5],
        'overlap_dz_max_m': max((r['dz_m'] for r in rows), default=None),
    }
