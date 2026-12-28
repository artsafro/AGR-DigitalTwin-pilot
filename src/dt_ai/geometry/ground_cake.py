"""Ground layered cake (model-ground method C): plan, flat mesh, TIN, Z-only projection, skirt, checks.

Pattern: n/a | new-case: Ground surface master from typed SPOZU adapter output (layered cake, issue #295).

Pure Python (shapely + numpy); the DCC side only turns the returned arrays into a mesh and an FBX.

- ``plan_layers``: base plane = surface (boundary minus footprint holes) with the base covering at level 0;
  every other covering at level 1 (+step); where it lies on a larger non-base covering, that part at level 2.
- ``build_flat``: every layer cut by a ``cell`` grid (4 m) plus the covering edges only (curves simplified with
  ``chord`` deviation), each piece triangulated (constrained Delaunay), stacked tiling UV per grid cell.
- ``build_tin`` / ``project_z``: TIN through the source points (no new vertex), Z-only sampling, misses listed.
- ``add_skirt``: vertical skirt down ``depth`` along every open edge of the base layer (GND-03).
- ``measure_*``: coverage, faces-inside-contour, Z steps, texel density.
"""
from __future__ import annotations

import math
import importlib.util
from pathlib import Path
from contextlib import contextmanager
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import MultiPoint, MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

GRID = 1e-6
SURFACES = ("layered", "shared")  # build_flat modes (#1738)
_spec = importlib.util.spec_from_file_location(
    "udimtile_core_ground", Path(__file__).resolve().parents[3] / "adapters/max/agr_tools/udimtile_core.py")
assert _spec is not None and _spec.loader is not None
_udimtile = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_udimtile)
_TRI_REPAIRS: list[str] = []  # pieces whose triangulation needed a make_valid repair (reported by build_flat)


def _polys(g) -> list[Polygon]:
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    out: list[Polygon] = []
    for p in getattr(g, "geoms", []):
        out.extend(_polys(p))
    return out


@dataclass
class Layer:
    slot: str  # material slot
    covering: str  # covering type(s) joined by "+"
    level: int  # 0 base, 1 = +step, 2 = +2 step
    geom: MultiPolygon


@dataclass
class Plan:
    surface: MultiPolygon
    holes: list[Polygon]
    layers: list[Layer]
    step: float
    report: dict = field(default_factory=dict)


def plan_layers(boundary: Polygon, coverings: dict[str, list[Polygon]], base: str, slots: dict[str, str],
                footprint_min_area: float = 1000.0, step: float = 0.006,
                normalize_clips: bool = False) -> Plan:
    """Layer plan of method C. ``slots`` maps covering type -> material slot (several types may share one).

    Footprints: parts of the boundary not covered by any covering with area >= ``footprint_min_area`` become
    holes (no surface); smaller uncovered slivers stay on the base plane (base covering).
    """
    if boundary is None or boundary.is_empty or not boundary.is_valid:
        raise ValueError("boundary missing or invalid")
    if base not in coverings:
        raise ValueError(f"base covering {base!r} not in coverings")
    if not math.isfinite(step) or step <= 0:
        raise ValueError("step must be a positive finite number")
    dispositions = []

    def polygonal(g, covering, stage):
        # Opt-in preserves the accepted legacy plan/mesh bytes, including ring order.
        if not normalize_clips:
            return g
        kept = []

        def collect(part):
            if part.is_empty:
                dispositions.append(dict(covering=covering, stage=stage, reason="empty", area_m2=0.0))
            elif part.geom_type == "Polygon":
                if part.area < 1e-6:
                    dispositions.append(dict(covering=covering, stage=stage, reason="below_area_threshold",
                                             area_m2=float(part.area)))
                else:
                    kept.append(part)
            elif hasattr(part, "geoms"):
                for child in part.geoms:
                    collect(child)
            else:
                dispositions.append(dict(covering=covering, stage=stage, reason="non_polygonal",
                                         geometry_type=part.geom_type, area_m2=0.0))

        collect(shapely.make_valid(g))
        snapped_parts = []
        for part in kept:
            snapped = shapely.set_precision(part, GRID)
            polygons = _polys(snapped)
            if not polygons:
                dispositions.append(dict(covering=covering, stage=stage, reason="precision_collapse",
                                         area_m2=float(part.area)))
            for polygon in polygons:
                if polygon.area < 1e-6:
                    dispositions.append(dict(covering=covering, stage=stage, reason="snapped_below_area_threshold",
                                             area_m2=float(polygon.area)))
                else:
                    snapped_parts.append(polygon)
        return MultiPolygon(_polys(unary_union(snapped_parts)))

    unions = {t: polygonal(unary_union([polygonal(p.intersection(boundary), t, "clip") for p in ps]),
                           t, "union") for t, ps in coverings.items() if ps}
    allcov = unary_union(list(unions.values())) if unions else Polygon()
    uncovered = _polys(boundary.difference(allcov))
    holes = sorted((p for p in uncovered if p.area >= footprint_min_area), key=lambda p: -p.area)
    surface = boundary.difference(unary_union(holes)) if holes else boundary
    surface = MultiPolygon(_polys(surface))
    layers = [Layer(slots[base], base, 0, surface)]
    # non-base slots: merge covering types that share a slot, larger slot area first
    by_slot: dict[str, list[str]] = {}
    for t in unions:
        if t != base:
            by_slot.setdefault(slots[t], []).append(t)
    slot_geom = {s: polygonal(unary_union([unions[t] for t in ts]).intersection(surface),
                               "+".join(sorted(ts)), "surface_clip") for s, ts in by_slot.items()}
    order = sorted((s for s in slot_geom if not slot_geom[s].is_empty), key=lambda s: -slot_geom[s].area)
    below = Polygon()
    overlaps = {}
    for s in order:
        g = slot_geom[s]
        up = g.intersection(below)
        low = g.difference(up)
        for lev, part in ((1, low), (2, up)):
            ps = [p for p in _polys(part) if p.area > 1e-6]
            if ps:
                layers.append(Layer(s, "+".join(sorted(by_slot[s])), lev, MultiPolygon(ps)))
        if up.area > 0:
            overlaps[s] = round(up.area, 4)
        below = unary_union([below, g])
    rep = {"surface_m2": round(surface.area, 3), "holes_m2": [round(h.area, 2) for h in holes],
           "slivers_on_base": len(uncovered) - len(holes),
           "slivers_m2": round(sum(p.area for p in uncovered) - sum(h.area for h in holes), 3),
           "level2_m2": overlaps}
    if normalize_clips:
        rep["clip_dispositions"] = dispositions
    return Plan(surface, holes, layers, step, rep)


@dataclass
class Mesh:
    verts: np.ndarray  # (n, 3)
    faces: np.ndarray  # (m, 3) int
    slot: list[str]  # per face
    level: np.ndarray  # per face int (-1 = skirt)
    uv: np.ndarray  # (m, 3, 2) per corner, stacked tiling: one grid cell = [0,1]^2
    cell: float
    report: dict = field(default_factory=dict)


def validate_seed(mesh: Mesh):
    """Reject malformed or ambiguous triangle seeds before either conversion."""
    from dt_ai.ops.inv_quads import PolyMesh

    checked = PolyMesh(mesh.verts, tuple(map(tuple, mesh.faces)))
    if not checked.faces or any(len(f) != 3 for f in checked.faces):
        raise ValueError('nonempty triangle seed required')
    n = len(checked.faces)
    if len(mesh.slot) != n or any(not isinstance(s, str) or not s.strip() for s in mesh.slot):
        raise ValueError('every seed face requires a nonblank texture slot')
    if np.shape(mesh.level) != (n,) or not np.isfinite(mesh.level).all():
        raise ValueError('every seed face requires a finite level')
    if np.shape(mesh.uv) != (n, 3, 2) or not np.isfinite(mesh.uv).all():
        raise ValueError('every seed corner requires finite UV coordinates')
    if not np.isfinite(mesh.cell) or mesh.cell <= 0:
        raise ValueError('cell must be positive and finite')
    seen = set()
    for k, f in enumerate(checked.faces):
        p = checked.vertices[list(f)]
        area = np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) / 2
        if not np.isfinite(area) or area <= 1e-12:
            raise ValueError(f'seed face {k}: degenerate or nonfinite area')
        key = tuple(sorted(f))
        if key in seen:
            raise ValueError(f'seed face {k}: duplicate face {key}')
        seen.add(key)


def _cut(geom: MultiPolygon, cell: float, origin: tuple[float, float], grid: float = GRID):
    """Yield (ix, iy, piece) of ``geom`` cut by the cell grid anchored at ``origin``."""
    x0, y0 = origin
    minx, miny, maxx, maxy = geom.bounds
    tree_geom = geom
    for ix in range(int(math.floor((minx - x0) / cell)), int(math.ceil((maxx - x0) / cell))):
        for iy in range(int(math.floor((miny - y0) / cell)), int(math.ceil((maxy - y0) / cell))):
            b = box(x0 + ix * cell, y0 + iy * cell, x0 + (ix + 1) * cell, y0 + (iy + 1) * cell)
            if not tree_geom.intersects(b):
                continue
            piece = tree_geom.intersection(b, grid_size=grid)
            for p in _polys(piece):
                if p.area > 1e-8:
                    yield ix, iy, p


def _tri_piece(p: Polygon) -> list[list[tuple[float, float]]]:
    """Constrained Delaunay triangles of one piece, counter-clockwise (normal +Z), degenerate ones dropped."""
    out = []
    try:
        tri = shapely.constrained_delaunay_triangles(p)
    except shapely.errors.GEOSException:
        # a welded ring can carry repeated / spike points; repair, triangulate each part
        tri = unary_union([shapely.constrained_delaunay_triangles(q)
                           for q in _polys(shapely.make_valid(shapely.remove_repeated_points(p, 1e-9)))
                           if q.area > 1e-10]) if p.area > 1e-10 else Polygon()
        _TRI_REPAIRS.append(p.wkt[:200])
    for t in _polys(tri):
        if t.area < 1e-10:
            continue
        cs = list(t.exterior.coords)[:3]
        if (cs[1][0] - cs[0][0]) * (cs[2][1] - cs[0][1]) - (cs[1][1] - cs[0][1]) * (cs[2][0] - cs[0][0]) < 0:
            cs = [cs[0], cs[2], cs[1]]
        out.append(cs)
    return out


def _partition(lines: list, surface, snap: float) -> list[Polygon]:
    """Faces of the planar subdivision of ``lines`` (snap-rounded noding on a ``snap`` grid) inside ``surface``.
    Adjacent faces share identical edges and vertices, so the mesh built from them has no T-junction."""
    noded = shapely.union_all(shapely.GeometryCollection(_flat_lines(lines)), grid_size=snap)
    faces = [p for p in _polys(shapely.polygonize(_lines(noded))) if p.area > 1e-10]
    if not faces:
        return []
    rp = shapely.get_coordinates(shapely.point_on_surface(faces))
    keep = shapely.contains_xy(surface, rp[:, 0], rp[:, 1])
    return _cut_rim_steps([f for f, k in zip(faces, keep) if k], snap)


def _ring_key(a, b) -> tuple:
    return (a, b) if a <= b else (b, a)


def _cut_rim_steps(faces: list, snap: float) -> list:
    """Cut the snap-rounding steps off the partition rim (#1315 SIL13 skirt contacts).

    Snap rounding routes a diagonal outline through every hot pixel it passes, so a TIN mark on the boundary next
    to a clipped TIN line leaves a one-pixel stair: a rim vertex whose two rim edges are both <= 2 ``snap``. The
    skirt hangs a wall from each rim edge, and two parallel stair walls ``snap`` apart are an xView contact. A stair
    vertex owned by one face only, with both incident edges on the rim and a convex turn, is dropped: its face loses
    a triangle of <= 2 snap^2 (inside the coverage tolerance), no neighbour shares it, so no hole or T-junction
    opens. Reflex steps (dropping them would add area outside the face) are kept."""
    lim = 2.0 * snap + 1e-12
    while True:
        rings = [[list(r.coords)[:-1] for r in (f.exterior, *f.interiors)]
                 for f in (orient(f, 1.0) for f in faces)]
        use: dict = {}
        owners: dict = {}
        for i, rs in enumerate(rings):
            for r in rs:
                for a, b in zip(r, r[1:] + r[:1]):
                    use[_ring_key(a, b)] = use.get(_ring_key(a, b), 0) + 1
                    owners.setdefault(a, set()).add(i)
        changed = False
        out = []
        for i, rs in enumerate(rings):
            new_rs, cut = [], False
            for r in rs:
                n = len(r)
                for k, v in enumerate(r):  # at most one step per ring and pass: neighbours are re-read next pass
                    a, b = r[k - 1], r[(k + 1) % n]
                    cross = (v[0] - a[0]) * (b[1] - v[1]) - (v[1] - a[1]) * (b[0] - v[0])
                    if n > 3 and len(owners[v]) == 1 and cross > 0 \
                            and use[_ring_key(a, v)] == 1 and use[_ring_key(v, b)] == 1 \
                            and math.dist(a, v) <= lim and math.dist(v, b) <= lim:
                        r = r[:k] + r[k + 1:]
                        cut = True
                        break
                new_rs.append(r)
            out.append(Polygon(new_rs[0], new_rs[1:]) if cut else faces[i])
            changed |= cut
        if not changed:
            return faces
        faces = out


def _flat_lines(gs) -> list:
    out = []
    for g in gs:
        out.extend(_lines(g))
    return out


def _lines(g) -> list:
    if g is None or g.is_empty:
        return []
    if g.geom_type in ("LineString", "LinearRing"):
        return [g]
    out = []
    for p in getattr(g, "geoms", []):
        out.extend(_lines(p))
    return out


def build_flat(plan: Plan, cell: float = 4.0, chord: float = 0.02, origin: tuple[float, float] | None = None,
               sampler: "ReliefSampler | None" = None, tol: float = 0.01, max_iter: int = 8,
               snap: float = GRID, surfaces: str = "layered") -> Mesh:
    """Flat Ground mesh: one plane per layer at z = level * step, cut at ``cell`` + covering edges.

    ``surfaces`` (#1738): ``"layered"`` (method C, default, accepted bytes) emits a triangle once per layer covering
    it; ``"shared"`` emits every triangle ONCE, at z = 0, with the slot of the topmost covering (the underlay exists
    only where no covering hides it). The partition is the same, so every covering boundary is one vertex set
    shared by both sides: no stacked or overlapping faces can appear (build, never repair).

    All layers share ONE planar partition (snap-rounded noding of the surface outline, the upper-layer outlines and
    the ``cell`` grid lines): every face is triangulated once and emitted once per layer covering it (own vertices
    per level). Stacked plates therefore have identical triangles and the gap stays exactly (level) * step over any
    relief; adjacent faces share edges (no T-junction). Upper layers are clipped to the surface and made disjoint
    per level (chord simplification must not create same-level overlaps = z-fighting).

    With ``sampler`` (relief refinement, user decision 2026-10-19 [D153]): faces whose triangles deviate from the relief
    by more than ``tol`` (exact maximum, ``ReliefSampler.max_error``) get the TIN edges inside them added to the
    linework and the partition is rebuilt; the relief is planar inside each resulting face there, so the error is
    0. Faces elsewhere keep the plain 4 m cut (they only gain the vertices where a TIN edge ends on their border).

    ``snap``: noding grid (1 mm for production: no edge shorter than the snap; outlines move <= snap / sqrt(2)).
    """
    if not (math.isfinite(snap) and 0 < snap <= 0.01):
        raise ValueError("snap must be in (0, 0.01] m")
    if surfaces not in SURFACES:
        raise ValueError(f"surfaces {surfaces!r}: expected one of {SURFACES}")
    if not (math.isfinite(cell) and cell > 0 and math.isfinite(chord) and chord >= 0):
        raise ValueError("cell must be > 0 and chord >= 0, finite")
    if sampler is not None and not (math.isfinite(tol) and tol > 0):
        raise ValueError("tol must be a positive finite number")
    if origin is None:
        minx, miny, _, _ = plan.surface.bounds
        origin = (math.floor(minx / cell) * cell, math.floor(miny / cell) * cell)
    _TRI_REPAIRS.clear()
    geoms: list = []
    taken: dict[int, object] = {}
    for li, lay in enumerate(plan.layers):
        if li == 0:
            g = plan.surface
        else:
            g = lay.geom.simplify(chord, preserve_topology=True) if chord > 0 else lay.geom
            g = shapely.make_valid(g).intersection(plan.surface)
            if lay.level in taken:
                g = g.difference(taken[lay.level])
            taken[lay.level] = unary_union([taken.get(lay.level, Polygon()), g])
        geoms.append(MultiPolygon([p for p in _polys(shapely.make_valid(g)) if p.area > 1e-8]))
    surface = geoms[0]
    x0, y0 = origin
    minx, miny, maxx, maxy = surface.bounds
    grid = [shapely.LineString([(x0 + i * cell, miny - 1), (x0 + i * cell, maxy + 1)])
            for i in range(int(math.floor((minx - x0) / cell)), int(math.ceil((maxx - x0) / cell)) + 1)]
    grid += [shapely.LineString([(minx - 1, y0 + j * cell), (maxx + 1, y0 + j * cell)])
             for j in range(int(math.floor((miny - y0) / cell)), int(math.ceil((maxy - y0) / cell)) + 1)]
    grid = [g.intersection(surface) for g in grid]
    lines = [surface.boundary] + [g.boundary for g in geoms[1:]] + grid
    tin_lines = None
    if sampler is not None:
        e = set()
        for t in sampler.tin.tris:
            for i, j in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                e.add((min(i, j), max(i, j)))
        P = sampler.tin.pts[:, :2]
        tin_lines = shapely.linestrings(np.stack([P[[i for i, _ in e]], P[[j for _, j in e]]], axis=1))
        tin_tree = STRtree(tin_lines)
    relief_region = Polygon()
    max_err_before = None
    for it in range(max_iter + 1):
        faces = _partition(lines, surface, snap)
        tris = [_tri_piece(f) for f in faces]
        if sampler is None:
            break
        flat_t = [t for ts in tris for t in ts]
        err = sampler.max_error(np.array(flat_t, float)) if flat_t else np.zeros(0)
        pos = np.cumsum([0] + [len(ts) for ts in tris])
        ferr = np.array([err[pos[i]:pos[i + 1]].max() if pos[i + 1] > pos[i] else 0.0 for i in range(len(faces))])
        if max_err_before is None:
            max_err_before = float(ferr.max()) if len(ferr) else 0.0
        bad = [faces[i] for i in np.nonzero(ferr > tol)[0]]
        if not bad:
            break
        nbad = [i for i in np.nonzero(ferr > tol)[0]
                if not relief_region.buffer(snap).contains(faces[i])]
        if not nbad:  # every remaining bad face is already TIN-cut: residual from the snap grid, reported
            break
        if it == max_iter:
            raise RuntimeError(f"relief refinement did not converge in {max_iter} rounds")
        region = unary_union([faces[i] for i in nbad])
        relief_region = unary_union([relief_region, region])
        cand = tin_lines[tin_tree.query(region, predicate="intersects")]
        lines.append(shapely.intersection(shapely.multilinestrings(list(cand)), region, grid_size=snap))
    # cell statistics on the partition faces
    rp = shapely.get_coordinates(shapely.point_on_surface(faces)) if faces else np.zeros((0, 2))
    cix = np.floor((rp[:, 0] - x0) / cell).astype(int) if len(rp) else np.zeros(0, int)
    ciy = np.floor((rp[:, 1] - y0) / cell).astype(int) if len(rp) else np.zeros(0, int)
    cells_total = set(zip(cix.tolist(), ciy.tolist()))
    per_cell: dict = {}
    for i, c in enumerate(zip(cix.tolist(), ciy.tolist())):
        per_cell.setdefault(c, []).append(i)
    cells_extra = {c for c, ids in per_cell.items()
                   if len(ids) > 1 or abs(faces[ids[0]].area - cell * cell) >= 1e-6}
    xy_relief = set()
    if not relief_region.is_empty:
        inr = shapely.contains_xy(relief_region.buffer(snap), rp[:, 0], rp[:, 1])
        for i in np.nonzero(inr)[0]:
            xy_relief.add((int(cix[i]), int(ciy[i])))
    # one shared triangle list (welded on the partition vertices)
    V: list[tuple[float, float]] = []
    vkey: dict[tuple[float, float], int] = {}
    T: list[list[int]] = []
    for ts in tris:
        for cs in ts:
            ids = []
            for x, y in cs:
                kk = (round(x, 6), round(y, 6))
                if kk not in vkey:
                    vkey[kk] = len(V)
                    V.append(kk)
                ids.append(vkey[kk])
            T.append(ids)
    refine = {}
    if sampler is not None:
        # residual faces (snap moved a vertex across a steep TIN break): insert the point of maximum deviation
        # (interior split or shared-edge split, no T-junction) until every triangle is within ``tol``; fail closed
        V, T, refine = _refine_relief(V, T, sampler, tol)
    V, T, outl = _recover_outlines(V, T, geoms[1:], snap)
    if sampler is not None and outl["points_inserted"]:  # new points can bend the relief again
        V, T, ref2 = _refine_relief(V, T, sampler, tol)
        refine["points_inserted"] += ref2["points_inserted"]
        refine["max_error_mm"] = ref2["max_error_mm"]
        refine["tri_ids"] = sorted(set(refine["tri_ids"]) | set(ref2["tri_ids"]))
    Va = np.array(V, float).reshape(-1, 2)
    Ta = np.array(T, int).reshape(-1, 3)
    cen = Va[Ta].mean(axis=1) if len(Ta) else np.zeros((0, 2))
    # labels per TRIANGLE (convex, never crossed by a partition line): base + first layer per level whose
    # geometry contains the centroid. A partition face can carry a snap spike into a neighbouring covering, so a
    # face-level interior point may sit in the spike and mislabel the whole face (Mulch faces 3575-3579, v005).
    labels = [[0] for _ in range(len(Ta))]
    for lev in sorted({l.level for l in plan.layers[1:]}):
        free = np.ones(len(Ta), bool)
        for li in range(1, len(geoms)):
            if plan.layers[li].level != lev or geoms[li].is_empty:
                continue
            inside = shapely.contains_xy(geoms[li], cen[:, 0], cen[:, 1]) & free
            for i in np.nonzero(inside)[0]:
                labels[i].append(li)
            free &= ~inside
    tix = np.floor((cen[:, 0] - x0) / cell).astype(int)
    tiy = np.floor((cen[:, 1] - y0) / cell).astype(int)
    if refine:
        for i in refine.pop("tri_ids"):
            xy_relief.add((int(tix[i]), int(tiy[i])))
    outline_cells = sorted({(int(tix[i]), int(tiy[i])) for i in outl.pop("tri_ids")})
    tri_edges = np.linalg.norm(Va[Ta] - Va[np.roll(Ta, 1, axis=1)], axis=2) if len(Ta) else np.zeros((0, 3))
    refined_edges = []
    if xy_relief:
        inr = np.array([(a, b) in xy_relief for a, b in zip(tix.tolist(), tiy.tolist())], bool)
        refined_edges = tri_edges[inr].ravel().tolist()
    verts: list[tuple[float, float, float]] = []
    fl, slots, levels, uvs = [], [], [], []
    index: dict[tuple[int, int], int] = {}
    for i in range(len(Ta)):
        cx0, cy0 = x0 + tix[i] * cell, y0 + tiy[i] * cell
        cs = Va[Ta[i]]
        for li in (labels[i] if surfaces == "layered" else labels[i][-1:]):
            lay = plan.layers[li]
            lev = lay.level if surfaces == "layered" else 0
            z = lev * plan.step
            ids = []
            for v in Ta[i]:
                kk = (lev, int(v))  # same level welded across slots
                if kk not in index:
                    index[kk] = len(verts)
                    verts.append((Va[v, 0], Va[v, 1], z))
                ids.append(index[kk])
            fl.append(ids)
            slots.append(lay.slot)
            levels.append(lev)
            # stacked tiling UV: one grid cell = [0, 1]^2, clipped to the closed tile (vertices sit on the cell
            # border at most; the clip only removes float noise)
            uvs.append(np.clip([((x - cx0) / cell, (y - cy0) / cell) for x, y in cs], 0.0, 1.0).tolist())
    m = Mesh(np.array(verts, float), np.array(fl, int).reshape(-1, 3), slots, np.array(levels, int),
             np.array(uvs, float).reshape(-1, 3, 2), cell)
    m.report = {"surfaces": surfaces, "triangulation_repairs": len(_TRI_REPAIRS), "xy_cells": len(cells_total),
                "xy_cells_with_extra_cuts": len(cells_extra), "partition_faces": len(faces),
                "triangles": len(fl), "origin": list(origin),
                "outline_recovery": {**outl, "cells": [list(c) for c in outline_cells]}, "chord_m": chord, "cell_m": cell, "snap_m": snap}
    if sampler is not None:
        m.report.update({"relief_tol_m": tol, "relief_rounds": it, "relief_cut_xy_cells": len(xy_relief),
                         "relief_cut_xy_list": sorted([list(c) for c in xy_relief]),
                         "relief_region_m2": round(relief_region.area, 3),
                         "relief_max_error_before_mm": (max_err_before or 0.0) * 1000,
                         "relief_residual_partition_faces_over_tol": int((ferr > tol).sum()),
                         **{f"relief_refine_{k}": v for k, v in refine.items()},
                         "relief_shortest_edge_m": min(refined_edges) if refined_edges else None,
                         "shortest_edge_m": float(tri_edges.min()) if len(tri_edges) else None})
    return m


def _insert_points(V: list, T: list, evaluate, what: str, max_rounds: int = 60,
                   eps: float = 1e-6, precision: int = 6) -> tuple[list, list, dict]:
    """Insert points into a CCW triangle list until ``evaluate`` reports no bad triangle (fail closed).

    ``evaluate(V, T, ids) -> (score, where)``: score > 0 = bad (larger first), where = (x, y) to insert. A point
    strictly inside splits its triangle in 3; a point on an edge (within ``eps``) splits that edge in BOTH
    triangles sharing it (no T-junction). Raises when a round makes no progress or ``max_rounds`` is exceeded.
    Returns (V, T, report) with report["tri_ids"] = final triangles created by a split.
    """
    V = [tuple(v) for v in V]
    T = [list(t) for t in T]
    key = {(round(x, precision), round(y, precision)): i for i, (x, y) in enumerate(V)}
    created = [False] * len(T)
    sc, w = evaluate(V, T, list(range(len(T))))
    score, where = list(map(float, sc)), [tuple(p) for p in w]
    before = int((np.asarray(sc) > 0).sum())
    inserted = 0
    for rnd in range(max_rounds + 1):
        bad = sorted((i for i in range(len(T)) if score[i] > 0), key=lambda i: -score[i])
        if not bad:
            return V, T, {"rounds": rnd, "triangles_bad_before": before, "points_inserted": inserted,
                          "tri_ids": [i for i, c in enumerate(created) if c]}
        if rnd == max_rounds:
            raise RuntimeError(f"{what}: {len(bad)} triangles still bad after {max_rounds} rounds")
        emap: dict[tuple[int, int], list[int]] = {}
        for ti, (a, b, c) in enumerate(T):
            for u, v in ((a, b), (b, c), (c, a)):
                emap.setdefault((min(u, v), max(u, v)), []).append(ti)
        touched: set[int] = set()
        changed: list[int] = []
        for ti in bad:
            if ti in touched:
                continue
            p = np.array(where[ti], float)
            if not np.isfinite(p).all():
                continue
            a, b, c = T[ti]
            P = np.array([V[a], V[b], V[c]], float)
            best = None
            for k, (u, v) in enumerate(((a, b), (b, c), (c, a))):
                A, B = P[k], P[(k + 1) % 3]
                d = B - A
                t = float(np.clip(np.dot(p - A, d) / np.dot(d, d), 0.0, 1.0))
                dist = float(np.linalg.norm(A + t * d - p))
                if dist < eps and (best is None or dist < best[0]):
                    best = (dist, u, v, A + t * d)
            q = best[3] if best else p
            kq = (round(float(q[0]), precision), round(float(q[1]), precision))
            if kq in key:
                continue  # rounds onto an existing vertex: no progress from this point
            if best is not None:
                u, v = best[1], best[2]
                adj = emap[(min(u, v), max(u, v))]
                if any(t in touched for t in adj):
                    continue
                key[kq] = n = len(V)
                V.append(kq)
                for t in adj:
                    tri = T[t]
                    j = next(j for j in range(3) if {tri[j], tri[(j + 1) % 3]} == {u, v})
                    x, y, o = tri[j], tri[(j + 1) % 3], tri[(j + 2) % 3]
                    T[t] = [x, n, o]
                    T.append([n, y, o])
                    created[t] = True
                    created.append(True)
                    touched.add(t)
                    changed += [t, len(T) - 1]
            else:
                key[kq] = n = len(V)
                V.append(kq)
                T[ti] = [a, b, n]
                T += [[b, c, n], [c, a, n]]
                created[ti] = True
                created += [True, True]
                touched.add(ti)
                changed += [ti, len(T) - 2, len(T) - 1]
            inserted += 1
        if not changed:
            raise RuntimeError(f"{what} stuck: {len(bad)} bad triangles, no insertable point")
        score += [0.0] * (len(T) - len(score))
        where += [(np.nan, np.nan)] * (len(T) - len(where))
        sc, w = evaluate(V, T, changed)
        for i, ev, wv in zip(changed, sc, w):
            score[i], where[i] = float(ev), tuple(wv)
    raise AssertionError("unreachable")


def _refine_relief(V: list, T: list, sampler: "ReliefSampler", tol: float) -> tuple[list, list, dict]:
    """Insert the point of maximum relief deviation into every triangle off by more than ``tol`` (exact
    maximum) until none is; residuals come from the snap moving a vertex across a steep TIN break."""
    def ev(V, T, ids):
        if not ids:
            return np.zeros(0), np.zeros((0, 2))
        e, w = sampler.max_error(np.array(V, float)[np.array([T[i] for i in ids], int)], return_where=True)
        return np.where(e > tol, e, 0.0), w
    # Micrometre rounding can push a shared-edge split outside a skinny face and stall on steep source TINs.
    # Keep a picometre identity grid here; outline recovery retains its historical micrometre contract.
    V, T, rep = _insert_points(V, T, ev, "relief refinement", eps=1e-10, precision=12)
    xy = np.array(V, float)[np.array(T, int)]
    rep["max_error_mm"] = float(sampler.max_error(xy).max() * 1000) if len(T) else 0.0
    return V, T, rep


def _recover_outlines(V: list, T: list, regions: list, snap: float) -> tuple[list, list, dict]:
    """Insert outline crossings into every triangle whose centroid side of a layer outline disagrees with a part
    of it farther than 2 ``snap`` on the other side (noding can drop a collapsed sliver of a narrow covering as a cut edge, so its outline never
    reaches the partition); afterwards each triangle is on one side and its centroid label is right."""
    prepped = []
    for g in regions:
        if g.is_empty:
            continue
        inner, outer = g.buffer(-2 * snap), g.buffer(2 * snap)
        shapely.prepare(inner)
        shapely.prepare(outer)
        shapely.prepare(g)
        prepped.append((g, inner, outer, g.boundary))

    def ev(V, T, ids):
        sc = np.zeros(len(ids))
        w = np.full((len(ids), 2), np.nan)
        if not ids:
            return sc, w
        tri = shapely.polygons(np.array(V, float)[np.array([T[i] for i in ids], int)])
        for g, inner, outer, bnd in prepped:
            c = shapely.centroid(tri)
            inside = shapely.contains(g, c)
            cand = np.nonzero(np.where(inside, ~shapely.within(tri, outer), shapely.intersects(tri, inner))
                              & (sc == 0))[0]
            for k in cand:
                corners = shapely.get_coordinates(tri[k])[:3]
                pts = np.vstack([shapely.get_coordinates(shapely.intersection(tri[k].boundary, bnd)),
                                 shapely.get_coordinates(shapely.intersection(bnd, tri[k]))])
                if len(pts):
                    dmin = np.min(np.linalg.norm(pts[:, None, :] - corners[None], axis=2), axis=1)
                    pts, dmin = pts[dmin > 1e-5], dmin[dmin > 1e-5]
                sc[k] = float(tri[k].area) + 1e-12
                ln = np.linalg.norm(corners - np.roll(corners, -1, axis=0), axis=1)
                j = int(np.argmax(ln))
                if len(pts) and 2 * tri[k].area / ln[j] >= 2 * snap:
                    w[k] = pts[int(np.argmax(dmin))]
                else:  # sliver along the outline (crossings numerically unstable): bisect its longest edge
                    w[k] = (corners[j] + corners[(j + 1) % 3]) / 2
        return sc, w
    return _insert_points(V, T, ev, "outline recovery")


# ---------------------------------------------------------------- relief


@dataclass
class Tin:
    pts: np.ndarray  # (n, 3) unique source points
    tris: np.ndarray  # (m, 3) index into pts
    contradictory: list[tuple[float, float, list[float]]]
    merged: int
    slivers_peeled: int = 0  # border triangles thinner than the point grid, dropped (``peel_slivers``)
    slivers_inner: int = 0  # such triangles kept (neighbours on all sides, or last holder of a mark), reported


def _peel_border_slivers(P: np.ndarray, tris: np.ndarray, height: float) -> tuple[np.ndarray, int, int]:
    """Drop, from the outside in, every triangle on the TIN border whose height is <= ``height``.

    Delaunay of points rounded to the ``xy_tol`` grid closes the convex hull with near-degenerate triangles over
    (nearly) collinear border marks: height below the grid step, gradient 10^2-10^4 (a 0.2 m wall over < 1 mm). Their
    slope is not relief, and the relief stage chases it with micrometre point clusters (#1315 SIL13: 176 top edges
    <= 2 mm). Peeling never drops a triangle that is the last one holding a source mark, nor one with a neighbour on
    all sides; both stay and are counted as ``inner``. The border strip it opens is about ``height`` wide (one grid
    step; SIL13 boundary Hausdorff 1.12 mm at ``height`` 1 mm). Returns (tris, peeled, thin triangles left).
    """
    q = P[tris][:, :, :2]
    ln = np.linalg.norm(q - np.roll(q, -1, axis=1), axis=2)
    d1, d2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
    h = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / np.maximum(ln.max(axis=1), 1e-300)
    thin = h <= height
    alive = np.ones(len(tris), bool)
    owners: dict[tuple[int, int], list[int]] = {}
    for ti, t in enumerate(tris.tolist()):
        for i, j in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            owners.setdefault((min(i, j), max(i, j)), []).append(ti)

    def on_border(ti):
        t = tris[ti]
        return any(sum(alive[o] for o in owners[(min(i, j), max(i, j))]) == 1
                   for i, j in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])))

    uses = np.bincount(tris.ravel(), minlength=len(P))  # alive triangles per source mark
    peeled, changed = 0, True
    while changed:
        changed = False
        for ti in np.nonzero(thin & alive)[0]:
            # never orphan a mark: its last triangle stays (counted in ``inner``), else its Z is lost silently
            if alive.sum() > 1 and (uses[tris[ti]] > 1).all() and on_border(ti):
                alive[ti] = False
                uses[tris[ti]] -= 1
                peeled += 1
                changed = True
    return tris[alive], peeled, int((thin & alive).sum())


def build_tin(points: list[tuple[float, float, float]], xy_tol: float = 0.001, z_tol: float = 0.001,
              peel_slivers: bool = False) -> Tin:
    """Delaunay TIN through the source points; same XY + same Z merged, same XY + other Z -> contradictory (dropped).

    ``peel_slivers`` (#1315, Ground core relief stage): drop border triangles with height <= ``xy_tol`` (see
    ``_peel_border_slivers``); off by default so accepted producers (v015) keep their bytes.
    """
    groups: dict[tuple[int, int], list[float]] = {}
    for x, y, z in points:
        if not all(math.isfinite(v) for v in (x, y, z)):
            raise ValueError(f"non-finite elevation point {(x, y, z)}")
        groups.setdefault((round(x / xy_tol), round(y / xy_tol)), []).append(z)
    pts, contra, merged = [], [], 0
    for (kx, ky), zs in groups.items():
        if max(zs) - min(zs) > z_tol:
            contra.append((kx * xy_tol, ky * xy_tol, sorted(zs)))
            continue
        merged += len(zs) - 1
        pts.append((kx * xy_tol, ky * xy_tol, zs[0]))
    if len(pts) < 3:
        raise ValueError("fewer than 3 distinct elevation points: no relief")
    arr = np.array(pts, float)
    tri = shapely.delaunay_triangles(MultiPoint(arr[:, :2]))
    lookup = {(round(x / xy_tol), round(y / xy_tol)): i for i, (x, y, _) in enumerate(arr)}
    tris = []
    for t in _polys(tri):
        cs = list(t.exterior.coords)[:3]
        tris.append([lookup[(round(x / xy_tol), round(y / xy_tol))] for x, y in cs])
    if not tris:
        raise ValueError("elevation points are collinear: no relief")
    tris = np.array(tris, int)
    peeled = inner = 0
    if peel_slivers:
        tris, peeled, inner = _peel_border_slivers(arr, tris, xy_tol)
    return Tin(arr, tris, contra, merged, peeled, inner)


class ReliefSampler:
    def __init__(self, tin: Tin):
        self.tin = tin
        self.polys = [Polygon(tin.pts[t, :2]) for t in tin.tris]
        self.tree = STRtree(self.polys)
        P = tin.pts[tin.tris]  # (m, 3, 3)
        A = np.concatenate([P[:, :, :2], np.ones((len(P), 3, 1))], axis=2)
        self.planes = np.linalg.solve(A, P[:, :, 2:3])[:, :, 0]  # z = a x + b y + c per TIN triangle

    def max_error(self, xy: np.ndarray, z: np.ndarray | None = None, return_where: bool = False):
        """Exact max |face plane - relief| per triangle (m, 3, 2); ``z`` (m, 3) defaults to the relief at the
        corners. The relief is piecewise planar, so the maximum lies at a vertex of face ∩ TIN triangle."""
        xy = np.asarray(xy, float).reshape(-1, 3, 2)
        m = len(xy)
        if z is None:
            zz, hit = self.sample(xy.reshape(-1, 2))
            if not hit.all():
                raise ValueError("face corner outside the TIN: relief error undefined")
            z = zz.reshape(-1, 3)
        delta = xy[:, 1:] - xy[:, :1]
        ok = np.abs(np.linalg.det(delta)) > 1e-14
        gradient = np.zeros((m, 2))
        zz = np.asarray(z, float)
        gradient[ok] = np.linalg.solve(delta[ok], (zz[:, 1:] - zz[:, :1])[ok, :, None])[:, :, 0]
        polys = shapely.polygons(xy)
        qi, ti = self.tree.query(polys, predicate="intersects")
        inter = shapely.intersection(polys[qi], np.array(self.polys, dtype=object)[ti])
        coords, idx = shapely.get_coordinates(inter, return_index=True)
        f, t = qi[idx], ti[idx]
        x, y = coords[:, 0], coords[:, 1]
        d = np.abs(zz[f, 0] + np.einsum('ij,ij->i', gradient[f], coords - xy[f, 0])
                   - (self.planes[t, 0] * x + self.planes[t, 1] * y + self.planes[t, 2]))
        err = np.zeros(m)
        np.maximum.at(err, f, d)
        err[~ok] = 0.0
        if not return_where:
            return err
        where = np.full((m, 2), np.nan)
        if len(d):
            order = np.lexsort((-d, f))
            first = order[np.r_[True, f[order][1:] != f[order][:-1]]]
            where[f[first]] = coords[first]
        where[~ok] = np.nan
        return err, where

    def sample(self, xy: np.ndarray, eps: float = 1e-7) -> tuple[np.ndarray, np.ndarray]:
        """Relief Z straight below every XY; returns (z, hit mask). Misses get NaN."""
        xy = np.asarray(xy, float).reshape(-1, 2)
        z = np.full(len(xy), np.nan)
        pts = shapely.points(xy)
        qi, ti = self.tree.query(pts, predicate="intersects")
        done = np.zeros(len(xy), bool)
        P = self.tin.pts
        for q, t in zip(qi, ti):
            if done[q]:
                continue
            a, b, c = P[self.tin.tris[t]]
            d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(d) < 1e-14:
                continue
            x, y = xy[q]
            l1 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
            l2 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
            l3 = 1 - l1 - l2
            if min(l1, l2, l3) < -eps:
                continue
            z[q] = l1 * a[2] + l2 * b[2] + l3 * c[2]
            done[q] = True
        return z, done


def project_z(mesh: Mesh, sampler: ReliefSampler, step: float) -> tuple[Mesh, list[int]]:
    """Z-only projection: z = relief(x, y) + level * step per vertex; misses listed and never moved.

    Raises when a vertex is used by faces of different levels (a layer must not share vertices).
    """
    lev_of = np.full(len(mesh.verts), -99)
    for f, lv in zip(mesh.faces, mesh.level):
        for v in f:
            if lev_of[v] not in (-99, lv):
                raise ValueError(f"vertex {v} shared by levels {lev_of[v]} and {lv}")
            lev_of[v] = lv
    z, hit = sampler.sample(mesh.verts[:, :2])
    misses = [int(i) for i in np.nonzero(~hit)[0]]
    nv = mesh.verts.copy()
    ok = hit & (lev_of >= 0)
    nv[ok, 2] = z[ok] + lev_of[ok] * step
    out = Mesh(nv, mesh.faces.copy(), list(mesh.slot), mesh.level.copy(), mesh.uv.copy(), mesh.cell, dict(mesh.report))
    out.report["projection_misses"] = len(misses)
    return out, misses


def _vertex_levels(mesh: Mesh) -> np.ndarray:
    """Level per vertex of the surface faces (level >= 0); -1 for vertices of no surface face."""
    lev_v = np.full(len(mesh.verts), -1, int)
    surf = mesh.level >= 0
    for f, lv in zip(mesh.faces[surf], mesh.level[surf]):
        lev_v[f] = lv
    return lev_v


# The validator's parallel test (cos > 0.999999, about 0.08 deg) flips for faces a few hundredths of a degree off
# parallel once the FBX is read back in float32; the Ground checks use 0.999998 (0.115 deg, still inside the
# validator's 2e-3 normal-cell neighbourhood) so a pair the readback may count is cleared on the master already.
PARALLEL_COS_MARGIN = 0.999998


@contextmanager
def _parallel_cos(value: float):
    import twinqa.clearance as clearance
    old = clearance.PARALLEL_COS_MIN
    clearance.PARALLEL_COS_MIN = min(old, value)
    try:
        yield
    finally:
        clearance.PARALLEL_COS_MIN = old


def readback_f32(verts: np.ndarray) -> np.ndarray:
    """Vertices as an FBX readback sees them: shifted to the XY bounding-box centre (GND-12 pivot of
    tools/blender/ground_json_to_fbx.py) and stored in float32 by Blender. Sliver faces change their normal by
    ~1e-3 rad under this rounding, enough to move a co-directional distance by more than 1 mm. The validator's
    face geometry (tools/blender/fbx_readback.py) is then rounded to 1e-6 m, reproduced here as well, after the
    1e-6 m rounding of the mesh JSON itself (``mesh_to_dict``)."""
    v = np.round(np.asarray(verts, float), 6)
    piv = np.array([(v[:, 0].min() + v[:, 0].max()) / 2, (v[:, 1].min() + v[:, 1].max()) / 2, 0.0])
    return np.round((v - piv).astype(np.float32).astype(float), 6)


def _point_gaps(verts: np.ndarray, faces: np.ndarray, level: np.ndarray, *, identities=False) -> tuple:
    """Gap along the normal of the lower-level face below a point next to every corner of every upper face (the
    corner pulled 0.1 % toward the centroid, so it lies inside the face). Returns (vertex id, gap m, lower nz);
    with identities=True also returns upper/lower face IDs in the supplied mesh."""
    surf = np.nonzero(level >= 0)[0]
    P = verts[faces[surf]]
    A = np.concatenate([P[:, :, :2], np.ones((len(P), 3, 1))], axis=2)
    ok = np.abs(np.linalg.det(A)) > 1e-14
    pl = np.zeros((len(P), 3))
    pl[ok] = np.linalg.solve(A[ok], P[ok][:, :, 2:3])[:, :, 0]
    lev = level[surf]
    up = np.nonzero((lev > 0) & ok)[0]
    pv = (0.999 * P[up] + 0.001 * P[up].mean(axis=1)[:, None, :]).reshape(-1, 3)
    owner, vid = np.repeat(up, 3), faces[surf][up].reshape(-1)
    vi, vb = STRtree(shapely.polygons(P[:, :, :2])).query(shapely.points(pv[:, :2]), predicate="intersects")
    k = (lev[vb] < lev[owner[vi]]) & ok[vb]
    vi, vb = vi[k], vb[k]
    nzb = 1.0 / np.sqrt(pl[vb, 0] ** 2 + pl[vb, 1] ** 2 + 1.0)
    gap = (pv[vi, 2] - (pl[vb, 0] * pv[vi, 0] + pl[vb, 1] * pv[vi, 1] + pl[vb, 2])) * nzb
    if identities:
        return vid[vi], gap, nzb, surf[owner[vi]], surf[vb]
    return vid[vi], gap, nzb


def raise_steep_layers(mesh: Mesh, step: float, gap_min: float = 0.0055, gap_max: float = 0.02,
                       max_rounds: int = 10) -> tuple[Mesh, np.ndarray, dict]:
    """Raise upper-layer vertices locally (Z only) so the gap to the base along the face normal is in
    [gap_min, gap_max] (user decision 2026-10-19 [D154]: V004 band 5-20 mm on steep relief; nominal step on flat ground).

    A vertical step ``s`` over a face with unit-normal z component ``nz`` gives a normal gap ``s * nz``; at
    ``nz < gap_min / step`` the nominal step is too small. Per vertex ``s_v = max(step, gap_min / nz_f)`` over its
    upper faces (offset = level * s_v). Where a vertex joins faces so different in slope that ``s_v`` also exceeds
    ``gap_max / (level_f * nz_f)`` of a flatter face, no continuous vertical offset fits both: gap_min wins (below
    5 mm is a V004 fail, above 20 mm a review) and the vertex is listed in ``over_gap_max_vertices``.
    Phase 2 runs the validator's co-directional test (twinqa.clearance) on the surface and raises the upper face of
    every pair of different levels closer than 5 mm by the deficit to ``gap_min`` (plate borders next to slightly
    tilted base faces), and every upper corner whose pointwise normal gap to the lower face below it is under 5 mm
    (the lower face bends within the relief tolerance), up to ``max_rounds``; a raised vertex lifts the higher
    levels of its XY stack by the same amount. Base vertices, XY, UV, slots and faces are unchanged.
    Returns (mesh, per-vertex offset above the relief in metres, report).
    """
    for name, v in (("step", step), ("gap_min", gap_min), ("gap_max", gap_max)):
        if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0):
            raise ValueError(f"{name} must be a finite positive number, got {v!r}")
    if gap_min >= gap_max:
        raise ValueError(f"gap_min {gap_min} must be below gap_max {gap_max}")
    lev_v = _vertex_levels(mesh)
    up = np.nonzero(mesh.level >= 1)[0]
    P = mesh.verts[mesh.faces[up]]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    nz = np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-300)
    if (nz <= 0).any():
        raise ValueError(f"{int((nz <= 0).sum())} vertical upper-layer faces: no vertical offset gives a normal gap")
    lo = np.full(len(mesh.verts), float(step))
    hi = np.full(len(mesh.verts), np.inf)
    lv_f = mesh.level[up].astype(float)
    for k in range(3):
        np.maximum.at(lo, mesh.faces[up][:, k], gap_min / nz)
        np.minimum.at(hi, mesh.faces[up][:, k], gap_max / (lv_f * nz))
    # one step per XY stack (layers share XY vertices): a level-2 vertex never drops below the level-1 one, and a
    # vertex raised later lifts the vertices of the higher levels at the same XY too (the stack keeps its gaps)
    by_xy: dict[tuple[float, float], list[int]] = {}
    for v in np.nonzero(lev_v >= 0)[0]:
        by_xy.setdefault((round(float(mesh.verts[v, 0]), 4), round(float(mesh.verts[v, 1]), 4)), []).append(int(v))
    above = {v: [w for w in grp if lev_v[w] > lev_v[v]] for grp in by_xy.values() for v in grp}
    for grp in by_xy.values():
        up_g = [v for v in grp if lev_v[v] >= 1]
        if len(up_g) > 1:
            lo[up_g] = lo[up_g].max()
            hi[up_g] = hi[up_g].min()
    upper_v = np.nonzero(lev_v >= 1)[0]
    over = upper_v[lo[upper_v] > hi[upper_v] + 1e-12]  # gap_min wins: a fail below 5 mm, a review above 20 mm
    nominal = np.where(lev_v >= 1, lev_v * float(step), 0.0)
    offsets = np.where(lev_v >= 1, lev_v * lo, 0.0)
    verts = mesh.verts.copy()
    verts[upper_v, 2] += offsets[upper_v] - nominal[upper_v]
    steep_v = upper_v[lo[upper_v] > step + 1e-12]
    # phase 2: the validator's own co-directional test (V004). A plate border next to a slightly tilted base face
    # can sit closer than 5 mm to that face's plane; raise the upper face of every such pair by the deficit.
    from twinqa.clearance import BAND_EDGE_TOL_M, co_directional_pairs
    surf = np.nonzero(mesh.level >= 0)[0]
    band = 0.005
    rounds, pair_raised, point_raised, left = 0, set(), set(), []
    for rounds in range(1, max_rounds + 1):
        low = []
        for rep_v in (verts, readback_f32(verts)):  # the master and its float32 readback representation
            faces = [{"object": "g", "index": int(f), "points": rep_v[mesh.faces[f]].tolist()} for f in surf]
            with _parallel_cos(PARALLEL_COS_MARGIN):
                low += [q for q in co_directional_pairs(faces, window_m=band) if q["distance_m"] < band - BAND_EDGE_TOL_M]
        left = [q for q in low if mesh.level[q["a"][1]] == mesh.level[q["b"][1]]]
        fix = [q for q in low if mesh.level[q["a"][1]] != mesh.level[q["b"][1]]]
        pvid, pgap, pnz = _point_gaps(verts, mesh.faces, mesh.level)
        thin = pgap < band - BAND_EDGE_TOL_M
        if not fix and not thin.any():
            break
        dz = np.zeros(len(verts))
        for v, g, nzb in zip(pvid[thin], pgap[thin], pnz[thin]):  # pointwise: lower face bent within relief tol
            for w in [int(v), *above.get(int(v), [])]:
                dz[w] = max(dz[w], (gap_min - g) / nzb)
            point_raised.add(int(v))
        for q in fix:
            a, b = q["a"][1], q["b"][1]
            u = a if mesh.level[a] > mesh.level[b] else b
            p3 = verts[mesh.faces[a]]
            nrm = np.cross(p3[1] - p3[0], p3[2] - p3[0])
            nzi = abs(nrm[2]) / np.linalg.norm(nrm)
            need = (gap_min - q["distance_m"]) / nzi
            for v in mesh.faces[u]:
                for w in [int(v), *above.get(int(v), [])]:
                    dz[w] = max(dz[w], need)
            pair_raised.add(int(u))
        verts[:, 2] += dz
        offsets += dz
    else:
        left = left + fix
    raised_v = upper_v[offsets[upper_v] > nominal[upper_v] + 1e-12]
    raised_f = np.isin(mesh.faces[up], raised_v).any(axis=1)
    out = Mesh(verts, mesh.faces.copy(), list(mesh.slot), mesh.level.copy(), mesh.uv.copy(), mesh.cell,
               dict(mesh.report))
    rep = {"gap_min_mm": gap_min * 1000, "gap_max_mm": gap_max * 1000, "nominal_step_mm": step * 1000,
           "upper_faces": int(len(up)), "steep_vertices": int(len(steep_v)), "raised_vertices": int(len(raised_v)),
           "raised_faces": int(raised_f.sum()), "codirectional_rounds": rounds,
           "codirectional_raised_faces": len(pair_raised), "codirectional_left": len(left),
           "pointwise_raised_vertices": len(point_raised),
           "max_raise_mm": float((offsets - nominal)[upper_v].max() * 1000) if len(upper_v) else 0.0,
           "max_offset_mm": float(offsets.max() * 1000) if len(offsets) else 0.0,
           "min_upper_face_nz": float(nz.min()) if len(nz) else None,
           "over_gap_max_vertices": [int(v) for v in over],
           "over_gap_max_bounds_mm": [[round(lo[v] * 1000, 3), round(hi[v] * 1000, 3)] for v in over]}
    out.report["steep_raise"] = rep
    return out, offsets, rep


def clean_topology(mesh: Mesh, weld_m: float = 0.0021) -> Mesh:
    """Weld regulatory near-duplicates, dissolve collapsed faces, subdivide solitary plates.

    Run on the projected surface before the skirt/profile UV derivation. Welding uses the
    regulatory connected-cluster definition with 0.1 mm float32 margin. It never merges layers
    separated by 6 mm. Remaining gates must remeasure coverage, relief and containment; this
    operation is not itself acceptance. Solitary triangles are split on a long edge (same
    surface/UV, shared edge), never bridged to another covering or silently deleted.
    """

    from twinqa.geometry.topology import vertex_cluster_ids

    if not np.isfinite(mesh.verts).all() or not math.isfinite(weld_m) or weld_m <= 0:
        raise ValueError("cleanup requires finite geometry and positive finite weld_m")
    clusters = vertex_cluster_ids(mesh.verts, weld_m)
    first = {}
    for i, c in enumerate(clusters):
        first.setdefault(int(c), i)
    reps = np.array([first[int(c)] for c in clusters], int)
    mapped = reps[mesh.faces]
    keep, seen = [], set()
    for i, f in enumerate(mapped):
        key = tuple(sorted(f))
        area_vector = np.cross(mesh.verts[f[1]] - mesh.verts[f[0]], mesh.verts[f[2]] - mesh.verts[f[0]])
        if len(set(f)) == 3 and key not in seen and np.linalg.norm(area_vector) > 2e-12 \
                and (mesh.level[i] < 0 or abs(area_vector[2]) > 2e-12):
            keep.append(i)
            seen.add(key)
    f = mapped[keep]
    uv = mesh.uv[keep].copy()
    uv += (mesh.verts[f, :2] - mesh.verts[mesh.faces[keep], :2]) / mesh.cell

    # A weld can flatten a sliver into A--M--B. Dissolving it alone leaves the
    # opposite A--B triangle with a T-junction. Split that neighbour at the EXISTING
    # middle vertex; do not add geometry or bridge the two stacked layers.
    fl, ul, source = f.tolist(), uv.tolist(), list(keep)
    for i, collapsed in enumerate(mapped):
        if i in keep or len(set(collapsed)) != 3 or mesh.level[i] < 0:
            continue
        p = mesh.verts[collapsed, :2]
        d1,d2=p[1]-p[0],p[2]-p[0]
        if abs(d1[0]*d2[1]-d1[1]*d2[0]) > 2e-12:
            continue
        aa, bb = max(((0,1),(1,2),(2,0)), key=lambda ab: np.linalg.norm(p[ab[0]]-p[ab[1]]))
        mm = 3-aa-bb
        a,b,mid = int(collapsed[aa]),int(collapsed[bb]),int(collapsed[mm])
        for j in range(len(fl)):
            tri=fl[j]
            if a not in tri or b not in tri or mid in tri:
                continue
            ia,ib=tri.index(a),tri.index(b)
            if (ia+1)%3 != ib:
                a,b=b,a;ia,ib=ib,ia
            c=tri[3-ia-ib]
            fraction=float(np.linalg.norm(mesh.verts[mid,:2]-mesh.verts[a,:2]) /
                           np.linalg.norm(mesh.verts[b,:2]-mesh.verts[a,:2]))
            tex=np.array(ul[j]); mu=(1-fraction)*tex[ia]+fraction*tex[ib]; ic=3-ia-ib
            fl[j]=[a,mid,c]; fl.append([mid,b,c])
            ul[j]=[tex[ia].tolist(),mu.tolist(),tex[ic].tolist()]
            ul.append([mu.tolist(),tex[ib].tolist(),tex[ic].tolist()]);source.append(source[j])
    f=np.array(fl,int); uv=np.array(ul); keep=source
    used, counts = np.unique(f, return_counts=True)
    uses = dict(zip(used.tolist(), counts.tolist()))
    v = mesh.verts.tolist()
    faces, uvs, slots, levels = [], [], [], []
    used_positions = mesh.verts[used]
    split = 0
    for j, (fi, t) in enumerate(zip(keep, f)):
        triangles, tex = [t.tolist()], [uv[j].tolist()]
        if all(uses[int(k)] == 1 for k in t):
            # Pick the safest point among edge midpoints; all points lie ON the original plate.
            options = []
            for a, b, c in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
                p = (mesh.verts[t[a]] + mesh.verts[t[b]]) / 2
                dist = float(np.linalg.norm(used_positions - p, axis=1).min())
                options.append((dist, a, b, c, p))
            dist, a, b, c, p = max(options, key=lambda x: x[0])
            if dist <= weld_m:
                raise ValueError(f"solitary face {fi} cannot be subdivided without new near-duplicates")
            vi = len(v); v.append(p.tolist())
            puv = ((uv[j, a] + uv[j, b]) / 2).tolist()
            triangles = [[int(t[a]), vi, int(t[c])], [vi, int(t[b]), int(t[c])]]
            tex = [[uv[j, a].tolist(), puv, uv[j, c].tolist()], [puv, uv[j, b].tolist(), uv[j, c].tolist()]]
            split += 1
        faces.extend(triangles); uvs.extend(tex)
        slots.extend([mesh.slot[fi]] * len(triangles)); levels.extend([int(mesh.level[fi])] * len(triangles))
    faces = np.array(faces, int).reshape(-1, 3)
    tex = np.array(uvs)
    points = np.array(v)[faces]
    down = (np.cross(points[:,1]-points[:,0], points[:,2]-points[:,0])[:,2] < 0) & (np.array(levels) >= 0)
    faces[down] = faces[down, ::-1]
    tex[down] = tex[down, ::-1]
    used = np.unique(faces)
    remap = np.full(len(v), -1); remap[used] = np.arange(len(used))
    report = dict(mesh.report)
    report["cleanup"] = {"weld_m": weld_m, "welded_vertices": len(mesh.verts) - len(first),
                         "collapsed_faces": len(mesh.faces) - len(keep), "solitary_plates_subdivided": split,
                         "winding_corrected": int(down.sum())}
    return Mesh(np.array(v)[used], remap[faces], slots, np.array(levels), tex, mesh.cell, report)


def weld_base_boundary(mesh: Mesh, weld_m: float = .0041,
                       displacement_limit_m: float = .0021, *,
                       accepted_boundary=None, retained_midpoints=()) -> Mesh:
    """Opt-in midpoint closure of tiny base-outline seams before curtain extrusion.

    Only open-edge base vertices may participate. Unlike whole-outline projection,
    cluster centroids bound displacement by the existing 2.2 mm coverage tolerance.
    Reject a chained cluster reaching the tighter 2.1 mm movement bound. Close
    seams at their midpoint, but widen implicated short face edges within the same
    bound so their long tongues do not disappear during degenerate-face cleanup.
    Never split/displace disconnected fans. Recheck all geometry gates after
    cleanup; neither bounded vertex motion nor this primitive is delivery acceptance.
    """
    from twinqa.geometry.topology import vertex_cluster_ids
    from dt_ai.ops.inv_quads import PolyMesh
    from shapely.geometry import LineString

    if accepted_boundary is not None:
        if (not isinstance(accepted_boundary, (Polygon, MultiPolygon)) or accepted_boundary.is_empty
                or not accepted_boundary.is_valid or not np.isfinite(accepted_boundary.bounds).all()):
            raise ValueError('valid finite nonempty accepted boundary required')
        permitted = accepted_boundary.buffer(.00219)
    else:
        permitted = None
    protected = np.asarray(retained_midpoints, dtype=float)
    if protected.size and (protected.ndim != 2 or protected.shape[1] != 2 or not np.isfinite(protected).all()):
        raise ValueError('finite XY retained midpoints required')

    for name, value in (("weld_m", weld_m), ("displacement_limit_m", displacement_limit_m)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be positive finite")
    if weld_m > .0041 or displacement_limit_m > .0021:
        raise ValueError("boundary weld cannot exceed 4.1 mm search / 2.1 mm displacement")
    checked = PolyMesh(mesh.verts, tuple(map(tuple, mesh.faces)))
    if not checked.faces or any(len(f) != 3 for f in checked.faces):
        raise ValueError("boundary weld requires nonempty triangles")
    if np.shape(mesh.level) != (len(mesh.faces),) or not np.isfinite(mesh.level).all() or np.any(mesh.level < 0):
        raise ValueError("boundary weld requires finite surface-only levels")
    if len(mesh.slot) != len(mesh.faces) or any(not isinstance(s, str) or not s.strip() for s in mesh.slot) or np.shape(mesh.uv) != (len(mesh.faces), 3, 2) or not np.isfinite(mesh.uv).all():
        raise ValueError("complete nonblank slots and finite corner UV required")
    if not math.isfinite(mesh.cell) or mesh.cell <= 0:
        raise ValueError("positive finite cell required")
    base = np.flatnonzero(mesh.level == 0)
    if not len(base):
        raise ValueError("base surface required")
    edges = {}
    for fi in base:
        for a, b in zip(mesh.faces[fi], np.roll(mesh.faces[fi], -1)):
            edges.setdefault(tuple(sorted((int(a), int(b)))), []).append(int(fi))
    if any(len(ids) > 2 for ids in edges.values()):
        raise ValueError("nonmanifold base edge before boundary weld")
    boundary = np.array(sorted({v for edge, ids in edges.items() if len(ids) == 1 for v in edge}), int)
    if not len(boundary):
        raise ValueError("open base boundary required")
    neighbours = {}
    for (a, b), uses in edges.items():
        if len(uses) == 1:
            neighbours.setdefault(a, []).append(b)
            neighbours.setdefault(b, []).append(a)
    corners = []
    for i in boundary:
        adjacent = neighbours[int(i)]
        if len(adjacent) == 2:
            a, b = mesh.verts[adjacent, :2]-mesh.verts[i, :2]
            # Exact straight-line samples are tessellation, not a width defect.
            cross = a[0]*b[1]-a[1]*b[0]
            if abs(cross) <= 1e-12*np.linalg.norm(a)*np.linalg.norm(b) and np.dot(a, b) < 0:
                continue
        corners.append(int(i))
    # Third construction route: target measured curtain defects, not every pair
    # of nearby contour samples. A valid tiny source corner must remain unchanged.
    from dt_ai.ops.inv_xview import part_report, XviewTolerance
    curtain = add_skirt(mesh)
    walls = curtain.faces[len(mesh.faces):]
    quads = tuple((int(a[0]), int(a[1]), int(a[2]), int(b[2]))
                  for a, b in zip(walls[::2], walls[1::2]))
    before = part_report('base_curtains', PolyMesh(curtain.verts, quads), XviewTolerance())
    implicated = {v for fi in before.faces for v in quads[fi-1] if v < len(mesh.verts)}
    boundary = np.array(sorted(set(corners) & implicated), int)
    clusters = vertex_cluster_ids(mesh.verts[boundary], weld_m) if len(boundary) else np.empty(0, int)
    v = mesh.verts.copy()
    groups = []
    retained = []
    for cluster in np.unique(clusters):
        ids = boundary[clusters == cluster]
        if len(ids) == 1:
            continue
        centre = mesh.verts[ids].mean(axis=0)
        displacement = np.linalg.norm(mesh.verts[ids]-centre, axis=1)
        if displacement.max() >= displacement_limit_m:
            raise ValueError(f"boundary cluster {ids.tolist()}: displacement {displacement.max()} m reaches {displacement_limit_m} m")
        target = centre
        strategy = 'midpoint_seam'
        preserve_midpoint = protected.size and np.any(np.linalg.norm(protected-centre[:2],axis=1)<1e-7)
        if len(ids) == 2 and not preserve_midpoint and (permitted is not None or any(set(ids).issubset(face) for face in mesh.faces)):
            # Preserve a narrow tongue; vertex-motion bounds alone do not bound
            # the surface lost when a short edge is collapsed.
            direction = mesh.verts[ids[1]] - mesh.verts[ids[0]]
            length = np.linalg.norm(direction)
            direction /= length
            width = .0059  # construction width, not a changed xView tolerance
            target = np.array([centre-direction*width/2, centre+direction*width/2])
            if permitted is not None:
                budget = displacement_limit_m-abs(width-length)/2-1e-8
                if budget <= 0 or np.dot(direction[:2],direction[:2]) <= 0:
                    raise ValueError('no bounded retained-edge translation')
                intervals = [(-budget,budget)]
                for point in target:
                    line = LineString([point[:2]-direction[:2]*budget,point[:2]+direction[:2]*budget])
                    clipped = line.intersection(permitted)
                    pieces = list(clipped.geoms) if hasattr(clipped,'geoms') else [clipped]
                    available = []
                    for piece in pieces:
                        if piece.geom_type != 'LineString' or piece.is_empty:continue
                        values = [(np.asarray(p)-point[:2])@direction[:2]/np.dot(direction[:2],direction[:2]) for p in piece.coords]
                        available.append((min(values),max(values)))
                    intervals = [(max(a,c),min(b,d)) for a,b in intervals for c,d in available if max(a,c)<=min(b,d)]
                if not intervals:raise ValueError('retained edge cannot fit the unchanged outline/movement bounds')
                retained.append(dict(group=len(groups),ids=ids,direction=direction.copy(),target=target.copy(),intervals=intervals))
                shift = min((min(max(0.,a),b) for a,b in intervals),key=abs)
                target += direction*shift
            strategy = 'retained_short_edge'
            actual_displacement = np.linalg.norm(mesh.verts[ids]-target, axis=1)
            if actual_displacement.max() >= displacement_limit_m:
                raise ValueError(f"retained boundary edge {ids.tolist()}: displacement reaches {displacement_limit_m} m")
        v[ids] = target
        groups.append(dict(vertices=ids.tolist(), before=mesh.verts[ids].tolist(), after=target.tolist(), strategy=strategy))
    # Connected ends of the same narrow strip must use one translation. Merely
    # clipping endpoints independently can leave the connecting edge outside a
    # concave outline even when every endpoint is inside the buffered polygon.
    pending = set(range(len(retained)))
    incidence = [{i for i,f in enumerate(mesh.faces) if set(r['ids']) & set(f)} for r in retained]
    while pending:
        component = {pending.pop()}
        while True:
            extra = {j for j in pending if any(incidence[i]&incidence[j] and abs(np.dot(retained[i]['direction'],retained[j]['direction']))>.999 for i in component)}
            if not extra:break
            component.update(extra);pending.difference_update(extra)
        ref = retained[min(component)]['direction']
        choices = [(-displacement_limit_m,displacement_limit_m)]
        for i in sorted(component):
            r = retained[i];sign = 1 if np.dot(r['direction'],ref)>0 else -1
            available = r['intervals'] if sign==1 else [(-b,-a) for a,b in r['intervals']]
            choices = [(max(a,c),min(b,d)) for a,b in choices for c,d in available if max(a,c)<=min(b,d)]
        if not choices:raise ValueError('connected retained edges cannot fit the unchanged bounds')
        shift = min((min(max(0.,a),b) for a,b in choices),key=abs)
        for i in component:
            r = retained[i];sign = 1 if np.dot(r['direction'],ref)>0 else -1
            target = r['target']+r['direction']*(sign*shift)
            if np.linalg.norm(target-mesh.verts[r['ids']],axis=1).max()>=displacement_limit_m:
                raise ValueError('connected retained edge reaches movement bound')
            v[r['ids']] = target;groups[r['group']]['after'] = target.tolist()
    delta = np.linalg.norm(v-mesh.verts, axis=1)
    moved = np.flatnonzero(delta > 1e-12)
    if np.intersect1d(moved, mesh.faces[mesh.level > 0]).size:
        raise ValueError("base boundary shares moved vertices with upper sheets")
    uv = mesh.uv.copy() + (v[mesh.faces, :2]-mesh.verts[mesh.faces, :2])/mesh.cell
    result = clean_topology(Mesh(v, mesh.faces.copy(), list(mesh.slot), mesh.level.copy(), uv, mesh.cell, dict(mesh.report)))
    result.report['boundary_weld'] = dict(weld_m=weld_m, displacement_limit_m=displacement_limit_m,
        max_displacement_m=float(delta.max()), groups=groups,
        before_curtains=before.to_dict(), cleanup=result.report['cleanup'])
    return result


def close_base_notch(mesh: Mesh, triangle_xy, *, approval_reference: str) -> Mesh:
    """Add one explicitly approved boundary triangle without moving existing geometry.

    This construction primitive is not an approval validator: the job must bind the
    exact coordinates and source hash to the user's decision. Two sides must already
    be oppositely oriented open base edges with one unambiguous material. No generic
    tolerance waiver, fan displacement or automatic hole filling is performed.
    """
    from dt_ai.ops.inv_quads import PolyMesh

    PolyMesh(mesh.verts, tuple(map(tuple, mesh.faces)))
    n = len(mesh.faces)
    if not n or np.shape(mesh.faces) != (n, 3):
        raise ValueError("notch closure requires nonempty triangles")
    if np.shape(mesh.level) != (n,) or not np.isfinite(mesh.level).all() or np.any(mesh.level < 0):
        raise ValueError("notch closure requires finite surface-only levels")
    if len(mesh.slot) != n or any(not isinstance(s, str) or not s.strip() for s in mesh.slot):
        raise ValueError("complete nonblank slots required")
    if np.shape(mesh.uv) != (n, 3, 2) or not np.isfinite(mesh.uv).all() or not math.isfinite(mesh.cell) or mesh.cell <= 0:
        raise ValueError("finite UV and positive cell required")
    if not isinstance(approval_reference, str) or not approval_reference.strip():
        raise ValueError("explicit approval_reference required")
    xy = np.asarray(triangle_xy, dtype=float)
    if xy.shape != (3, 2) or not np.isfinite(xy).all():
        raise ValueError("three finite approved XY coordinates required")
    patch = Polygon(xy)
    if not patch.is_valid or patch.area <= 0:
        raise ValueError("approved triangle must have positive area")
    ids = []
    base = np.flatnonzero(mesh.level == 0)
    used = np.unique(mesh.faces[base])
    for point in xy:
        found = used[np.all(mesh.verts[used, :2] == point, axis=1)]
        if len(found) != 1:
            raise ValueError(f"approved point {point.tolist()} needs exactly one base vertex")
        ids.append(int(found[0]))
    p = mesh.verts[ids]
    if np.cross(p[1]-p[0], p[2]-p[0])[2] < 0:
        ids.reverse()
    edges = {}
    for fi in base:
        for a, b in zip(mesh.faces[fi], np.roll(mesh.faces[fi], -1)):
            edges.setdefault(tuple(sorted((int(a), int(b)))), []).append((int(a), int(b), int(fi)))
    owners = []
    for a, b in zip(ids, ids[1:]+ids[:1]):
        uses = edges.get(tuple(sorted((a, b))), [])
        if uses:
            if len(uses) != 1 or uses[0][:2] != (b, a):
                raise ValueError("approved triangle must oppose open boundary edges")
            owners.append(uses[0][2])
    if len(owners) != 2:
        raise ValueError("exactly two existing boundary sides required")
    slots = {mesh.slot[i] for i in owners}
    if len(slots) != 1:
        raise ValueError(f"ambiguous notch material slots: {sorted(slots)}")
    # Reject another base triangle occupying any positive patch area. Upper layers
    # stay separate by method C; the job must remeasure their normal gaps.
    triangles = shapely.polygons(mesh.verts[mesh.faces[base], :2])
    tree = STRtree(triangles)
    for i in tree.query(patch):
        if triangles[i].intersection(patch).area > 0:
            raise ValueError(f"approved notch overlaps base face {int(base[i])}")
    report = dict(mesh.report)
    report['approved_notch'] = dict(approval_reference=approval_reference,
        triangle_xy=xy.tolist(), area_m2=float(patch.area), added_face=n,
        boundary_owner_faces=owners, slot=next(iter(slots)))
    return Mesh(mesh.verts.copy(), np.vstack([mesh.faces, ids]),
                list(mesh.slot)+[next(iter(slots))], np.append(mesh.level, 0),
                np.concatenate([mesh.uv, mesh.verts[ids, :2][None, :, :]/mesh.cell]),
                mesh.cell, report)


def dissolve_base_vertex(mesh: Mesh, vertex: int) -> Mesh:
    """Dissolve one single-slot interior construction sample; recheck relief after.

    Does not move boundary vertices, split fans, approve source changes or certify
    the altered triangulation. Unsupported/ambiguous ownership is refused.
    """
    validate_seed(mesh)
    if (isinstance(vertex, (bool, np.bool_)) or not isinstance(vertex, (int, np.integer))
            or not 0 <= vertex < len(mesh.verts)):
        raise ValueError('base dissolve requires a valid vertex index')
    incident = np.flatnonzero(np.any(mesh.faces == vertex, axis=1))
    if (len(incident) < 3 or np.any(mesh.level[incident] != 0)
            or len({mesh.slot[i] for i in incident}) != 1):
        raise ValueError('base dissolve requires one interior base slot')
    triangles = mesh.verts[mesh.faces[incident]]
    normals = np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
    if np.any(normals[:,2] <= 0):
        raise ValueError('base dissolve requires upward source winding')
    region = unary_union(face_polys(mesh, np.isin(np.arange(len(mesh.faces)), incident)))
    point = shapely.Point(mesh.verts[vertex, :2])
    if not isinstance(region, Polygon) or region.interiors or not region.contains_properly(point):
        raise ValueError('base dissolve requires one interior disk, not a boundary or split fan')
    lookup, uv = {}, {}
    for i in incident:
        for vi, tex in zip(mesh.faces[i], mesh.uv[i]):
            key = tuple(mesh.verts[vi, :2])
            if key in lookup and lookup[key] != vi:
                raise ValueError('base dissolve has ambiguous source vertex positions')
            if vi in uv and not np.allclose(uv[vi],tex,rtol=0,atol=1e-10):
                raise ValueError('base dissolve crosses a UV seam')
            lookup[key] = int(vi); uv[int(vi)] = tex
    replacement = [[lookup[tuple(xy)] for xy in tri] for tri in _tri_piece(region)]
    if vertex in {i for f in replacement for i in f} or not replacement:
        raise ValueError('base dissolve failed to remove interior vertex')
    keep = np.ones(len(mesh.faces),bool);keep[incident] = False
    faces = np.vstack([mesh.faces[keep],np.asarray(replacement)])
    slots = np.asarray(mesh.slot)[keep].tolist()+[mesh.slot[incident[0]]]*len(replacement)
    levels = np.concatenate([mesh.level[keep],np.zeros(len(replacement),int)])
    tex = np.concatenate([mesh.uv[keep],np.asarray([[uv[i] for i in f] for f in replacement])])
    used = np.unique(faces);remap = np.full(len(mesh.verts),-1);remap[used] = np.arange(len(used))
    report = dict(mesh.report)
    report['base_vertex_dissolve'] = {'removed_vertex':int(vertex), 'source_faces':incident.tolist(),
        'reason':'interior construction sample; caller must remeasure relief'}
    return Mesh(mesh.verts[used].copy(),remap[faces],slots,levels,tex,mesh.cell,report)


def cut_base_void(mesh: Mesh, void: Polygon, depth: float = 1.0) -> Mesh:
    """Cut an explicitly supplied interior source void and add its perimeter skirt.

    Caller must certify the void against the source outline; this is not authority
    to invent holes. Original triangle planes, corner UVs, slots and source IDs
    survive clipping. Only the new void gets a skirt, not existing boundaries.
    """
    from shapely.geometry import LineString
    validate_seed(mesh)
    if (not isinstance(void, Polygon) or void.is_empty or not void.is_valid
            or void.interiors or not np.isfinite(shapely.get_coordinates(void)).all()
            or not math.isfinite(depth) or depth < 1.):
        raise ValueError('finite simple source void and skirt depth >= 1 m required')
    base = mesh.level == 0
    base_region = unary_union(face_polys(mesh, base))
    if not base_region.contains_properly(void):
        raise ValueError('source void must lie strictly inside the base')
    if any(p.intersection(void).area > 0 for p in face_polys(mesh, mesh.level > 0)):
        raise ValueError('source void intersects a raised covering')
    vertices = mesh.verts.tolist()
    lookup = {tuple(np.round(mesh.verts[i, :2], 9)): int(i) for i in np.unique(mesh.faces[base])}
    faces, slots, levels, uvs, sources, trimmed = [], [], [], [], [], []
    overlay_cleanup_area = 0.
    for i, face in enumerate(mesh.faces):
        pts = mesh.verts[face]
        poly = Polygon(pts[:, :2]) if base[i] else None
        if poly is None or poly.intersection(void).area == 0:
            faces.append(face.tolist()); slots.append(mesh.slot[i]); levels.append(mesh.level[i])
            uvs.append(mesh.uv[i]); sources.append(i)
            continue
        trimmed.append(i)
        raw_region = poly.difference(void)
        region = shapely.remove_repeated_points(raw_region, 1e-9)
        overlay_cleanup_area += raw_region.symmetric_difference(region).area
        pieces = [xy for p in _polys(region) for xy in _tri_piece(p)]
        if abs(sum(Polygon(xy).area for xy in pieces) - region.area) > 1e-12:
            raise ValueError(f'source void clipping lost area of face {i}')
        for xy in pieces:
            xy = np.asarray(xy)
            weights = np.linalg.solve((pts[1:, :2]-pts[0, :2]).T, (xy-pts[0, :2]).T).T
            xyz = np.column_stack((xy, pts[0, 2]+weights @ (pts[1:, 2]-pts[0, 2])))
            ids = []
            for point in xyz:
                key = tuple(np.round(point[:2], 9))
                if key not in lookup:
                    lookup[key] = len(vertices); vertices.append(point.tolist())
                ids.append(lookup[key])
            faces.append(ids); slots.append(mesh.slot[i]); levels.append(0)
            uvs.append(mesh.uv[i, 0]+weights @ (mesh.uv[i, 1:]-mesh.uv[i, 0])); sources.append(i)
    # Clipping can put a void corner on an untrimmed neighbour's edge.
    # Node these existing points on BOTH sides before creating the curtain.
    for vi in range(len(mesh.verts), len(vertices)):
        point = np.asarray(vertices[vi])
        for fi in range(len(faces)):
            face = faces[fi]
            if levels[fi] != 0 or vi in face:
                continue
            for j, (a,b) in enumerate(zip(face,face[1:]+face[:1])):
                pa, pb = np.asarray(vertices[a]), np.asarray(vertices[b])
                edge = pb[:2]-pa[:2]
                t = np.dot(point[:2]-pa[:2], edge)/np.dot(edge,edge)
                if not 1e-9 < t < 1-1e-9 or np.linalg.norm(pa[:2]+t*edge-point[:2]) > 1e-9:
                    continue
                if abs(pa[2]+t*(pb[2]-pa[2])-point[2]) > 1e-8:
                    raise ValueError('source void point has ambiguous base height')
                c = face[(j+2)%3]
                tex = uvs[fi]; ta,tb,tc = tex[j],tex[(j+1)%3],tex[(j+2)%3]
                uvpoint = ta+t*(tb-ta)
                faces[fi] = [a,vi,c]; uvs[fi] = np.asarray([ta,uvpoint,tc])
                faces.append([vi,b,c]); uvs.append(np.asarray([uvpoint,tb,tc]))
                slots.append(slots[fi]); levels.append(0); sources.append(sources[fi])
                break
    edges = {}
    for face, level in zip(faces, levels):
        if level == 0:
            for a, b in zip(face, face[1:]+face[:1]):
                edges.setdefault(tuple(sorted((a,b))), []).append((a,b))
    low = {}
    for uses in edges.values():
        if len(uses) != 1:
            continue
        a, b = uses[0]
        line = LineString([vertices[a][:2], vertices[b][:2]])
        if line.difference(void.boundary.buffer(1e-8)).length > 1e-8:
            continue
        for v in (a,b):
            if v not in low:
                low[v] = len(vertices)
                vertices.append((np.asarray(vertices[v])-[0,0,depth]).tolist())
        faces.extend([[b,a,low[a]], [b,low[a],low[b]]])
        slots.extend(['Skirt']*2); levels.extend([-1]*2); sources.extend([-1]*2)
        uvs.extend([np.full((3,2),.5)]*2)
    if not low:
        raise ValueError('source void produced no perimeter')
    used = np.unique(faces); remap = np.full(len(vertices),-1); remap[used] = np.arange(len(used))
    result = Mesh(np.asarray(vertices)[used], remap[np.asarray(faces)], slots, np.asarray(levels),
                  np.asarray(uvs), mesh.cell, dict(mesh.report))
    result.report['base_void'] = {'trimmed_source_faces': trimmed, 'source_faces': sources,
                                  'removed_area_m2': void.area, 'skirt_depth_m': depth,
                                  'overlay_vertex_merge_m': 1e-9, 'overlay_cleanup_area_m2': overlay_cleanup_area}
    return result


def add_skirt(mesh: Mesh, depth: float = 1.0, slot: str = "Skirt") -> Mesh:
    """Vertical skirt down ``depth`` m along every open (single-face) edge of the base layer."""
    if not math.isfinite(depth) or depth < 1.0:
        raise ValueError("skirt depth must be >= 1 m (GND-03)")
    count: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for fi, (f, lv) in enumerate(zip(mesh.faces, mesh.level)):
        if lv != 0:
            continue
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            count.setdefault((min(a, b), max(a, b)), []).append((a, b))
    verts = [tuple(v) for v in mesh.verts]
    low: dict[int, int] = {}
    faces, uvs = [], []
    for k, uses in count.items():
        if len(uses) != 1:
            continue
        a, b = uses[0]  # directed as in the CCW face: outside is to the right
        for v in (a, b):
            if v not in low:
                low[v] = len(verts)
                x, y, z = mesh.verts[v]
                verts.append((x, y, z - depth))
        la, lb = low[a], low[b]
        # wall facing outward: (b, a, la) and (b, la, lb) — normal points right of a->b
        faces += [[b, a, la], [b, la, lb]]
        uvs += [[(0.5, 0.5)] * 3] * 2
    n = len(faces)
    out = Mesh(np.array(verts, float), np.vstack([mesh.faces, np.array(faces, int).reshape(-1, 3)]),
               list(mesh.slot) + [slot] * n, np.concatenate([mesh.level, -np.ones(n, int)]),
               np.concatenate([mesh.uv, np.array(uvs, float).reshape(-1, 3, 2)]), mesh.cell, dict(mesh.report))
    out.report["skirt_faces"] = n
    out.report["skirt_depth_m"] = depth
    return out


# ---------------------------------------------------------------- measurements


def face_polys(mesh: Mesh, mask=None) -> list[Polygon]:
    idx = range(len(mesh.faces)) if mask is None else np.nonzero(mask)[0]
    return [Polygon(mesh.verts[mesh.faces[i], :2]) for i in idx]


def measure_inside(mesh: Mesh, plan: Plan, tol: float = 0.02) -> dict:
    """Every surface face of a layer inside that layer's contour buffered by ``tol`` (the chord)."""
    bad = 0
    total = 0
    for lay in plan.layers:
        region = lay.geom.buffer(tol, quad_segs=64)  # 8 segments inscribe the arc 0.4 mm inside a 22 mm buffer
        tree_ok = region
        m = np.array([s == lay.slot for s in mesh.slot]) & (mesh.level == lay.level)
        for p in face_polys(mesh, m):
            total += 1
            if not tree_ok.covers(p):
                bad += 1
    return {"faces": total, "outside": bad, "tol_m": tol}


def measure_coverage(mesh: Mesh, plan: Plan, tol: float = 0.0) -> dict:
    """Top-down coverage of the surface (boundary minus holes) by the base layer faces; with ``tol`` (the vertex
    snap) also the gap left after shrinking the surface by ``tol`` (coverage within the stated tolerance)."""
    base = unary_union(face_polys(mesh, mesh.level == 0))
    gap = plan.surface.difference(base).area
    out = {"surface_m2": plan.surface.area, "base_m2": base.area, "uncovered_m2": gap,
           "coverage_pct": 100.0 * (1 - gap / plan.surface.area)}
    if tol > 0:
        out["tol_m"] = tol
        out["uncovered_beyond_tol_m2"] = plan.surface.buffer(-tol).difference(base).area
        out["outside_surface_beyond_tol_m2"] = base.difference(plan.surface.buffer(tol)).area
    return out


def _offsets(mesh: Mesh, step: float, offsets) -> np.ndarray:
    """Per-vertex layer offset above the relief: the given array, else level * step."""
    if offsets is not None:
        off = np.asarray(offsets, float)
        if off.shape != (len(mesh.verts),) or not np.isfinite(off).all():
            raise ValueError(f"offsets must be {len(mesh.verts)} finite values, got shape {off.shape}")
        return off
    return np.maximum(_vertex_levels(mesh), 0) * step


def measure_steps(mesh: Mesh, sampler: ReliefSampler, step: float, offsets=None) -> dict:
    """Layer gap against the relief at vertices and face centres: |z - relief - offset| in metres (offset =
    level * step, or the per-vertex ``offsets`` of ``raise_steep_layers``)."""
    surf = mesh.level >= 0
    vids = np.unique(mesh.faces[surf])
    off = _offsets(mesh, step, offsets)
    zr, hit = sampler.sample(mesh.verts[vids, :2])
    dv = np.abs(mesh.verts[vids, 2] - zr - off[vids])
    cent = mesh.verts[mesh.faces[surf]].mean(axis=1)
    zc, hitc = sampler.sample(cent[:, :2])
    dc = np.abs(cent[:, 2] - zc - off[mesh.faces[surf]].mean(axis=1))
    return {"vertex_max_mm": float(np.nanmax(dv) * 1000) if len(dv) else 0.0,
            "centre_max_mm": float(np.nanmax(dc) * 1000) if len(dc) else 0.0,
            "centres_over_1mm": int(np.sum(dc > 0.001)), "centres": int(len(dc)),
            "misses": int(np.sum(~hit) + np.sum(~hitc))}


def measure_relief_error(mesh: Mesh, sampler: ReliefSampler, step: float, tol: float = 0.01, offsets=None) -> dict:
    """Exact max deviation of every surface face from relief + offset (whole face, not only centres)."""
    surf = mesh.level >= 0
    f = mesh.faces[surf]
    p = mesh.verts[f]
    err = sampler.max_error(p[:, :, :2], p[:, :, 2] - _offsets(mesh, step, offsets)[f])
    return {"faces": int(len(err)), "max_mm": float(err.max() * 1000) if len(err) else 0.0,
            "faces_over_tol": int((err > tol).sum()), "tol_mm": tol * 1000}


def measure_stack_gaps(mesh: Mesh, step: float, offsets=None, band: tuple[float, float] = (0.005, 0.02),
                       *, include_under_band_samples: bool = False) -> dict:
    """At the centroid of every upper-layer face: Z gap to the face below it of every lower level against the
    expected offset difference (level difference * step, or the per-vertex ``offsets``); the same-level top-down
    overlap area; and the gap along the lower face's normal at the upper face's centroid and at its vertices."""
    if not isinstance(include_under_band_samples, bool):
        raise ValueError('include_under_band_samples must be bool')
    if include_under_band_samples:
        validate_seed(mesh)
    surf = np.nonzero(mesh.level >= 0)[0]
    polys = shapely.polygons(mesh.verts[mesh.faces[surf], :2])
    P = mesh.verts[mesh.faces[surf]]
    A = np.concatenate([P[:, :, :2], np.ones((len(P), 3, 1))], axis=2)
    ok = np.abs(np.linalg.det(A)) > 1e-14
    pl = np.zeros((len(P), 3))
    pl[ok] = np.linalg.solve(A[ok], P[ok][:, :, 2:3])[:, :, 0]
    off = _offsets(mesh, step, offsets)
    po = np.zeros((len(P), 3))
    po[ok] = np.linalg.solve(A[ok], off[mesh.faces[surf]][ok][:, :, None])[:, :, 0]
    lev = mesh.level[surf]
    up = np.nonzero((lev > 0) & ok)[0]
    cen = P[up].mean(axis=1)
    tree = STRtree(polys)
    qi, ti = tree.query(shapely.points(cen[:, :2]), predicate="intersects")
    a, b = up[qi], ti
    k0 = (lev[b] < lev[a]) & ok[b]
    a, b, c = a[k0], b[k0], cen[qi[k0]]
    zb = pl[b, 0] * c[:, 0] + pl[b, 1] * c[:, 1] + pl[b, 2]
    ob = po[b, 0] * c[:, 0] + po[b, 1] * c[:, 1] + po[b, 2]
    err = np.abs(c[:, 2] - zb - (off[mesh.faces[surf][a]].mean(axis=1) - ob))
    nzb = 1.0 / np.sqrt(pl[b, 0] ** 2 + pl[b, 1] ** 2 + 1.0)
    gc_ = (c[:, 2] - zb) * nzb
    vids, gv, _, upper_faces, lower_faces = _point_gaps(mesh.verts, mesh.faces, mesh.level, identities=True)
    # Preserve every sample identity (no truncation): an exception is a finite list, never a global threshold.
    over_samples = [
        {"kind": "centroid", "upper_face": int(surf[x]), "lower_face": int(surf[y]), "vertex": None,
         "gap_mm": float(gap * 1000)}
        for x, y, gap in zip(a, b, gc_) if gap > band[1] + 1e-5]
    over_samples += [
        {"kind": "corner", "upper_face": int(x), "lower_face": int(y), "vertex": int(v),
         "gap_mm": float(gap * 1000)}
        for x, y, v, gap in zip(upper_faces, lower_faces, vids, gv) if gap > band[1] + 1e-5]
    over_samples.sort(key=lambda s: (s["kind"], s["upper_face"], s["lower_face"], s["vertex"] or -1))
    i, j = tree.query(polys, predicate="intersects")
    k = (i < j) & (lev[i] == lev[j])
    inter = shapely.area(shapely.intersection(polys[i[k]], polys[j[k]])) if k.any() else np.zeros(0)
    mm = (lambda x, f: float(f(x) * 1000) if len(x) else None)
    result = {"checked": int(len(err)), "max_gap_error_mm": float(err.max() * 1000) if len(err) else 0.0,
            "min_gap_mm": float((c[:, 2] - zb).min() * 1000) if len(err) else None,
            "normal_gap_centroid_min_mm": mm(gc_, np.min), "normal_gap_centroid_max_mm": mm(gc_, np.max),
            "normal_gap_vertex_min_mm": mm(gv, np.min), "normal_gap_vertex_max_mm": mm(gv, np.max),
            "normal_gap_band_mm": [band[0] * 1000, band[1] * 1000],
            "normal_gap_centroids_below": int((gc_ < band[0] - 1e-5).sum()),
            "normal_gap_centroids_above": int((gc_ > band[1] + 1e-5).sum()),
            "normal_gap_vertices_below": int((gv < band[0] - 1e-5).sum()),
            "normal_gap_vertices_above": int((gv > band[1] + 1e-5).sum()),
            "normal_gap_faces_above": sorted({int(surf[x]) for x in up[qi[k0]][gc_ > band[1] + 1e-5]})[:50],
            "normal_gap_over_band_samples": over_samples,
            "same_level_overlap_m2": float(inter.sum())}
    if include_under_band_samples:
        under = [{"kind":"centroid", "upper_face":int(surf[x]), "lower_face":int(surf[y]),
                  "vertex":None, "gap_mm":float(gap*1000)}
                 for x,y,gap in zip(a,b,gc_) if gap < band[0]-1e-5]
        under += [{"kind":"corner", "upper_face":int(x), "lower_face":int(y),
                   "vertex":int(v), "gap_mm":float(gap*1000)}
                  for x,y,v,gap in zip(upper_faces,lower_faces,vids,gv) if gap < band[0]-1e-5]
        under.sort(key=lambda s:(s['kind'],s['upper_face'],s['lower_face'],s['vertex'] or -1))
        result['normal_gap_under_band_samples'] = under
    return result


def measure_codirectional(mesh: Mesh, band_min: float = 0.005, parallel_cos: float = PARALLEL_COS_MARGIN) -> dict:
    """V004 co-directional clearance on the master with the validator's own pair test (twinqa.clearance): pairs
    of parallel, overlapping faces closer than ``band_min`` (all faces: surface, skirt, details), on the float64
    master and on its float32 readback representation; the parallel test is widened to ``parallel_cos`` (never
    narrower than the validator's)."""
    from twinqa.clearance import BAND_EDGE_TOL_M, co_directional_pairs
    low, per_rep = [], {}
    for name, rep_v in (("master_f64", mesh.verts), ("readback_f32", readback_f32(mesh.verts))):
        faces = [{"object": "ground", "index": i, "points": p} for i, p in enumerate(rep_v[mesh.faces].tolist())]
        with _parallel_cos(parallel_cos):
            pairs = co_directional_pairs(faces, window_m=band_min)
        lo_ = [p for p in pairs if p["distance_m"] < band_min - BAND_EDGE_TOL_M]
        per_rep[name] = len(lo_)
        low += lo_
    return {"band_min_mm": band_min * 1000, "parallel_cos_min": parallel_cos, "pairs_below": len(low),
            "pairs_below_by_representation": per_rep,
            "min_mm": float(min(p["distance_m"] for p in low) * 1000) if low else None,
            "levels_below": sorted({(int(mesh.level[p["a"][1]]), int(mesh.level[p["b"][1]])) for p in low})[:20],
            "worst": [[p["a"][1], p["b"][1], round(p["distance_m"] * 1000, 4)] for p in low[:10]]}


def measure_open_edges(mesh: Mesh, plan: Plan, eps: float = 1e-5) -> dict:
    """Open edges of the base layer that do not lie on the surface outline (cracks / T-junctions)."""
    count: dict[tuple[int, int], int] = {}
    for f, lv in zip(mesh.faces, mesh.level):
        if lv != 0:
            continue
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            k = (min(a, b), max(a, b))
            count[k] = count.get(k, 0) + 1
    open_e = [k for k, c in count.items() if c == 1]
    outline = plan.surface.boundary
    mids = shapely.points((mesh.verts[[a for a, _ in open_e], :2] + mesh.verts[[b for _, b in open_e], :2]) / 2) \
        if open_e else []
    inner = int(np.sum(shapely.distance(mids, outline) > eps)) if open_e else 0  # eps >= the vertex snap
    return {"open_edges": len(open_e), "open_edges_off_outline": inner, "non_manifold": sum(c > 2 for c in count.values())}


def texel_density(verts: np.ndarray, faces: np.ndarray, uv: np.ndarray, tex_px: int) -> np.ndarray:
    """Per face px per linear metre: tex_px * sqrt(uv area / 3D area). NaN for degenerate faces."""
    p = verts[faces]
    a3 = 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    e1, e2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    a2 = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    with np.errstate(divide="ignore", invalid="ignore"):
        d = tex_px * np.sqrt(a2 / a3)
    d[(a3 < 1e-12) | (a2 < 1e-16)] = np.nan
    return d


def _density_charts(faces, uv, selected, period, tolerance_uv):
    """Unfold connected faces by an integer number of repeats at each common edge."""
    from dt_ai.geometry.uv_phase import edge_uses

    links = {}
    for rows in edge_uses(faces).values():
        if len(rows) == 1 or not any(selected[r[0]] for r in rows):
            continue
        if len(rows) != 2:
            raise ValueError("cannot repair density across a nonmanifold edge")
        (i, a, b), (j, c, d) = rows
        delta = uv[i, a] - uv[j, c]
        shift = np.zeros(2) if period is None else np.rint(delta / period) * period
        residual = max(abs(delta - shift).max(), abs(uv[i, b] - uv[j, d] - shift).max())
        if not math.isfinite(residual):
            raise ValueError("non-finite phase residual")
        if residual > tolerance_uv:
            continue  # existing UV cut
        if not (selected[i] and selected[j]):
            raise ValueError("partial density repair would split a continuous chart")
        links.setdefault(i, []).append((j, shift, residual))
        links.setdefault(j, []).append((i, -shift, residual))

    seen = set()
    for start in np.flatnonzero(selected):
        if start in seen:
            continue
        offsets = {start: np.zeros(2)}
        worst = 0.0
        stack = [start]
        while stack:
            i = stack.pop()
            for j, shift, residual in links.get(i, ()):
                worst = max(worst, residual)
                proposed = offsets[i] + shift
                if j not in offsets:
                    offsets[j] = proposed
                    stack.append(j)
                elif abs(offsets[j] - proposed).max() > 1e-8:
                    raise ValueError("periodic chart winds around a cycle")
        seen.update(offsets)
        yield list(offsets), np.array(list(offsets.values()))[:, None, :], worst


def _scale_chart(points, offsets, scale):
    # Transform in one frame and restore each face's original repeat offset.
    chart = points + offsets
    centre = chart.mean(axis=(0, 1))
    moved = centre + (chart - centre) * scale - offsets

    # The legacy API can also operate on unbounded pre-packing coordinates.
    # Each face already confined to one closed tile must remain in that tile.
    origins = np.floor(points.min(axis=1) + 1e-9)
    locked = np.all(points.max(axis=1) <= origins + 1 + 1e-9, axis=1)
    if locked.any():
        low = (origins - moved.min(axis=1))[locked].max(axis=0)
        high = (origins + 1 - moved.max(axis=1))[locked].min(axis=0)
        if np.any(low > high + 1e-9):
            raise ValueError("density correction cannot fit in original tile")
        moved += np.clip(0.0, low, high)
    return moved


def fix_density(
    verts: np.ndarray,
    faces: np.ndarray,
    uv: np.ndarray,
    tex_px: int,
    lo: float,
    hi: float,
    target: float,
    *,
    period=None,
    tolerance_px=0.5,
) -> tuple[np.ndarray, np.ndarray]:
    """Scale out-of-band UV charts without separating shared edges or moving in-band faces.

    The target applies to the median area density within each chart. Keep every
    repaired triangle in band or raise before returning. Pass a UV repeat pair
    only for tiled patterns. Treat edges consistent within tolerance_px as
    continuous, including subpixel rounding after readback. Larger offsets
    are treated as existing cuts. This pre-packing operation does not test V009.
    """
    from dt_ai.geometry.uv_phase import repeat_pair

    if (
        not all(math.isfinite(v) for v in (tex_px, lo, hi, target, tolerance_px))
        or tolerance_px < 0
        or tex_px <= 0
        or not (0 < lo <= target <= hi)
    ):
        raise ValueError("target density outside the band")
    repeat = None if period is None else np.array(repeat_pair(period))
    verts, faces, uv = np.asarray(verts, float), np.asarray(faces), np.asarray(uv, float)
    if (
        verts.ndim != 2
        or verts.shape[1] != 3
        or faces.ndim != 2
        or faces.shape[1] != 3
        or faces.dtype.kind not in "iu"
        or (faces < 0).any()
        or (faces >= len(verts)).any()
        or uv.shape != (len(faces), 3, 2)
        or not np.isfinite(uv).all()
        or not np.isfinite(verts).all()
    ):
        raise ValueError("invalid density geometry")
    density = texel_density(verts, faces, uv, tex_px)
    if not np.isfinite(density).all() or (density <= 0).any():
        raise ValueError("undefined density on a degenerate face")
    selected = (density < lo) | (density > hi)
    out = uv.copy()
    if selected.any():
        tolerance_uv = tolerance_px / tex_px
        for ids, offsets, residual in _density_charts(faces, uv, selected, repeat, tolerance_uv):
            d = density[ids]
            lower, upper = lo / d.min(), hi / d.max()
            if lower > upper:
                raise ValueError("no common scale puts this chart in the density band")
            scale = np.clip(target / np.median(d), lower, upper)
            if residual * scale > tolerance_uv:
                raise ValueError("scaling would amplify UV roundoff across a shared edge")
            out[ids] = _scale_chart(uv[ids], offsets, scale)
        measured = texel_density(verts, faces[selected], out[selected], tex_px)
        if not np.isfinite(measured).all() or np.any((measured < lo - 1e-7) | (measured > hi + 1e-7)):
            raise ValueError("corrected density outside the band")
    return out, np.flatnonzero(selected)


def side_project_uv(verts: np.ndarray, faces: np.ndarray, uv: np.ndarray, tex_px: int, lo: float,
                    length: float, wrap: bool) -> tuple[np.ndarray, np.ndarray]:
    """Faces whose top-down texel density is below ``lo`` (steep relief: walls, step risers) get a projection onto
    the vertical plane of their dominant horizontal normal axis at the same scale (``length`` metres per UV unit), shifted by whole UV units next to the origin:
    normal mostly along Y -> (x, z), along X -> (y, z); u flipped where needed so no island is mirrored (UV winding
    = face winding). With ``wrap`` every such triangle is shifted by whole UV units into the tile [0, 1]^2 (an
    integer shift is the same texel of a tiling texture). Density after >= tex_px / length * 0.68 (dominant axis
    >= 0.683 of the normal whenever the top-down density failed with lo >= 0.5 * flat). Every other face keeps
    its UV. Returns (uv, side face ids). Their crease with the top-down neighbours is a texture seam (reported)."""
    d = texel_density(verts, faces, uv, tex_px)
    ids = np.nonzero(~np.isfinite(d) | (d < lo))[0]
    out = uv.copy()
    if not len(ids):
        return out, ids
    P = verts[faces[ids]]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    alongy = np.abs(n[:, 1]) >= np.abs(n[:, 0])
    h = np.where(alongy[:, None], P[:, :, 0], P[:, :, 1])
    q = np.stack([h / length, P[:, :, 2] / length], axis=2)
    e1, e2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
    flip = (e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) < 0
    q[flip, :, 0] *= -1
    q -= np.floor(q.min(axis=1, keepdims=True) + 1e-9)  # whole-unit shift: same texel, small float32 UV
    if wrap:
        over = np.any(q.max(axis=1) > 1 + 1e-9, axis=1)  # integer shift cannot fit: shift to 0 (own island)
        q[over] -= q[over].min(axis=1, keepdims=True)
    out[ids] = q
    return out, ids


def uv_tile_report(uv: np.ndarray, eps: float = 1e-9) -> dict:
    """UDIM containment of per-corner UV (m, 3, 2): a triangle is tile-contained when all corners lie in one closed
    tile [i, i+1] x [j, j+1] (corners exactly on a tile border count for that tile). Returns the UDIM numbers used
    (1001 + i + 10 j, sorted) and the number of straddling triangles; u outside [0, 10) or v < 0 is invalid."""
    uv = np.asarray(uv, float).reshape(-1, 3, 2)
    lo = np.floor(uv.min(axis=1) + eps)
    straddle = np.any(uv.max(axis=1) > lo + 1 + eps, axis=1)
    bad_range = (lo[:, 0] < 0) | (lo[:, 0] > 9) | (lo[:, 1] < 0)
    tiles = sorted({_udimtile.udim_of_cell(i, j) for i, j in lo[~straddle & ~bad_range].astype(int).tolist()})
    return {"triangles": int(len(uv)), "straddling": int(straddle.sum()), "outside_udim_range": int(bad_range.sum()),
            "tiles": tiles, "u_range": [float(uv[..., 0].min()), float(uv[..., 0].max())] if len(uv) else None,
            "v_range": [float(uv[..., 1].min()), float(uv[..., 1].max())] if len(uv) else None}


def uv_scale_for_density(cell: float, tex_px: int, px_per_m: float) -> float:
    """UV side of one stacked cell for a target density: cell * density / tex_px."""
    return cell * px_per_m / tex_px


def mesh_to_dict(mesh: Mesh, slots_order: list[str]) -> dict:
    sid = {s: i for i, s in enumerate(slots_order)}
    return {"verts": mesh.verts.round(6).tolist(), "faces": mesh.faces.tolist(),
            "mat": [sid[s] for s in mesh.slot], "level": mesh.level.tolist(),
            "uv": mesh.uv.round(7).tolist(), "slots": slots_order, "report": mesh.report}
