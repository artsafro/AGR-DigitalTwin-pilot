"""Plan contours + level heights of a building body: the shared "drawing" input of the building-body variants (#727).

Pattern: new-case: level bands and plan contours measured from a source mesh (stand-in for DWG plans + sections).

The benchmark set carries no DWG plan per object, so the drawing input is MEASURED from the benchmark source
mesh, the same way for every variant (this is what a plan + section give: a contour per storey and the level
heights). It is marked `"synthetic_drawing": true` in the JSON: it is not a drawing of the real object.

- Levels: z of horizontal faces (|n.z| >= 0.99) rounded to LEVEL_ROUND_M, kept when their area is at least
  LEVEL_MIN_SHARE of the largest such area; plus the lowest and highest vertex z; levels closer than
  LEVEL_MERGE_M merge into the lower one. A band is the span between two consecutive levels.
- Band contour: plan (XY) polygons from (a) the horizontal sections of every triangle at SECTION_FRACTIONS of
  the band height, grown by GAP_CLOSE_M (round, 2 segments per quarter), outer outlines filled, shrunk back by GAP_CLOSE_M - wall gaps
  (openings) up to 1.5 m close, inner rooms and courtyards are filled (limit) - and (b) the band's own caps (horizontal faces looking down at its bottom level or up
  at its top level); pieces below MIN_PIECE_M2 dropped (listed), the union simplified by SIMPLIFY_M. A band with no
  polygon is listed in `empty_bands` (no guess, no copy from the band below).

z0_snap (contours, default "off"): "off" leaves measured elevations unchanged. "on" runs
snap_band_z0, which rewrites an upper band's z0 to the point-domain top of its single lower
band, float32(float32(z0) + float32(z1 - z0)). Unknown z0_snap raises ValueError naming it.
"""
from __future__ import annotations

import copy
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient

LEVEL_ROUND_M = 0.05
LEVEL_MIN_SHARE = 0.05
LEVEL_MERGE_M = 0.5
SECTION_FRACTIONS = (0.05, 0.25, 0.5, 0.75, 0.95)
MIN_PIECE_M2 = 0.5
SIMPLIFY_M = 0.02
GAP_CLOSE_M = 0.75
PRECISION_M = 0.001  # coordinates snapped to 1 mm before the GEOS unions (robust and fast)
HORIZONTAL_NZ = 0.99


def soup(rb: dict) -> tuple[np.ndarray, np.ndarray]:
    """World vertices and fan triangles of every non-UCX mesh of a readback."""
    vs, ts, off = [np.zeros((0, 3))], [np.zeros((0, 3), np.int64)], 0
    for m in rb["meshes"]:
        if m["name"].upper().startswith("UCX_"):
            continue
        fg = m["face_geometry"]
        v = np.asarray(fg["vertices"], float).reshape(-1, 3)
        t = np.array([(p[0], p[i], p[i + 1]) for p in fg["polygons"] for i in range(1, len(p) - 1)],
                     np.int64).reshape(-1, 3)
        vs.append(v)
        ts.append(t + off)
        off += len(v)
    v, t = np.concatenate(vs), np.concatenate(ts)
    if not len(t):
        raise ValueError("source has no model triangle")
    if not np.isfinite(v).all():
        raise ValueError("source has a non-finite vertex")
    return v, t


def levels(v: np.ndarray, t: np.ndarray) -> list[float]:
    p = v[t]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    with np.errstate(invalid="ignore", divide="ignore"):
        nz = np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    hor = (nz >= HORIZONTAL_NZ) & (area > 0)
    acc: dict = {}
    for z, a in zip(np.round(p[hor, :, 2].mean(1) / LEVEL_ROUND_M) * LEVEL_ROUND_M, area[hor]):
        acc[round(float(z), 4)] = acc.get(round(float(z), 4), 0.0) + float(a)
    top = max(acc.values()) if acc else 0.0
    zs = sorted({round(float(v[:, 2].min()), 4), round(float(v[:, 2].max()), 4)} |
                {z for z, a in acc.items() if a >= LEVEL_MIN_SHARE * top})
    out = [zs[0]]
    for z in zs[1:]:
        if z - out[-1] >= LEVEL_MERGE_M:
            out.append(z)
    if out[-1] < zs[-1]:  # the top vertex level is never merged away: it ends the last band
        out[-1] = zs[-1]
    return out


def section(v: np.ndarray, t: np.ndarray, z: float) -> list[LineString]:
    p = v[t]
    d = p[:, :, 2] - z
    segs = []
    cross = (d.min(1) < 0) & (d.max(1) > 0)
    for tri, dd in zip(p[cross], d[cross]):
        pts = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (dd[i] < 0) != (dd[j] < 0):
                s = dd[i] / (dd[i] - dd[j])
                pts.append(tuple((tri[i] + s * (tri[j] - tri[i]))[:2]))
        if len(pts) == 2 and pts[0] != pts[1]:
            segs.append(LineString(pts))
    return segs


def section_segments(tris, z):
    """Segments where the plane z cuts each triangle (xy) - the Revit-crop plan section of the jobs' body hooks.

    Moved verbatim from jobs/garibaldi22/body-training-1619/hooks/floor_from_dump.py `section` (#2139 harvest): the
    G22 and POLY63-A hooks call it here. `tris` is an (n, 3, 3) array; a triangle that only touches the plane gives
    no segment unless two of its edges change sign; cuts shorter than 0.1 mm are dropped.
    """
    segs = []
    for t in tris:
        d = t[:, 2] - z
        if d.min() > 0 or d.max() < 0:
            continue
        pts = []
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]
            da, db = a[2] - z, b[2] - z
            if (da < 0) != (db < 0) and da != db:
                u = da / (da - db)
                pts.append((a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1])))
        if len(pts) == 2 and math.dist(*pts) > 1e-4:
            segs.append(pts)
    return segs


def pockets_of(poly, r, min_area=0.05):
    """Recesses of a plan contour [D341]: closing(poly, r) minus poly -> [(pocket, depth m, mouth length m)].

    Moved verbatim from jobs/garibaldi22/body-training-1619/hooks/envelope_check.py (#2139 harvest); G22
    `envelope_check` and POLY63-A `pockets_self` call it here. Pockets of area <= min_area are not listed.
    """
    closed = poly.buffer(r, join_style="mitre").buffer(-r, join_style="mitre")
    diff = closed.difference(poly)
    geoms = [g for g in getattr(diff, "geoms", [diff]) if g.geom_type == "Polygon" and g.area > min_area]
    out = []
    for g in geoms:
        mouth = g.boundary.difference(poly.exterior.buffer(1e-3))  # the open side of the pocket
        mouth_len = mouth.length
        # depth = farthest pocket point from the mouth line (from the closed outline)
        pts = np.array(g.exterior.coords)
        dep = max(closed.exterior.distance(Point(p)) for p in pts) if mouth_len > 0 else 0.0
        out.append((g, round(float(dep), 3), round(float(mouth_len), 3)))
    return out


def band_contour(v, t, z0: float, z1: float) -> tuple[list[Polygon], list[float]]:
    lines = []
    for f in SECTION_FRACTIONS:
        lines += section(v, t, z0 + f * (z1 - z0))
    polys = []
    if lines:  # close wall gaps (openings) up to 2 * GAP_CLOSE_M, keep the outer outline, shrink back
        grid = shapely.set_precision(np.array(lines, dtype=object), PRECISION_M)
        thick = shapely.union_all(shapely.buffer(grid, GAP_CLOSE_M, quad_segs=2))  # per-segment buffers: fast in GEOS
        filled = shapely.union_all([Polygon(q.exterior) for q in shapely.get_parts(thick) if q.geom_type == "Polygon"])
        polys = [q for q in shapely.get_parts(filled.buffer(-GAP_CLOSE_M, quad_segs=2)) if q.geom_type == "Polygon"]
    p = v[t]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    ln = np.linalg.norm(n, axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        nz = n[:, 2] / np.maximum(ln, 1e-12)
    zc = p[:, :, 2].mean(1)
    # the band's own caps: faces looking down at its bottom level, faces looking up at its top level
    flat = (ln > 0) & (((nz <= -HORIZONTAL_NZ) & (np.abs(zc - z0) < LEVEL_ROUND_M)) |
                       ((nz >= HORIZONTAL_NZ) & (np.abs(zc - z1) < LEVEL_ROUND_M)))
    polys += [Polygon(tri[:, :2]) for tri in p[flat]]
    polys = [q for q in polys if q.area > 0]
    if not polys:
        return [], []
    merged = shapely.union_all(shapely.set_precision(np.array(polys, dtype=object), PRECISION_M)).simplify(SIMPLIFY_M)
    merged = shapely.make_valid(merged)
    keep, dropped = [], []
    for q in shapely.get_parts(merged):
        if q.geom_type != "Polygon":
            continue
        q = simple_rings(q)
        (keep if q.area >= MIN_PIECE_M2 else dropped).append(q)
    return [orient(q, 1.0) for q in keep], [round(q.area, 4) for q in dropped]


def simple_rings(q: Polygon) -> Polygon:
    """No vertex shared between rings (a prism side would be non-manifold there): a hole under MIN_PIECE_M2 or
    touching the outline or another hole at a vertex is filled (a plan contour has no such touching ring)."""
    seen = {tuple(c) for c in q.exterior.coords[:-1]}
    holes = []
    for r in sorted(q.interiors, key=lambda r: -Polygon(r).area):
        pts = {tuple(c) for c in r.coords[:-1]}
        if Polygon(r).area >= MIN_PIECE_M2 and not (pts & seen) and len(pts) == len(r.coords) - 1:
            holes.append(r)
            seen |= pts
    return Polygon(q.exterior, holes)


def _point_domain_top(z0: float, z1: float) -> float:
    """float64 of float32(float32(z0) + float32(z1 - z0)), the point-domain band top."""
    z0f = np.float32(z0)
    height = np.float32(z1 - z0)
    return float(np.float32(z0f + height))


def _finite_elevation(band: dict, index: int, key: str) -> float:
    if not isinstance(band, dict) or key not in band:
        raise ValueError(f"band {index} has no {key}")
    raw = band[key]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError(f"band {index} {key} is not a real number: {raw!r}")
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError(f"band {index} {key} is not finite: {value!r}")
    return value


def _snap_parents(bands: list[dict]) -> dict[int, int]:
    by_z1 = defaultdict(list)
    for j, band in enumerate(bands):
        by_z1[float(band["z1"])].append(j)
    parents = {}
    for i, band in enumerate(bands):
        lowers = [j for j in by_z1[float(band["z0"])] if j != i]
        if len(lowers) == 1:
            parents[i] = lowers[0]
    return parents


def _snap_order(n: int, parents: dict[int, int]) -> list[int]:
    children = defaultdict(list)
    indeg = [0] * n
    for child, parent in parents.items():
        children[parent].append(child)
        indeg[child] += 1
    queue = [i for i in range(n) if indeg[i] == 0]
    order = []
    while queue:
        i = queue.pop()
        order.append(i)
        for child in children[i]:
            indeg[child] -= 1
            if indeg[child] == 0:
                queue.append(child)
    if len(order) != n:
        raise ValueError("z0 snap cycle")
    return order


def snap_band_z0(contours: dict) -> dict:
    """Move each upper band's z0 onto its single lower band's point-domain top.

    One lower band means exactly one other band whose z1 equals this z0. Bands with no
    lower, or with more than one, keep their z0 and are not dropped. The result is a
    fixed point: snapping again changes nothing. Empty ``bands`` and a non-finite z0
    or z1 raise ValueError. Every input band is present in the output.
    """
    if not isinstance(contours, dict):
        raise ValueError("empty bands")
    bands = contours.get("bands")
    if not isinstance(bands, list) or not bands:
        raise ValueError("empty bands")
    for i, band in enumerate(bands):
        _finite_elevation(band, i, "z0")
        _finite_elevation(band, i, "z1")
    out = copy.deepcopy(contours)
    parents = _snap_parents(out["bands"])
    for i in _snap_order(len(out["bands"]), parents):
        if i not in parents:
            continue
        lower = out["bands"][parents[i]]
        out["bands"][i]["z0"] = _point_domain_top(float(lower["z0"]), float(lower["z1"]))
    if len(out["bands"]) != len(bands):
        raise RuntimeError("z0 snap dropped a band")
    return out


def contours(rb: dict, *, z0_snap: str = "off") -> dict:
    """Measured contours. ``z0_snap="off"`` (default) is the previous output; ``"on"`` snaps z0."""
    if z0_snap not in ("off", "on"):
        raise ValueError(f"unknown z0_snap {z0_snap!r}; known: off, on")
    v, t = soup(rb)
    lv = levels(v, t)
    bands, empty = [], []
    for z0, z1 in zip(lv, lv[1:]):
        polys, dropped = band_contour(v, t, z0, z1)
        if not polys:
            empty.append([z0, z1])
            continue
        bands.append({"z0": z0, "z1": z1, "dropped_piece_areas_m2": dropped,
                      "polygons": [{"exterior": [list(map(float, c)) for c in q.exterior.coords[:-1]],
                                    "holes": [[list(map(float, c)) for c in r.coords[:-1]] for r in q.interiors]}
                                   for q in polys]})
    if not bands:
        raise ValueError("no band gave a plan contour")
    result = {"schema": "body-contours/1", "synthetic_drawing": True,
            "method": "levels from horizontal-face area, contours from closed sections (tools/methods/body/contours.py)",
            "levels_m": lv, "bands": bands, "empty_bands": empty,
            "params": {"level_round_m": LEVEL_ROUND_M, "level_min_share": LEVEL_MIN_SHARE,
                       "level_merge_m": LEVEL_MERGE_M, "section_fractions": list(SECTION_FRACTIONS),
                       "min_piece_m2": MIN_PIECE_M2, "simplify_m": SIMPLIFY_M, "gap_close_m": GAP_CLOSE_M}}
    if z0_snap == "on":
        result = snap_band_z0(result)
    return result


def polygons(band: dict) -> list[Polygon]:
    out = []
    for p in band["polygons"]:
        q = Polygon(p["exterior"], p["holes"])
        if not q.is_valid or q.area <= 0 or not all(math.isfinite(c) for c in q.bounds):
            raise ValueError(f"band {band['z0']}..{band['z1']}: invalid contour")
        out.append(q)
    return out


def main(argv=None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from safe_write import Refused, guard_cli, publish_text

    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("usage: contours.py <source readback .json> <contours .json>", file=sys.stderr)
        return 2
    src, out = Path(argv[0]), Path(argv[1])
    try:
        guard_cli([src], [out])
    except Refused as exc:
        print(f"CONTOURS refused: {exc}", file=sys.stderr)
        return 4
    rb = json.loads(src.read_text(encoding="utf-8"))
    publish_text(out, json.dumps(contours(rb)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
