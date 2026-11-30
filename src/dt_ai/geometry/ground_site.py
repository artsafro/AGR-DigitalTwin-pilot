"""Ground for any site in the D293 order: sources -> boundary / zero -> flat Ground -> triangles / seams / insets
-> textures by ID (dense export UDIMs [D399]) -> projection onto the relief -> texture fix + skirt -> UCX (#1406).

Pattern: n/a | new-case: site-independent Ground orchestration over ground_cake (one owner for every site, #1406).

Program choice per step (one line why):
- sources / boundary / covers / relief points: ezdxf (DXF adapter below) - reads hatches, bgcolor and native Z
  without a DCC; any other reader (3ds Max / AGR Tools) passes the same plain polygons to ``build_site``.
- flat Ground, triangles, seams, insets, projection, skirt: ``dt_ai.geometry.ground_cake`` (shapely + numpy) -
  the existing layered-cake core; pure Python, so the same call works from the agent CLI and from Max Python.
- textures by ID: shift UVs to consecutive tiles allocated to the cover slots present on the mesh.
- UCX: not built here; owner is compaction 7 (#1404, ``ucx10_core.py`` [D225]); the report says ``not_run``.

The core never invents data: missing zero, unmapped covers, hatches without a background colour (unless the
site spec states the colour), relief misses and non-sequential IDs are errors naming the item.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from shapely.affinity import translate
from shapely.geometry import Polygon, box

from dt_ai.core.heights import height_values
from dt_ai.geometry import ground_cake as gc

STAGES = ("sources", "zero", "surfaces", "quads", "textures", "relief", "skirt", "ucx")
UCX_OWNER = "#1404 compaction 7 (ucx10_core.py, D225)"
FBX_ZERO_NOT_MEASURED = {"status": "not_measured",
                         "reason": "no FBX is exported or read back by the site build (OBJ only, #1821)"}
MAX_COVER_ID = 1000  # Working material IDs are not export tile numbers [D030].


@dataclass
class Cover:
    id: int
    name: str
    polygons: list
    colour: tuple
    colour_source: str  # "hatch-bgcolor" | "spec"
    sources: list = field(default_factory=list)


@dataclass
class SiteResult:
    flat: gc.Mesh
    mesh: gc.Mesh
    slots: list
    report: dict


class SnapSampler(gc.ReliefSampler):
    """Relief sampler that accepts a vertex at most ``margin`` (the noding snap) outside the TIN: it takes the plane
    of the nearest TIN triangle. Snap rounding moves outlines <= snap / sqrt(2), so a vertex of a boundary that lies
    inside the TIN can land just outside it; anything farther is a miss (no extrapolation). Every use is counted."""

    def __init__(self, tin, margin: float):
        super().__init__(tin)
        self.margin = margin
        self.margin_uses: dict = {}

    def sample(self, xy, eps: float = 1e-7):
        import shapely
        xy = np.asarray(xy, float).reshape(-1, 2)
        z, hit = super().sample(xy, eps)
        for i in np.flatnonzero(~hit):
            p = shapely.Point(xy[i])
            t = int(self.tree.nearest(p))
            dist = self.polys[t].distance(p)
            if dist <= self.margin:
                z[i] = self.planes[t] @ [xy[i, 0], xy[i, 1], 1.0]
                hit[i] = True
                self.margin_uses[tuple(np.round(xy[i], 6))] = float(dist)
        return z, hit


def _finite(name: str, value, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if positive and value <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return float(value)


def check_covers(covers: list[Cover], base_id: int) -> None:
    """Working cover IDs are unique integers; only export tile numbers must be consecutive [D399]."""
    if not covers:
        raise ValueError("no covers: the flat Ground needs at least one cover (hatch -> ID)")
    for cid in [*(c.id for c in covers), base_id]:
        if type(cid) is not int or not 1 <= cid <= MAX_COVER_ID:
            raise ValueError(f"cover ID {cid!r}: expected an integer in 1..{MAX_COVER_ID}")
    ids = {c.id for c in covers}
    if len(ids) != len(covers):
        raise ValueError(f"duplicate cover IDs: {sorted(c.id for c in covers)}")
    names = [c.name for c in covers]
    if len(set(names)) != len(names):
        raise ValueError(f"duplicate cover names {sorted(n for n in set(names) if names.count(n) > 1)}")
    for c in covers:
        if not c.name or not all(ch.isalnum() or ch == "_" for ch in c.name):
            raise ValueError(f"cover name {c.name!r}: Latin letters, digits and _ only (GND-11)")
        if len(c.colour) != 3 or any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 255
                                     for v in c.colour):
            raise ValueError(f"cover {c.id} {c.name}: colour must be three integers 0..255, got {c.colour!r}")
        if not c.polygons:
            raise ValueError(f"cover {c.id} {c.name}: no polygons")
    if base_id not in ids:
        raise ValueError(f"base cover ID {base_id} is not one of the cover IDs {sorted(ids)}")


def slot_name(cover: Cover) -> str:
    return f"ID{cover.id:02d}_{cover.name}"


def _cover_cells(covers: list[Cover], used_slots) -> dict[str, tuple[int, int]]:
    """Allocate dense UV cells in ascending working-ID order, only to faces that exist."""
    slots = {slot_name(c): c.id for c in covers}
    used = set(used_slots)
    if extra := used - slots.keys():
        raise ValueError(f"unmapped Ground cover slots: {sorted(extra)}")
    width = gc._udimtile.U_TILES
    if not 1 <= len(used) <= width**2:
        raise ValueError(f"Ground needs 1..{width**2} used cover slots for UDIM, got {len(used)}")
    return {slot: (i % width, i // width) for i, slot in enumerate(sorted(used, key=slots.__getitem__))}


def relief_margin(snap, extension):
    """Fail-closed explicit bound for a user-authorized nearest-TIN-plane continuation."""
    snap = _finite("snap", snap, positive=True)
    if extension is None:
        return snap
    if (not isinstance(extension, dict) or set(extension) != {"max_m", "reason"}
            or not isinstance(extension.get("reason"), str) or not extension["reason"].strip()):
        raise ValueError("relief_extension needs exactly max_m and a non-empty reason")
    bound = _finite("relief_extension max_m", extension["max_m"], positive=True)
    if bound <= snap:
        raise ValueError("relief_extension max_m must exceed snap")
    return bound


def build_site(boundary: Polygon, covers: list[Cover], base_id: int, relief_xyz, project_zero_m: float, *,
               origin_xy=None, cell: float = 4.0, chord: float = 0.02, step: float = 0.006, snap: float = 0.001,
               relief_tol: float = 0.01, skirt_m: float = 1.0, tex_px: int = 4096,
               footprint_min_area: float = 1000.0, crop_box=None, unhatched: dict | None = None,
               relief_extension: dict | None = None, surfaces: str = "layered") -> SiteResult:
    """Build one site's Ground in the D293 order and return flat + projected meshes and the stage report.

    ``unhatched``: boundary area under no hatch (smaller than ``footprint_min_area``) lands on the base cover only
    with ``{"cover_id": base_id, "reason": ...}`` (e.g. D283 / D284); without it any such area is a finding.

    Coordinates: XY local = source XY - ``origin_xy``; Z local = source Z - ``project_zero_m`` (local Z 0 = ±0.000
    by construction). No FBX is written or read here: the FBX Z of the zero is reported ``not_measured`` (#1821).

    Report (#1821): ``geometry_failures`` decide ``geometry_status`` (and the CLI exit code); ``advisories`` (e.g.
    ``UCX not built``) never do; ``findings`` = failures + advisories, kept for compatibility.
    """
    report: dict = {"order": list(STAGES), "passed": False, "stages": {}}
    if surfaces not in gc.SURFACES:
        raise ValueError(f"surfaces {surfaces!r}: expected one of {gc.SURFACES} (#1738)")
    zero = _finite("project_zero_m", project_zero_m)
    height_values(zero, 0.0, 0.0)  # same validation as the project zero command (D279)
    for name, value in (("cell", cell), ("step", step), ("relief_tol", relief_tol)):
        _finite(name, value, positive=True)
    skirt_m = _finite("skirt_m", skirt_m)
    if skirt_m < 1.0:
        raise ValueError(f"skirt drop {skirt_m} m < 1 m (GND-03, D251)")
    if boundary is None or boundary.is_empty or not boundary.is_valid or boundary.geom_type != "Polygon":
        raise ValueError("boundary must be one valid non-empty polygon")
    check_covers(covers, base_id)
    if crop_box is not None:
        if len(crop_box) != 4 or not all(math.isfinite(_finite("crop_box", v)) for v in crop_box):
            raise ValueError("crop_box must be [xmin, ymin, xmax, ymax]")
        clipped = boundary.intersection(box(*crop_box))
        if clipped.is_empty or clipped.geom_type != "Polygon":
            raise ValueError(f"crop_box {crop_box} does not give one polygon of the boundary")
        boundary = clipped
    if origin_xy is None:
        minx, miny, _, _ = boundary.bounds
        origin_xy = (math.floor(minx), math.floor(miny))
    ox, oy = (_finite("origin_xy", v) for v in origin_xy)
    local = lambda g: translate(g, xoff=-ox, yoff=-oy)  # noqa: E731
    report["stages"]["sources"] = {"origin_xy_m": [ox, oy], "boundary_m2": round(boundary.area, 6),
                                   "fragment": crop_box is not None, "crop_box": crop_box,
                                   "covers": len(covers), "relief_points": len(relief_xyz)}

    # zero: relief points and project zero -> local Z
    pts = []
    for p in relief_xyz:
        x, y, z = (_finite("relief point", v) for v in p)
        pts.append((x - ox, y - oy, z - zero))
    tin = gc.build_tin(pts, peel_slivers=True)  # relief stage: no sub-grid border slivers (#1315)
    if tin.contradictory:
        raise ValueError(f"{len(tin.contradictory)} relief points with the same XY and other Z, first "
                         f"{tin.contradictory[0]}: resolve the source marks, no average")
    zabs = tin.pts[:, 2] + zero
    report["stages"]["zero"] = {"project_zero_m": zero, "project_zero_role": "supplied by the project (caller input)",
                                "h_relief": round(zero, 2), "local_z_of_project_zero_m": 0.0,
                                "local_z_rule": "Z local = source Z - project_zero_m (construction, not a measurement)",
                                "fbx_z_of_zero": dict(FBX_ZERO_NOT_MEASURED),
                                "relief_abs_range_m": [float(zabs.min()), float(zabs.max())],
                                "tin_points": int(len(tin.pts)), "tin_triangles": int(len(tin.tris)),
                                "merged_duplicates": tin.merged, "tin_slivers_peeled": tin.slivers_peeled,
                                "tin_slivers_inner": tin.slivers_inner}

    # surfaces: covers -> IDs (ID colour = hatch background colour)
    base = next(c for c in covers if c.id == base_id)
    slots = {c.name: slot_name(c) for c in covers}
    plan = gc.plan_layers(local(boundary), {c.name: [local(p) for p in c.polygons] for c in covers}, base.name,
                          slots, footprint_min_area=footprint_min_area, step=step)
    sliver = float(plan.report.get("slivers_m2", 0.0))
    if unhatched is not None:
        if unhatched.get("cover_id") != base_id or not str(unhatched.get("reason", "")).strip():
            raise ValueError(f"unhatched policy must name the base cover {base_id} and a reason, got {unhatched}")
    report["stages"]["surfaces"] = {"mode": surfaces, "plan": plan.report, "unhatched_m2": sliver,
                                    "unhatched_policy": unhatched, "ids": [
        {"id": c.id, "name": c.name, "slot": slots[c.name], "colour_rgb": list(c.colour),
         "colour_source": c.colour_source, "sources": c.sources,
         "area_m2": round(sum(p.area for p in c.polygons), 6)} for c in covers]}

    # quads: flat Ground first (no relief), one partition with shared seams and inset layers
    flat = gc.build_flat(plan, cell=cell, chord=chord, origin=(0.0, 0.0), snap=snap, surfaces=surfaces)
    cells = _cover_cells(covers, flat.slot)
    cover_tiles = {slot: [gc._udimtile.udim_of_cell(*cell)] for slot, cell in cells.items()}
    for row in report["stages"]["surfaces"]["ids"]:
        row["udim"] = cover_tiles[row["slot"]][0] if row["slot"] in cover_tiles else None
    _place_udims(flat, cells)
    cov = gc.measure_coverage(flat, plan, tol=snap)
    report["stages"]["quads"] = {"flat_triangles": int(len(flat.faces)), "flat_vertices": int(len(flat.verts)),
                                 "coverage": cov, "flat_z": sorted({float(z) for z in np.unique(flat.verts[:, 2])})}

    # relief: same partition refined by TIN edges where a face misses the relief by > tol, then Z-only lift
    sampler = SnapSampler(tin, relief_margin(snap, relief_extension))
    for stage in ("flat", "refined"):
        if stage == "refined":
            refined = gc.build_flat(plan, cell=cell, chord=chord, origin=(0.0, 0.0), snap=snap, sampler=sampler,
                                    tol=relief_tol, surfaces=surfaces)
        verts = flat.verts if stage == "flat" else refined.verts
        _, hit = sampler.sample(verts[:, :2])
        if hit.all():
            continue
        miss = verts[~hit][:5, :2] + [ox, oy]
        raise ValueError(f"{int((~hit).sum())} {stage} Ground vertices outside the relief TIN, first "
                         f"{miss.round(3).tolist()} (no extrapolation: extend the relief source or the crop)")
    mesh, misses = gc.project_z(refined, sampler, step)
    if misses:
        raise ValueError(f"projection missed {len(misses)} vertices")
    _place_udims(mesh, cells)
    kept = _retained(flat.verts[:, :2], mesh.verts[:, :2], snap)
    err = gc.measure_relief_error(mesh, sampler, step, tol=relief_tol)
    report["stages"]["relief"] = {"triangles": int(len(mesh.faces)), "flat_vertices_retained": kept,
                                  "relief_error": err, "uv_parity": _uv_parity_not_measured(flat, refined),
                                  "snap_margin_vertices": len(sampler.margin_uses),
                                  "snap_margin_max_m": max(sampler.margin_uses.values(), default=0.0)}

    if relief_extension is not None:
        continued = {p: d for p, d in sampler.margin_uses.items() if d > snap}
        report["stages"]["relief"]["continuation"] = {
            **relief_extension, "sampled_points": len(continued),
            "max_used_m": max(continued.values(), default=0.0),
            "samples": [{"local_xy": list(p), "distance_m": d} for p, d in sorted(continued.items())],
            "status": "assumed_nearest_plane", "not_source_elevations": True}

    # texture fix + skirt (outer edges of the base layer only, holes included as their own rings, D251)
    mesh = gc.add_skirt(mesh, skirt_m, slot="Skirt")
    _skirt_ids_and_uv(mesh, cells, cell)
    gaps = skirt_gaps(mesh, skirt_m)
    invalid_uv = np.flatnonzero(~np.isfinite(mesh.uv).all(axis=(1, 2)))
    if invalid_uv.size:
        i = int(invalid_uv[0])
        raise ValueError(f"non-finite UV on Ground cover slot {mesh.slot[i]!r}, face {i}")
    tiles = gc.uv_tile_report(mesh.uv)
    # Skirts that inherit a cover slot are checked with that cover, just like the OBJ readback.
    assignment = _udim_assignment(mesh, cover_tiles)
    dens = gc.texel_density(mesh.verts, mesh.faces, mesh.uv, tex_px)
    top = mesh.level >= 0
    report["stages"]["textures"] = {"tiles": tiles,
                                    "expected_tiles": [ts[0] for ts in assignment["expected"].values()],
                                    "udim_assignment": assignment,
                                    "tex_px": tex_px,
                                    "density_px_per_m_top": [float(np.nanmin(dens[top])), float(np.nanmax(dens[top]))]}
    report["stages"]["skirt"] = {"drop_m": skirt_m, "skirt_faces": int((~top).sum()), "skirt_gap_edges": gaps}
    report["stages"]["ucx"] = {"status": "not_run", "owner": UCX_OWNER}
    findings = []  # geometry failures (#1821: the status follows these only)
    if tiles["straddling"] or tiles["outside_udim_range"]:
        findings.append(f"UV: {tiles['straddling']} straddling, {tiles['outside_udim_range']} outside UDIM range")
    if sorted(tiles["tiles"]) != sorted(report["stages"]["textures"]["expected_tiles"]):
        findings.append(f"UDIM tiles {tiles['tiles']} != IDs {report['stages']['textures']['expected_tiles']}")
    for slot, diff in assignment["differences"].items():
        findings.append(f"UDIM slot {slot}: expected {diff['expected']}, observed {diff['observed']}")
    if sliver > 0 and unhatched is None:
        findings.append(f"unhatched {sliver} m2 has no cover (put on the base only with a stated policy)")
    if gaps:
        findings.append(f"skirt: {len(gaps)} outer edges drop < {skirt_m} m")
    if err.get("over_tol", 0):
        findings.append(f"relief: {err['over_tol']} samples over {relief_tol} m")
    if cov.get("uncovered_beyond_tol_m2", 0) > 1e-6:
        findings.append(f"flat coverage gap {cov['uncovered_beyond_tol_m2']} m2")
    report["geometry_failures"] = findings
    report["advisories"] = ["UCX not built: " + UCX_OWNER]
    finalize_geometry(report)
    out_slots = [slots[c.name] for c in sorted(covers, key=lambda c: c.id)]
    return SiteResult(flat, mesh, out_slots, report)


def finalize_geometry(report: dict) -> bool:
    """Set ``geometry_status`` and the compatibility ``findings`` from ``geometry_failures`` only (#1821).

    Advisories (informational, e.g. ``UCX not built``) never change the status, whatever their count. Returns True
    when the geometry failed. Missing or malformed lists raise (fail closed, never ``built``)."""
    lists = {}
    for key in ("geometry_failures", "advisories"):
        items = report[key]
        if not isinstance(items, list) or not all(isinstance(m, str) and m.strip() for m in items):
            raise ValueError(f"report {key} must be a list of non-empty messages, got {items!r}")
        lists[key] = items
    failed = bool(lists["geometry_failures"])
    report["findings"] = lists["geometry_failures"] + lists["advisories"]
    report["findings_scope"] = "compatibility: geometry_failures + advisories; status follows geometry_failures"
    report["geometry_status"] = "fail" if failed else "built"
    return failed


def _udim_assignment(mesh: gc.Mesh, cover_tiles: dict) -> dict:
    indices = {}
    for i, slot in enumerate(mesh.slot):
        if slot not in cover_tiles:
            raise ValueError(f"unmapped Ground cover slot {slot!r} on face {i}")
        indices.setdefault(slot, []).append(i)
    if not len(mesh.slot) == len(mesh.uv) == len(mesh.faces) or not indices:
        raise ValueError("Ground cover slots require one UV row per face and at least one face")
    observed, invalid = {}, {}
    for slot in cover_tiles:
        facts = gc.uv_tile_report(mesh.uv[indices[slot]])
        observed[slot] = facts["tiles"]
        if facts["straddling"] or facts["outside_udim_range"]:
            invalid[slot] = {key: facts[key] for key in ("straddling", "outside_udim_range")}
    differences = {slot: {"expected": ts, "observed": observed[slot]}
                   for slot, ts in cover_tiles.items() if ts != observed[slot]}
    return {"status": "fail" if differences or invalid else "pass", "expected": cover_tiles,
            "observed": observed, "differences": differences, "invalid_faces_by_slot": invalid}


def _uv_parity_not_measured(flat: gc.Mesh, relief: gc.Mesh) -> dict:
    """UV parity across the relief stage is not measured here (#1821): the relief refinement adds vertices, so a
    row-by-row UV comparison with the flat stage is meaningless, and UDIM tiles per ID only prove tile assignment."""
    return {"status": "not_measured", "flat_vertices": int(len(flat.verts)), "relief_vertices": int(len(relief.verts)),
            "reason": "relief refinement can add vertices (see flat_vertices vs relief_vertices), so UV rows are not "
                      "comparable; no before/after UV comparison is done, and UDIM tile assignment per ID "
                      "(stages.textures) is not UV-parity proof"}


def _place_udims(mesh: gc.Mesh, cells: dict[str, tuple[int, int]]) -> None:
    """Move each face by whole UV cells without changing its in-tile coordinates."""
    for i, slot in enumerate(mesh.slot):
        if slot not in cells:
            raise ValueError(f"unmapped Ground cover slot: {slot}")
        mesh.uv[i, :, 0] -= np.floor(mesh.uv[i, :, 0].min() + 1e-9)
        mesh.uv[i] += cells[slot]


def _skirt_ids_and_uv(mesh: gc.Mesh, cells: dict[str, tuple[int, int]], cell: float) -> None:
    """Texture fix: each skirt quad takes the ID of the base face above it; vertical planar UV in that tile."""
    edge_slot = {}
    for f, lv, s in zip(mesh.faces, mesh.level, mesh.slot):
        if lv == 0:
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                edge_slot[(min(a, b), max(a, b))] = s
    scale = 1.0 / (cell * math.sqrt(2.0) + 1.0)
    skirt = np.nonzero(mesh.level < 0)[0]
    if len(skirt) % 2:
        raise ValueError("skirt faces are not in quad pairs")
    for i, j in zip(skirt[0::2], skirt[1::2]):
        b, a, la = mesh.faces[i]
        lb = mesh.faces[j][2]
        if mesh.faces[j][0] != b or mesh.faces[j][1] != la:
            raise ValueError(f"skirt faces {i}, {j} are not one quad")
        s = edge_slot[(min(a, b), max(a, b))]
        cu, cv = cells[s]
        length = float(np.linalg.norm(mesh.verts[a, :2] - mesh.verts[b, :2]))
        depth = float(mesh.verts[b, 2] - mesh.verts[lb, 2])
        uv = {b: (0.0, 1.0), a: (length * scale, 1.0), la: (length * scale, 1.0 - depth * scale),
              lb: (0.0, 1.0 - depth * scale)}
        for f in (i, j):
            mesh.slot[f] = s
            for k, v in enumerate(mesh.faces[f]):
                mesh.uv[f, k] = (cu + uv[v][0], cv + uv[v][1])


def skirt_gaps(mesh: gc.Mesh, drop_m: float, xy_tol: float = 1e-6) -> list:
    """Edge-level skirt check (review r1 P1-2): every outer (single-use) base edge (a, b) needs a skirt quad - two
    skirt triangles (a, b, la) + (b, la, lb) or (a, b, lb) + (a, lb, la) - whose lower vertices la, lb sit at the
    XY of a and b and at least ``drop_m`` below them. An edge without such a quad is a gap with its reason."""
    drop_m = _finite("drop_m", drop_m, positive=True)
    xy_tol = _finite("xy_tol", xy_tol, positive=True)
    if not np.isfinite(mesh.verts).all():
        raise ValueError("skirt vertices must be finite")
    count: dict = {}
    for f, lv in zip(mesh.faces, mesh.level):
        if lv == 0:
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                count[(min(a, b), max(a, b))] = count.get((min(a, b), max(a, b)), 0) + 1
    tris = {frozenset(int(v) for v in f) for f, lv in zip(mesh.faces, mesh.level) if lv < 0}
    by_edge: dict = {}
    for t in tris:
        for v in t:
            for w in t:
                if v < w:
                    by_edge.setdefault((v, w), []).append(t)
    xy = mesh.verts[:, :2]
    z = mesh.verts[:, 2]

    def below(top, low):
        return low != top and float(np.abs(xy[low] - xy[top]).max()) <= xy_tol

    gaps = []
    for (a, b), n in count.items():
        if n != 1:
            continue
        a, b = int(a), int(b)
        best = None  # (min drop, la, lb) over every quad found on this edge
        for t in by_edge.get((a, b), []):
            (c,) = t - {a, b}
            for top, other in ((a, b), (b, a)):
                if not below(top, c):
                    continue
                # second triangle: (other, c, l_other) with l_other below `other`
                for t2 in by_edge.get((min(other, c), max(other, c)), []):
                    if t2 == t:
                        continue
                    (d,) = t2 - {other, c}
                    if below(other, d):
                        drop = min(float(z[top] - z[c]), float(z[other] - z[d]))
                        if best is None or drop > best[0]:
                            best = (drop, c, d)
        if best is None:
            gaps.append({"edge": [a, b], "reason": "no skirt quad", "drop_m": 0.0})
        elif best[0] < drop_m - 1e-9:
            gaps.append({"edge": [a, b], "reason": f"drop < {drop_m} m", "drop_m": round(best[0], 6)})
    return gaps


def skirt_check_export(path: Path, drop_m: float = 1.0, up_cos: float = 1e-9, xy_tol: float = 1e-4,
                       rings: str = "all") -> dict:
    """GND-03 on the EXPORTED file (#1738): groups, levels and slot names are ignored, only geometry counts.

    Top faces = triangles whose normal z > ``up_cos``. An outer edge is a top edge used by one top face with no top
    face on its outer side in plan (a layered inset rim over the base is not the perimeter). At every station of an
    outer edge (both ends, every wall vertex on the edge's vertical plane, midpoints between them) the vertical line must
    be covered by wall triangles parallel to the edge (its own vertical plane; the neighbour's perpendicular wall at
    a corner does not count) without a gap
    from the surface down to ``drop_m``; any wall topology counts (per-edge quads, n-gon fans), only the covered
    depth is measured. ``rings="outer"`` checks only the exterior ring of each component (D251: inner rings are
    exempt); ``"all"`` checks holes too. Empty, non-finite or non-triangle input is an error; a file without
    upward faces or without outer edges fails (never a pass on nothing measured)."""
    from shapely import STRtree, points as _pts
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    drop_m = _finite("drop_m", drop_m, positive=True)
    if rings not in ("all", "outer"):
        raise ValueError(f"rings {rings!r}: expected 'all' or 'outer'")
    verts, faces = [], []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        head, _, rest = line.partition(" ")
        if head == "v":
            verts.append([float(t) for t in rest.split()[:3]])
        elif head == "f":
            ids = [int(c.split("/")[0]) - 1 for c in rest.split()]
            if len(ids) != 3:
                raise ValueError(f"{path}: non-triangle face {rest!r}")
            faces.append(ids)
    if not faces:
        raise ValueError(f"{path}: no faces to measure")
    v = np.array(verts, float)
    if not np.isfinite(v).all():
        raise ValueError(f"{path}: vertices must be finite")
    f = np.array(faces, int)
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    ln = np.linalg.norm(n, axis=1)
    nz = np.where(ln > 0, n[:, 2] / np.where(ln > 0, ln, 1.0), 0.0)
    is_top = nz > up_cos
    is_wall = (ln > 0) & (np.abs(nz) <= 1e-3)
    count: dict = {}
    directed: dict = {}
    for tri in f[is_top]:
        for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            k = (min(a, b), max(a, b))
            count[k] = count.get(k, 0) + 1
            directed[k] = (int(a), int(b))
    top_polys = [Polygon(v[t, :2]) for t in f[is_top]]
    tree = STRtree(top_polys) if top_polys else None
    open_edges = [k for k, c in count.items() if c == 1]
    probes = []
    for k in open_edges:
        a, b = directed[k]
        d = v[b, :2] - v[a, :2]
        probes.append((v[a, :2] + v[b, :2]) / 2 + np.array([d[1], -d[0]]) / (float(np.hypot(*d)) or 1.0) * 1e-4)
    covered = set()
    if probes and tree is not None:
        hit = tree.query(_pts(np.array(probes)), predicate="intersects")
        covered = {open_edges[i] for i in hit[0].tolist()}
    outer_set = [k for k in open_edges if k not in covered]
    if rings == "outer" and outer_set:
        shell = unary_union([p.buffer(0) for p in top_polys])
        ext = unary_union([LineString(p.exterior.coords) for p in gc._polys(shell)])
        outer_set = [k for k in outer_set if ext.distance(_pts((v[k[0], :2] + v[k[1], :2]) / 2)) <= xy_tol]
    walls = np.nonzero(is_wall)[0]
    wtree = STRtree([LineString(v[f[i], :2]).envelope.buffer(xy_tol) for i in walls]) if len(walls) else None

    def depth_at(p_xy, z_top, u, side, reach):
        """Covered depth below ``z_top`` at ``p_xy`` by walls in the vertical plane of the edge with unit plan
        direction ``u``, as the one-sided limit from ``side`` (+1 towards b, -1 towards a): a wall counts only when
        it extends more than ``reach`` from the station to that side. A perpendicular wall of the neighbour edge
        also contains the corner line, and the next quad's full-depth side hides a shallow vertex of this quad;
        neither may count (#1738 r2 P1-1)."""
        if wtree is None:
            return 0.0
        spans = []
        for wi in wtree.query(_pts(p_xy)).tolist():
            P = v[f[walls[wi]]]
            pairs = [P[j, :2] - P[i, :2] for i, j in ((0, 1), (1, 2), (0, 2))]
            h = max(pairs, key=lambda w: float(np.linalg.norm(w)))  # longest plan span: stable wall direction
            hl = float(np.linalg.norm(h))
            if hl < 1e-9:
                continue
            h = h / hl
            if abs(float(h[0] * u[1] - h[1] * u[0])) > 1e-3:
                continue  # not parallel to the edge: another edge's wall
            q = p_xy - P[0, :2]
            if abs(float(h[0] * q[1] - h[1] * q[0])) > xy_tol:
                continue  # not in this wall's vertical plane
            su = (P[:, :2] - p_xy) @ u  # one-sided limit: the wall must extend from the station towards ``side``
            if (side > 0 and su.max() <= reach) or (side < 0 and su.min() >= -reach):
                continue
            s = (P[:, :2] - P[0, :2]) @ h
            sp = float((p_xy - P[0, :2]) @ h)
            zs = []
            for i, j in ((0, 1), (1, 2), (2, 0)):
                s0, s1 = s[i], s[j]
                if min(s0, s1) - xy_tol <= sp <= max(s0, s1) + xy_tol:
                    if abs(s1 - s0) < 1e-9:
                        zs += [P[i, 2], P[j, 2]]
                    else:
                        t = min(1.0, max(0.0, (sp - s0) / (s1 - s0)))
                        zs.append(P[i, 2] + t * (P[j, 2] - P[i, 2]))
            if zs:
                spans.append((min(zs), max(zs)))
        low = z_top
        for lo, hi in sorted(spans, key=lambda s: -s[1]):  # walk down while the spans touch
            if hi >= low - 1e-6:
                low = min(low, lo)
        return float(z_top - low)

    def stations(a, b):
        """Edge ends + every wall vertex on the edge's vertical plane + midpoints between them (#1738 r1 P1-1).

        Between two consecutive wall-vertex stations every wall span is linear in s, so a gap (a removed quad,
        a shallow vertex) shows at a station or at the midpoint; three fixed samples missed inner quads."""
        e = v[b, :2] - v[a, :2]
        el = float(np.linalg.norm(e))
        ts = {0.0, 1.0}
        if wtree is not None and el > 1e-9:
            u = e / el
            for wi in wtree.query(LineString([v[a, :2], v[b, :2]]).buffer(xy_tol)).tolist():
                for q in v[f[walls[wi]], :2] - v[a, :2]:
                    if abs(float(u[0] * q[1] - u[1] * q[0])) <= xy_tol:
                        t = float(q @ u) / el
                        if 0.0 < t < 1.0:
                            ts.add(round(t, 9))
        ts = sorted(ts)
        return ts + [(t0 + t1) / 2 for t0, t1 in zip(ts, ts[1:])]

    gaps, drops = [], []
    for a, b in outer_set:
        d = []
        e = v[b, :2] - v[a, :2]
        el = float(np.linalg.norm(e))
        u = e / (el or 1.0)
        for t in stations(a, b):
            p = v[a] + t * (v[b] - v[a])
            # a side exists while the edge continues that way; the wall must reach min(xy_tol, half the rest)
            sides = [(s, min(xy_tol, r / 2)) for s, r in ((-1, t * el), (1, (1 - t) * el)) if r > 1e-12]
            d.append(min(depth_at(p[:2], float(p[2]), u, s, r) for s, r in sides) if sides else 0.0)
        drop = min(d)
        drops.append(drop)
        if drop < drop_m - 1e-6:
            gaps.append({"edge": [int(a), int(b)], "reason": "no skirt wall" if drop <= 1e-9 else f"drop < {drop_m} m",
                         "drop_m": round(drop, 6), "xy": v[a, :2].round(3).tolist()})
    top = int(is_top.sum())
    status = "pass" if top and outer_set and not gaps else "fail"
    return {"file": str(path), "drop_required_m": drop_m, "rings": rings, "status": status, "top_faces": top,
            "outer_edges": len(outer_set), "gaps": gaps[:20], "gap_count": len(gaps),
            "min_drop_m": round(min(drops), 6) if drops else None,
            "median_drop_m": round(float(np.median(drops)), 6) if drops else None}


def _retained(flat_xy: np.ndarray, xy: np.ndarray, tol: float) -> dict:
    keys = {tuple(k) for k in np.round(xy / tol).astype(np.int64).tolist()}
    fk = np.round(flat_xy / tol).astype(np.int64).tolist()
    lost = [i for i, k in enumerate(fk) if tuple(k) not in keys]
    return {"flat": len(fk), "missing": len(lost)}


# ---------------------------------------------------------------- output (OBJ + JSON) and readback


MATERIAL_KEYS = {"library", "decision", "by_cover"}
COVER_MATERIAL_KEYS = {"diffuse", "recolour", "reason"}
RECOLOUR = ("cover-colour",)  # tint the library map so its mean RGB = the cover ID colour (hatch background)


def resolve_materials(materials: dict, covers: list[Cover]) -> list[dict]:
    """Spec ``materials`` -> one binding per cover (fail closed, before any build or write; #1315 V005).

    ``{"library": DIR, "decision": "who/when/what", "by_cover": {"<id>": {"diffuse": "rel/path.png",
    "recolour": "cover-colour"?, "reason"?}}}``. Every cover ID needs a library diffuse file inside DIR; nothing
    is picked by the core."""
    if not isinstance(materials, dict) or set(materials) - MATERIAL_KEYS:
        raise ValueError(f"materials: keys {sorted(MATERIAL_KEYS)} only, got {materials!r}")
    if not str(materials.get("decision", "")).strip():
        raise ValueError("materials: decision (who approved the cover -> library mapping) is required")
    lib = Path(str(materials.get("library", "")))
    if not str(materials.get("library", "")).strip() or not lib.is_dir():
        raise ValueError(f"materials: library {lib} is not a directory")
    rows = materials.get("by_cover")
    if not isinstance(rows, dict):
        raise ValueError("materials: by_cover must map cover ID -> binding")
    ids = {str(c.id) for c in covers}
    if set(rows) - ids:
        raise ValueError(f"materials: by_cover names unknown cover IDs {sorted(set(rows) - ids)}")
    out = []
    for c in sorted(covers, key=lambda c: c.id):
        row = rows.get(str(c.id))
        if not isinstance(row, dict) or not row.get("diffuse"):
            raise ValueError(f"materials: cover {c.id} {c.name} has no library diffuse (ask the user, #1315)")
        if set(row) - COVER_MATERIAL_KEYS:
            raise ValueError(f"materials: cover {c.id} unknown keys {sorted(set(row) - COVER_MATERIAL_KEYS)}")
        recolour = row.get("recolour")
        if recolour is not None and recolour not in RECOLOUR:
            raise ValueError(f"materials: cover {c.id} recolour {recolour!r} not in {RECOLOUR}")
        src = (lib / row["diffuse"]).resolve()
        if not src.is_relative_to(lib.resolve()):
            raise ValueError(f"materials: cover {c.id} diffuse {row['diffuse']} must lie inside the library")
        if not src.is_file():
            raise ValueError(f"materials: cover {c.id} diffuse {src} does not exist")
        out.append({"cover": c, "source": src, "diffuse": row["diffuse"], "recolour": recolour,
                    "reason": row.get("reason")})
    return out


def _recoloured(rgb: np.ndarray, target) -> np.ndarray:
    """Keep the map's luminance pattern, move its mean to ``target``: per channel ``t + k * (lum - mean lum)``,
    contrast ``k <= 1`` shrunk so the 0.5-99.5 % luminance range fits 0..255 (a channel at 0 or 255 stays
    flat), then clipped with mean re-centring."""
    t = np.asarray(target, dtype=np.float64)
    lum = rgb.astype(np.float64) @ np.array([0.2126, 0.7152, 0.0722])
    dev = lum - lum.mean()
    lo, hi = np.percentile(dev, [0.5, 99.5])
    k = np.array([min(1.0, (255 - c) / hi if hi > 0 else 1.0, c / -lo if lo < 0 else 1.0) for c in t])
    out = t + k * dev[..., None]
    for _ in range(6):
        out = np.clip(out + (t - out.reshape(-1, 3).mean(0)), 0, 255)
    return np.rint(out).astype(np.uint8)


def write_materials(folder: Path, prefix: str, bindings: list[dict], tiles: list[dict]) -> dict:
    """``<prefix>.mtl`` (one material per cover slot, map_Kd -> a PNG beside it) + the diffuse PNGs."""
    from PIL import Image
    lines, slots = [f"# {prefix}: cover -> library diffuse (#1315)"], []
    by_slot = {slot_name(b["cover"]): b for b in bindings}
    for row in tiles:
        slot, name, tex = row["slot"], row["material"], row["diffuse"]
        b = by_slot[slot]
        with Image.open(b["source"]) as im:
            rgb = np.asarray(im.convert("RGB"))
        if b["recolour"] == "cover-colour":
            rgb = _recoloured(rgb, b["cover"].colour)
        Image.fromarray(rgb, "RGB").save(folder / tex)
        lines += [f"newmtl {name}", "Kd 1.000000 1.000000 1.000000", f"map_Kd {tex}", ""]
        slots.append({"slot": slot, "material": name, "texture": tex, "library_file": b["diffuse"],
                      "library_sha256": sha256(b["source"]), "texture_sha256": sha256(folder / tex),
                      "size_px": [int(rgb.shape[1]), int(rgb.shape[0])], "recolour": b["recolour"],
                      "target_rgb": list(b["cover"].colour) if b["recolour"] else None,
                      "mean_rgb": [round(float(v), 2) for v in rgb.reshape(-1, 3).mean(0)],
                      "reason": b["reason"]})
    (folder / f"{prefix}.mtl").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return {"mtl": f"{prefix}.mtl", "slots": slots}


def read_mtl(path: Path) -> dict:
    """Material -> map_Kd of a written MTL."""
    out, cur = {}, None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        head, _, rest = line.strip().partition(" ")
        if head == "newmtl":
            cur = rest.strip()
        elif head == "map_Kd" and cur:
            out[cur] = rest.strip()
    return out


def obj_material(prefix: str, slot: str) -> str:
    """OBJ ``usemtl`` name of a cover slot, as ``write_obj`` writes it."""
    return f"M_{prefix.removeprefix('SM_')}_{slot}"


def _obj_face_order(mesh: gc.Mesh, slots: list) -> list[tuple[str, list[int]]]:
    """``write_obj`` face order: (group name, mesh face indices sorted by slot order, then index) per group."""
    order = {s: i for i, s in enumerate(slots)}
    groups = [("ground" if lv == 0 else f"ground_inset{lv}", mesh.level == lv)
              for lv in sorted({int(v) for v in mesh.level if v >= 0})] + [("skirt", mesh.level < 0)]
    return [(gname, sorted((int(i) for i in np.nonzero(mask)[0]), key=lambda i: (order[mesh.slot[i]], i)))
            for gname, mask in groups]


def write_obj(path: Path, mesh: gc.Mesh, slots: list, prefix: str, origin: str, mtllib: str | None = None) -> None:
    lines = [f"# {origin}"] + ([f"mtllib {mtllib}"] if mtllib else []) + [f"o {prefix}"]
    lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in mesh.verts]
    vt = 1
    for gname, idx in _obj_face_order(mesh, slots):
        lines.append(f"g {gname}")
        current = None
        for i in idx:
            if mesh.slot[i] != current:
                current = mesh.slot[i]
                lines.append(f"usemtl {obj_material(prefix, current)}")
            for u, v in mesh.uv[i]:
                lines.append(f"vt {u:.7f} {v:.7f}")
            f = mesh.faces[i] + 1
            lines.append(f"f {f[0]}/{vt} {f[1]}/{vt + 1} {f[2]}/{vt + 2}")
            vt += 3
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _obj_faces(path: Path, verts: list):
    """Lazy OBJ face reader shared by ``read_obj`` and ``udim_seam_comparison``: appends ``v`` rows to ``verts``
    and yields ``(group, material, vertex indices, corner UVs)`` per triangle in file order."""
    uvs, group, mat = [], None, None
    for lineno, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        head, _, rest = line.partition(" ")
        if head == "v":
            verts.append([float(t) for t in rest.split()])
        elif head == "vt":
            uvs.append([float(t) for t in rest.split()])
        elif head == "g":
            group = rest
        elif head == "usemtl":
            mat = rest
        elif head == "f":
            corners = [c.split("/") for c in rest.split()]
            if len(corners) != 3:
                raise ValueError(f"{path}:{lineno}: non-triangle face {rest!r}")
            vis, us = [], []
            for corner in corners:
                try:
                    vi, ti = map(int, corner)
                except ValueError as exc:
                    raise ValueError(f"{path}:{lineno}: invalid face indices {'/'.join(corner)!r}") from exc
                # Site OBJ exports use positive one-based indices into preceding rows.
                if not 1 <= vi <= len(verts):
                    raise ValueError(f"{path}:{lineno}: vertex index {vi} outside 1..{len(verts)}")
                if not 1 <= ti <= len(uvs):
                    raise ValueError(f"{path}:{lineno}: texture index {ti} outside 1..{len(uvs)}")
                vis.append(vi - 1)
                us.append(uvs[ti - 1])
            yield group, mat, vis, us


def read_obj(path: Path) -> dict:
    """Readback of a written OBJ: vertices, per group Z, per material UDIM tiles, triangle count."""
    verts, groups, tiles, tris = [], {}, {}, 0
    for group, mat, vis, us in _obj_faces(path, verts):
        tris += 1
        groups.setdefault(group, set()).update(vis)
        # UDIM owner: udimtile_core (via ground_cake); a face crossing its tile raises here
        tiles.setdefault(mat, set()).add(gc._udimtile.face_tile(us, strict=True))
    arr = np.array(verts, float)
    for v in arr.ravel():
        if not math.isfinite(v):
            raise ValueError(f"{path}: non-finite vertex value")
    level_of: dict = {}
    for g, ix in groups.items():
        if g != "ground" and not (g or "").startswith("ground_inset"):
            continue
        lv = 0 if g == "ground" else int(g.removeprefix("ground_inset"))
        for i in ix:
            if level_of.setdefault(i, lv) != lv:
                raise ValueError(f"{path}: vertex {i + 1} in ground levels {level_of[i]} and {lv}")
    return {"vertices": len(verts), "triangles": tris,
            "z": {g: [float(arr[sorted(ix), 2].min()), float(arr[sorted(ix), 2].max())] for g, ix in groups.items()},
            "z_values": {g: arr[sorted(ix), 2].tolist() for g, ix in groups.items()},
            "points": [(*arr[i].tolist(), lv) for i, lv in sorted(level_of.items())],
            "tiles": {m: sorted(t) for m, t in tiles.items()}}


UDIM_SEAM_SCOPE = (
    "#1948 diagnostic: the two existing UDIM classifiers on the final in-memory mesh (after the skirt, the input "
    "of stages.textures) and on the saved final OBJ (the input of readback.tiles), same faces matched in write "
    "order. Not a verdict: stages.textures, udim_assignment and readback.tiles keep their own results and this "
    "section adds no geometry failure. Not compared with the flat stage.")
UDIM_SEAM_CLASSIFIERS = {
    "containment": "ground_cake.uv_tile_report (closed tile from floor(min UV + 1e-9); used by stages.textures)",
    "centroid_strict": "udimtile_core.face_tile(strict=True, tol=FACE_TOL) (centroid tile, corners within tol; "
                       "used by readback.tiles via read_obj)"}
UDIM_SEAM_NOT_EVIDENCE = [
    "FBX readback is a separate contract (tools/blender/ground_json_to_fbx.py readback, #1921); no FBX is read here",
    "pre/post-relief UV parity: stages.relief.uv_parity stays not_measured; neither this comparison nor a tile "
    "label proves parity",
    "which classifier is the production authority at a tile seam (not decided, #1948)"]


def _containment_label(uv3: np.ndarray):
    one = gc.uv_tile_report(uv3[None])
    if one["straddling"]:
        return "straddling"
    return "outside_udim_range" if one["outside_udim_range"] else one["tiles"][0]


def _centroid_label(uv3):
    try:
        return gc._udimtile.face_tile([tuple(p) for p in np.asarray(uv3, float).tolist()], strict=True)
    except gc._udimtile.UdimCrossTileError:
        return "crossing"
    except gc._udimtile.UdimDomainError:
        return "outside_udim_domain"


def _seam_facts(uv: np.ndarray, centroid: list) -> dict:
    rep = gc.uv_tile_report(uv)
    return {"containment": {k: rep[k] for k in ("triangles", "straddling", "outside_udim_range", "tiles")},
            "centroid_strict": {"triangles": len(centroid), "crossing": centroid.count("crossing"),
                                "outside_udim_domain": centroid.count("outside_udim_domain"),
                                "tiles": sorted({c for c in centroid if isinstance(c, int)})}}


def udim_seam_comparison(mesh: gc.Mesh, slots: list, prefix: str, obj_path: Path, examples: int = 10) -> dict:
    """#1948: compare the existing UDIM classifiers on the in-memory mesh and on its written OBJ (diagnostic).

    ``classifier_disagreement`` counts faces where ``containment`` and ``centroid_strict`` give a different tile
    (a tile vs a rejection counts; two rejections agree) on the SAME basis; ``serialization_change`` counts faces
    whose label of ONE classifier changes between the in-memory UV and the OBJ ``vt`` text. ``status`` is
    ``agree`` / ``differs`` (never ``pass``), or ``not_available`` with a reason when the OBJ is missing, holds
    non-finite UV, or is not the same surface (face count, write order, vertex indices or material names)."""
    base = {"scope": UDIM_SEAM_SCOPE, "classifiers": UDIM_SEAM_CLASSIFIERS, "not_evidence_of": UDIM_SEAM_NOT_EVIDENCE,
            "basis": {"in_memory": "final mesh after the skirt, float64 UV (stages.textures input)",
                      "obj": f"{Path(obj_path).name} vt rows as written (%.7f) and parsed (readback.tiles input)"}}

    def unavailable(reason):
        return {**base, "status": "not_available", "reason": reason}
    uv = np.asarray(mesh.uv, float).reshape(-1, 3, 2)
    if not len(uv) or not len(uv) == len(mesh.faces) == len(mesh.slot):
        return unavailable(f"in-memory mesh has {len(uv)} UV rows for {len(mesh.faces)} triangles: no evidence")
    if not np.isfinite(uv).all():
        return unavailable("non-finite in-memory UV")
    if not Path(obj_path).is_file():
        return unavailable(f"OBJ {obj_path} is missing")
    unmapped = sorted(set(mesh.slot) - set(slots))
    if unmapped:
        return unavailable(f"in-memory slots {unmapped} are not in the OBJ slot order")
    order = [i for _, idx in _obj_face_order(mesh, slots) for i in idx]
    try:
        faces = list(_obj_faces(obj_path, []))
    except (ValueError, IndexError) as exc:
        return unavailable(f"OBJ unreadable: {exc}")
    if len(faces) != len(order):
        return unavailable(f"OBJ has {len(faces)} triangles, the in-memory mesh {len(order)}: not the same surface")
    obj_uv = np.array([us for *_, us in faces], float).reshape(-1, 3, 2) if faces else np.zeros((0, 3, 2))
    if not np.isfinite(obj_uv).all():
        return unavailable("non-finite OBJ UV")
    for k, ((_, mat, vis, _), i) in enumerate(zip(faces, order)):
        if mat != obj_material(prefix, mesh.slot[i]):
            return unavailable(f"OBJ face {k + 1} material {mat!r} != {obj_material(prefix, mesh.slot[i])!r}")
        if vis != [int(v) for v in mesh.faces[i]]:
            return unavailable(f"OBJ face {k + 1} vertex indices {vis} != mesh face {i}: not the same surface")
    mem_uv = uv[order]
    labels = {b: {"containment": [_containment_label(a) for a in arr], "centroid_strict": [_centroid_label(a) for a in arr]}
              for b, arr in (("in_memory", mem_uv), ("obj", obj_uv))}

    def disagree(b, k):
        a, c = labels[b]["containment"][k], labels[b]["centroid_strict"][k]
        return (a if isinstance(a, int) else None) != (c if isinstance(c, int) else None)
    by_mat: dict = {}
    for k, i in enumerate(order):
        by_mat.setdefault(obj_material(prefix, mesh.slot[i]), []).append(k)
    by_material = {m: {"slot": mesh.slot[order[ks[0]]], **{
        b: _seam_facts(arr[ks], [labels[b]["centroid_strict"][k] for k in ks])
        for b, arr in (("in_memory", mem_uv), ("obj", obj_uv))}} for m, ks in by_mat.items()}
    delta = np.abs(mem_uv - obj_uv).max(axis=(1, 2))
    rows, cd, sc = [], {"in_memory": 0, "obj": 0}, {"containment": 0, "centroid_strict": 0}
    for k, i in enumerate(order):
        kind = []
        for b in cd:
            if disagree(b, k):
                cd[b] += 1
                if "classifier_disagreement" not in kind:
                    kind.append("classifier_disagreement")
        for c in sc:
            if labels["in_memory"][c][k] != labels["obj"][c][k]:
                sc[c] += 1
                if "serialization_change" not in kind:
                    kind.append("serialization_change")
        if kind and len(rows) < examples:
            rows.append({"obj_face": k + 1, "mesh_face": int(i), "material": obj_material(prefix, mesh.slot[i]),
                         "kind": kind, **{b: {c: labels[b][c][k] for c in sc} for b in cd},
                         "uv_in_memory": mem_uv[k].tolist(), "uv_obj": obj_uv[k].tolist()})
    return {**base, "status": "differs" if any(cd.values()) or any(sc.values()) else "agree",
            "triangles": len(order), "by_material": by_material, "classifier_disagreement": cd,
            "serialization_change": {**sc, "faces_uv_changed": int((delta > 0).sum()),
                                     "max_abs_uv_delta": float(delta.max())},
            "examples": rows}


def ground_points(back: dict, origin_xy) -> list:
    """Ground-top vertices of a ``read_obj`` result in source XY: ``(x + ox, y + oy, z, level)``."""
    ox, oy = (_finite("origin_xy", v) for v in origin_xy)
    if not back.get("points"):
        raise ValueError("OBJ has no ground group: nothing to check (export the site with `dt ground site`)")
    return [(x + ox, y + oy, z, lv) for x, y, z, lv in back["points"]]


def relief_z_at(relief_xyz, margin: float = 0.001, origin_xy=(0.0, 0.0)):
    """Absolute relief sampler for the project zero check: TIN of the source points (no extrapolation; at most
    ``margin`` outside, the noding snap of ``build_site``). Returns ``f(list of (x, y)) -> list of Z or None``.
    The TIN is built around ``origin_xy`` (as in ``build_site``) so that large source XY stay well conditioned."""
    ox, oy = (_finite("origin_xy", v) for v in origin_xy)
    pts = []
    for p in relief_xyz:
        if len(p) != 3:
            raise ValueError(f"relief point {p!r}: expected (x, y, z)")
        x, y, z = (_finite("relief point", v) for v in p)
        pts.append((x - ox, y - oy, z))
    tin = gc.build_tin(pts, peel_slivers=True)  # relief stage: no sub-grid border slivers (#1315)
    if tin.contradictory:
        raise ValueError(f"{len(tin.contradictory)} relief points with the same XY and other Z, first "
                         f"{tin.contradictory[0]}: resolve the source marks, no average")
    sampler = SnapSampler(tin, _finite("margin", margin))

    def at(xy):
        z, hit = sampler.sample(np.asarray(list(xy), float).reshape(-1, 2) - [ox, oy])
        return [float(v) if h else None for v, h in zip(z, hit)]
    return at


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_spec(path: Path) -> dict:
    """Strict JSON: duplicate keys and NaN / Infinity refused."""
    def pairs(rows):
        d = {}
        for k, v in rows:
            if k in d:
                raise ValueError(f"duplicate key {k!r} in {path}")
            d[k] = v
        return d

    def bad(token):
        raise ValueError(f"non-finite JSON value {token} in {path}")
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=pairs, parse_constant=bad)


# ---------------------------------------------------------------- DXF adapter (ezdxf)


def hatch_polygon(hatch, chord: float) -> Polygon:
    """Hatch boundary paths -> polygon by symmetric difference of the rings (nesting); invalid ring = error."""
    from ezdxf.path import from_hatch
    result = Polygon()
    for path in from_hatch(hatch):
        pts = [(v.x, v.y) for v in path.flattening(chord)]
        ring = Polygon(pts)
        if len(pts) < 3 or not ring.is_valid:
            raise ValueError(f"hatch {hatch.dxf.handle}: invalid boundary ring (not repaired)")
        result = result.symmetric_difference(ring)
    if result.is_empty:
        raise ValueError(f"hatch {hatch.dxf.handle}: empty region")
    return result


def hatch_colour(hatch, spec_colour=None) -> tuple[tuple, str]:
    """ID colour = hatch background colour (bgcolor), never the pattern line colour; else the spec colour."""
    bg = getattr(hatch, "bgcolor", None)
    if bg is not None:
        rgb = (int(bg[0]), int(bg[1]), int(bg[2]))
        return rgb, "hatch-bgcolor"
    if spec_colour is None:
        raise ValueError(f"hatch {hatch.dxf.handle} has no background colour: state the ID colour in the site spec"
                         " (colour + colour_reason); the pattern line colour is not used (hatch-colours)")
    return tuple(spec_colour), "spec"


def _chain_matrices(doc, chain, owner_prefix: str):
    """Resolve an outermost-first INSERT chain into validated transform matrices (outermost-first).

    ``owner_prefix`` prefixes chain-level errors (``hatch 1A2`` or ``relief block NAME``); INSERT-level
    errors keep their ``INSERT <handle>`` prefix. Returns ``(matrices, final_owner)`` where ``final_owner``
    is the block-record handle of the block the last INSERT references (the block that owns the placed
    entity). Non-uniform XY scales, singular/zero scales, tilted placements and non-finite values are
    named errors (the covers-path conventions).
    """
    from ezdxf.math import Vec3

    if not isinstance(chain, list):
        raise ValueError(f"{owner_prefix}: insert_chain must be a list")
    owner = doc.modelspace().block_record_handle
    matrices = []
    for ref in chain:
        if isinstance(ref, str):
            handle, cell = ref, None
        elif isinstance(ref, dict) and set(ref) <= {"handle", "cell"}:
            handle, cell = ref.get("handle"), ref.get("cell")
        else:
            raise ValueError(f"{owner_prefix}: unsupported INSERT reference {ref!r}")
        ins = doc.entitydb.get(handle) if isinstance(handle, str) else None
        if ins is None or ins.dxftype() != "INSERT":
            raise ValueError(f"INSERT {handle!r}: not an INSERT in the DXF")
        if ins.dxf.owner != owner:
            raise ValueError(f"INSERT {handle}: broken insert_chain owner")
        block = ins.block()
        if block is None:
            raise ValueError(f"INSERT {handle}: missing block {ins.dxf.name}")
        owner = block.block_record_handle
        nr, nc = ins.dxf.row_count, ins.dxf.column_count
        if nr < 1 or nc < 1:
            raise ValueError(f"INSERT {handle}: invalid MINSERT counts {nr}, {nc}")
        if nr > 1 or nc > 1 or cell is not None:
            if (not isinstance(cell, list) or len(cell) != 2
                    or any(type(v) is not int for v in cell)
                    or not (0 <= cell[0] < nr and 0 <= cell[1] < nc)):
                raise ValueError(f"INSERT {handle}: MINSERT requires cell [row, column] within {nr} x {nc}")
        for name in ("xscale", "yscale", "zscale", "rotation", "row_spacing", "column_spacing"):
            _finite(f"INSERT {handle} {name}", ins.dxf.get(name, ins.DXFATTRIBS.get(name).default))
        if abs(ins.dxf.xscale) != abs(ins.dxf.yscale):
            raise ValueError(f"INSERT {handle}: non-uniform XY scale")
        if not all(math.isfinite(v) for v in (*ins.dxf.insert, *ins.dxf.extrusion)):
            raise ValueError(f"INSERT {handle}: non-finite insert/extrusion")
        if cell is not None:
            # ezdxf.multi_insert semantics: spacing in OCS, rotated but NOT scaled.
            placed = ins.copy()
            offset = Vec3(cell[1] * ins.dxf.column_spacing, cell[0] * ins.dxf.row_spacing)
            placed.dxf.insert += offset.rotate_deg(ins.dxf.rotation)
        else:
            placed = ins
        matrix = placed.matrix44()
        u, v = matrix.transform_direction(Vec3(1, 0, 0)), matrix.transform_direction(Vec3(0, 1, 0))
        scale = u.magnitude
        if (not all(math.isfinite(x) for x in matrix) or scale == 0 or v.magnitude == 0
                or ins.dxf.zscale == 0
                or not math.isclose(scale, v.magnitude, rel_tol=1e-12, abs_tol=0.0)
                or abs(u.dot(v)) > 1e-12 * scale * v.magnitude
                or abs(u.z) > 1e-12 * scale or abs(v.z) > 1e-12 * scale):
            raise ValueError(f"INSERT {handle}: non-uniform, singular or unsupported non-planar transform")
        matrices.append(matrix)
    return matrices, owner


def _placed_hatch_paths(doc, hatch, chain, chord):
    """Resolve an outermost-first INSERT chain, then flatten in world units (including MINSERT cells)."""
    from ezdxf.path import from_hatch

    matrices, owner = _chain_matrices(doc, chain, f"hatch {hatch.dxf.handle}")
    if hatch.dxf.owner != owner:
        raise ValueError(f"hatch {hatch.dxf.handle}: insert_chain does not place its block definition")
    for path in from_hatch(hatch):
        for matrix in reversed(matrices):
            path = path.transform(matrix)
        pts = list(path.flattening(chord))
        if not pts or not all(math.isfinite(x) for p in pts for x in p):
            raise ValueError(f"hatch {hatch.dxf.handle}: non-finite or empty transformed boundary")
        if any(abs(p.z - pts[0].z) > 1e-9 for p in pts):
            raise ValueError(f"hatch {hatch.dxf.handle}: unsupported non-planar boundary")
        yield pts


def _even_odd_ring(xy):
    """Node existing segments without snapping; retain every positive-area odd-parity face [D343]."""
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union

    if xy[0] != xy[-1]:
        xy = [*xy, xy[0]]
    faces = []
    for face in polygonize(unary_union(LineString(xy))):
        x, y = face.representative_point().coords[0]
        odd = False
        for (ax, ay), (bx, by) in zip(xy, xy[1:]):
            if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                odd = not odd
        if odd and face.area > 0:
            faces.append(face)
    return unary_union(faces)


def _placed_hatch_polygon(doc, hatch, chain, chord, self_touching=None):
    result = Polygon()
    for pts in _placed_hatch_paths(doc, hatch, chain, chord):
        xy = [(p.x, p.y) for p in pts]
        ring = Polygon(xy)
        if not ring.is_valid and self_touching == "even-odd":
            ring = _even_odd_ring(xy)
        if len(pts) < 3 or not ring.is_valid or ring.is_empty or not math.isfinite(ring.area):
            raise ValueError(f"hatch {hatch.dxf.handle}: invalid transformed boundary ring (not repaired)")
        result = result.symmetric_difference(ring)
    if result.is_empty or not result.is_valid or not math.isfinite(result.area):
        raise ValueError(f"hatch {hatch.dxf.handle}: empty or invalid transformed region")
    return result


def covers_from_dxf(doc, rows: list, chord: float) -> list[Cover]:
    """String modelspace handles or {handle, insert_chain} references; repeated hatch identity is refused."""
    chord = _finite("chord", chord, positive=True)
    if not isinstance(rows, list) or not rows:
        raise ValueError("no covers: expected a non-empty list")
    covers, seen = [], {}
    msp = doc.modelspace()
    for row in rows:
        allowed = {"id", "name", "hatches", "colour", "colour_reason", "self_touching"}
        if not isinstance(row, dict) or set(row) - allowed:
            raise ValueError(f"unsupported cover row or keys: {row!r}")
        handles = row.get("hatches") or []
        if not handles:
            raise ValueError(f"cover {row.get('id')}: no hatch handles")
        polys, colours = [], []
        for ref in handles:
            if isinstance(ref, str):
                h, chain = ref.upper(), []
            elif isinstance(ref, dict) and set(ref) == {"handle", "insert_chain"} and isinstance(ref["handle"], str):
                h, chain = ref["handle"].upper(), ref["insert_chain"]
            else:
                raise ValueError(f"cover {row.get('id')}: unsupported hatch reference {ref!r}")
            if h in seen:
                raise ValueError(f"hatch {h} listed by covers {seen[h]} and {row.get('id')}")
            seen[h] = row.get("id")
            e = doc.entitydb.get(h)
            if e is None or e.dxftype() != "HATCH":
                raise ValueError(f"cover {row.get('id')}: handle {h} is not a HATCH in the DXF")
            if not chain and e.dxf.owner != msp.block_record_handle:
                raise ValueError(f"hatch {h} is inside a block definition: give its insert_chain")
            if "colour" in row and not row.get("colour_reason"):
                raise ValueError(f"cover {row.get('id')}: spec colour needs colour_reason")
            colours.append(hatch_colour(e, row.get("colour")))
            policy = row.get("self_touching")
            if policy is not None and policy != "even-odd":
                raise ValueError(f"cover {row.get('id')}: unsupported self_touching {policy!r}")
            g = _placed_hatch_polygon(doc, e, chain, chord, policy)
            polys += list(getattr(g, "geoms", [g]))
        if len({c for c, _ in colours}) != 1:
            raise ValueError(f"cover {row.get('id')}: hatches have different background colours {colours}")
        covers.append(Cover(row.get("id"), row.get("name"), polys, colours[0][0], colours[0][1], list(handles)))
    return covers


def relief_from_spec(spec_path: Path) -> tuple[list, dict]:
    """Relief points (absolute) of a site spec: the spec's DXF (sha256 checked) and relief selector."""
    spec = load_spec(spec_path)
    for key in ("dxf", "relief"):
        if not isinstance(spec.get(key), dict):
            raise ValueError(f"spec {spec_path} misses {key!r}")
    dxf = Path(spec["dxf"]["path"])
    digest = sha256(dxf)
    if digest != spec["dxf"].get("sha256"):
        raise ValueError(f"DXF sha256 {digest} != spec {spec['dxf'].get('sha256')}")
    import ezdxf
    return relief_from_dxf(ezdxf.readfile(str(dxf)), spec["relief"]), spec


def relief_from_dxf(doc, spec: dict, chord: float = 0.01) -> list:
    """Planning marks (INSERT names) and design contours (layers), in model space or in a placed block.

    Model space (no ``block``) is read directly and is unchanged. A ``block`` is placed by an explicit
    outermost-first ``insert_chain`` (the covers-path conventions) and its marks/contours are transformed
    into modelspace XYZ, so an identity INSERT gives unchanged coordinates. Reading a block definition in
    its own local coordinates is an explicit opt-in via ``definition_only: true`` (no placement consulted).
    A ``block`` with neither selector refuses and lists the INSERT handles that place it; never silently
    assume identity placement. Non-finite source or transformed points are an error.
    """
    from ezdxf.math import Vec3
    from ezdxf.path import make_path
    name = spec.get("block")
    chain = spec.get("insert_chain")
    definition_only = spec.get("definition_only")
    if definition_only is not None and not isinstance(definition_only, bool):
        raise ValueError(f"relief: definition_only must be true/false, got {definition_only!r}")
    if name is None:
        if chain is not None or definition_only is not None:
            raise ValueError("relief: insert_chain / definition_only need a block")
        space = doc.modelspace()
        matrices = []
    else:
        block = doc.blocks.get(name)
        if block is None:
            raise ValueError(f"relief block {name!r} not in the DXF")
        if definition_only and chain is not None:
            raise ValueError("relief: definition_only and insert_chain are mutually exclusive")
        if not definition_only and chain is None:
            handles = sorted(e.dxf.handle for e in doc.modelspace()
                             if e.dxftype() == "INSERT" and e.dxf.name == name)
            if handles:
                raise ValueError(
                    f"relief block {name!r}: placement must be explicit; INSERT handles that place it: "
                    f"{', '.join(handles)} - give insert_chain (or definition_only: true for its local "
                    f"coordinates)")
            raise ValueError(f"relief block {name!r}: not placed in model space; give insert_chain or "
                             f"definition_only: true")
        if definition_only:
            matrices = []
        else:
            matrices, owner = _chain_matrices(doc, chain, f"relief block {name!r}")
            if owner != block.block_record_handle:
                raise ValueError(f"relief block {name!r}: insert_chain does not place this block definition")
        space = block
    inserts, layers = set(spec.get("insert_names") or []), set(spec.get("contour_layers") or [])
    if not inserts and not layers:
        raise ValueError("relief needs insert_names and/or contour_layers")
    pts = []
    for e in space:
        if e.dxftype() == "INSERT" and e.dxf.name in inserts:
            pts.append(tuple(e.dxf.insert))
        elif e.dxf.layer in layers and e.dxftype() in ("LWPOLYLINE", "POLYLINE", "LINE", "SPLINE"):
            pts += [tuple(p) for p in make_path(e).flattening(chord)]
    if matrices:
        out = []
        for p in pts:
            v = Vec3(*p)
            for matrix in reversed(matrices):
                v = matrix.transform(v)
            out.append((v.x, v.y, v.z))
        pts = out
    if not all(math.isfinite(x) for p in pts for x in p):
        raise ValueError(f"relief: non-finite point in {name or 'model space'}")
    if len(pts) < 3:
        raise ValueError(f"relief: {len(pts)} points found in {name or 'model space'}")
    return pts


def boundary_from_dxf(doc, handle: str) -> Polygon:
    e = doc.entitydb.get(handle)
    if e is None or e.dxftype() != "LWPOLYLINE":
        raise ValueError(f"boundary handle {handle} is not an LWPOLYLINE in the DXF")
    poly = Polygon([(p[0], p[1]) for p in e.get_points()])
    if not poly.is_valid or poly.is_empty:
        raise ValueError(f"boundary {handle} is not a valid closed polygon")
    return poly
