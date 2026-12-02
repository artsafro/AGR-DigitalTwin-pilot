"""Visibility invariants of the operation kernel: what must hold before and after every operation [D108, D115].

The invariant is visibility, not closure (grilling log Q18): an open border is normal at a joint as long as nobody
sees it. After an operation on a part (1) every open border edge lies inside another shell — a neighbouring part, or
another shared-vertex component of the same part — embedded at least `embed_min_m` (10 mm), or below the Ground, or
the part is an opacity / glass plane; the component that owns the edge never hides it; (2) no face was deleted that was
not covered: a projection of the scene from many directions loses no pixel; (3) no viewer sees a back face (gnawed
geometry, flipped normals) except on parts that are two-sided on purpose; (4) no co-directional faces closer than
`overlap_min_m` (5 mm, reg p.8 §3.9; z-fighting). The checks return counts and the first offenders so a broken
invariant can roll the operation back and stop with a question.

NPM opacity swaps [D109]: the plane counts as cover, so filling an old railing gap is not a failure (the opacity
map restores that gap). The lost-pixel tolerance remains zero. Only rays whose BEFORE first hit was a registered
candidate actually replaced by a verified quad (>2 triangles -> 2) are exempt from lost pixels: its thickness
vanishes. The triangles must cover all four source PCA rectangle corners on its mid-plane with unchanged tangent
extents; duplicate/degenerate triangles, shifted planes and shrunken planes get no exemption. Registration alone,
deleting a part, and holes in any other first-hit part are not exempt.
This first-hit rule was confirmed by the orchestrator on #292 (2026-10-19); it is not a global opacity hole waiver.

Pure numpy on triangle meshes in metres (the 2-4 checks reuse `twinqa.clearance`); no Blender. Meant for parts and
synthetic scenes: the ray probe tests every ray against every triangle, so a whole building needs a BVH (the
bpy kernel, later cards). The probe sees nothing smaller than one pixel (`2 * radius / resolution`).
Not here yet: quad dominance and texel readiness [D129] (they need polygons, not triangles).

Relative to the source [D201] (#968): with `Context(source=<scene>)` the checks of `check_operation` take a baseline
from the source - per invariant the set of violators (open border edges not hidden, back-face pixels, close-overlap
face pairs) - and an operation passes when it adds no NEW violator; what the source already violates is reported as
`baseline` ("было до нас"), never as a failure. Each result then carries `baseline`, `after` and `count` = new
violators, whose offenders name the new elements. Identity: a border edge is pre-existing when both its ends lie
within `WELD_M` of ONE baseline edge (a split border stays the same border); a back-face pixel by (direction, pixel)
on one probe frame spanning source and after; an overlap pair when all corners of both faces lie within `WELD_M` of
the baseline overlap faces. The hole check is already relative (before vs after). An empty source = no baseline.
Pattern: none - kernel foundation (grilling log card C3).
"""
from dataclasses import dataclass, field
from typing import Iterable

import numpy as np

from twinqa.clearance import near_parallel_overlaps
from twinqa.geometry.mesh import weld

EMBED_MIN_M = 0.010
OVERLAP_MIN_M = 0.005
WELD_M = 1e-4
_EPS = 1e-9
_BUDGET = 4_000_000     # ray x triangle pairs per numpy block


@dataclass(frozen=True)
class Mesh:
    vertices: np.ndarray   # (n, 3) metres
    triangles: np.ndarray  # (m, 3) int, counter-clockwise seen from the outside

    def __post_init__(self):
        v = np.asarray(self.vertices, dtype=float)
        t = np.asarray(self.triangles, dtype=int)
        if v.ndim != 2 or v.shape[1] != 3 or t.ndim != 2 or t.shape[1] != 3:
            raise ValueError("vertices must be (n, 3) and triangles (m, 3)")
        if len(t) and (t.min() < 0 or t.max() >= len(v)):
            raise ValueError("triangle index outside the vertices")
        if not np.isfinite(v).all():
            raise ValueError("vertices must be finite")
        object.__setattr__(self, "vertices", v)
        object.__setattr__(self, "triangles", t)

    def corners(self) -> np.ndarray:
        return self.vertices[self.triangles]


Scene = dict[str, Mesh]   # part id -> mesh


@dataclass(frozen=True)
class Context:
    ground_z: float | None = None                      # border edges at or below it are hidden
    opacity_parts: frozenset = frozenset()             # opacity / glass planes: open borders and back faces allowed
    embed_min_m: float = EMBED_MIN_M
    overlap_min_m: float = OVERLAP_MIN_M
    resolution: int = 48                               # rays per side of the probe
    lost_pixels_max: int = 0
    source: dict | None = field(default=None, compare=False, hash=False)   # [D201] baseline scene, None = absolute


@dataclass(frozen=True)
class InvariantResult:
    name: str
    passed: bool
    count: int
    offenders: tuple = ()      # up to 5 short descriptions
    gating: bool = True        # False = report-only: shown, but does not fail the report (#370)
    baseline: int | None = None   # [D201] violators already in the source; None = absolute check
    after: int | None = None      # [D201] violators after the op (count = the NEW ones among them)


@dataclass(frozen=True)
class InvariantReport:
    results: tuple = ()
    passed: bool = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "passed", all(r.passed for r in self.results if r.gating))

    @property
    def broken(self) -> tuple:
        return tuple(r for r in self.results if not r.passed and r.gating)

    def to_dict(self) -> dict:
        return {"passed": self.passed,
                "results": [{"name": r.name, "passed": r.passed, "count": r.count, "offenders": list(r.offenders),
                             "gating": r.gating,
                             **({} if r.baseline is None else {"baseline": r.baseline, "after": r.after,
                                                               "new": r.count})}
                            for r in self.results]}


def _result(name, offenders):
    return InvariantResult(name, not offenders, len(offenders), tuple(str(o) for o in offenders[:5]))


# ---- geometry helpers -------------------------------------------------------------------------------------------

def _triangle_shells(mesh: Mesh, ids: np.ndarray) -> np.ndarray:
    """(t,) shell id of every triangle: triangles sharing a welded (0.1 mm) vertex belong to one shell.

    Connectivity uses the welded ids, so a shell whose vertices are split at UV / normal seams stays one shell.
    """
    parent = np.arange(int(ids.max()) + 1, dtype=int)

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = int(parent[x])
        return x

    welded = ids[mesh.triangles]
    for a, b, c in welded:
        ra = find(int(a))
        for raw in (int(b), int(c)):
            rb = find(raw)
            if ra != rb:
                parent[rb] = ra
    return np.array([find(int(a)) for a in welded[:, 0]], dtype=int)


def _border_records(mesh: Mesh) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Border edges as world points, the shell of the triangle that owns each edge, and the shell of every triangle.

    Points match `border_edges`: an edge used by exactly one triangle after a 0.1 mm weld.
    """
    if not len(mesh.triangles):
        return np.zeros((0, 2, 3)), np.zeros((0,), dtype=int), np.zeros((0,), dtype=int)
    ids = weld(mesh.vertices, WELD_M)
    tri_comp = _triangle_shells(mesh, ids)
    welded = ids[mesh.triangles]
    pairs = np.sort(np.stack([welded[:, [0, 1]], welded[:, [1, 2]], welded[:, [2, 0]]], axis=1).reshape(-1, 2), axis=1)
    owner = np.repeat(np.arange(len(mesh.triangles)), 3)
    order = np.lexsort((pairs[:, 1], pairs[:, 0]))
    pairs, owner = pairs[order], owner[order]
    change = np.empty(len(pairs), dtype=bool)
    change[0] = True
    if len(pairs) > 1:
        change[1:] = np.any(pairs[1:] != pairs[:-1], axis=1)
    starts = np.flatnonzero(change)
    ends = np.concatenate([starts[1:], [len(pairs)]])
    single = (ends - starts) == 1
    use = pairs[starts[single]]
    first = np.zeros(int(ids.max()) + 1, dtype=int)
    first[ids[::-1]] = np.arange(len(ids))[::-1]    # a vertex of each welded id
    return mesh.vertices[first[use]], tri_comp[owner[starts[single]]], tri_comp


def border_edges(mesh: Mesh) -> np.ndarray:
    """(k, 2, 3) world points of the edges used by exactly one triangle, after a 0.1 mm weld."""
    return _border_records(mesh)[0]


def winding_number(points: np.ndarray, mesh: Mesh) -> np.ndarray:
    """(P,) generalised winding number of a closed mesh: about +1 inside, 0 outside (Van Oosterom-Strackee)."""
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    tri = mesh.corners()
    if not len(tri) or not len(points):
        return np.zeros(len(points))
    total = np.zeros(len(points))
    step = max(1, _BUDGET // (9 * len(tri)))
    for s in range(0, len(points), step):
        r = tri[None, :, :, :] - points[s:s + step, None, None, :]          # (P, T, 3, 3)
        ra, rb, rc = r[:, :, 0], r[:, :, 1], r[:, :, 2]
        la, lb, lc = (np.linalg.norm(x, axis=-1) for x in (ra, rb, rc))
        num = np.einsum("ptk,ptk->pt", ra, np.cross(rb, rc))
        den = la * lb * lc + np.einsum("ptk,ptk->pt", ra, rb) * lc + np.einsum("ptk,ptk->pt", ra, rc) * lb \
            + np.einsum("ptk,ptk->pt", rb, rc) * la
        total[s:s + step] = (2 * np.arctan2(num, den)).sum(axis=1) / (4 * np.pi)
    return total


def distance_to_surface(points: np.ndarray, mesh: Mesh) -> np.ndarray:
    """(P,) distance from every point to the nearest triangle of the mesh."""
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    tri = mesh.corners()
    if not len(tri) or not len(points):
        return np.full(len(points), np.inf)
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    e1, e2 = b - a, c - a
    n = np.cross(e1, e2)
    nn = np.linalg.norm(n, axis=1)
    d11, d12, d22 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
    det = d11 * d22 - d12 * d12
    out = np.empty(len(points))
    step = max(1, _BUDGET // (9 * len(tri)))
    for s in range(0, len(points), step):
        p = points[s:s + step, None, :]
        sv = p - a[None]
        d1, d2 = (sv * e1[None]).sum(2), (sv * e2[None]).sum(2)
        with np.errstate(divide="ignore", invalid="ignore"):
            l1 = (d22 * d1 - d12 * d2) / det
            l2 = (d11 * d2 - d12 * d1) / det
            plane = np.abs((sv * n[None]).sum(2)) / nn
        inside = (det > 1e-18) & (nn > 1e-12) & (l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1)
        best = np.where(inside, plane, np.inf)
        for p0, p1 in ((a, b), (b, c), (c, a)):
            seg = (p1 - p0)[None]
            ll = np.maximum((seg * seg).sum(2), 1e-30)
            t = np.clip(((p - p0[None]) * seg).sum(2) / ll, 0.0, 1.0)
            best = np.minimum(best, np.linalg.norm(p - (p0[None] + t[..., None] * seg), axis=2))
        out[s:s + step] = best.min(axis=1)
    return out


def _directions() -> np.ndarray:
    """The 26 directions of a cube's faces, edges and corners, unit length."""
    d = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)],
                 dtype=float)
    return d / np.linalg.norm(d, axis=1)[:, None]


def _first_hits(origins, d, corners, budget=_BUDGET):
    """Nearest triangle along d for every origin: (index or -1, back_face flag). Moller-Trumbore with matmuls."""
    r = len(origins)
    if not len(corners):
        return np.full(r, -1), np.zeros(r, dtype=bool)
    v0 = corners[:, 0]
    e1, e2 = corners[:, 1] - v0, corners[:, 2] - v0
    h = np.cross(d, e2)
    a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-14
    f = np.where(ok, 1.0 / np.where(ok, a, 1.0), 0.0)
    n = np.cross(e1, e2)
    w = np.cross(e1, d)
    c_u, c_v, c_t = (v0 * h).sum(1), (v0 * w).sum(1), (v0 * n).sum(1)
    hit = np.full(r, -1)
    step = max(1, budget // len(corners))
    for s in range(0, r, step):
        o = origins[s:s + step]
        u = (o @ h.T - c_u) * f
        v = (o @ w.T - c_v) * f
        t = (o @ n.T - c_t) * f
        valid = ok & (u >= -_EPS) & (v >= -_EPS) & (u + v <= 1 + _EPS) & (t > _EPS)
        t = np.where(valid, t, np.inf)
        idx = t.argmin(axis=1)
        found = np.isfinite(t[np.arange(len(o)), idx])
        hit[s:s + step] = np.where(found, idx, -1)
    back = np.zeros(r, dtype=bool)
    got = hit >= 0
    back[got] = (n[hit[got]] @ d) > 0       # the ray travels along the normal: it enters from behind
    return hit, back


def _grid(center, radius, d, res):
    helper = np.array([0.0, 0.0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(d, helper)
    u /= np.linalg.norm(u)
    v = np.cross(d, u)
    cell = 2 * radius / res
    s = (np.arange(res) + 0.37) * cell - radius           # off-centre so rays avoid shared edges and axis planes
    gx, gy = np.meshgrid(s, s + 0.11 * cell)
    return center - d * (1.5 * radius) + gx.reshape(-1, 1) * u + gy.reshape(-1, 1) * v


def _stack(scene: Scene):
    parts = list(scene)
    corners = [scene[p].corners() for p in parts]
    owner = np.concatenate([np.full(len(c), i) for i, c in enumerate(corners)]) if corners else np.zeros(0, int)
    return parts, (np.concatenate(corners) if corners else np.zeros((0, 3, 3))), owner


def _frame(*scenes: Scene):
    pts = np.concatenate([m.vertices for s in scenes for m in s.values() if len(m.vertices)] or [np.zeros((1, 3))])
    lo, hi = pts.min(0), pts.max(0)
    return (lo + hi) / 2, max(float(np.linalg.norm(hi - lo)) / 2 * 1.02, 1e-3)


# ---- the four invariants ----------------------------------------------------------------------------------------

def open_borders_hidden(scene: Scene, part: str, ctx: Context = Context()) -> InvariantResult:
    """(1) Every open border edge of `part` is inside another shell (>= embed_min_m deep) or at / below the Ground.

    Another shell is a different part, or a shared-vertex component of `part` that does not contain the edge.
    """
    return _result("open_borders_hidden", [_edge_name(part, e) for e in _unhidden_edges(scene, part, ctx)])


def _edge_name(part, e):
    return f"{part}: edge {np.round(e[0], 4).tolist()} -> {np.round(e[1], 4).tolist()}"


def _require_part(scene: Scene, part: str) -> Mesh:
    """The named mesh, or an error that names `part`: an unknown key never passes silently."""
    if part not in scene:
        raise ValueError(f"unknown part {part!r}")
    return scene[part]


def _require_finite(ctx: Context) -> None:
    if not np.isfinite(ctx.embed_min_m):
        raise ValueError("embed_min_m must be finite")
    if ctx.ground_z is not None and not np.isfinite(ctx.ground_z):
        raise ValueError("ground_z must be finite")


def _mark_embedded(samples: np.ndarray, hidden: np.ndarray, mesh: Mesh, embed_min_m: float) -> None:
    """Mark samples that sit at least embed_min_m inside `mesh` (winding, then depth)."""
    if hidden.all() or not len(mesh.triangles):
        return
    todo = np.flatnonzero(~hidden)
    inside = np.abs(winding_number(samples[todo], mesh)) > 0.5
    deep_at = todo[inside]
    if not len(deep_at):
        return
    deep = distance_to_surface(samples[deep_at], mesh) >= embed_min_m - 1e-9
    hidden[deep_at[deep]] = True


def _unhidden_edges(scene: Scene, part: str, ctx: Context) -> np.ndarray:
    """(k, 2, 3) open border edges of `part` that no other shell embeds and that are not at / below the Ground."""
    _require_finite(ctx)
    mesh = _require_part(scene, part)
    if part in ctx.opacity_parts:
        return np.zeros((0, 2, 3))
    edges, edge_comp, tri_comp = _border_records(mesh)
    if not len(edges):
        return edges
    samples = np.concatenate([edges[:, 0], edges[:, 1], edges.mean(axis=1)])        # ends and middle of every edge
    hidden = np.zeros(len(samples), dtype=bool)
    if ctx.ground_z is not None:
        hidden |= samples[:, 2] <= ctx.ground_z + 1e-6
    for other, other_mesh in scene.items():
        if other == part:
            continue
        _mark_embedded(samples, hidden, other_mesh, ctx.embed_min_m)
    k = len(edges)
    for cid in np.unique(tri_comp):                 # other shells of the same part; a shell never hides itself
        own = np.tile(edge_comp == cid, 3)          # samples are [ends 0, ends 1, middles], k each
        if own.all():
            continue
        saved = hidden[own].copy()
        hidden[own] = True                          # skip the shell's own samples, restore them afterwards
        _mark_embedded(samples, hidden, Mesh(mesh.vertices, mesh.triangles[tri_comp == cid]), ctx.embed_min_m)
        hidden[own] = saved
    return edges[~(hidden[:k] & hidden[k:2 * k] & hidden[2 * k:])]


def _is_source_opacity_quad(source: Mesh, plane: Mesh) -> bool:
    """Verify coverage and source PCA mid-plane/extents, independently of vertex order or diagonal.

    Counts/rank alone admit duplicate triangles and moved/shrunken quads. Match all four corners with
    absolute numerical precision (not a relative tolerance that grows with world coordinates), then
    require two nondegenerate, consistently wound triangles sharing a rectangle diagonal.
    """
    if len(source.triangles) <= 2 or len(plane.vertices) != 4 or len(plane.triangles) != 2:
        return False
    center = source.vertices.mean(axis=0)
    relative = source.vertices - center
    _, axes = np.linalg.eigh(relative.T @ relative)
    local = relative @ axes
    lo, hi = local.min(axis=0), local.max(axis=0)
    if np.any(hi[1:] - lo[1:] <= _EPS):
        return False
    mid = (lo[0] + hi[0]) / 2
    expected = np.array([(mid, u, v) for u, v in ((lo[1], lo[2]), (hi[1], lo[2]),
                                               (hi[1], hi[2]), (lo[1], hi[2]))])
    actual = (plane.vertices - center) @ axes
    distances = np.linalg.norm(actual[:, None] - expected[None], axis=2)
    corners = distances.argmin(axis=1)
    if len(set(corners)) != 4 or np.any(distances[np.arange(4), corners] > _EPS):
        return False
    faces = corners[plane.triangles]
    a, b = (set(face) for face in faces)
    shared = sorted(a & b)
    if len(a) != 3 or len(b) != 3 or len(shared) != 2 or shared[1] - shared[0] != 2:
        return False
    tri = actual[plane.triangles]
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    return bool(normals[0] @ normals[1] > 0)


def no_see_through_hole(before: Scene, after: Scene, ctx: Context = Context()) -> InvariantResult:
    """(2) Zero newly missing rays, except vanished thickness of a replaced opacity candidate (see module policy)."""
    name = "no_see_through_hole"
    parts, c0, owner = _stack(before)
    _, c1, _ = _stack(after)
    # Registration alone does not waive holes in existing opacity parts, or removal of a part.
    replaced = np.array([
        p in ctx.opacity_parts and p in after and _is_source_opacity_quad(before[p], after[p])
        for p in parts], dtype=bool)
    center, radius = _frame(before, after)
    lost = []
    total = 0
    for d in _directions():
        origins = _grid(center, radius, d, ctx.resolution)
        first = _first_hits(origins, d, c0)[0]
        was = first >= 0
        # Exempt only rays whose BEFORE first hit belongs to the replaced candidate.
        # Never index -1 (misses), nor exempt a different first-hit part behind/in front of it.
        was[was] &= ~replaced[owner[first[was]]]
        now = _first_hits(origins, d, c1)[0] >= 0
        n = int((was & ~now).sum())
        total += n
        if n:
            lost.append(f"direction {np.round(d, 2).tolist()}: {n} pixels lost")
    if total <= ctx.lost_pixels_max:
        return InvariantResult(name, True, total)
    return InvariantResult(name, False, total, tuple(lost[:5]))


def no_visible_back_faces(scene: Scene, ctx: Context = Context()) -> InvariantResult:
    """(3) The first surface a viewer meets is never a back face, except on opacity / glass parts. count = pixels."""
    count, notes = 0, []
    for d, seen, names in _back_face_pixels(scene, ctx, *_frame(scene)):
        n = int(seen.sum())
        count += n
        if n:
            notes.append(f"direction {np.round(d, 2).tolist()}: {n} pixels of {names(seen)}")
    return InvariantResult("no_visible_back_faces", count == 0, count, tuple(notes[:5]))


def _back_face_pixels(scene: Scene, ctx: Context, center, radius):
    """Per probe direction: (d, mask of pixels whose first hit is a non-exempt back face, part names of a mask)."""
    parts, corners, owner = _stack(scene)
    exempt = np.array([p in ctx.opacity_parts for p in parts], dtype=bool)
    for d in _directions():
        origins = _grid(center, radius, d, ctx.resolution)
        hit, back = _first_hits(origins, d, corners)
        seen = back & (hit >= 0)
        seen[seen] = ~exempt[owner[hit[seen]]]
        yield d, seen, (lambda m, h=hit: sorted({parts[i] for i in owner[h[m]]}))


def no_close_overlap(scene: Scene, parts: Iterable[str] | None = None, ctx: Context = Context()) -> InvariantResult:
    """(4) No close co-directional pairs touching `parts`, or unusable normals on watched faces."""
    return _result("no_close_overlap", [_pair_name(q) for q in _overlap_pairs(scene, parts, ctx)])


def _pair_name(q):
    if "face" in q:
        obj, index = q["face"]
        name = f"{obj}#{index}"
    else:
        name = f"{q['a'][0]}#{q['a'][1]} / {q['b'][0]}#{q['b'][1]}"
    if "measurement_error" in q:
        return f"{name}: unmeasurable ({q['measurement_error']})"
    return f"{name}: {q['distance_m'] * 1000:.1f} mm"


def _overlap_pairs(scene: Scene, parts, ctx: Context) -> list:
    faces = [{"object": p, "index": i, "points": tri.tolist()}
             for p, mesh in scene.items() for i, tri in enumerate(mesh.corners())]
    watch = set(scene if parts is None else parts)
    findings = []
    for q in near_parallel_overlaps(faces, ctx.overlap_min_m):
        if "face" in q:
            relevant = q["face"][0] in watch
        else:
            relevant = q["same_direction"] and (q["a"][0] in watch or q["b"][0] in watch)
        if relevant:
            findings.append(q)
    return findings


# ---- relative to the source [D201] --------------------------------------------------------------------------------

def _point_segment_distance(points: np.ndarray, segments: np.ndarray) -> np.ndarray:
    """(P, S) distance of every point to every segment (S, 2, 3)."""
    a, b = segments[:, 0][None], segments[:, 1][None]
    p = points[:, None, :]
    ab = b - a
    t = np.clip(((p - a) * ab).sum(2) / np.maximum((ab * ab).sum(2), 1e-30), 0.0, 1.0)
    return np.linalg.norm(p - (a + t[..., None] * ab), axis=2)


def _new_edges(edges: np.ndarray, base: np.ndarray) -> np.ndarray:
    """Mask of edges NOT lying on one baseline edge (both ends within WELD_M of the same baseline segment)."""
    if not len(edges):
        return np.zeros(0, dtype=bool)
    if not len(base):
        return np.ones(len(edges), dtype=bool)
    on = (_point_segment_distance(edges[:, 0], base) <= WELD_M) & (_point_segment_distance(edges[:, 1], base) <= WELD_M)
    return ~on.any(axis=1)


def _relative_borders(source: Scene, after: Scene, changed, ctx: Context) -> InvariantResult:
    base = [_unhidden_edges(source, p, ctx) for p in source]
    base = np.concatenate(base) if base else np.zeros((0, 2, 3))
    total, new = 0, []
    for p in changed:
        edges = _unhidden_edges(after, p, ctx)
        total += len(edges)
        new += [_edge_name(p, e) for e in edges[_new_edges(edges, base)]]
    return InvariantResult("open_borders_hidden", not new, len(new), tuple(new[:5]), baseline=len(base), after=total)


def _relative_back_faces(source: Scene, after: Scene, ctx: Context) -> InvariantResult:
    frame = _frame(source, after)                      # one probe frame: pixel (direction, index) is comparable
    base_n = after_n = new_n = 0
    notes = []
    for (d, was, _), (_, now, names) in zip(_back_face_pixels(source, ctx, *frame),
                                            _back_face_pixels(after, ctx, *frame)):
        new = now & ~was
        base_n, after_n, n = base_n + int(was.sum()), after_n + int(now.sum()), int(new.sum())
        new_n += n
        if n:
            notes.append(f"direction {np.round(d, 2).tolist()}: {n} new pixels of {names(new)}")
    return InvariantResult("no_visible_back_faces", new_n == 0, new_n, tuple(notes[:5]), baseline=base_n,
                           after=after_n)


def _baseline_faces_of(tri: np.ndarray, faces: list, union: Mesh) -> frozenset:
    """Baseline overlap faces an after-face lies on: its corners on the baseline union, its centroid on each face."""
    if not len(faces) or (distance_to_surface(tri, union) > WELD_M).any():
        return frozenset()
    centroid = tri.mean(axis=0)
    return frozenset(k for k, t in faces if distance_to_surface(centroid, Mesh(t, np.array([(0, 1, 2)])))[0] <= WELD_M)


def _relative_overlap(source: Scene, after: Scene, changed, ctx: Context) -> InvariantResult:
    """A pair is pre-existing only when face A lies on baseline face X, face B on baseline face Y and (X, Y) is a
    baseline pair - a copy of a baseline face paired with its original is a new pair (review round 1, PR #1006)."""
    # Unmeasurable faces and pairs cannot establish that an overlap already existed in the source.
    base = [q for q in _overlap_pairs(source, None, ctx) if "measurement_error" not in q]
    keys = {tuple(f) for q in base for f in (q["a"], q["b"])}
    faces = [(k, source[k[0]].corners()[k[1]]) for k in sorted(keys)]
    union = Mesh(np.array([t for _, t in faces]).reshape(-1, 3), np.arange(len(faces) * 3).reshape(-1, 3))
    base_pairs = {frozenset((tuple(q["a"]), tuple(q["b"]))) for q in base}
    pairs = _overlap_pairs(after, changed, ctx)
    new = []
    for q in pairs:
        if "measurement_error" in q:
            new.append(_pair_name(q))
            continue
        sx, sy = (_baseline_faces_of(after[o].corners()[i], faces, union) for o, i in (q["a"], q["b"]))
        if not any(frozenset((x, y)) in base_pairs for x in sx for y in sy if x != y):
            new.append(_pair_name(q))
    return InvariantResult("no_close_overlap", not new, len(new), tuple(new[:5]), baseline=len(base), after=len(pairs))


def _check_source(source) -> Scene:
    if not isinstance(source, dict) or not all(isinstance(m, Mesh) for m in source.values()):
        raise TypeError("ctx.source must be a scene: part id -> Mesh")
    return source


def check_operation(before: Scene | None, after: Scene, changed: Iterable[str], ctx: Context = Context()) -> InvariantReport:
    """All four invariants for an operation that changed the parts `changed`; `before` None skips the hole check.

    `ctx.source` set: relative to that source [D201] - see the module docstring."""
    changed = list(changed)
    missing = [p for p in changed if p not in after]
    if missing:
        raise ValueError(f"changed parts not in the scene: {missing}")
    if ctx.source is not None:                     # [D201] relative to the source: only new violators fail
        source = _check_source(ctx.source)
        results = [_relative_borders(source, after, changed, ctx)]
        if before is not None:
            results.append(no_see_through_hole(before, after, ctx))
        results += [_relative_back_faces(source, after, ctx), _relative_overlap(source, after, changed, ctx)]
        return InvariantReport(tuple(results))
    results = [_merge("open_borders_hidden", [open_borders_hidden(after, p, ctx) for p in changed])]
    if before is not None:
        results.append(no_see_through_hole(before, after, ctx))
    results += [no_visible_back_faces(after, ctx), no_close_overlap(after, changed, ctx)]
    return InvariantReport(tuple(results))


def _merge(name, results):
    offenders = [o for r in results for o in r.offenders]
    return InvariantResult(name, all(r.passed for r in results), sum(r.count for r in results), tuple(offenders[:5]))
