"""Geometry checks of a model against its etalon (archive/2026-11:docs/HARNESS_PLAN.md §5 (historical), benchmark/README.md).

Input: two mesh dumps in one object system, the etalon's spec and the `geometry` block of the
benchmark's tolerances.json; every threshold comes from there. Each check returns
{id, status, value, limit, details}; status is pass, fail or not_measured, and the run passes only
when every check passes (an unmeasured check is an open gate, never a pass). These checks compare
geometry before UV and textures; they do not replace the delivery validator V001-V017.
"""
import os
from pathlib import Path

import numpy as np
import shapely
import yaml

from dt_ai.geometry.from_spec import DECOR_INSET_M, SEAT_SHARE
from dt_ai.spec.model import Spec
from twinqa.clearance import near_parallel_overlaps
from twinqa.geometry import measure
from shapely.ops import polygonize

from twinqa.geometry.mesh import Soup, edge_uses, parts, weld
from twinqa.geometry.winding import same_direction_edges

RANGES = Path(__file__).resolve().parents[3] / "standards" / "material_id_ranges.yaml"


def result(check_id, ok, value, limit, details=None, measured=True):
    return {"id": check_id, "status": ("pass" if ok else "fail") if measured else "not_measured",
            "value": value, "limit": limit, "details": details or {}}


def load_ranges(path: Path = RANGES) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _group_of(mid: int, ranges: dict) -> str | None:
    if mid == ranges["unassigned"]:
        return "unassigned"
    return next((g for g, r in ranges["groups"].items() if r["first"] <= mid <= r["last"]), None)


def check_bbox(model: Soup, etalon: Soup, tol: dict) -> dict:
    a, b = measure.bbox(model.corners()), measure.bbox(etalon.corners())
    worst = float(np.abs(a - b).max())
    return result("bbox", worst <= tol["bbox_m"], round(worst, 4), tol["bbox_m"],
                  {"model": a.round(4).tolist(), "etalon": b.round(4).tolist()})


def check_levels(model: Soup, etalon: Soup, spec: Spec, tol: dict) -> dict:
    """LEVEL_<name> helpers of the model against the etalon's (the spec's levels if the etalon has none)."""
    ref = etalon.levels or {lv.name: lv.elev_m for lv in spec.levels}
    missing = sorted(set(ref) - set(model.levels))
    diffs = {n: round(abs(model.levels[n] - z), 4) for n, z in ref.items() if n in model.levels}
    worst = max(diffs.values(), default=0.0)
    ok = not missing and worst <= tol["level_elev_m"]
    return result("levels", ok, worst, tol["level_elev_m"], {"diff_m": diffs, "missing_in_model": missing})


def check_floor_areas(model: Soup, etalon: Soup, spec: Spec, tol: dict, basis: str = "etalon") -> dict:
    """Outer section area of every storey at the sampled heights. Where both sections close they are
    compared; where only one closes the model differs from the etalon there (a fail, never skipped).
    Where neither closes both agree; the height is listed as open_on_both_sides, not judged, because an
    NPM shell open at its reveals has no closed section in a window band (user decision 2026-10-09 [D141]).
    A storey with no compared height at all fails. basis "spec" (a panelised source, user 2026-10-14 [D149]: its
    sections never close): the model's section, decor left out, against the area of the storey's spec contour less
    the recesses of the spec's openings at that height (width x depth; npm_min at the full depth, mid at half)."""
    names = [lv.name for lv in spec.levels]
    elev = {lv.name: lv.elev_m for lv in spec.levels}
    mc, ec = model.corners(), etalon.corners()
    contour = {f.level: shapely.Polygon([p[:2] for p in f.contour]).area for f in spec.expanded_floors()}
    share = 1.0 if spec.profile == "npm_min" else 0.5
    recess = {f.level: [(o.sill_m, o.sill_m + o.h_m, o.w_m * (o.depth_m if o.depth_m is not None
                                                             else spec.opening_depth_default_m) * share)
                        for o in f.openings if o.kind in ("window", "door", None)] for f in spec.expanded_floors()}
    if basis == "spec" and model.mesh_index is not None and DECOR_MESH in model.mesh_names:
        mc = mc[model.mesh_index != model.mesh_names.index(DECOR_MESH)]
    per_floor, worst, unmeasured, one_sided, both_open = {}, 0.0, [], [], []
    for lo, hi in zip(names, names[1:]):
        rows = []
        for f in tol["section_fractions"]:
            z = elev[lo] + f * (elev[hi] - elev[lo])
            am = measure.section_area(mc, z)
            ae = (contour[lo] - sum(a for s0, s1, a in recess.get(lo, []) if s0 < z - elev[lo] < s1)
                  if basis == "spec" and lo in contour else measure.section_area(ec, z))
            if am is None or ae is None or ae <= 0:
                rows.append({"z": round(z, 3), "model_m2": am, "etalon_m2": ae})
                if (am is None) != (ae is None):
                    one_sided.append([lo, round(z, 3)])
                elif am is None:
                    both_open.append([lo, round(z, 3)])
                continue
            rel = abs(am - ae) / ae
            worst = max(worst, rel)
            rows.append({"z": round(z, 3), "model_m2": round(am, 3), "etalon_m2": round(ae, 3), "rel": round(rel, 4)})
        if not any("rel" in r for r in rows):
            unmeasured.append(lo)
        per_floor[lo] = rows
    ok = worst <= tol["floor_area_rel"] and not unmeasured and not one_sided
    return result("floor_areas", ok, round(worst, 4), tol["floor_area_rel"],
                  {"floors": per_floor, "no_closed_section": unmeasured, "closed_on_one_side": one_sided,
                   "open_on_both_sides": both_open, "basis": "spec-based" if basis == "spec" else "etalon"})


def check_silhouettes(model: Soup, etalon: Soup, tol: dict) -> dict:
    mc, ec = model.corners(), etalon.corners()
    ious = {v: round(measure.iou(measure.silhouette(mc, v), measure.silhouette(ec, v)), 4)
            for v in tol["silhouette_views"]}
    worst = min(ious.values())
    return result("silhouettes", worst >= tol["silhouette_iou_min"], worst, tol["silhouette_iou_min"], {"iou": ious})


GAP_NOISE_M = 1e-6   # a readback gap measured within this of the pattern range is in it


def inner_outlines_match(hole, plate, overlap, weld):
    """Every inner outline of the hole (a shaft) shrunk by the overlap is one outline, and the plate's inner
    outlines are exactly these, one to one (reviews 1-2 of PR #65: a shaft that vanishes or splits never
    hides behind a matching count)."""
    want = []
    for ring in hole.interiors:
        shrunk = shapely.Polygon(ring).buffer(-overlap, join_style="mitre", mitre_limit=1e6)
        if shrunk.geom_type != "Polygon" or shrunk.is_empty:
            return False
        want.append(shrunk.exterior)
    have = list(plate.interiors)
    if len(want) != len(have):
        return False
    used = set()
    for w_ in want:
        hit = [k for k, h in enumerate(have) if k not in used and w_.hausdorff_distance(h) <= weld]
        if len(hit) != 1:
            return False
        used.add(hit[0])
    return True


def open_loops(model: Soup, ids, counts, side_edges, skip, tol: dict, ranges: dict, structures=(), seat=False) -> list[dict]:
    """Open edges grouped into loops and classified (pattern roof-inset-plane, user rules 2026-10-10 [D038]):
    `bottom` - flat, at the model's lowest point. The joint of an inset slab (a roof in a parapet or a
    terrace) is exactly two closed loops per slab: `roof-foot` (contour A, the hole in the body: the
    foot of the upright faces around it - parapet inner faces, and walls of the floor above for a
    terrace - at a LEVEL_<name>) and `roof-plane` (contour B, the outline of a flat roof-group plate facing up,
    roof_inset_gap_m above that level, embedded into the faces around the hole: in plan B is A grown
    by one even offset within roof_inset_embed_m, so the outlines never cross). A roof without an inset
    has no loop. Anything else - a third loop, a lone A or B, a loop that is not one simple closed
    cycle - is `other`. `roof-structure` (spec v0.7, pattern roof-screen-enclosure): the bottom of a roof
    structure's walls - a flat closed loop at the top level on one of the spec's outlines; it takes no part in
    the slab joints. structures: [(outline Polygon, roof level z[, top z])]; with a top z an open ring on the
    outline there is the open top of a screen enclosure (no top plane, user 2026-10-14 [D086])."""
    tri = np.flatnonzero(~skip)
    sides = side_edges[tri]
    open_mask = counts[sides] == 1
    edge_tris = {}
    for t, k in zip(*np.nonzero(open_mask)):
        edge_tris.setdefault(int(sides[t, k]), (int(tri[t]), int(k)))
    if not edge_tris:
        return []
    welded = np.zeros((int(ids.max()) + 1, 3))
    welded[ids] = model.vertices
    tri_ids = ids[model.triangles]
    parent = {}

    def find(v):
        parent.setdefault(v, v)
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    ends = {}
    for e, (t, k) in edge_tris.items():
        va, vb = int(tri_ids[t][k]), int(tri_ids[t][(k + 1) % 3])
        ends[e] = (va, vb)
        parent[find(va)] = find(vb)
    loops = {}
    for e, (va, _) in ends.items():
        loops.setdefault(find(va), []).append(e)
    g_roof = ranges["groups"]["roof"]
    zmin = float(model.vertices[:, 2].min())
    corners = model.corners()
    out = []
    for edges in loops.values():
        verts = sorted({v for e in edges for v in ends[e]})
        degree = {}
        for e in edges:
            for v in ends[e]:
                degree[v] = degree.get(v, 0) + 1
        closed = all(d == 2 for d in degree.values())
        z = welded[verts, 2]
        flat_loop = float(z.max() - z.min()) <= tol["weld_m"]
        tris_ = [edge_tris[e][0] for e in edges]
        mids = model.material_ids[tris_]
        roof_faces = bool(np.all((mids >= g_roof["first"]) & (mids <= g_roof["last"])))
        c = corners[tris_]
        n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
        nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
        kind, level = "other", None
        gap_lo, gap_hi = tol["roof_inset_gap_m"]
        if flat_loop and abs(float(z.mean()) - zmin) <= tol["weld_m"]:
            kind = "bottom"
        elif flat_loop and closed:
            for name, lz in model.levels.items():
                dz = float(z.mean()) - lz
                # an inset gap is never welded (user 2026-10-13 [D068]): past weld_m, within the pattern's range
                if (roof_faces and np.all(nz > 0.99) and dz > tol["weld_m"]
                        and gap_lo - GAP_NOISE_M <= dz <= gap_hi + GAP_NOISE_M):
                    kind, level = "roof-plane", name
                elif np.all(np.abs(nz) < 0.01) and abs(dz) <= tol["weld_m"]:
                    kind, level = "roof-foot", name
        segs = [welded[list(ends[e]), :2] for e in edges]
        upward = bool(np.all(c_mid > float(z.mean()) + tol["weld_m"])) if (c_mid := corners[tris_][:, :, 2].mean(
            axis=1)).size else False
        if flat_loop and closed and structures and roof_faces and upward:   # walls standing on it, roof ids: a
            ring = list(polygonize(shapely.linestrings(segs)))              # shaft's open top is none (review 1)
            if len(ring) == 1 and any(abs(float(z.mean()) - st[1]) <= tol["weld_m"]
                                      and ring[0].exterior.hausdorff_distance(st[0].exterior) <= tol["weld_m"]
                                      for st in structures):
                kind, level = "roof-structure", None
        downward = bool(c_mid.size and np.all(c_mid < float(z.mean()) - tol["weld_m"]))
        if kind == "other" and flat_loop and closed and roof_faces and downward:   # an enclosure with no top
            ring = list(polygonize(shapely.linestrings(segs)))                     # (user 2026-10-14 [D086]): its top
            if len(ring) == 1 and any(len(st) > 2 and abs(float(z.mean()) - st[2]) <= tol["weld_m"]   # edge on
                                      and ring[0].exterior.hausdorff_distance(st[0].exterior) <= tol["weld_m"]
                                      for st in structures):                       # the outline at its top
                kind, level = "roof-structure-top", None
        out.append({"kind": kind, "level": level, "edges": len(edges), "z": round(float(z.mean()), 4), "_z": float(z.mean()),
                    "closed": closed, "_segs": segs, "_tris": tris_})
    shape = lambda lp: list(polygonize(shapely.linestrings(lp["_segs"])))  # noqa: E731
    lo, hi = tol["roof_inset_embed_m"]
    w = tol["weld_m"]
    for name in {lp["level"] for lp in out if lp["level"]}:
        planes = [lp for lp in out if lp["level"] == name and lp["kind"] == "roof-plane"]
        feet = [lp for lp in out if lp["level"] == name and lp["kind"] == "roof-foot"]
        # one slab = the hole A (outer foot loop, and an inner one per shaft) and the plate B (its outline,
        # and an inner one around each shaft): regions by even-odd of the loops of a level, so a shaft's
        # loops are the region's inner outlines (KPP1, user 2026-10-10 [D038]); every A region lies under exactly
        # one B region and every B region over exactly one A; B is A grown by one even overlap, outer
        # outline out and inner outlines in; a level may hold several slabs (a ledge in parts)
        rings = {id(lp): shape(lp) for lp in planes + feet}
        good_feet = [lp for lp in feet if len(rings[id(lp)]) == 1]
        good_planes = [lp for lp in planes if len(rings[id(lp)]) == 1]

        def regions(loops):
            area = shapely.Polygon()
            for lp in loops:
                area = area.symmetric_difference(rings[id(lp)][0])
            return [g for g in shapely.get_parts(area) if g.geom_type == "Polygon" and g.area > w * w]

        def owners(region, loops):
            edge = region.boundary.buffer(w)
            return [lp for lp in loops if edge.contains(rings[id(lp)][0].exterior)]

        a_regions, b_regions = regions(good_feet), regions(good_planes)
        paired = set()
        for b_ in b_regions:
            under = [a_ for a_ in a_regions if b_.buffer(-w).contains(a_)]
            if len(under) != 1 or sum(1 for g in b_regions if g.buffer(-w).contains(under[0])) != 1:
                continue
            a_ = under[0]
            embed = float(a_.boundary.distance(b_.boundary))
            # sharp corners keep their full mitre (no clipping); evenness within the weld tolerance
            grown = a_.buffer(embed, join_style="mitre", mitre_limit=1e6)
            # every inner outline of A (a shaft) survives the overlap and has its own in B (review 1 of PR #65)
            even = (grown.geom_type == "Polygon" and inner_outlines_match(a_, b_, embed, w)
                    and float(grown.exterior.hausdorff_distance(b_.exterior)) <= w)
            if even and lo - w <= embed <= hi + w:
                for pl in owners(b_, good_planes):
                    pl["embed_m"], pl["_embed"] = round(embed, 4), embed
                    paired.add(id(pl))
                paired |= {id(f) for f in owners(a_, good_feet)}
        for lp in planes + feet:
            if id(lp) not in paired:
                lp["kind"] = "other"
    if seat:
        _seat(model, out, tol["weld_m"], parts(model.triangles, ids))
    for lp in out:
        lp.pop("_segs")
        lp.pop("_tris")
    for lp in out:
        lp["allowed"] = lp["kind"] != "other"
    return out


def fan_vertices(triangles, ids, side_edges, skip) -> list[int]:
    """Non-manifold vertices (issue #57): welded vertices whose faces form more than one fan, i.e. two
    face groups meet only at that point (no shared edge through it). An open fan (a boundary vertex)
    is one fan. Triangles in `skip` are left out."""
    tri = np.flatnonzero(~skip)
    tri_ids = ids[triangles[tri]]
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    by_edge = {}
    for t, row in zip(tri, side_edges[tri]):
        for k in range(3):
            by_edge.setdefault(int(row[k]), []).append((int(t), k))
    for faces in by_edge.values():
        for (t0, k0), (t1, _) in zip(faces, faces[1:]):
            for v in (int(ids[triangles[t0][k0]]), int(ids[triangles[t0][(k0 + 1) % 3]])):
                parent[find((v, t1))] = find((v, t0))
    fans = {}
    for t, row in zip(tri, tri_ids):
        for v in row:
            fans.setdefault(int(v), set()).add(find((int(v), int(t))))
    return sorted(v for v, roots in fans.items() if len(roots) > 1)


def check_mesh(model: Soup, tol: dict, ranges: dict, slabs=None, plate=None, structures=(),
               build: str = "from_spec") -> dict:
    """Edge- and vertex-manifold (one face fan per vertex, issue #57), no n-gons, no overlapping faces, and open edges only where the pattern
    roof-inset-plane allows them (user rule 2026-10-10 [D038]): the bottom ring and, per roof, the joint of an
    inset roof plane (its outline and the foot of the faces it is inset into). Parts made only of
    open_part_groups are left out of the open-edge rule. A mesh named DECOR_MESH is facade decor of its own
    (pattern facade-decor-inset: the body is never cut; user 2026-10-13 [D146], 2a): it is left out of these checks -
    its boxes may meet and overlap - and check_decor reads it. An open loop flat on a horizontal face of the
    model at its height is closed by contact ("seated": a wall standing on a slab, user 2026-10-13 [D147]); a
    separate closed part whose top lies at a slab level over the slab's region is that slab (a slab box). These
    three rules and the open enclosure top are the from_source path's (build="from_source"); the from_spec path
    keeps the strict rules (review 1 of #106). After OBJ03 was closed as unsuccessful
    (user 2026-10-14 [D079], #117) these from_source relaxations are experimental only:
    they do not authorize skipping topology on any mesh of a new passing delivery."""
    fs = build == "from_source"
    if not fs:
        structures = [st[:2] for st in structures]
    left_out = 0
    if fs and model.mesh_index is not None and DECOR_MESH in model.mesh_names:
        keep = model.mesh_index != model.mesh_names.index(DECOR_MESH)
        left_out = int((~keep).sum())
        model = _sub_soup(model, keep)
    ids = weld(model.vertices, tol["weld_m"])
    _, counts, side_edges = edge_uses(model.triangles, ids)
    part = parts(model.triangles, ids)
    groups = np.array([_group_of(int(m), ranges) for m in model.material_ids], dtype=object)
    open_ok = {p for p in np.unique(part) if set(groups[part == p]) <= set(tol["open_part_groups"])}
    tri_open = np.array([p in open_ok for p in part], dtype=bool)
    boundary = np.zeros(len(counts), dtype=bool)
    boundary[np.unique(side_edges[~tri_open][counts[side_edges[~tri_open]] == 1])] = True
    loops = open_loops(model, ids, counts, side_edges, tri_open, tol, ranges, structures, seat=fs)
    # every slab is inset (user rule 2026-10-10 [D038]). With the spec's slabs known (a list): a slab joint at a
    # level the spec implies no slab at is not allowed, each slab level needs a joint, and no up-facing
    # face of the model may lie flat at a slab level - that is a solid slab beside an inset one
    # (Codex review 1 of PR #63). slabs=None: the spec is unknown, joints are only allowed.
    not_inset, solid = [], {}
    if slabs is not None:
        for lp in loops:
            if lp["kind"] in ("roof-foot", "roof-plane") and lp["level"] not in slabs:
                lp["kind"], lp["allowed"] = "other", False
        inset = {lp["level"] for lp in loops if lp["kind"] == "roof-plane" and lp["allowed"]}
        c = model.corners()
        n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
        up = n[:, 2] > 0.99 * np.maximum(np.linalg.norm(n, axis=1), 1e-12)
        boxes = _slab_boxes(model, part, counts, side_edges) if fs else np.zeros(len(part), dtype=bool)
        boxed = set()
        for name in slabs:                             # with no inset joint at a level, a separate closed part
            lz, region = model.levels.get(name), slabs[name] if isinstance(slabs, dict) else None   # topped at it
            if lz is None or name in inset:            # is that slab; beside a joint it stays a solid slab
                continue                               # (review 2 of PR #63)
            top = boxes & up & (np.abs(c[:, :, 2] - lz).max(axis=1) <= tol["weld_m"])
            cover = shapely.union_all([shapely.Polygon(t[:, :2]) for t in c[top] if shapely.Polygon(t[:, :2]).area > 0]
                                      or [shapely.Polygon()])
            if top.any() and (region is None or cover.intersection(region).area >= 0.9 * region.area):
                boxed.add(name)
        inset |= boxed
        mid = c.mean(axis=1)
        for name in slabs:
            lz = model.levels.get(name)
            mine = up & ~boxes if name in boxed else up       # a slab box's own top is no solid slab
            flat = mine & (np.abs(c[:, :, 2] - lz).max(axis=1) <= tol["weld_m"]) if lz is not None else up & False
            region = slabs[name] if isinstance(slabs, dict) else None
            if region is None:
                area = float(np.linalg.norm(n[flat], axis=1).sum() / 2)
            else:                                      # only the part inside the slab's own region counts (a cap
                inner = region.buffer(-tol["weld_m"])  # of a lower terrace may lie there), whatever the
                area = sum(shapely.Polygon(t[:, :2]).intersection(inner).area   # triangulation (review 3 of PR #63)
                           for t in c[flat] if shapely.Polygon(t[:, :2]).area > 0)
            if area > tol["weld_m"] ** 2:
                solid[name] = round(area, 4)
        not_inset = [name for name in slabs if name not in inset or name in solid]
    # the plates match the building's plate_gap_m / plate_overlap_m (spec, user 2026-10-10 [D039]) within plate_tol_m
    plate_off = []
    if plate is not None:
        gap_s, overlap_s = plate
        for lp in loops:
            if lp["kind"] == "roof-plane" and lp["allowed"]:   # raw values, rounded only in the report
                gap = lp["_z"] - model.levels[lp["level"]]       # (review 1 of PR #64)
                lp["gap_m"] = round(gap, 4)
                limit = tol["plate_tol_m"] + 1e-9               # the limit itself passes (review 2 of PR #64)
                if abs(gap - gap_s) > limit or abs(lp["_embed"] - overlap_s) > limit:
                    plate_off.append({"level": lp["level"], "gap_m": round(gap, 4), "overlap_m": lp["embed_m"]})
    bad_loops = [lp for lp in loops if not lp["allowed"]]
    for lp in loops:
        lp.pop("_z", None)
        lp.pop("_embed", None)
    non_manifold = int((counts > 2).sum())
    fan_v = fan_vertices(model.triangles, ids, side_edges, tri_open)
    boundary_n = int(boundary.sum())
    corners = model.corners()
    faces = [{"object": "model", "index": i, "points": c.tolist()} for i, c in enumerate(corners)]   # decor left out
    # an overlap is a crossing deeper than the weld (user 2026-10-14 [D148]): two faces within weld_m are one weld; an
    # inset 5 mm off a face (plate_gap_m) is no overlap
    overlaps, unmeasurable, unmeasurable_faces = [], [], []
    for pair in near_parallel_overlaps(faces, tol["weld_m"]):
        if "face" in pair:
            unmeasurable_faces.append(pair)
        else:
            (unmeasurable if "measurement_error" in pair else overlaps).append(pair)
    if model.polygon_sizes is None:
        ngons, ngon_measured = None, False
    else:
        ngons, ngon_measured = int((model.polygon_sizes > 4).sum()), True
    details = {"non_manifold_edges": non_manifold, "non_manifold_vertices": len(fan_v),
               "non_manifold_vertex_points": [[round(float(c), 4) for c in model.vertices[ids == v][0]] for v in fan_v[:20]],
               "boundary_edges": boundary_n, "open_loops": loops, "slabs": None if slabs is None else list(slabs), "slabs_not_inset": not_inset,
               "solid_slab_m2": solid, "plates_off_spec": plate_off,
               "open_parts_allowed": len(open_ok), "ngons": ngons, "collision_meshes_left_out": model.collisions,
               "triangles_in_polygons": None if model.polygon_sizes is None else int((model.polygon_sizes == 3).sum()),
               "overlap_pairs": len(overlaps), "overlaps": overlaps[:20], "decor_triangles_left_out": left_out}
    # Raw geometry diagnostic only. Short edges may collapse during a UCX weld.
    if len(model.triangles):
        from .ucx_seams import sliver_report, EDGE_MIN_M, HEIGHT_MIN_M
        details["triangle_quality"] = {
            **sliver_report(model.vertices, model.triangles, weld_first=False),
            "edge_min_m": EDGE_MIN_M, "height_min_m": HEIGHT_MIN_M, "diagnostic_only": True,
        }
    if unmeasurable:
        details.update(unmeasurable_overlap_pairs=len(unmeasurable), unmeasurable_overlaps=unmeasurable[:20])
    if unmeasurable_faces:
        details.update(unmeasurable_overlap_faces=len(unmeasurable_faces), unmeasurable_faces=unmeasurable_faces)
    ok = (non_manifold <= tol["non_manifold_edges_max"] and not fan_v and not bad_loops and not not_inset
          and not plate_off and not unmeasurable and not unmeasurable_faces
          and len(overlaps) <= tol["overlap_pairs_max"] and (ngons or 0) <= tol["ngons_max"])
    if not ngon_measured and ok:
        return result("mesh", False, None, None, {**details, "why": "dump has no polygon_sizes matching its triangles"},
                      measured=False)
    return result("mesh", ok, {"non_manifold": non_manifold, "non_manifold_vertices": len(fan_v), "boundary": boundary_n,
                               "open_loops_not_allowed": len(bad_loops), "slabs_not_inset": len(not_inset),
                               "overlaps": len(overlaps), "ngons": ngons},
                  None, details)


DECOR_MESH = "decor"


def _sub_soup(model: Soup, keep) -> Soup:
    """The soup of the kept triangles (vertices unchanged)."""
    return Soup(model.vertices, model.triangles[keep], model.material_ids[keep],
                None if model.polygon_sizes is None else _sizes_of(model, keep), model.levels, model.collisions,
                model.mesh_names, model.mesh_index[keep])


def _sizes_of(model: Soup, keep):
    """Polygon sizes of the kept triangles; a polygon is kept whole or not at all."""
    out, k = [], 0
    for n in model.polygon_sizes:
        span = keep[k:k + int(n) - 2]
        if span.all():
            out.append(int(n))
        elif span.any():
            return None
        k += int(n) - 2
    return np.asarray(out, dtype=int)


def _seat(model: Soup, loops, w, part):
    """Mark open loops of no other kind that lie flat on a horizontal face of another part of the model at their
    height as seated (a loop's own part is no support: a lone open plate is not seated on itself, review 1 of #106)."""
    c = model.corners()
    n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    flat = np.abs(n[:, 2]) > 0.99 * np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    zc = c[:, :, 2].mean(axis=1)
    for lp in loops:
        if lp["kind"] != "other" or not lp["_segs"]:
            continue
        at = flat & (np.abs(zc - lp["_z"]) <= w) & ~np.isin(part, np.unique(part[lp["_tris"]]))
        if not at.any():
            continue
        faces = shapely.union_all([shapely.Polygon(t[:, :2]) for t in c[at] if shapely.Polygon(t[:, :2]).area > 0]
                                  or [shapely.Polygon()]).buffer(w)
        if all(faces.covers(shapely.Point(*((s[0] + s[1]) / 2))) for s in lp["_segs"]):
            lp["kind"] = "seated"


def _slab_boxes(model: Soup, part, counts, side_edges):
    """Triangles of separate closed parts (no open edge) other than the largest part: slab boxes, decks."""
    if len(part) == 0:
        return np.zeros(0, dtype=bool)
    ids, sizes = np.unique(part, return_counts=True)
    largest = ids[sizes.argmax()]
    closed = {p for p in ids if p != largest and (counts[side_edges[part == p]] == 2).all()}
    return np.array([p in closed for p in part], dtype=bool)


def check_budget(model: Soup, tol: dict) -> dict:
    n = int(len(model.triangles))
    return result("triangle_budget", n <= tol["triangles_max"], n, tol["triangles_max"])


# Working-mesh face IDs at or above this value are UDIM tile numbers. The team script
# UDIM-MultiSub_Universal(max22-26).ms writes 1001+floor(U)+10*floor(V) into the face
# material ID. The reading scheme stays 1-35; export still renumbers tiles 1001-1100 [D030].
UDIM_AS_MATERIAL_ID = 1001


def _working_material_ids(model: Soup):
    """Integral per-triangle IDs, or (None, reason) when the input cannot be judged.

    Empty, partial, non-integral and non-finite input fails closed. A float never counts
    as an ID, including a whole number, so truncation cannot turn 5.5 into facade 5."""
    raw = getattr(model, "material_ids", None)
    tris = getattr(model, "triangles", None)
    if raw is None or tris is None:
        return None, "unsupported"
    try:
        ids = np.asarray(raw)
        n = len(np.asarray(tris))
    except (TypeError, ValueError):
        return None, "unsupported"
    if getattr(ids, "ndim", None) != 1:
        return None, "unsupported"
    if n == 0 or ids.size == 0:
        return None, "empty"
    if ids.shape[0] != n:
        return None, "partial"
    if ids.dtype == np.bool_ or ids.dtype.kind not in "iuf":
        return None, "unsupported"
    if ids.dtype.kind == "f":
        return None, "non-finite" if not np.isfinite(ids).all() else "unsupported"
    if ids.dtype.kind == "u" and int(ids.max()) > np.iinfo(np.int64).max:
        return None, "unsupported"
    return ids.astype(np.int64, copy=False), None


def check_material_ids(model: Soup, tol: dict, ranges: dict) -> dict:
    """Reading-scheme IDs on the working mesh (standards/material_id_ranges.yaml) [D030].

    A face whose material ID is >= 1001 fails: that number is a UDIM tile, not a group ID.
    Empty, partial, unsupported and non-finite IDs fail; they are never a pass or not_measured.
    """
    limit = tol["unassigned_ids_max"]
    ids, problem = _working_material_ids(model)
    if problem is not None:
        return result("material_ids", False, {"out_of_range": [], "unassigned_triangles": 0}, limit,
                      {"groups": {}, "udim_as_material_id": [], "reason": problem})
    used = {}
    for mid in np.unique(ids):
        used.setdefault(_group_of(int(mid), ranges) or "out_of_range", []).append(int(mid))
    unassigned = int((ids == ranges["unassigned"]).sum())
    out = used.get("out_of_range", [])
    # >= 1001 fails even if a group range were later extended over the UDIM numbers.
    udim = [int(mid) for mid in np.unique(ids) if int(mid) >= UDIM_AS_MATERIAL_ID]
    ok = not out and not udim and unassigned <= limit
    return result("material_ids", ok, {"out_of_range": out, "unassigned_triangles": unassigned},
                  limit, {"groups": used, "udim_as_material_id": udim})


def _wall(contour, i):
    pts = np.asarray([p[:2] for p in contour], dtype=float)
    a, b = pts[i], pts[(i + 1) % len(pts)]
    u = (b - a) / np.linalg.norm(b - a)
    x, y = pts[:, 0], pts[:, 1]
    ccw = float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y)) > 0  # spec contours are CCW; never assume
    n = np.array([u[1], -u[0]])
    return a, u, n if ccw else -n


def opening_planes(spec: Spec, kinds) -> list[dict]:
    """Every spec opening the check expects a plane in, with its rectangle in wall coordinates."""
    elev = {lv.name: lv.elev_m for lv in spec.levels}
    rows = []
    for floor in spec.expanded_floors():
        for k, o in enumerate(floor.openings):
            if o.kind not in kinds:
                continue
            rows.append({"level": floor.level, "index": k, "opening": o, "contour": floor.contour,
                         "z0": elev[floor.level] + o.sill_m,
                         "depth": spec.opening_depth_default_m if o.depth_m is None else o.depth_m,
                         "seat": (spec.opening_depth_default_m if o.depth_m is None else o.depth_m) * SEAT_SHARE[spec.profile]})
    return rows


def check_opening_planes(model: Soup, spec: Spec, tol: dict, ranges: dict) -> dict:
    """In every spec opening a plane facing out of the wall, at the profile's seat (C24: npm_min the full
    opening depth, mid half of it) within opening_plane_offset_m, of group `opening`, covering it."""
    g = ranges["groups"]["opening"]
    corners = model.corners()
    in_group = (model.material_ids >= g["first"]) & (model.material_ids <= g["last"])
    n3 = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    norm = np.linalg.norm(n3, axis=1)
    off = tol["opening_plane_offset_m"]
    rows, worst = [], 1.0
    for row in opening_planes(spec, tol["opening_plane_kinds"]):
        o, z0 = row["opening"], row["z0"]
        a, u, n = _wall(row["contour"], o.wall)
        s0, s1, z1 = o.x_m, o.x_m + o.w_m, z0 + o.h_m
        rel = corners[:, :, :2] - a
        s, t, z = rel @ u, rel @ n, corners[:, :, 2]
        facing = (n3[:, :2] @ n) / np.where(norm > 0, norm, 1) > 0.99   # the plane faces out of the wall
        inside = ((s.min(1) >= s0 - off) & (s.max(1) <= s1 + off) & (z.min(1) >= z0 - off) & (z.max(1) <= z1 + off)
                  & (t.max(1) <= -row["seat"] + off) & (t.min(1) >= -row["seat"] - off))   # at the profile's seat (C24)
        hit = in_group & facing & inside
        rect = shapely.box(s0, z0, s1, z1)
        cover = 0.0
        ids = sorted({int(m) for m in model.material_ids[hit]})
        if hit.any():
            flat = np.stack([s[hit], z[hit]], axis=2)
            area = shapely.union_all(shapely.polygons(flat), grid_size=1e-4)
            cover = float(shapely.intersection(area, rect).area / rect.area)
        wrong_id = o.material_id is not None and ids not in ([], [o.material_id])
        worst = min(worst, 0.0 if wrong_id else cover)
        rows.append({"level": row["level"], "opening": row["index"], "wall": o.wall, "kind": o.kind,
                     "cover": round(cover, 4), "material_ids": ids, "expected_id": o.material_id})
    ok = bool(rows) and worst >= tol["opening_plane_cover_min"]
    return result("opening_planes", ok, round(worst, 4) if rows else None, tol["opening_plane_cover_min"],
                  {"openings": rows}, measured=bool(rows))


def slabs(spec: Spec) -> dict:
    """Slabs that must be inset (user rule 2026-10-10 [D038]), level name -> plan region: the roof inside the top
    floor's contour when it has a parapet, every terrace on its ledge (the floor below minus its own floor)."""
    floors = spec.expanded_floors()
    contour = {f.level: shapely.Polygon(f.contour) for f in floors}
    names = [lv.name for lv in spec.levels]
    out = {}
    if spec.roof and spec.roof.parapet_h_m > 0 and floors:
        out[names[-1]] = contour[floors[-1].level]
    for t in spec.terraces:
        k = names.index(t.level)
        if names[k - 1] in contour and t.level in contour:
            out[t.level] = contour[names[k - 1]].difference(contour[t.level])
    return out


FACE_M = 0.001        # a body vertex on the wall face within this; one line of the body within this


def _plan(t3):
    """A part's own geometry in the plan: its non-vertical faces as polygons, its vertical faces as segments.
    Nothing is filled: a hole, a recess or a missing cap adds no area (reviews 1-4 of #78)."""
    xy = t3[..., :2]
    e1, e2 = xy[:, 1] - xy[:, 0], xy[:, 2] - xy[:, 0]
    flat = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) > 1e-12
    out = [shapely.Polygon(q) for q in xy[flat]]
    for q in xy[~flat]:                              # a vertical face is a segment: its two farthest corners
        a, b = max(((0, 1), (1, 2), (2, 0)), key=lambda ij: float(np.linalg.norm(q[ij[0]] - q[ij[1]])))
        if np.linalg.norm(q[a] - q[b]) > 1e-12:
            out.append(shapely.LineString(q[[a, b]]))
    return shapely.union_all(out)


def _pieces_outside(plan, body, weld_m) -> int:
    """Connected pieces of a part's own geometry outside the body: closer than the weld distance is one piece,
    a bit smaller than it is a weld, not a piece (no threshold of its own; review 2 of #78)."""
    out = plan.difference(body)
    if out.is_empty:
        return 0
    bits = [g for g in getattr(out, "geoms", [out]) if not g.is_empty]
    group = list(range(len(bits)))                   # grouped by their real distance, not a faceted buffer

    def root(i):                                     # (review 5 of #78)
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i
    for i, j in zip(*shapely.STRtree(bits).query(bits, predicate="dwithin", distance=weld_m)):
        group[root(int(i))] = root(int(j))
    bounds = {}
    for i, g in enumerate(bits):
        x0, y0, x1, y1 = g.bounds
        b = bounds.get(root(i), (x0, y0, x1, y1))
        bounds[root(i)] = (min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1))
    return sum(max(x1 - x0, y1 - y0) > weld_m for x0, y0, x1, y1 in bounds.values())


def _matches(e, d, dt, elev, contours):
    """A model element read back (d) is the spec element (e) within dt: same kind, same wall line (whatever
    storey it is filed under), same absolute height, extent and projection."""
    if e.kind != d["kind"]:
        return False
    ez0, dz0 = elev[e.level] + e.z_m, elev[d["level"]] + d["z_m"]
    if abs(ez0 - dz0) > dt or abs(e.h_m - d["h_m"]) > dt:
        return False
    if e.kind == "column":
        return all(abs(x - y) <= dt for x, y in zip(e.footprint, d["footprint"]))
    ea, eu, en = _wall(contours[e.level], e.wall)
    da, du, dn = _wall(contours[d["level"]], d["wall"])
    if eu @ du < 1 - 1e-6 or abs(float((da - ea) @ en)) > dt:
        return False
    dx = float((da - ea) @ eu) + d["x_m"]
    return all(abs(x - y) <= dt for x, y in ((e.x_m, dx), (e.w_m, d["w_m"]), (e.projection_m, d["projection_m"])))


def check_decor(model: Soup, spec: Spec, tol: dict, ranges: dict) -> dict:
    """Facade decor (pattern facade-decor-inset, spec v0.5). The model's decor is read back as the extractor
    reads a source (dt_ai.spec.decor: boxes, merged pieces, run-ins, corner arms; reviews of PR #75) and
    matched one to one with the spec within decor_tol_m: every geometry element built, with ids of the
    attachment group (its own id when the spec gives one); nothing built over a texture element; nothing the
    spec does not list; no decor the extractor cannot read. Built elements keep plate_gap_m off every opening
    of their wall line, do not cut the body (no body vertex on their outline that is not on a line the body
    has anyway), meet another element only by a run-in of at most decor_inset_m + decor_tol_m and never with
    a face in the plane of the other's face. No decor in the spec: nothing to check (pass)."""
    if not spec.decor:
        return result("decor", True, 0, 0, {"elements": []})
    from dt_ai.spec import decor as reader                 # one reading for the extractor and the checker
    dt, weld_m = tol["decor_tol_m"], tol["weld_m"]
    # decor ids by the element's material (user 2026-10-12 [D055]): metal 16-20, plaster / stone / tile 26-30; the
    # finish behind an id is the object's materials table's (ADR 0001), so the check is the group, one per element
    groups = [ranges["groups"][g] for g in ("metal", "attachment")]
    attachment = frozenset(i for g in groups for i in range(g["first"], g["last"] + 1))
    names = [lv.name for lv in spec.levels]
    elev = {lv.name: lv.elev_m for lv in spec.levels}
    contours = {f.level: f.contour for f in spec.expanded_floors()}
    storeys = [contours[n] for n in names[:-1]]
    polys = [shapely.Polygon(c) for c in storeys]
    tri_part = parts(model.triangles, weld(model.vertices, weld_m))
    area = np.linalg.norm(np.cross(*(model.corners()[:, k] - model.corners()[:, 0] for k in (1, 2))), axis=1) / 2
    labels = np.unique(tri_part)
    body = labels[np.argmax([area[tri_part == p].sum() for p in labels])]
    others = [np.flatnonzero(tri_part == p) for p in labels if p != body]
    levels = [{"name": lv.name, "elev_m": lv.elev_m} for lv in spec.levels]
    got, asked, _, owned = reader.extract(model.vertices, model.triangles, model.material_ids, others, levels, storeys,
                                          polys, spec.plate_gap_m, attachment, with_parts=True)
    rows = [{"index": k, "kind": e.kind, "level": e.level, "texture": e.texture, "problems": []}
            for k, e in enumerate(spec.decor)]
    used = set()
    for row, e in zip(rows, spec.decor):
        if e.texture:
            continue
        k = next((k for k, d in enumerate(got) if k not in used and not d.get("texture") and _matches(e, d, dt, elev, contours)), None)
        if k is None:
            row["problems"].append("not built")
            continue
        used.add(k)
        row["read"], row["k"] = got[k], k
        ids = sorted({int(m) for m in model.material_ids[owned[k]]})
        row["material_ids"] = ids
        one_group = len({next((g["first"] for g in groups if g["first"] <= i <= g["last"]), None) for i in ids}) == 1
        if not set(ids) <= attachment or not one_group or (e.material_id is not None and ids != [e.material_id]):
            row["problems"].append(f"ids {ids}")
    def over_texture(d):
        """The spec texture element a read-back element lies over (wall line, absolute height), or None."""
        if d.get("wall") is None:
            return None
        da, du, dn = _wall(contours[d["level"]], d["wall"])
        dz0 = elev[d["level"]] + d["z_m"]
        for row, e in zip(rows, spec.decor):
            if not e.texture:
                continue
            ea, eu, en = _wall(contours[e.level], e.wall)
            if eu @ du < 1 - 1e-6 or abs(float((da - ea) @ en)) > dt:
                continue
            dx = float((da - ea) @ eu) + d["x_m"]
            ez0 = elev[e.level] + e.z_m
            if (min(e.x_m + e.w_m, dx + d["w_m"]) > max(e.x_m, dx) + FACE_M
                    and min(ez0 + e.h_m, dz0 + d["h_m"]) > max(ez0, dz0) + FACE_M):
                return row
        return None

    for k, d in enumerate(got):                          # read back but not in the spec (or over a texture element);
        if k in used:                                    # a read-back element is built geometry whatever its
            continue                                     # projection (review 3 of PR #75)
        over = over_texture(d)
        if over is not None:
            over["problems"].append("texture built as geometry")
        else:
            rows.append({"index": None, "kind": d["kind"], "level": d["level"],
                         "problems": [f"decor the spec does not list ({d['kind']} at {d['level']} z {d['z_m']})"]})
    for q in asked:                                      # over 0.8 m is an attachment candidate, no decor (EG2,
        if q["kind"] == "decor-deep":                    # user 2026-10-12 [D057])
            continue
        rows.append({"index": None, "kind": q["kind"], "level": q["levels"][0],
                     "problems": [f"decor the extractor cannot read ({q['kind']}, {q['count']} piece(s))"]})
    openings = opening_planes(spec, ("window", "door", None))
    decor_owned = np.zeros(len(model.triangles), bool)
    for o in owned:
        decor_owned[o] = True
    bv = np.unique(model.triangles[~decor_owned])        # everything but the decor read back
    # a box on one wall set into the body deeper than decor is (reader.EMBED_MAX_M) is decor-like geometry the
    # spec does not list, read or not (review 3 of PR #75); attachments - a coping ring round the roof, ladder
    # rungs, anything deeper than 0.8 m - are no decor (K01, PR #76)
    stray = 0
    for part in others:
        free = part[~decor_owned[part]]
        if not len(free):
            continue
        t3 = model.corners()[free]
        p = model.vertices[np.unique(model.triangles[free])]
        z0 = float(p[:, 2].min())
        z1 = float(p[:, 2].max())
        storey = reader._storey(levels, z0)
        bands = [i for i in range(len(storeys))          # every storey it stands in by more than a weld
                 if min(z1, levels[i + 1]["elev_m"]) - max(z0, levels[i]["elev_m"]) > weld_m] or [storey]
        plan = _plan(t3)                                 # its own geometry, not its bounding rectangle (#78)
        for a, u, n, length in reader._walls(storeys[storey]):
            s, dd = (p[:, :2] - a) @ u, (p[:, :2] - a) @ n
            # set into the body deeper than decor is, and not through it: in every storey it stands in, the
            # part of its plan outside the body is one piece (in front of the wall, past a corner or into a
            # concave one); a box through the building (a coping ring round the roof) comes out on the far side
            # too and is an attachment (user 2026-10-12 [D142]: against the body between storey contours, no new number)
            if (dd.min() < -reader.EMBED_MAX_M and 0 < dd.max() <= reader.ATTACHMENT_FROM_M
                    and s.max() > FACE_M and s.min() < length - FACE_M
                    and all(_pieces_outside(plan, polys[i], weld_m) == 1 for i in bands)
                    and reader._is_box(t3, u, n, float(a @ n), spec.plate_gap_m) is not None):
                stray += len(free)
                break
    if stray:
        rows.append({"index": None, "kind": "unspecified", "level": None,
                     "problems": [f"{stray} triangles set into the body and standing out of it that no spec decor lists"]})
    for row, e in zip(rows, spec.decor):
        if e.kind == "column" or "read" not in row:
            continue
        a, u, n = _wall(contours[e.level], e.wall)
        d = row["read"]
        z0 = elev[d["level"]] + d["z_m"]
        da, _, _ = _wall(contours[d["level"]], d["wall"])
        x0 = float((da - a) @ u) + d["x_m"]                # in the spec wall's frame
        rect = shapely.box(x0, z0, x0 + d["w_m"], z0 + d["h_m"])
        for r in openings:                               # openings on its wall line, any floor
            oa, ou, _ = _wall(r["contour"], r["opening"].wall)
            if ou @ u < 1 - 1e-6 or abs(float((oa - a) @ n)) > dt:
                continue
            os0 = float((oa - a) @ u) + r["opening"].x_m
            gap = rect.distance(shapely.box(os0, r["z0"], os0 + r["opening"].w_m, r["z0"] + r["opening"].h_m))
            row["opening_gap_m"] = min(row.get("opening_gap_m", gap), round(gap, 4))
            if gap < spec.plate_gap_m - 1e-4:
                row["problems"].append(f"{gap:.4f} m from an opening")
        # the body is not cut: a body vertex on its outline only on a line the body has anyway
        p = model.vertices[bv]
        s, dd, z = (p[:, :2] - a) @ u, (p[:, :2] - a) @ n, p[:, 2]
        ms0, ms1, mz0, mz1 = x0, x0 + d["w_m"], z0, z0 + d["h_m"]
        face = np.abs(dd) <= FACE_M
        under = face & (s >= ms0 - FACE_M) & (s <= ms1 + FACE_M) & (z >= mz0 - FACE_M) & (z <= mz1 + FACE_M)
        cut = 0
        wall_pts = np.asarray([q[:2] for q in contours[e.level]], float)
        wall_len = float(np.linalg.norm(wall_pts[(e.wall + 1) % len(wall_pts)] - wall_pts[e.wall]))
        ends = face & ((np.abs(s) <= FACE_M) | (np.abs(s - wall_len) <= FACE_M))
        for zl in (mz0, mz1):                            # horizontal outline edges: a body line runs on along this
            on = under & (np.abs(z - zl) <= FACE_M)      # wall or reaches its corners (review 3: not another wall)
            elsewhere = (np.abs(z - zl) <= FACE_M) & ((face & ~under) | ends)
            cut += int(on.sum()) if on.any() and not elsewhere.any() else 0
        for sl in (ms0, ms1):                            # vertical outline edges
            on = under & (np.abs(s - sl) <= FACE_M)
            elsewhere = face & (np.abs(s - sl) <= FACE_M) & ((z < mz0 - FACE_M) | (z > mz1 + FACE_M))
            cut += int(on.sum()) if on.any() and not elsewhere.any() else 0
        if cut:
            row["problems"].append(f"body cut: {cut} body vertices on its outline")
    # meetings: a run-in of at most decor_inset_m (+ decor_tol_m), no face in the plane of another's face
    built = [(row, owned[row["k"]]) for row in rows if "read" in row]
    for i, (ra, ta) in enumerate(built):
        for rb, tb in built[i + 1:]:
            ca, cb = model.vertices[np.unique(model.triangles[ta])], model.vertices[np.unique(model.triangles[tb])]
            za, zb = (ca[:, 2].min(), ca[:, 2].max()), (cb[:, 2].min(), cb[:, 2].max())
            zov = min(za[1], zb[1]) - max(za[0], zb[0])
            fa, fb = shapely.MultiPoint(ca[:, :2]).convex_hull, shapely.MultiPoint(cb[:, :2]).convex_hull
            meet = fa.intersection(fb)
            if zov < -FACE_M or fa.distance(fb) > FACE_M:
                continue
            if meet.area > FACE_M * FACE_M and zov > FACE_M:
                box = meet.minimum_rotated_rectangle
                side = min(np.linalg.norm(np.diff(np.asarray(box.exterior.coords)[:3], axis=0), axis=1)) \
                    if box.geom_type == "Polygon" else 0.0
                depth = min(float(side), float(zov))
                if depth > DECOR_INSET_M + dt:
                    ra["problems"].append(f"runs {depth:.3f} m into decor element {rb['index']} (over decor_inset_m)")
            elif ra["kind"] != "column" and rb["kind"] != "column" and spec.decor[ra["index"]].wall == \
                    spec.decor[rb["index"]].wall and spec.decor[ra["index"]].level == spec.decor[rb["index"]].level:
                ra["problems"].append(f"butt joint with decor element {rb['index']}: a face in the plane of its face")
    bad = sum(bool(r["problems"]) for r in rows)
    return result("decor", bad == 0, bad, 0, {"elements": [{k: v for k, v in r.items() if k != "k"} for r in rows]})


# rays level or down (never up: a from_spec body is open at the bottom). 16 azimuths at 0/30/60 deg, plus
# one near-vertical ray at 89 deg -> 49. Grid is rays per side of the projected window.
ORIENTATION_GRID = 32
_ORI_AZ = np.deg2rad(np.arange(16) * 22.5)
_ORI_EL = np.deg2rad(np.array([0.0, 30.0, 60.0]))
_ORI_AZS = np.append(np.tile(_ORI_AZ, len(_ORI_EL)), 0.0)
_ORI_ELS = np.append(np.repeat(_ORI_EL, len(_ORI_AZ)), np.deg2rad(89.0))
ORIENTATION_DIRECTIONS = np.stack((
    np.cos(_ORI_ELS) * np.cos(_ORI_AZS), np.cos(_ORI_ELS) * np.sin(_ORI_AZS), -np.sin(_ORI_ELS)), axis=1)
_ORI_EDGE = 1e-6
_ORI_BARY = -1e-9
_ORI_BINS = 64
# depths within this (metres along the ray) are one hit; float noise on a shared edge is ~1e-14
_ORI_DEPTH = 1e-8


def _orientation_groups(model: Soup):
    """Render-mesh names and the mesh index of every triangle. No mesh_index: one mesh named model."""
    if model.mesh_index is None or len(model.mesh_names) == 0:
        return ("model",), np.zeros(len(model.triangles), dtype=np.int64)
    return tuple(model.mesh_names), np.asarray(model.mesh_index, dtype=np.int64)


def winding_bad_edges(model: Soup, weld_m: float) -> np.ndarray:
    """Per render mesh, shared edges whose two triangles traverse them the same way.

    Vertices are welded per mesh (meshes never join). A triangle whose welded corners repeat is dropped.
    An edge used by one triangle or by more than two is not judged (that is check_mesh). The count is
    the shared rule twinqa.geometry.winding.same_direction_edges (also used by mesh_audit)."""
    names, owner = _orientation_groups(model)
    out = np.zeros(len(names), dtype=int)
    for m in range(len(names)):
        tri = model.triangles[owner == m]
        if len(tri) == 0:
            continue
        uniq, inv = np.unique(tri.reshape(-1), return_inverse=True)
        welded = weld(model.vertices[uniq], weld_m)[inv].reshape(-1, 3)
        welded = welded[(welded[:, 0] != welded[:, 1]) & (welded[:, 1] != welded[:, 2])
                        & (welded[:, 2] != welded[:, 0])]
        if len(welded) == 0:
            continue
        out[m] = same_direction_edges(welded.tolist())
    return out


def _ray_basis(direction):
    """Orthonormal u, w perpendicular to a unit direction."""
    helper = np.array([0.0, 0.0, 1.0]) if abs(direction[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    along = np.cross(helper, direction)
    along /= np.linalg.norm(along)
    across = np.cross(direction, along)
    return along, across


def _proj_bins(coord, origin, extent, bins):
    """Bin ids in ``[0, bins)`` for coordinates on a window of ``extent`` starting at ``origin``."""
    x = (coord - origin) / extent * bins
    return np.clip(np.floor(x).astype(np.int64), 0, bins - 1)


# Optional experiment. Keep the Python path independent of Cargo and the wheel.
_rust_orientation = None
if os.environ.get("AGR_RUST_ORIENTATION") == "1" and not os.environ.get("FAST_ANYTHING_DISABLE"):
    try:
        import _agr_orientation as _rust_orientation
    except ImportError:
        pass


def _native_arrays(floats, indices):
    return (all(type(a) is np.ndarray and a.dtype == np.float64 and a.flags.c_contiguous
                and a.flags.aligned for a in floats)
            and all(type(a) is np.ndarray and a.dtype == np.int64 and a.flags.c_contiguous
                    and a.flags.aligned for a in indices))


def _enumerate_bins(lo, hi, s, t, origin_s, extent_s, bins, grow_s, grow_t, occupied):
    """Projected triangle row spans, conservatively padded for the legacy narrow phase.

    Return (row, first column, last column, triangle), not every cell of a bbox.
    The caller bounds the number of rows before calling. Horizontal edges and
    vertices in a strip contribute too; padding retains tolerance/roundoff hits.
    """
    if _rust_orientation is not None and _native_arrays((s, t, grow_s, grow_t), (lo, hi, occupied)):
        return _rust_orientation.enumerate_bins(lo, hi, s, t, origin_s, extent_s, bins, grow_s, grow_t, occupied)
    # lo and hi index the occupied rows only. Restore original bin coordinates
    # before clipping so padding, strip boundaries and triangle order stay exact.
    counts = hi - lo + 1
    chosen = np.repeat(np.arange(len(s)), counts)
    start = np.cumsum(counts) - counts
    row = occupied[lo[chosen] + np.arange(len(chosen)) - start[chosen]]
    left = origin_s + row / bins * extent_s - grow_s[chosen]
    right = origin_s + (row + 1) / bins * extent_s + grow_s[chosen]
    low = np.full(len(row), np.inf)
    high = np.full(len(row), -np.inf)
    for i in range(3):
        j = (i + 1) % 3
        x, y = s[chosen, i], t[chosen, i]
        dx, dy = s[chosen, j] - x, t[chosen, j] - y
        vertex = (x >= left) & (x <= right)
        low = np.minimum(low, np.where(vertex, y, np.inf))
        high = np.maximum(high, np.where(vertex, y, -np.inf))
        for edge in (left, right):
            f = np.divide(edge - x, dx, out=np.zeros_like(x), where=dx != 0)
            cross = (dx != 0) & (f >= 0) & (f <= 1)
            value = y + f * dy
            low = np.minimum(low, np.where(cross, value, np.inf))
            high = np.maximum(high, np.where(cross, value, -np.inf))
    return row, low - grow_t[chosen], high + grow_t[chosen], chosen


def _enumerate_cells(lo_s, hi_s, lo_t, hi_t):
    """Every integer cell of an inclusive s/t range. Full-cell enumeration for upward crossings.

    ``_enumerate_bins`` stays the orientation narrow phase (row spans). This helper is separate
    so horizontal rays still visit every cell of a triangle's bin box.
    """
    counts = ((hi_s - lo_s + 1) * (hi_t - lo_t + 1)).astype(np.int64)
    total = int(counts.sum())
    if total == 0:
        empty = np.zeros(0, dtype=np.int64)
        return empty, empty, empty
    chosen = np.repeat(np.arange(len(counts)), counts)
    base = np.repeat(np.cumsum(counts) - counts, counts)
    local = np.arange(total) - base
    span_t = np.repeat(hi_t - lo_t + 1, counts)
    di = local // span_t
    cell_s = np.repeat(lo_s, counts) + di
    cell_t = np.repeat(lo_t, counts) + (local - di * span_t)
    return cell_s, cell_t, chosen


def _orientation_pair_hits(s, t, depth, unit_dot, ray_s, ray_t, tri_idx, ray_idx):
    """Unchanged barycentric/depth narrow phase on one bounded pair batch."""
    if _rust_orientation is not None and _native_arrays((s, t, depth, unit_dot, ray_s, ray_t), (tri_idx, ray_idx)):
        return _rust_orientation.pair_hits(s, t, depth, unit_dot, ray_s, ray_t, tri_idx, ray_idx, _ORI_BARY)
    ps = ray_s[ray_idx] - s[tri_idx, 0]
    pt = ray_t[ray_idx] - t[tri_idx, 0]
    e1s, e1t = s[tri_idx, 1] - s[tri_idx, 0], t[tri_idx, 1] - t[tri_idx, 0]
    e2s, e2t = s[tri_idx, 2] - s[tri_idx, 0], t[tri_idx, 2] - t[tri_idx, 0]
    dot00 = e1s * e1s + e1t * e1t
    dot01 = e1s * e2s + e1t * e2t
    dot11 = e2s * e2s + e2t * e2t
    dot02 = e1s * ps + e1t * pt
    dot12 = e2s * ps + e2t * pt
    den = dot00 * dot11 - dot01 * dot01
    inv = np.divide(1.0, den, out=np.zeros_like(den), where=np.abs(den) > 1e-20)
    bu = (dot11 * dot02 - dot01 * dot12) * inv
    bv = (dot00 * dot12 - dot01 * dot02) * inv
    inside = (np.abs(den) > 1e-20) & (bu >= _ORI_BARY) & (bv >= _ORI_BARY) & (bu + bv <= 1.0 - _ORI_BARY)
    if not inside.any():
        return None
    picked = tri_idx[inside]
    bw, bv_ = bu[inside], bv[inside]
    hit_depth = (1.0 - bw - bv_) * depth[picked, 0] + bw * depth[picked, 1] + bv_ * depth[picked, 2]
    hit_dot = unit_dot[picked]
    hit_ray = ray_idx[inside]
    return picked, hit_depth, hit_dot, hit_ray


# Row registrations and triangle/ray pairs have independent hard working-set bounds.
_ORI_ROWS = 65536
_ORI_PAIRS = 131072


def _first_back_hits(s, t, depth, unit_dot, ray_s, ray_t):
    """Legacy first hits, using adaptive triangle row spans as a candidate filter.

    Rays, barycentric arithmetic and rounded-depth/dot ranking are unchanged.
    Exact ties retain the first (lowest triangle index) legacy candidate. Pair
    expansion is chunked even when all rays and triangles occupy a single cell.
    Ill-conditioned triangles use the legacy bbox cells, rather than risk pruning
    floating-point barycentric hits outside the mathematical triangle.
    """
    n, nr = len(s), len(ray_s)
    empty = np.zeros(0, dtype=np.int64)
    if n == 0 or nr == 0:
        return empty, empty
    bins = int(np.clip(np.ceil(3 * np.sqrt(n + nr)), _ORI_BINS, 1024))
    s_min, s_max = s.min(1), s.max(1)
    t_min, t_max = t.min(1), t.max(1)
    lo_s = min(float(s_min.min()), float(ray_s.min()))
    hi_s = max(float(s_max.max()), float(ray_s.max()))
    lo_t = min(float(t_min.min()), float(ray_t.min()))
    hi_t = max(float(t_max.max()), float(ray_t.max()))
    pad_s = max(hi_s - lo_s, 1e-9) * 1e-9 + 1e-9
    pad_t = max(hi_t - lo_t, 1e-9) * 1e-9 + 1e-9
    origin_s, origin_t = lo_s - pad_s, lo_t - pad_t
    extent_s, extent_t = hi_s - lo_s + 2 * pad_s, hi_t - lo_t + 2 * pad_t
    # Retain the exact legacy candidate envelope as well as its stable tie order.
    gs = np.maximum(s_max - s_min, 1e-12) * 1e-8 + 1e-12
    gt = np.maximum(t_max - t_min, 1e-12) * 1e-8 + 1e-12
    cb_s = _proj_bins(s.mean(1), origin_s, extent_s, _ORI_BINS)
    cb_t = _proj_bins(t.mean(1), origin_t, extent_t, _ORI_BINS)
    old_lo_s = np.minimum(_proj_bins(s_min - gs, origin_s, extent_s, _ORI_BINS), cb_s)
    old_hi_s = np.maximum(_proj_bins(s_max + gs, origin_s, extent_s, _ORI_BINS), cb_s)
    old_lo_t = np.minimum(_proj_bins(t_min - gt, origin_t, extent_t, _ORI_BINS), cb_t)
    old_hi_t = np.maximum(_proj_bins(t_max + gt, origin_t, extent_t, _ORI_BINS), cb_t)
    old_ray_s = _proj_bins(ray_s, origin_s, extent_s, _ORI_BINS)
    old_ray_t = _proj_bins(ray_t, origin_t, extent_t, _ORI_BINS)
    e1s, e1t = s[:, 1] - s[:, 0], t[:, 1] - t[:, 0]
    e2s, e2t = s[:, 2] - s[:, 0], t[:, 2] - t[:, 0]
    d00, d01, d11 = e1s * e1s + e1t * e1t, e1s * e2s + e1t * e2t, e2s * e2s + e2t * e2t
    den = d00 * d11 - d01 * d01
    error = 256 * np.finfo(float).eps * np.divide(
        d00 * d11 + d01 * d01, np.abs(den), out=np.full(n, np.inf), where=np.abs(den) > 1e-20)
    fallback = error > 1e-3
    grow_s = np.minimum(error, 1) * extent_s + gs
    grow_t = np.minimum(error, 1) * extent_t + gt
    bs_lo = _proj_bins(s_min - grow_s, origin_s, extent_s, bins)
    bs_hi = _proj_bins(s_max + grow_s, origin_s, extent_s, bins)
    # A fallback must cover whole old cells, not just a more finely binned bbox.
    bs_lo[fallback] = (old_lo_s[fallback] * bins // _ORI_BINS)
    bs_hi[fallback] = np.minimum(bins - 1, (old_hi_s[fallback] + 1) * bins // _ORI_BINS)
    ray_bin = _proj_bins(ray_s, origin_s, extent_s, bins) * bins + _proj_bins(ray_t, origin_t, extent_t, bins)
    order = np.argsort(ray_bin)
    sorted_bin = ray_bin[order]
    occupied = np.zeros(bins, dtype=bool)
    occupied[ray_bin // bins] = True
    occupied = np.flatnonzero(occupied)
    bs_lo = np.searchsorted(occupied, bs_lo)
    bs_hi = np.searchsorted(occupied, bs_hi, side="right") - 1
    # A dense offset table pays off for long spans. Bound it by the same
    # 1024 x 1024 projection grid and retain binary search for sparse inputs.
    offsets = None
    if (bs_hi - bs_lo + 1).sum() > bins * bins:
        offsets = np.empty(bins * bins + 1, dtype=np.int64)
        offsets[0] = 0
        np.cumsum(np.bincount(ray_bin, minlength=bins * bins), out=offsets[1:])
    best_depth = np.full(nr, np.inf)
    best_dot = np.full(nr, np.inf)
    best_tri = np.full(nr, n, dtype=np.int64)
    row_end = np.cumsum(bs_hi - bs_lo + 1)
    begin = 0
    while begin < n:
        prior = int(row_end[begin - 1]) if begin else 0
        end = max(begin + 1, int(np.searchsorted(row_end, prior + _ORI_ROWS, side="right")))
        row, low, high, chosen = _enumerate_bins(
            bs_lo[begin:end], bs_hi[begin:end], s[begin:end], t[begin:end],
            origin_s, extent_s, bins, grow_s[begin:end], grow_t[begin:end], occupied)
        chosen += begin
        fb = fallback[chosen]
        low[fb] = origin_t + old_lo_t[chosen[fb]] / _ORI_BINS * extent_t
        high[fb] = origin_t + (old_hi_t[chosen[fb]] + 1) / _ORI_BINS * extent_t
        valid = low <= high
        row, chosen, low, high = row[valid], chosen[valid], low[valid], high[valid]
        left = row * bins + _proj_bins(low, origin_t, extent_t, bins)
        right = row * bins + _proj_bins(high, origin_t, extent_t, bins) + 1
        if offsets is None:
            first, last = np.searchsorted(sorted_bin, left), np.searchsorted(sorted_bin, right)
        else:
            first, last = offsets[left], offsets[right]
        counts = last - first
        valid = counts > 0
        chosen, first, counts = chosen[valid], first[valid], counts[valid]
        cumulative = np.cumsum(counts)
        total = int(cumulative[-1]) if len(cumulative) else 0
        for offset in range(0, total, _ORI_PAIRS):
            positions = np.arange(offset, min(offset + _ORI_PAIRS, total))
            span = np.searchsorted(cumulative, positions, side="right")
            base = cumulative[span] - counts[span]
            tri_idx = chosen[span]
            ray_idx = order[first[span] + positions - base]
            valid = ((old_ray_s[ray_idx] >= old_lo_s[tri_idx]) & (old_ray_s[ray_idx] <= old_hi_s[tri_idx])
                     & (old_ray_t[ray_idx] >= old_lo_t[tri_idx]) & (old_ray_t[ray_idx] <= old_hi_t[tri_idx]))
            hits = _orientation_pair_hits(s, t, depth, unit_dot, ray_s, ray_t, tri_idx[valid], ray_idx[valid])
            if hits is None:
                continue
            picked, hit_depth, hit_dot, hit_ray = hits
            rounded = np.round(hit_depth / _ORI_DEPTH)
            ranked = np.lexsort((picked, hit_dot, rounded, hit_ray))
            rr = hit_ray[ranked]
            take = np.r_[True, rr[1:] != rr[:-1]]
            k = ranked[take]
            r, d, dot, tr = hit_ray[k], rounded[k], hit_dot[k], picked[k]
            better = ((d < best_depth[r]) | ((d == best_depth[r]) & ((dot < best_dot[r])
                      | ((dot == best_dot[r]) & (tr < best_tri[r])))))
            r = r[better]
            best_depth[r], best_dot[r], best_tri[r] = d[better], dot[better], tr[better]
        begin = end
    judged = best_tri < n
    return best_tri[judged & (best_dot > 0)], best_tri[judged]


def _orientation_hits(model: Soup):
    """Per mesh: back-hit triangles, judged triangles, rays cast, non-degenerate triangles.

    Each direction casts the global ``ORIENTATION_GRID`` square about the bounding sphere and one ray
    through the projected centroid of every triangle that is not edge-on. Every ray is tested against
    every mesh, so a closer face still hides what is behind it."""
    names, owner = _orientation_groups(model)
    n_mesh = len(names)
    zeros = np.zeros(n_mesh, dtype=int)
    if len(model.triangles) == 0 or len(model.vertices) == 0:
        return zeros, zeros.copy(), 0, zeros.copy()
    corners = model.corners()
    lo, hi = model.vertices.min(axis=0), model.vertices.max(axis=0)
    centre = (lo + hi) / 2
    radius = float(np.linalg.norm(hi - lo) / 2) + 1.0
    scale = ((np.arange(ORIENTATION_GRID) + 0.5) / ORIENTATION_GRID * 2.0 - 1.0) * radius
    grid_s, grid_t = np.meshgrid(scale, scale, indexing="ij")
    grid_s, grid_t = grid_s.ravel(), grid_t.ravel()
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    length = np.linalg.norm(normals, axis=1)
    # D093 corner ends leave a 5 mm slit: a descending ray can enter there and hit
    # the back of a correctly downward-facing ground cap. At the global minimum Z,
    # a horizontal downward normal is provably outward (all geometry is above it).
    # Exempt only this supporting plane from back-hit failures, not from winding;
    # elevated caps, sloped faces and upward normals at the minimum remain judged.
    ground_caps = ((corners[:, :, 2] == lo[2]).all(axis=1)
                   & (normals[:, 0] == 0) & (normals[:, 1] == 0) & (normals[:, 2] < 0))
    nondeg = np.zeros(n_mesh, dtype=int)
    np.add.at(nondeg, owner[length > 0], 1)
    back = np.zeros(len(corners), dtype=bool)
    seen = np.zeros(len(corners), dtype=bool)
    ray_total = 0
    for direction in ORIENTATION_DIRECTIONS:
        along, across = _ray_basis(direction)
        unit_dot = (normals @ direction) / np.maximum(length, 1e-30)
        keep = np.flatnonzero((length > 0) & (np.abs(unit_dot) >= _ORI_EDGE))
        if len(keep) == 0:
            continue
        s = corners[keep] @ along
        t = corners[keep] @ across
        depth = corners[keep] @ direction
        su, sv = float(centre @ along), float(centre @ across)
        ray_s = np.concatenate((su + grid_s, s.mean(1)))
        ray_t = np.concatenate((sv + grid_t, t.mean(1)))
        ray_total += int(ray_s.size)
        back_local, win_local = _first_back_hits(s, t, depth, unit_dot[keep], ray_s, ray_t)
        if len(win_local):
            seen[keep[win_local]] = True
        if len(back_local):
            hit = keep[back_local]
            back[hit[~ground_caps[hit]]] = True
    backs = np.zeros(n_mesh, dtype=int)
    judged = np.zeros(n_mesh, dtype=int)
    if back.any():
        np.add.at(backs, owner[back], 1)
    if seen.any():
        np.add.at(judged, owner[seen], 1)
    return backs, judged, ray_total, nondeg


def outside_back_faces(model: Soup) -> np.ndarray:
    """Per render mesh, triangles a ray from outside hits first on their back side.

    Rays travel along +d (level or down; rays from below are never cast) on an ORIENTATION_GRID square about
    the bounding sphere, plus one ray through each non-edge-on triangle centroid. The first hit is the
    smallest depth; equal depth keeps the front face. It is a back hit when the triangle normal (cross of
    its edges) points the same way as the ray, except a horizontal downward cap at the global minimum Z
    (provably outward, even if seen through an open corner slit). Faces not visible from outside — the back
    of an inner niche — are not judged, because a closer face takes the ray."""
    backs, _, _, _ = _orientation_hits(model)
    return backs


def check_orientation(model: Soup, tol: dict) -> dict:
    """Winding agrees on shared edges, and every face first seen from outside faces the ray.

    value is bad winding edges plus back-hit triangles; 0 passes, and an empty model passes. A mesh whose
    triangles are all hidden (``judged_faces == 0``) is listed in ``unjudged_meshes`` and does not fail.
    Origin: experiment card t_fea03fc1 (docs/experiments/blender-bpy-automation.md on branch
    experiment/blender-bpy-automation, methods M1a/M1b). The BMesh prototype stays the native cross-check."""
    names, _ = _orientation_groups(model)
    winding = winding_bad_edges(model, tol["weld_m"])
    backs, judged, rays, nondeg = _orientation_hits(model)
    value = int(winding.sum() + backs.sum())
    meshes = [{"name": name, "winding_bad_edges": int(winding[i]), "outside_back_faces": int(backs[i]),
               "judged_faces": int(judged[i])} for i, name in enumerate(names)]
    unjudged = [name for i, name in enumerate(names) if nondeg[i] > 0 and judged[i] == 0]
    note = ("rays from below are not cast (open body bottom); faces not visible from outside are not judged; "
            "horizontal downward caps at global minimum Z are outward and exempt from back-hit failures")
    return result("orientation", value == 0, value, 0, {
        "meshes": meshes, "rays": rays, "directions": len(ORIENTATION_DIRECTIONS),
        "unjudged_meshes": unjudged, "note": note})


# |n_z| / |n| at least this close to 1: the face is horizontal. Issue #56 / #314.
HORIZONTAL_COS_TOL = 1e-6
# a hit this far (m) above the ray is a real crossing; closer is the face itself or a coplanar neighbour
_HOR_DEPTH = 1e-6
# Planarity of a boundary loop / sheet also accepts float32 storage noise: FBX keeps vertices as
# float32, so a plane at z = 6.6 m reads back with a Z spread of ~1.4e-6 m (3 float32 ulps), above
# _HOR_DEPTH. 16 ulps of the largest |z| (~1.3e-5 m at 6.6 m, ~1.9e-4 m at 100 m) stay far below
# _HOR_CAP_M and any modelled step.
_HOR_FLAT_F32_ULPS = 16


def _hor_flat_tol(z) -> np.ndarray | float:
    """Z spread (m) still treated as one plane at height(s) |z|: _HOR_DEPTH or the float32 noise."""
    scale = _HOR_FLAT_F32_ULPS * float(np.finfo(np.float32).eps)
    return np.maximum(_HOR_DEPTH, scale * np.abs(np.asarray(z, dtype=float)))
# barycentric distance to an edge at or below this is a boundary hit, not a strict interior crossing
_HOR_BOUNDARY = 1e-8
# weld for joining meshes into volumes when tol has none: the Spec default (weld_m 0 overflows the weld grid)
_HOR_WELD_M = Spec.model_fields["weld_m"].default
# a planar sheet joins an open owner only inside this coplanar band (m)
_HOR_CAP_M = 0.01
# 1.0 - 0.99 is 0.010000000000000009; 1e-12 covers that and stays under the 1e-10 gap that must not join
_HOR_CAP_ATOL = 1e-12
# XY slack for an inset plate that overlaps its hole by 0.02 m. Corners of that homothety sit
# 0.02*sqrt(2) m outside the loop. 0.03 m covers them; outside/hole/concave caps at 0.2 m stay out.
_HOR_CAP_EMBED_M = 0.03
_HOR_NOTE = (
    "closed welded components (every non-collapsed edge used twice) are judged alone; "
    "each open component is judged alone, except a planar sheet that joins its unique open owner "
    "when that owner's horizontal boundary-loop footprint covers the sheet, or the sheet overlaps "
    "the footprint by at most 0.03 m, and the sheet lies within 0.01 m of the loop plane. "
    "Touching unwelded parts never share a context. Decor is isolated; render-mesh partition is ignored. "
    "Upward-ray parity decides up versus down, except a detached pure sheet: it faces down when a closed "
    "solid sits strictly above it and covers its footprint, and faces up otherwise. Both owner sides at "
    "once is not a clean pass. A ray along a vertical boundary uses scale-adaptive off-boundary samples "
    "and is not certified when those samples disagree or none of them leaves the boundary. "
    "A collapsed or non-finite face is never a silent pass. "
    "A detached soffit faces down, away from the owner above; a ledge cap faces up, away from the wall below."
)


def _vertices_finite(model: Soup) -> bool:
    return len(model.vertices) == 0 or bool(np.isfinite(model.vertices).all())


def _upward_cross_once(tri: np.ndarray, ray: np.ndarray, tri_label: np.ndarray | None = None,
                       ray_label: np.ndarray | None = None):
    """Distinct +Z crossings of each ray, and whether any kept hit lies on a triangle boundary.

    Point-in-triangle is barycentric in XY (``_ORI_BARY``). Heights that round to the same multiple
    of ``_HOR_DEPTH`` are one crossing. Hits at or below the ray origin plus ``_HOR_DEPTH`` are dropped.
    """
    n_ray = len(ray)
    counts = np.zeros(n_ray, dtype=int)
    on_boundary = np.zeros(n_ray, dtype=bool)
    if len(tri) == 0 or n_ray == 0:
        return counts, on_boundary
    bins = _ORI_BINS
    s, t, depth = tri[:, :, 0], tri[:, :, 1], tri[:, :, 2]
    ray_s, ray_t = ray[:, 0], ray[:, 1]
    s_min, s_max = s.min(1), s.max(1)
    t_min, t_max = t.min(1), t.max(1)
    lo_s = min(float(s_min.min()), float(ray_s.min()))
    hi_s = max(float(s_max.max()), float(ray_s.max()))
    lo_t = min(float(t_min.min()), float(ray_t.min()))
    hi_t = max(float(t_max.max()), float(ray_t.max()))
    pad_s = max(hi_s - lo_s, 1e-9) * 1e-9 + 1e-9
    pad_t = max(hi_t - lo_t, 1e-9) * 1e-9 + 1e-9
    origin_s, origin_t = lo_s - pad_s, lo_t - pad_t
    extent_s, extent_t = (hi_s - lo_s) + 2.0 * pad_s, (hi_t - lo_t) + 2.0 * pad_t
    grow_s = np.maximum(s_max - s_min, 1e-12) * 1e-8 + 1e-12
    grow_t = np.maximum(t_max - t_min, 1e-12) * 1e-8 + 1e-12
    bs_lo = _proj_bins(s_min - grow_s, origin_s, extent_s, bins)
    bs_hi = _proj_bins(s_max + grow_s, origin_s, extent_s, bins)
    bt_lo = _proj_bins(t_min - grow_t, origin_t, extent_t, bins)
    bt_hi = _proj_bins(t_max + grow_t, origin_t, extent_t, bins)
    cb_s = _proj_bins(s.mean(1), origin_s, extent_s, bins)
    cb_t = _proj_bins(t.mean(1), origin_t, extent_t, bins)
    bs_lo, bs_hi = np.minimum(bs_lo, cb_s), np.maximum(bs_hi, cb_s)
    bt_lo, bt_hi = np.minimum(bt_lo, cb_t), np.maximum(bt_hi, cb_t)
    bin_s, bin_t, chosen = _enumerate_cells(bs_lo, bs_hi, bt_lo, bt_hi)
    if len(chosen) == 0:
        return counts, on_boundary
    tri_bin = bin_s * bins + bin_t
    ray_bin = _proj_bins(ray_s, origin_s, extent_s, bins) * bins + _proj_bins(ray_t, origin_t, extent_t, bins)
    order = np.argsort(ray_bin)
    uniq, start, rcount = np.unique(ray_bin[order], return_index=True, return_counts=True)
    pos = np.searchsorted(uniq, tri_bin)
    pos_c = np.minimum(pos, len(uniq) - 1)
    valid = (pos < len(uniq)) & (uniq[pos_c] == tri_bin)
    if not valid.any():
        return counts, on_boundary
    n_hit = rcount[pos[valid]]
    tri_idx = np.repeat(chosen[valid], n_hit)
    pair_base = np.repeat(np.cumsum(n_hit) - n_hit, n_hit)
    ray_idx = order[np.repeat(start[pos[valid]], n_hit) + (np.arange(int(n_hit.sum())) - pair_base)]
    ps = ray_s[ray_idx] - s[tri_idx, 0]
    pt = ray_t[ray_idx] - t[tri_idx, 0]
    e1s, e1t = s[tri_idx, 1] - s[tri_idx, 0], t[tri_idx, 1] - t[tri_idx, 0]
    e2s, e2t = s[tri_idx, 2] - s[tri_idx, 0], t[tri_idx, 2] - t[tri_idx, 0]
    dot00 = e1s * e1s + e1t * e1t
    dot01 = e1s * e2s + e1t * e2t
    dot11 = e2s * e2s + e2t * e2t
    dot02 = e1s * ps + e1t * pt
    dot12 = e2s * ps + e2t * pt
    den = dot00 * dot11 - dot01 * dot01
    inv = np.divide(1.0, den, out=np.zeros_like(den), where=np.abs(den) > 1e-20)
    bu = (dot11 * dot02 - dot01 * dot12) * inv
    bv = (dot00 * dot12 - dot01 * dot02) * inv
    inside = (np.abs(den) > 1e-20) & (bu >= _ORI_BARY) & (bv >= _ORI_BARY) & (bu + bv <= 1.0 - _ORI_BARY)
    if tri_label is not None and ray_label is not None:
        inside &= np.asarray(tri_label)[tri_idx] == np.asarray(ray_label)[ray_idx]
    if not inside.any():
        return counts, on_boundary
    bu_i, bv_i = bu[inside], bv[inside]
    bary_min = np.minimum(np.minimum(bu_i, bv_i), 1.0 - bu_i - bv_i)
    picked = tri_idx[inside]
    hit_z = (1.0 - bu_i - bv_i) * depth[picked, 0] + bu_i * depth[picked, 1] + bv_i * depth[picked, 2]
    hit_ray = ray_idx[inside]
    above = hit_z > ray[hit_ray, 2] + _HOR_DEPTH
    if not above.any():
        return counts, on_boundary
    hit_z, hit_ray, bary_min = hit_z[above], hit_ray[above], bary_min[above]
    on_boundary[hit_ray[bary_min <= _HOR_BOUNDARY]] = True
    rounded = np.round(hit_z / _HOR_DEPTH).astype(np.int64)
    order = np.lexsort((rounded, hit_ray))
    hit_ray, rounded = hit_ray[order], rounded[order]
    keep = np.empty(len(hit_ray), dtype=bool)
    keep[0] = True
    keep[1:] = (hit_ray[1:] != hit_ray[:-1]) | (rounded[1:] != rounded[:-1])
    np.add.at(counts, hit_ray[keep], 1)
    return counts, on_boundary


def _hor_shift_pairs(tri: np.ndarray, ray: np.ndarray):
    """Eight XY nudges proportional to the local extent.

    A fixed 1e-8 m step stays inside the barycentric boundary band (``_HOR_BOUNDARY``)
    once the solid grows: the barycentric move is ``step / extent``. ``extent * 1e-6``
    leaves that band, and at unit scale it remains a small step off the wall.
    """
    chunks = []
    if len(tri):
        chunks.append(np.asarray(tri, float).reshape(-1, 3)[:, :2])
    if len(ray):
        chunks.append(np.asarray(ray, float).reshape(-1, 3)[:, :2])
    extent = 1.0
    if chunks:
        xy = np.concatenate(chunks, axis=0)
        finite = xy[np.isfinite(xy).all(axis=1)]
        if len(finite):
            span = float(np.ptp(finite, axis=0).max())
            if np.isfinite(span) and span > 0:
                extent = span
    step = max(extent * 1e-6, 1e-8)
    signs = ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0),
             (1.0, 1.0), (1.0, -1.0), (-1.0, 1.0), (-1.0, -1.0))
    return tuple((step * a, step * b) for a, b in signs)


def _upward_crossings(tri: np.ndarray, ray: np.ndarray, tri_label: np.ndarray | None = None,
                      ray_label: np.ndarray | None = None) -> np.ndarray:
    """+Z crossing counts. A ray that only grazes a vertical boundary is reclassified.

    Inclusive barycentric hits plus unique heights count a ray running along a vertical wall as
    extra crossings and can invert a closed face. Rays with a boundary hit take the parity agreed
    by samples that leave the boundary. If none of them leave it, or the samples that do leave
    it disagree, the count is negative: the on-boundary raw parity is not a certificate.
    """
    counts, on_boundary = _upward_cross_once(tri, ray, tri_label, ray_label)
    if not on_boundary.any():
        return counts
    idx = np.flatnonzero(on_boundary)
    votes = []
    resolved = []
    for dx, dy in _hor_shift_pairs(tri, ray):
        shifted = np.array(ray, copy=True, dtype=float)
        shifted[idx, 0] += dx
        shifted[idx, 1] += dy
        shifted_counts, shifted_boundary = _upward_cross_once(tri, shifted, tri_label, ray_label)
        votes.append(shifted_counts[idx] % 2)
        resolved.append(~shifted_boundary[idx])
    votes = np.stack(votes)
    resolved = np.stack(resolved)
    for column, ray_i in enumerate(idx):
        taken = votes[resolved[:, column], column]
        if len(taken) == 0 or not np.all(taken == taken[0]):
            counts[ray_i] = -1
        else:
            counts[ray_i] = int(taken[0])
    return counts


def _regroup_open_part(chunk: np.ndarray, triangles: np.ndarray, vertices: np.ndarray,
                       weld_m: float) -> list[np.ndarray]:
    """Re-split one open welded component by original vertex indices.

    ``parts(local, arange)`` keeps two touching parts apart: they do not share vertex
    indices even when their coordinates fall inside ``weld_m``, and even when both parts
    sit in one render mesh. A welded edge used twice is a manifold seam (a render-mesh
    partition of one shell) and stays joined. A welded edge used three or more times is
    a non-manifold seam and does not join those index-connected components.
    """
    chunk = np.asarray(chunk, dtype=np.int64)
    if len(chunk) == 0:
        return []
    tris = np.asarray(triangles, dtype=np.int64)[chunk]
    used = np.unique(tris.reshape(-1))
    local = np.searchsorted(used, tris)
    index_labels = parts(local, np.arange(len(used)))
    welded_ids = weld(vertices[used], weld_m)
    edges, counts, sides = edge_uses(local, welded_ids)
    parent = np.arange(len(chunk))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(int(a)), find(int(b))
        if ra != rb:
            parent[rb] = ra

    order = np.argsort(index_labels, kind="mergesort")
    for i in range(1, len(order)):
        if index_labels[order[i]] == index_labels[order[i - 1]]:
            union(int(order[i]), int(order[i - 1]))
    edge_id = sides.reshape(-1)
    tri_of_side = np.repeat(np.arange(len(chunk)), 3)
    collapsed = edges[:, 0] == edges[:, 1]
    for edge in range(len(counts)):
        if collapsed[edge] or counts[edge] != 2:
            continue
        users = np.unique(tri_of_side[edge_id == edge])
        if len(users) < 2:
            continue
        for user in users[1:]:
            union(int(users[0]), int(user))
    labels = np.array([find(i) for i in range(len(chunk))], dtype=np.int64)
    order = np.argsort(labels, kind="mergesort")
    ordered = labels[order]
    grouped = chunk[order]
    _uniq, start, sizes = np.unique(ordered, return_index=True, return_counts=True)
    return [grouped[int(s):int(s) + int(size)] for s, size in zip(start, sizes)]


def _side_contexts(tri_idx: np.ndarray, triangles: np.ndarray, vertices: np.ndarray,
                   weld_m: float) -> list[np.ndarray]:
    """Closed components alone; every other component uses the bounded cap-join contract.

    Closure is exactly two uses of every non-collapsed welded edge. Winding is ignored, so
    reversing a face does not change which component it belongs to. An open welded component
    is re-split by original vertex indices before the cap join, so touching unwelded parts
    do not share a context, in one render mesh or in several. Open components are not poured
    into one bucket: a sheet joins only its unique owner.
    """
    if len(tri_idx) == 0:
        return []
    tris = np.asarray(triangles, dtype=np.int64)[tri_idx]
    used = np.unique(tris.reshape(-1))
    local = np.searchsorted(used, tris)
    welded = weld(vertices[used], weld_m)
    labels = parts(local, welded)
    edges, counts, sides = edge_uses(local, welded)
    invalid = (edges[:, 0] == edges[:, 1]) | (counts != 2)
    bad_tri = invalid[sides].any(axis=1)
    order = np.argsort(labels, kind="mergesort")
    ordered = labels[order]
    tri_s = tri_idx[order]
    bad_s = bad_tri[order]
    _uniq, start, sizes = np.unique(ordered, return_index=True, return_counts=True)
    closed = []
    open_parts = []
    for s, size in zip(start, sizes):
        stop = int(s) + int(size)
        chunk = tri_s[int(s):stop]
        if bad_s[int(s):stop].any():
            open_parts.extend(_regroup_open_part(chunk, triangles, vertices, weld_m))
        else:
            closed.append(chunk)
    return closed + _cap_contexts(open_parts, triangles, vertices, weld_m)


def _cap_footprints(chunk, triangles, vertices, weld_m):
    """Horizontal, simple open-boundary loops as (plane Z, polygon) pairs.

    Only degree-two cycles are supported. Nested loops on the same plane are XORed,
    preserving holes. Non-horizontal, incomplete or branched loops cannot authorize a cap join.
    """
    tris = triangles[chunk]
    used = np.unique(tris)
    xyz = vertices[used]
    ids = weld(xyz, weld_m)
    local = np.searchsorted(used, tris)
    edges, counts, _sides = edge_uses(local, ids)
    _uniq, representative = np.unique(ids, return_index=True)
    points = xyz[representative]
    boundary = edges[(counts == 1) & (edges[:, 0] != edges[:, 1])]
    if not len(boundary):
        return []
    za, zb = points[boundary[:, 0], 2], points[boundary[:, 1], 2]
    flat = np.abs(za - zb) <= _hor_flat_tol(np.maximum(np.abs(za), np.abs(zb)))
    adjacency = {}
    for a, b in boundary[flat]:
        adjacency.setdefault(int(a), set()).add(int(b))
        adjacency.setdefault(int(b), set()).add(int(a))
    pending = set(adjacency)
    loops = []
    while pending:
        seed = min(pending)
        seen, stack = set(), [seed]
        while stack:
            v = stack.pop()
            if v not in seen:
                seen.add(v)
                stack.extend(adjacency[v] - seen)
        pending -= seen
        if any(len(adjacency[v]) != 2 for v in seen):
            continue
        ring, prev, current = [], None, seed
        while current not in ring:
            ring.append(current)
            nxt = min(adjacency[current] - ({prev} if prev is not None else set()))
            prev, current = current, nxt
        if current != seed or len(ring) != len(seen):
            continue
        coords = points[ring]
        if np.ptp(coords[:, 2]) > _hor_flat_tol(np.max(np.abs(coords[:, 2]))):
            continue
        poly = shapely.Polygon(coords[:, :2])
        if poly.is_valid and poly.area > 0:
            loops.append((float(coords[:, 2].mean()), poly))
    planes = []
    for z, poly in loops:
        for i, (plane_z, footprint) in enumerate(planes):
            if abs(z - plane_z) <= _hor_flat_tol(max(abs(z), abs(plane_z))):
                planes[i] = (plane_z, footprint.symmetric_difference(poly))
                break
        else:
            planes.append((z, poly))
    return planes


def _sheet_in_footprint(footprint, cap) -> bool:
    """The sheet sits in the loop, or overlaps it by at most the inset-plate embed.

    ``covers`` is exact, so a roof plate that runs 0.02 m into the parapet (about 0.028 m at
    the corners) would stay detached and the open shell under it would be judged without its
    roof. A 0.03 m buffer accepts that embed. A sheet that runs further out stays independent.
    """
    if footprint.covers(cap):
        return True
    grown = footprint.buffer(_HOR_CAP_EMBED_M, join_style="mitre", mitre_limit=2.0)
    return bool(grown.covers(cap))


def _cap_contexts(open_parts, triangles, vertices, weld_m):
    """Join a planar open sheet only to its unique coplanar boundary-loop owner.

    Closed components never enter here. Sheets cannot own sheets or bridge two owners.
    The sheet lies within ``_HOR_CAP_M`` of the loop plane and inside the footprint, or it
    overlaps that footprint by at most ``_HOR_CAP_EMBED_M``. Anything else stays its own
    part, including Ground and stacked open boxes.
    """
    if not open_parts:
        return []
    corners = [vertices[triangles[ix]] for ix in open_parts]
    sheet = [bool(np.ptp(c[..., 2]) <= _hor_flat_tol(np.max(np.abs(c[..., 2])))) for c in corners]
    footprints = [(i, z, poly) for i, ix in enumerate(open_parts) if not sheet[i]
                  for z, poly in _cap_footprints(ix, triangles, vertices, weld_m)]
    joined = {i: [ix] for i, ix in enumerate(open_parts) if not sheet[i]}
    separate = []
    for i, ix in enumerate(open_parts):
        if not sheet[i]:
            continue
        c = corners[i]
        cap = shapely.union_all(shapely.polygons(c[:, :, :2]))
        owners = {owner for owner, z, footprint in footprints
                  if np.max(np.abs(c[..., 2] - z)) <= _HOR_CAP_M + _HOR_CAP_ATOL
                  and _sheet_in_footprint(footprint, cap)}
        if len(owners) == 1:
            joined[next(iter(owners))].append(ix)
        else:
            separate.append(ix)
    return [np.concatenate(chunks) for chunks in joined.values()] + separate


def _horizontal_contexts(model: Soup, weld_m: float) -> list[np.ndarray]:
    """Triangle indices of each context, ordered by the smallest global index.

    Decor (mesh named ``DECOR_MESH``) never shares a weld or a ray with the body.
    On one side, triangles form connected components through shared welded vertices.
    """
    names, owner = _orientation_groups(model)
    if len(model.triangles) == 0 or len(model.vertices) == 0:
        return []
    decor = np.array([name == DECOR_MESH for name in names], dtype=bool)
    side = decor[owner]
    contexts: list[np.ndarray] = []
    for want_decor in (False, True):
        tri_idx = np.flatnonzero(side == want_decor)
        contexts.extend(_side_contexts(tri_idx, model.triangles, model.vertices, weld_m))
    contexts.sort(key=lambda ix: int(ix.min()))
    return contexts


def _context_volume(names: tuple, owner: np.ndarray, tri_idx: np.ndarray) -> list[str]:
    """Distinct render-mesh names of a context, in mesh-index order."""
    volume = []
    seen = set()
    for mesh_id in np.unique(owner[tri_idx]):
        name = names[int(mesh_id)]
        if name in seen:
            continue
        seen.add(name)
        volume.append(name)
    return volume


def _context_is_closed(tri_idx: np.ndarray, triangles: np.ndarray, vertices: np.ndarray,
                       weld_m: float) -> bool:
    """True when every non-collapsed welded edge of this context is used twice."""
    tris = np.asarray(triangles, dtype=np.int64)[np.asarray(tri_idx, dtype=np.int64)]
    if len(tris) == 0:
        return False
    used = np.unique(tris.reshape(-1))
    local = np.searchsorted(used, tris)
    edges, counts, _sides = edge_uses(local, weld(vertices[used], weld_m))
    keep = edges[:, 0] != edges[:, 1]
    return bool(np.any(keep) and np.all(counts[keep] == 2))


def _xy_polygon(tri_idx: np.ndarray, corners: np.ndarray):
    """Union of the horizontal projections of the non-vertical triangles."""
    polys = []
    for tri in corners[np.asarray(tri_idx, dtype=np.int64)]:
        xy = np.asarray(tri[:, :2], float)
        edge_a, edge_b = xy[1] - xy[0], xy[2] - xy[0]
        if abs(float(edge_a[0] * edge_b[1] - edge_a[1] * edge_b[0])) <= 1e-12:
            continue
        poly = shapely.Polygon(xy)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if not poly.is_empty and poly.area > 0:
            polys.append(poly)
    if not polys:
        return None
    geom = shapely.union_all(polys)
    if geom.is_empty or geom.area <= 0:
        return None
    return geom


def _footprint_covers(footprint, sheet) -> bool:
    if footprint is None or sheet is None or sheet.is_empty or footprint.is_empty:
        return False
    if footprint.covers(sheet):
        return True
    leftover = float(sheet.difference(footprint).area)
    return leftover <= max(1e-8, float(sheet.area) * 1e-8)


def _pure_sheet(tri_idx: np.ndarray, corners: np.ndarray, length: np.ndarray, nz: np.ndarray) -> bool:
    """A context of only horizontal, coplanar, positive-area triangles."""
    ix = np.asarray(tri_idx, dtype=np.int64)
    live = ix[(length[ix] > 0) & np.isfinite(length[ix]) & np.isfinite(nz[ix])]
    if len(live) == 0:
        return False
    if np.any(length[ix] <= 0) or not np.all(np.isfinite(length[ix])):
        return False
    if not np.all(np.abs(nz[live]) >= (1.0 - HORIZONTAL_COS_TOL) * length[live]):
        return False
    z = corners[live][..., 2]
    return bool(float(np.ptp(z)) <= _hor_flat_tol(float(np.max(np.abs(z)))))


def _sheet_owner_side(sheet_ix: np.ndarray, sheet_label: int, contexts, corners: np.ndarray,
                      triangles: np.ndarray, vertices: np.ndarray, weld_m: float,
                      decor: np.ndarray) -> str:
    """``down`` under a covering closed solid, ``up`` otherwise, ``ambiguous`` when both sides cover.

    Decor never supplies the owner, and a decor sheet does not borrow the body. Strictly above
    means the solid's minimum Z exceeds the sheet by more than ``weld_m``.
    """
    sheet_z = float(corners[sheet_ix][..., 2].mean())
    sheet_poly = _xy_polygon(sheet_ix, corners)
    eps = max(float(weld_m), _HOR_DEPTH)
    sheet_decor = bool(decor[sheet_ix].any())
    above = below = False
    for label, other in enumerate(contexts):
        if label == sheet_label:
            continue
        if bool(decor[other].any()) != sheet_decor:
            continue
        if not _context_is_closed(other, triangles, vertices, weld_m):
            continue
        if not _footprint_covers(_xy_polygon(other, corners), sheet_poly):
            continue
        height = corners[other][..., 2]
        if float(height.min()) > sheet_z + eps:
            above = True
        elif float(height.max()) < sheet_z - eps:
            below = True
    if above and below:
        return "ambiguous"
    return "down" if above else "up"


def _judge_horizontal_faces(model: Soup, weld_m: float):
    """Horizontal and inward counts per render mesh, one verdict per context."""
    names, owner = _orientation_groups(model)
    n_mesh = len(names)
    inward = np.zeros(n_mesh, dtype=int)
    horizontal = np.zeros(n_mesh, dtype=int)
    if len(model.triangles) == 0 or len(model.vertices) == 0 or not _vertices_finite(model):
        return inward, horizontal, [], []
    contexts = _horizontal_contexts(model, weld_m)
    volumes = [_context_volume(names, owner, ix) for ix in contexts]
    corners = model.corners()
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    length = np.linalg.norm(normal, axis=1)
    nz = normal[:, 2]
    finite_face = np.isfinite(length) & np.isfinite(nz) & np.isfinite(normal).all(axis=1)
    horiz = finite_face & (length > 0) & (np.abs(nz) >= (1.0 - HORIZONTAL_COS_TOL) * length)
    nonvert = finite_face & (np.abs(nz) > 1e-9 * length)
    if horiz.any():
        np.add.at(horizontal, owner[horiz], 1)
    context = np.full(len(corners), -1, dtype=np.int64)
    for label, tri_idx in enumerate(contexts):
        context[tri_idx] = label
    bad_tri = np.zeros(len(corners), dtype=bool)
    rays = np.flatnonzero(horiz & (context >= 0))
    if len(rays):
        targets = np.flatnonzero(nonvert & (context >= 0))
        k = _upward_crossings(corners[targets], corners[rays].mean(1), context[targets], context[rays])
        face_nz = nz[rays]
        bad_tri[rays] = (k < 0) | ((face_nz > 0) & (k % 2 == 1)) | ((face_nz < 0) & (k % 2 == 0))
    decor = np.array([names[int(i)] == DECOR_MESH for i in owner], dtype=bool)
    for label, tri_idx in enumerate(contexts):
        if not _pure_sheet(tri_idx, corners, length, nz):
            continue
        side = _sheet_owner_side(tri_idx, label, contexts, corners, model.triangles, model.vertices,
                                 weld_m, decor)
        if side == "ambiguous":
            bad_tri[tri_idx] = True
        elif side == "down":
            bad_tri[tri_idx] = nz[tri_idx] >= 0
        else:
            bad_tri[tri_idx] = nz[tri_idx] <= 0
    bad_tri[(~np.isfinite(length)) | (~np.isfinite(normal).all(axis=1)) | (length <= 0)] = True
    found = np.flatnonzero(bad_tri)
    if len(found) == 0:
        return inward, horizontal, [], volumes
    np.add.at(inward, owner[found], 1)
    return inward, horizontal, [int(i) for i in found], volumes


def inward_horizontal_faces(model: Soup, weld_m: float = _HOR_WELD_M) -> tuple[np.ndarray, np.ndarray, list[int]]:
    """Per-mesh inward and checked-horizontal counts, plus sorted defect indices.

    A closed component is judged alone. An open sheet joins only a unique owner inside
    ``_HOR_CAP_M`` (with a 0.03 m planar embed); every other open part keeps its own parity.
    Non-finite vertices are not a clean certificate: every triangle is reported inward.
    """
    if not _vertices_finite(model):
        n_mesh = len(_orientation_groups(model)[0])
        return (np.zeros(n_mesh, dtype=int), np.zeros(n_mesh, dtype=int),
                list(range(len(model.triangles))))
    inward, horizontal, wrong, _volumes = _judge_horizontal_faces(model, weld_m)
    return inward, horizontal, wrong


def check_horizontal_faces(model: Soup, tol: dict) -> dict:
    """Outward horizontal normals of closed volumes and of detached open parts (issues #56, #314).

    Each connected part is judged on its own. A planar sheet joins an open component only when
    that component's horizontal boundary loop covers the sheet, or the sheet overlaps the loop by
    at most 0.03 m, and the sheet lies within 0.01 m of the loop plane; two owners, or none, leave
    the sheet independent. A detached pure sheet faces down when a closed solid lies strictly
    above it and covers its footprint, and faces up when nothing does, or a solid is below or
    coincident; both sides at once is a fail. A collapsed or non-finite face is inward, never a
    silent pass. Non-finite vertices, an empty model and a model with no horizontal face are not
    measured, never a pass. This is not architectural acceptance or topology QA.
    """
    names, _owner = _orientation_groups(model)
    details = {
        "meshes": [{"name": name, "horizontal_faces": 0, "inward_faces": 0} for name in names],
        "volumes": [],
        "inward_triangles": [],
        "note": _HOR_NOTE}
    if not _vertices_finite(model):
        details["reason"] = "non-finite vertices"
        return result("horizontal_faces", False, None, 0, details, measured=False)
    weld_m = tol.get("weld_m") or _HOR_WELD_M
    inward, horizontal, wrong, volumes = _judge_horizontal_faces(model, weld_m)
    details = {
        "meshes": [{"name": name, "horizontal_faces": int(horizontal[i]), "inward_faces": int(inward[i])}
                   for i, name in enumerate(names)],
        "volumes": volumes,
        "inward_triangles": wrong[:50],
        "note": _HOR_NOTE}
    if int(horizontal.sum()) == 0:
        return result("horizontal_faces", False, None, 0, details, measured=False)
    value = int(inward.sum())
    return result("horizontal_faces", value == 0, value, 0, details)


def run(model: Soup, etalon: Soup, spec: Spec, tol: dict, ranges: dict | None = None,
        source_class: str | None = None, build: str = "from_spec") -> dict:
    """All §5 checks; tol is the `geometry` block of tolerances.json. The weld is the building's (spec weld_m,
    user 2026-10-13 [D068]): open edges, T-junctions and non-manifold are counted after welding the readback by it."""
    ranges = ranges or load_ranges()
    tol = {**tol, "weld_m": spec.weld_m}
    checks = [check_bbox(model, etalon, tol), check_levels(model, etalon, spec, tol),
              check_floor_areas(model, etalon, spec, tol, "spec" if source_class == "panelised" else "etalon"),
              check_silhouettes(model, etalon, tol),
              check_mesh(model, tol, ranges, slabs(spec), (spec.plate_gap_m, spec.plate_overlap_m),
                         [(shapely.Polygon(rs.outline), spec.levels[-1].elev_m, rs.z_top_m) for rs in spec.roof_structures],
                         build),
              check_budget(model, tol),
              check_opening_planes(model, spec, tol, ranges), check_material_ids(model, tol, ranges),
              check_decor(model, spec, tol, ranges), check_orientation(model, tol),
              check_horizontal_faces(model, tol)]
    return {"passed": all(c["status"] == "pass" for c in checks),
            "failed": [c["id"] for c in checks if c["status"] == "fail"],
            "not_measured": [c["id"] for c in checks if c["status"] == "not_measured"],
            "checks": checks}
