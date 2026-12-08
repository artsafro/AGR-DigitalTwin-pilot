"""Stage-3 outer contour (#2245): one closed outer ring per level band of a multi-wing or curved building.

Pattern: n/a | new-case: shared outer-contour core between measured sections/contours and plan_adapter_dwg (the
adapter needs exactly one outer ring per band; the cold swarm stopped at 15 wall pieces (Butovskaya) and at
sections that form no ring (Olimp)).

uv run python tools/methods/body/outer_contour.py contours CONTOURS.json NEW.json [--max-gap-m 12] [--min-share 0.05]
uv run python tools/methods/body/outer_contour.py sections SECTIONS.json NEW.json --levels Z0 Z1 [Z2 ...] [...]

CONTOURS = contours.py output (body-contours/1, any number of polygons per band). SECTIONS = source_sections_blender.py
output (body-sections/1, xy segments per cut height); each band (Zk, Zk+1) uses every cut strictly inside it.
NEW.json = body-contours/1 with exactly one polygon (no holes: outer envelope, D341) per band, plus per band
`outer_contour` = {"closing_m", "pieces_in", "dropped": [{"area_m2", "why"}]}.

Closing: the band geometry is grown by r, outer outlines filled, shrunk by r (mitre joins, so straight walls and
corners stay where they are) for r = CLOSE_STEPS_M up to max_gap_m / 2: wall gaps (openings, missing glazing)
narrower than 2 r close; recesses wider than 2 r stay. The smallest r at which all pieces but the largest
sum to at most min_share x the largest wins (a band of loose wall fragments never "closes" to its biggest fragment);
those detached pieces are dropped and listed with their area (never silently). A main piece whose mean width
(2 x area / perimeter) is below MIN_WIDTH_M is an unclosed chain of walls, not a ring, and never accepted.
Review r1 (#2247 P1-a): a candidate ring is also rejected (next r) when less than COVER_MIN of the input length lies
within ring + dropped pieces + r (open walls vanished by the closing), or when more than ADDED_SHARE of its area is
neither enclosed by the source (holes of the r-thickened input, grown back by r), nor a solid input, nor wall: a
recess narrower than the bridged gap (courtyard notch) is filled area the source does not enclose. Closing that
bridges two separate closed inputs (>= min_share each, apart > 2 x JOIN_M) is an error: two buildings, not one ring.
The report carries `input_covered` and `added_area_m2`.
Nothing is invented: a band that is empty, non-finite, or still splits into >= 2 large pieces at the largest r is
an error naming the band and the piece areas (no convex hull, no copy from another band).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient

CLOSE_STEPS_M = (0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0)
MAX_GAP_M = 12.0
MIN_SHARE = 0.05
MIN_WIDTH_M = 2.0  # mean width 2 x area / perimeter of the main piece; thickened open wall chains are ~0.3-1 m
SIMPLIFY_M = 0.02
COVER_TOL_M = 0.5  # an input within ring + r + this counts as on the ring (mitre/simplify slack)
COVER_MIN = 0.995  # share of the input outline/segment length that must lie within ring (+ dropped pieces) + r
JOIN_M = 0.3  # inputs closer than 2 x this are one piece (wall joint, mesh seam), not two buildings
ADDED_SHARE = 0.02  # ring area outside the source's own enclosure (+ r) and solids: at most this share


def _check_params(max_gap_m, min_share):
    if not (isinstance(max_gap_m, (int, float)) and math.isfinite(max_gap_m) and max_gap_m > 0):
        raise ValueError("max_gap_m must be finite and > 0, got %r" % (max_gap_m,))
    if not (isinstance(min_share, (int, float)) and math.isfinite(min_share) and 0 < min_share < 1):
        raise ValueError("min_share must be finite in (0, 1), got %r" % (min_share,))


def close_band(geoms, *, max_gap_m=MAX_GAP_M, min_share=MIN_SHARE, label="band"):
    """Shapely lines/polygons of one band -> (one CCW Polygon without holes, report). ValueError when it cannot."""
    _check_params(max_gap_m, min_share)
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        raise ValueError("%s: no section or contour geometry" % label)
    arr = np.array(geoms, dtype=object)
    if not np.isfinite(shapely.get_coordinates(arr)).all():
        raise ValueError("%s: non-finite coordinate" % label)
    radii = [r for r in CLOSE_STEPS_M if 2 * r <= max_gap_m + 1e-9] or [max_gap_m / 2]
    edges = np.array([g if g.geom_type in ("LineString", "MultiLineString", "LinearRing") else shapely.boundary(g)
                      if g.geom_type in ("Polygon", "MultiPolygon") else g for g in geoms], dtype=object)
    edge_len = float(shapely.length(edges).sum())
    solid = shapely.union_all([Polygon(p.exterior) for g in geoms for p in shapely.get_parts(g)
                               if p.geom_type == "Polygon"])
    lines = [g for g in geoms if g.geom_type not in ("Polygon", "MultiPolygon")]
    comps = _closed_components(arr, lines)
    last = []
    for r in radii:
        thick = shapely.union_all(shapely.buffer(arr, r, quad_segs=2, cap_style="square", join_style="mitre"))
        filled = shapely.union_all([Polygon(q.exterior) for q in shapely.get_parts(thick) if q.geom_type == "Polygon"])
        back = shapely.make_valid(filled.buffer(-r, quad_segs=2, join_style="mitre"))
        parts = sorted((q for q in shapely.get_parts(back) if q.geom_type == "Polygon" and q.area > 0),
                       key=lambda q: -q.area)
        if not parts:
            continue
        rest = sum(q.area for q in parts[1:])
        last = [round(q.area, 2) for q in parts[:6]]
        width = 2 * parts[0].area / parts[0].exterior.length
        if width < MIN_WIDTH_M:  # an unclosed chain of thickened walls, not a filled ring
            last = ["open chain, mean width %.2f m" % width] + last
            continue
        if rest > min_share * parts[0].area:  # every dropped piece together must stay below the share
            continue
        simple = Polygon(parts[0].exterior).simplify(SIMPLIFY_M)
        if not isinstance(simple, Polygon) or not simple.is_valid:
            raise ValueError("%s: closed ring is not a valid polygon at closing %.2f m" % (label, r))
        ring = orient(simple, 1.0)
        # review r1 P1-a (1): every input except the listed detached pieces lies within the ring + r
        cover = shapely.union_all([ring, *parts[1:]]).buffer(r + COVER_TOL_M, quad_segs=2)
        shapely.prepare(cover)
        covered = float(shapely.length(shapely.intersection(edges, cover)).sum()) / edge_len if edge_len else 0.0
        if covered < COVER_MIN:
            last = ["only %.1f %% of the input within ring + %.2f m" % (100 * covered, r)] + last
            continue
        # review r1 P1-a (2): the closing never bridges separate closed inputs (two buildings are two rings)
        joined = [round(c, 2) for g, c in comps if g.intersects(ring) and c >= min_share * ring.area]
        if len(joined) >= 2:
            raise ValueError("%s: closing %.2f m bridges %d separate closed inputs (m2 %s); not one building"
                             % (label, r, len(joined), joined))
        # review r1 P1-a (1): the ring adds no area beyond the bridged gaps (a recess narrower than 2 r filled
        # with a wall gap, e.g. a courtyard notch, is area the source does not enclose)
        holes = filled.difference(thick)
        support = shapely.union_all([holes.buffer(r + COVER_TOL_M, quad_segs=2), solid,
                                     shapely.union_all(shapely.buffer(arr, COVER_TOL_M, quad_segs=2))])
        added = ring.difference(support).area
        if added > ADDED_SHARE * ring.area:
            last = ["%.1f m2 (%.1f %%) not enclosed by the source at closing %.2f m"
                    % (added, 100 * added / ring.area, r)] + last
            continue
        dropped = [{"area_m2": round(q.area, 4), "why": "detached piece; all detached < %.3f x main ring" % min_share}
                   for q in parts[1:]]
        return ring, {"closing_m": r, "pieces_in": len(geoms), "dropped": dropped, "area_m2": round(ring.area, 3),
                      "input_covered": round(covered, 4), "added_area_m2": round(added, 3)}
    raise ValueError("%s: no single outer ring up to a %.2f m gap; large pieces m2 %s"
                     % (label, max_gap_m, last or "none"))


def _closed_components(arr, lines):
    """-> [(outline polygon, area it encloses by itself)] of the outermost input pieces (inputs closer than 2 x JOIN_M
    are one piece); a room or a column inside a larger piece is the same building and not listed."""
    comps = [c for c in shapely.get_parts(shapely.union_all(shapely.buffer(arr, JOIN_M, quad_segs=2)))
             if c.geom_type == "Polygon"]
    if not comps:
        return []
    comps = np.array(comps, dtype=object)
    encl = np.array([Polygon(c.exterior) for c in comps], dtype=object)
    if len(lines) == len(arr):  # lines only: the piece itself is thickened wall; it encloses its holes
        own = shapely.area(encl) - shapely.area(comps)
    elif not lines:  # solids only: the piece encloses its whole outline
        own = shapely.area(encl)
    else:
        line_buf = shapely.union_all(shapely.buffer(np.array(lines, dtype=object), JOIN_M, quad_segs=2))
        own = shapely.area(encl) - shapely.area(shapely.intersection(comps, line_buf))
    tree = shapely.STRtree(encl)
    inner, outer = tree.query(encl, predicate="within")
    nested = set(int(i) for i, j in zip(inner, outer) if i != j)
    return [(encl[i], float(own[i])) for i in range(len(encl)) if i not in nested]


def _band_out(z0, z1, ring, rep, extra=None):
    out = {"z0": z0, "z1": z1, "polygons": [{"exterior": [list(map(float, c)) for c in ring.exterior.coords[:-1]],
                                             "holes": []}], "outer_contour": rep}
    out.update(extra or {})
    return out


def from_contours(contours, *, max_gap_m=MAX_GAP_M, min_share=MIN_SHARE):
    """body-contours/1 (n polygons per band) -> body-contours/1 with one outer ring per band."""
    if not isinstance(contours, dict) or contours.get("schema") != "body-contours/1":
        raise ValueError("contours schema must be body-contours/1")
    bands = contours.get("bands") or []
    if not bands:
        raise ValueError("contours hold no band")
    out = []
    for i, b in enumerate(bands):
        z0, z1 = float(b["z0"]), float(b["z1"])
        if not (math.isfinite(z0) and math.isfinite(z1) and z0 < z1):
            raise ValueError("band %d: needs finite z0 < z1" % i)
        geoms = [Polygon(p["exterior"], p.get("holes") or []) for p in b.get("polygons", [])]
        ring, rep = close_band(geoms, max_gap_m=max_gap_m, min_share=min_share, label="band %d (%g..%g)" % (i, z0, z1))
        out.append(_band_out(z0, z1, ring, rep, {"dropped_piece_areas_m2": b.get("dropped_piece_areas_m2", [])}))
    res = {k: v for k, v in contours.items() if k != "bands"}
    res.update({"bands": out, "outer_contour": {"max_gap_m": max_gap_m, "min_share": min_share,
                                                "close_steps_m": list(CLOSE_STEPS_M)}})
    return res


def from_sections(sections, levels, *, max_gap_m=MAX_GAP_M, min_share=MIN_SHARE):
    """body-sections/1 + level heights -> body-contours/1, one outer ring per band from the cuts inside it."""
    if not isinstance(sections, dict) or sections.get("schema") != "body-sections/1":
        raise ValueError("sections schema must be body-sections/1")
    lv = [float(z) for z in levels]
    if len(lv) < 2 or not all(math.isfinite(z) for z in lv) or any(b <= a for a, b in zip(lv, lv[1:])):
        raise ValueError("levels must be >= 2 finite, strictly increasing heights, got %r" % (levels,))
    cuts = {float(z): segs for z, segs in (sections.get("sections") or {}).items()}
    out, unused = [], set(cuts)
    for i, (z0, z1) in enumerate(zip(lv, lv[1:])):
        inside = sorted(z for z in cuts if z0 < z < z1)
        if not inside:
            raise ValueError("band %d (%g..%g): no section cut inside it" % (i, z0, z1))
        unused -= set(inside)
        geoms = []
        for z in inside:
            for s in cuts[z]:
                if len(s) != 4:
                    raise ValueError("section %g: segment %r is not [x0, y0, x1, y1]" % (z, s))
                if (s[0], s[1]) != (s[2], s[3]):
                    geoms.append(LineString([(s[0], s[1]), (s[2], s[3])]))
        ring, rep = close_band(geoms, max_gap_m=max_gap_m, min_share=min_share, label="band %d (%g..%g)" % (i, z0, z1))
        rep["cuts_m"] = inside
        out.append(_band_out(z0, z1, ring, rep))
    return {"schema": "body-contours/1", "synthetic_drawing": True,
            "method": "outer ring per band from source sections (tools/methods/body/outer_contour.py)",
            "source": sections.get("source"), "sha256": sections.get("sha256"), "levels_m": lv, "bands": out,
            "empty_bands": [], "unused_cuts_m": sorted(unused),
            "outer_contour": {"max_gap_m": max_gap_m, "min_share": min_share, "close_steps_m": list(CLOSE_STEPS_M)}}


def main(argv=None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from safe_write import Refused, guard_cli, publish_text

    args = list(sys.argv[1:] if argv is None else argv)
    opt = {"--max-gap-m": MAX_GAP_M, "--min-share": MIN_SHARE}
    levels = None
    try:
        if "--levels" in args:
            i = args.index("--levels")
            j = i + 1
            while j < len(args) and not args[j].startswith("--"):
                j += 1
            levels = [float(z) for z in args[i + 1:j]]
            del args[i:j]
        for k in list(opt):
            if k in args:
                i = args.index(k)
                opt[k] = float(args[i + 1])
                del args[i:i + 2]
    except (ValueError, IndexError) as exc:
        print("OUTER_CONTOUR refused: bad option (%s)" % exc, file=sys.stderr)
        return 2
    if len(args) != 3 or args[0] not in ("contours", "sections") or (args[0] == "sections") != (levels is not None):
        print((__doc__ or "").split("\n\n")[2], file=sys.stderr)
        return 2
    mode, src, out = args[0], Path(args[1]), Path(args[2])
    try:
        guard_cli([src], [out])
    except Refused as exc:
        print("OUTER_CONTOUR refused: %s" % exc, file=sys.stderr)
        return 4
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
        kw = {"max_gap_m": opt["--max-gap-m"], "min_share": opt["--min-share"]}
        res = from_contours(data, **kw) if mode == "contours" else from_sections(data, levels, **kw)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print("OUTER_CONTOUR refused: %s" % exc, file=sys.stderr)
        return 2
    publish_text(out, json.dumps(res))
    print("OUTER_CONTOUR", json.dumps([{"z0": b["z0"], "z1": b["z1"], "closing_m": b["outer_contour"]["closing_m"],
                                        "area_m2": b["outer_contour"]["area_m2"],
                                        "dropped": len(b["outer_contour"]["dropped"])} for b in res["bands"]]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
