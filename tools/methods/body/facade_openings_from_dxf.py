"""Measure explicitly mapped rectangular facade openings from a millimetre DXF (F16).

Pattern: new-case: source-bound facade drawing opening schedule, not inferred cutter geometry.

CLI: uv run python tools/methods/body/facade_openings_from_dxf.py sheet.dxf map.json NEW.json
Start with plan_from_dxf.py census; review the sheet before mapping handles. Example map::

    {"facades": {"north": {"origin_mm": [1000, 1000], "direction": 1, "datum_m": 0.5}},
     "openings": [{"id": "W1", "kind": "window", "facade": "north", "handles": ["2F"]}],
     "drop": {"30": "dimension annotation"}}

origin_mm is the drawing's facade horizontal/height datum; direction is +1 or -1 for
sheet horizontal orientation; datum_m is the confirmed project height at origin_mm.y.
Every model-space handle must occur exactly once, in an opening or a reasoned drop.
An opening is a closed axis-aligned rectangular outline: LINE segments and/or closed
LWPOLYLINEs with zero bulge, default extrusion and zero elevation. Unsupported shapes,
units, nonfinite/degenerate coordinates and incomplete/duplicated outlines are errors,
not guessed bounding boxes. Exact rectangle boundaries are required (no snap tolerance).
Width/height, sill/head and horizontal sheet positions are metres, with source handles.
No wall depth, facade-to-plan placement, library type or architectural approval is inferred.
Only the selected outline is measured, not completeness of the architect's opening design.

The JSON is status=measured, never a delivery pass. Inputs are hashed before/after reading;
JSON duplicate keys are rejected. Output is exclusively created: existing files, aliases
and stale successes are refused without replacement. No fixed temp/partial file is used.
Hashes detect persistent changes during extraction, not a concurrent edit restored between
checks; callers must retain sole ownership of inputs through extraction/publication.
"""
from __future__ import annotations

import argparse
import hashlib
from itertools import pairwise
import json
import math
import sys
from pathlib import Path

import ezdxf
from shapely.geometry import LineString, box
from shapely.ops import unary_union


def _keys(value, expected, label):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError(f'{label}: expected keys {sorted(expected)}, got {value!r}')


def _number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{label}: expected finite number')
    return value


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key {key!r}')
        result[key] = value
    return result


def _segments(entity, *, diagonal=False):
    handle, kind = entity.dxf.handle, entity.dxftype()
    if kind not in ('LINE', 'LWPOLYLINE'):
        raise ValueError(f'handle {handle}: unsupported {kind}')
    if tuple(entity.dxf.get('extrusion', (0, 0, 1))) != (0, 0, 1):
        raise ValueError(f'handle {handle}: unsupported extrusion')
    if kind == 'LINE':
        points = [tuple(entity.dxf.start), tuple(entity.dxf.end)]
    else:
        if not entity.closed or entity.dxf.elevation != 0 or any(p[4] != 0 for p in entity):
            raise ValueError(f'handle {handle}: open, elevated or curved polyline')
        points = [(p[0], p[1], 0) for p in entity]
        if points:
            points.append(points[0])
    segments = []
    for point in points:
        for coord in point:
            _number(coord, f'handle {handle} coordinate')
        if point[2] != 0:
            raise ValueError(f'handle {handle}: nonzero Z')
    for a, b in zip(points, points[1:]):
        if a == b or (not diagonal and a[0] != b[0] and a[1] != b[1]):
            raise ValueError(f'handle {handle}: zero or diagonal edge')
        segments.append(LineString([a[:2], b[:2]]))
    if not segments:
        raise ValueError(f'handle {handle}: empty outline')
    return segments


def _overlapping(segments):
    """True when two axis-aligned segments share a positive-length piece (duplicate/overlap).

    Exact comparison of the original coordinates; no summed lengths, no tolerance (#1324).
    """
    spans = []
    for s in segments:
        (ax, ay), (bx, by) = s.coords
        spans.append(('h', ay, *sorted((ax, bx))) if ay == by else ('v', ax, *sorted((ay, by))))
    # Group collinear segments, then visit in start order. Any overlap implies
    # that some adjacent pair overlaps. Endpoints touching are still allowed.
    spans.sort()
    for (axis, line, _, hi), (other_axis, other_line, lo, _) in pairwise(spans):
        if axis == other_axis and line == other_line and lo < hi:
            return True
    return False


def extract(source: Path, mapping: Path) -> dict:
    """Return measured dimensions and full entity accounting; no filesystem writes."""
    source, mapping = Path(source), Path(mapping)
    if source.suffix.lower() != '.dxf':
        raise ValueError('source must be .dxf')
    raw_source, raw_map = source.read_bytes(), mapping.read_bytes()
    config = json.loads(raw_map, object_pairs_hook=_pairs)
    doc = ezdxf.readfile(source)
    if doc.units != 4:
        raise ValueError(f'expected millimetres ($INSUNITS 4), got {doc.units}')
    result = measure(doc.modelspace(), config)
    if source.read_bytes() != raw_source or mapping.read_bytes() != raw_map:
        raise ValueError('input changed during extraction')
    return {**result,
            'source': {'path': str(source.resolve()), 'sha256': hashlib.sha256(raw_source).hexdigest()},
            'mapping': {'path': str(mapping.resolve()), 'sha256': hashlib.sha256(raw_map).hexdigest()}}


def measure(selected, config: dict) -> dict:
    """Measure exclusively the caller's selected model-space entities in millimetres."""
    _keys(config, {'facades', 'openings', 'drop'}, 'mapping')
    if not isinstance(config['facades'], dict) or not config['facades']:
        raise ValueError('facades must be a nonempty object')
    for name, frame in config['facades'].items():
        if not name:
            raise ValueError('empty facade name')
        _keys(frame, {'origin_mm', 'direction', 'datum_m'}, f'facade {name}')
        origin = frame['origin_mm']
        if not isinstance(origin, list) or len(origin) != 2:
            raise ValueError(f'facade {name}: origin_mm must have two coordinates')
        for value in [*origin, frame['datum_m'], frame['direction']]:
            _number(value, f'facade {name}')
        if frame['direction'] not in (-1, 1):
            raise ValueError(f'facade {name}: direction must be -1 or 1')
    if not isinstance(config['openings'], list) or not config['openings']:
        raise ValueError('openings must be a nonempty list')
    if not isinstance(config['drop'], dict):
        raise ValueError('drop must be an object')
    entities = {e.dxf.handle: e for e in selected}
    if not entities or len(entities) != len(selected):
        raise ValueError('empty drawing or duplicate entity handles')
    assigned, ids, rows = {}, set(), []
    for opening in config['openings']:
        _keys(opening, {'id', 'kind', 'facade', 'handles'}, 'opening')
        oid = opening['id']
        if not isinstance(oid, str) or not oid.strip() or oid in ids:
            raise ValueError(f'empty or duplicate opening id {oid!r}')
        ids.add(oid)
        if opening['kind'] not in ('window', 'door'):
            raise ValueError(f'opening {oid}: unknown kind {opening["kind"]!r}')
        facade = opening['facade']
        if not isinstance(facade, str) or facade not in config['facades']:
            raise ValueError(f'opening {oid}: unknown facade {facade!r}')
        handles = opening['handles']
        if not isinstance(handles, list) or not handles:
            raise ValueError(f'opening {oid}: handles must be a nonempty list')
        segments = []
        for handle in handles:
            if not isinstance(handle, str) or handle not in entities or handle in assigned:
                raise ValueError(f'opening {oid}: missing or duplicate handle {handle!r}')
            assigned[handle] = {'status': 'used', 'opening': oid}
            segments.extend(_segments(entities[handle]))
        outline = unary_union(segments)
        left, bottom, right, top = outline.bounds
        boundary = box(left, bottom, right, top).boundary
        if left >= right or bottom >= top or not outline.equals(boundary) or _overlapping(segments):
            raise ValueError(f'opening {oid}: incomplete, duplicate or nonrectangular outline')
        frame = config['facades'][facade]
        ox, oy = frame['origin_mm']
        horizontal = sorted((v - ox) * .001 * frame['direction'] for v in (left, right))
        sill, head = [(v - oy) * .001 + frame['datum_m'] for v in (bottom, top)]
        values = [*horizontal, sill, head, (right-left)*.001, (top-bottom)*.001]
        if not all(math.isfinite(v) for v in values) or not (horizontal[0] < horizontal[1] and sill < head):
            raise ValueError(f'opening {oid}: unrepresentable dimensions or datum')
        rows.append(dict(id=oid, kind=opening['kind'], facade=facade, source_handles=handles,
                         **dict(zip(('left_m', 'right_m', 'sill_m', 'head_m', 'width_m', 'height_m'), values))))
    for handle, reason in config['drop'].items():
        if handle not in entities or handle in assigned:
            raise ValueError(f'missing or duplicate drop handle {handle!r}')
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f'handle {handle}: drop requires reason')
        assigned[handle] = {'status': 'dropped', 'reason': reason}
    missing = set(entities) - set(assigned)
    if missing:
        raise ValueError(f'unmapped handles: {sorted(missing)}')
    return {'status': 'measured', 'units': 'm', 'openings': rows,
            'entities': [{'handle': h, 'type': e.dxftype(), 'layer': e.dxf.layer, **assigned[h]}
                         for h, e in entities.items()]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'mapping', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args(argv)
    try:
        # Exclusive creation also rejects hardlink/symlink aliases and racing output writers.
        if args.output.exists() or args.output.is_symlink() or args.output.resolve() in (args.source.resolve(), args.mapping.resolve()):
            raise ValueError('output exists or aliases input; nothing written')
        result = extract(args.source, args.mapping)
        text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
        with args.output.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(text)
        print(f'measured: {len(result["openings"])} openings; architectural review required')
        return 0
    except (ValueError, OSError, ezdxf.DXFError, TypeError) as error:
        print(f'error: {error}', file=sys.stderr)
        return 2


def _rectangles(entities):
    """Recover disconnected rectangular outlines, rejecting leftovers and shared segments."""
    import shapely

    segments = [(line, e.dxf.handle) for e in entities for line in _segments(e)]
    if not segments or _overlapping([line for line, _ in segments]):
        raise ValueError("empty or overlapping layer")
    areas, cuts, dangles, invalid = shapely.polygonize_full([line for line, _ in segments])
    if not all(g.is_empty for g in (cuts, dangles, invalid)):
        raise ValueError("incomplete rectangle or extra line")
    tree = shapely.STRtree([line for line, _ in segments])
    for area in areas.geoms:
        if not area.equals(area.envelope):
            raise ValueError("expected isolated rectangular outline")
        handles = sorted({segments[i][1] for i in tree.query(area.boundary, predicate="covers")})
        if not handles:
            raise ValueError("missing rectangle provenance")
        yield area.bounds, handles


def _outline(entities):
    """One straight-edged elevation, including stepped and pitched tops."""
    import shapely

    lines = [line for e in entities for line in _segments(e, diagonal=True)]
    areas, cuts, dangles, invalid = shapely.polygonize_full(lines)
    if len(areas.geoms) != 1 or any(not g.is_empty for g in (cuts, dangles, invalid)):
        raise ValueError("expected one closed wall outline")
    poly = areas.geoms[0]
    if (
        not poly.is_valid
        or poly.interiors
        or not math.isclose(poly.length, math.fsum(l.length for l in lines), rel_tol=1e-12)
    ):
        raise ValueError("invalid wall outline")
    return poly


def propose_layers(doc, report):
    """Match known role names. Only assign openings to a single containing wall."""
    import shapely
    import re

    aliases = {
        "wall": {"wall", "walls", "стена", "стены", "фасад"},
        "window": {"win", "window", "windows", "окно", "окна"},
        "door": {"door", "doors", "двери", "дверь"},
    }
    layers = {}
    for e in doc.modelspace():
        layers.setdefault(e.dxf.layer, []).append(e)
    walls, openings, proposals = {}, {}, {}
    rejected = {}
    for name, entities in layers.items():
        words = set(re.split(r"[\W_]+", name.casefold()))
        roles = [k for k, v in aliases.items() if words & v]
        if len(roles) != 1:
            rejected[name] = "unknown or ambiguous role"
            continue
        try:
            if roles[0] == "wall":
                walls[name] = _outline(entities)
                proposals[name] = dict(layers={"wall": name}, origin_m=None, outward=None, depth_m=None)
            else:
                openings[name] = (roles[0], [shapely.box(*bounds) for bounds, _ in _rectangles(entities)])
        except ValueError as exc:
            rejected[name] = str(exc)
    for name, (kind, areas) in openings.items():
        matches = [[key for key, wall in walls.items() if wall.covers(p)] for p in areas]
        owners = matches[0] if matches and all(m == matches[0] for m in matches) else []
        if len(owners) != 1 or kind in proposals[owners[0]]["layers"]:
            rejected[name] = "no unique host or duplicate role"
        else:
            proposals[owners[0]]["layers"][kind] = name
    report["recognition"] = dict(method="layer roles and containment", unselected=rejected)
    return proposals


def panels_from_layers(doc, request):
    """Elevation sheets with explicit layers and lower-left placement in the project frame."""
    from dt_ai.geometry.facade import number

    if doc.units != 4:
        raise ValueError("facade DXF must specify millimetres")
    by_layer = {}
    for e in doc.modelspace():
        by_layer.setdefault(e.dxf.layer, []).append(e)
    dropped = request.get("drop_layers", {})
    if not isinstance(dropped, dict) or any(
        not isinstance(r, str) or not r.strip() for r in dropped.values()
    ):
        raise ValueError("each dropped layer needs a reason")
    used, panels = set(dropped), []
    for key, spec in request["panels"].items():
        if not isinstance(spec, dict) or set(spec) != {"layers", "outward", "origin_m", "depth_m"}:
            raise ValueError("expected layers, outward, origin_m and depth_m")
        layers = spec["layers"]
        if not isinstance(layers, dict) or "wall" not in layers or set(layers) - {"wall", "window", "door"}:
            raise ValueError("map wall and optional window/door layers")
        for name in layers.values():
            if name in used or name not in by_layer:
                raise ValueError(f"missing or multiply assigned layer {name}")
            used.add(name)
        entities = by_layer[layers["wall"]]
        wall = _outline(entities)
        handles = sorted({e.dxf.handle for e in entities})
        x0, z0, x1, z1 = wall.bounds
        extra = {}
        if not wall.equals(wall.envelope):
            ring = [[(x - x0) / 1000, (z - z0) / 1000] for x, z in wall.exterior.coords[:-1]]
            extra["profiles_m"] = [ring, ring]
        openings = []
        for kind in ("window", "door"):
            if kind not in layers:
                continue
            for (a, b, c, d), refs in _rectangles(by_layer[layers[kind]]):
                rect = [(a - x0) / 1000, (b - z0) / 1000, (c - x0) / 1000, (d - z0) / 1000]
                openings.append(dict(id="+".join(refs), kind=kind, handles=refs, rect_m=rect))
        panels.append(
            dict(
                **extra,
                id=key,
                origin_m=spec["origin_m"],
                outward=spec["outward"],
                handles=handles,
                size_m=[(x1 - x0) / 1000, number(spec["depth_m"]), (z1 - z0) / 1000],
                openings=openings,
            )
        )
    if set(by_layer) != used:
        raise ValueError(f"unaccounted or absent layers: {sorted(set(by_layer) ^ used)}")
    return panels


if __name__ == "__main__":
    raise SystemExit(main())
