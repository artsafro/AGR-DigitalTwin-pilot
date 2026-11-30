"""new-case: shared VPM quad-size policy for the slicer and master QA (#1380).

[D021], [D320]: (tile_px - 2 * padding_px) / density; default density 1024 px/m,
padding 16 px per 2048 tile. 4096 -> 3.9375 m, 2048 -> 1.96875 m.
This geometric ceiling does not waive finish-specific phase/padding constraints.
Tileable islands may overlap/stack; the opt-in shell observation never imposes a gate [D320].

Headless usage (normal project Python, not Blender's Python):
    uv run python tools/blender/vpm_uv_policy.py READBACK.json BINDINGS.json NEW_REPORT.json
Use fbx_readback.py --observe-uv-input for the readback. Bind each exact material name
to {"tiles": {"1001": 4096}, "stackable": false}; an explicit non-textured material
can instead be bound to {"exclude": "reason"}. A tile value is square diffuse size in
pixels. Set stackable only with explicit finish evidence, never from geometry alone.
Use --profile npm to compare against 8 px instead of the VPM 16/32 px references.
The same references on tile edges are advisory; they do not resolve conflict #29.
"""
import hashlib
import json
import math
import numbers
from pathlib import Path


def max_quad_side(tile_px=4096, *, padding_px=None, density_px_per_m=1024):
    """Inclusive maximum side in metres; malformed/unmeasurable policy raises ValueError."""
    if isinstance(tile_px, bool) or not isinstance(tile_px, numbers.Integral) or tile_px <= 0:
        raise ValueError(f'tile_px must be a positive integer: {tile_px!r}')
    padding_px = tile_px / 128 if padding_px is None else padding_px
    for name, value in (('padding_px', padding_px), ('density_px_per_m', density_px_per_m)):
        if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
            raise ValueError(f'{name} must be finite: {value!r}')
    if padding_px < 0 or 2 * padding_px >= tile_px or density_px_per_m <= 0:
        raise ValueError('tile padding must leave a positive span; density must be positive')
    side = (tile_px - 2 * padding_px) / density_px_per_m
    if not math.isfinite(side) or side <= 0:
        raise ValueError('tile side is unmeasurable')
    return side


def metric_triangle(vertices):
    """Positive-winding isometric chart from three world-metre corners, independent of source UV."""
    if (len(vertices) != 3 or any(len(p) != 3 for p in vertices)
            or any(isinstance(v, bool) or not isinstance(v, numbers.Real) or not math.isfinite(v)
                   for p in vertices for v in p)):
        raise ValueError('metric triangle requires three finite XYZ corners')
    # Take the longest edge as the baseline; cyclic ordering preserves winding.
    i = max(range(3), key=lambda j: math.dist(vertices[j], vertices[(j + 1) % 3]))
    a, b, c = (vertices[(i + j) % 3] for j in range(3))
    e = [y - x for x, y in zip(a, b)]
    d = [y - x for x, y in zip(a, c)]
    length = math.hypot(*e)
    if not math.isfinite(length) or length <= 0:
        raise ValueError('metric triangle has no measurable baseline')
    u = [x / length for x in e]
    along = sum(x * y for x, y in zip(u, d))
    height = math.hypot(*(u[j] * d[k] - u[k] * d[j] for j, k in ((0, 1), (1, 2), (2, 0))))
    if not math.isfinite(along) or not math.isfinite(height) or height <= length * 1e-14:
        raise ValueError('metric triangle has no measurable area')
    points = [(0., 0.), (length, 0.), (along, height)]
    return tuple(points[(j - i) % 3] for j in range(3))


INPUT_SCHEMA = 'uv-shell-input-v1'
PADDING_BY_PROFILE = {'vpm': {256: None, 2048: 16, 4096: 32},
                      'npm': dict.fromkeys((256, 512, 1024, 2048), 8)}
CONTACT_LIMIT = 4_096  # sampled footprint-contact rows per kind (not a measurement cap)


def _binding_table(bindings, padding):
    if not isinstance(bindings, dict) or not bindings:
        raise ValueError('expected non-empty material bindings')
    for material, spec in bindings.items():
        if not isinstance(material, str) or not material or not isinstance(spec, dict):
            raise ValueError(f'invalid material binding: {material!r}')
        if set(spec) == {'exclude'} and isinstance(spec['exclude'], str) and spec['exclude'].strip():
            continue
        if (set(spec) != {'tiles', 'stackable'} or type(spec['stackable']) is not bool
                or not isinstance(spec['tiles'], dict) or not spec['tiles']):
            raise ValueError(f'invalid tile binding for {material!r}')
        for tile, size in spec['tiles'].items():
            if (not isinstance(tile, str) or len(tile) != 4 or not tile.isascii() or not tile.isdecimal()
                    or not 1001 <= int(tile) <= 1100 or type(size) is not int or size not in padding):
                raise ValueError(f'unsupported tile {tile!r} or diffuse size {size!r} for {material!r}')


def _point(point, dimensions):
    if (not isinstance(point, (list, tuple)) or len(point) != dimensions
            or any(isinstance(x, bool) or not isinstance(x, numbers.Real) or not math.isfinite(x) for x in point)):
        raise ValueError(f'expected {dimensions} finite coordinates: {point!r}')
    return tuple(point)


def _components(mesh, bindings, excluded):
    """Connect triangles only across shared mesh edges with matching UV endpoints and material."""
    from collections import Counter, defaultdict

    name = mesh['name']
    vertices = [_point(point, 3) for point in mesh['vertices']]
    polygons = mesh.get('polygons')
    triangles = mesh['triangles']
    if not isinstance(triangles, list) or not triangles:
        raise ValueError(f'{name}: no triangle rows')
    if polygons is not None and (type(polygons) is not int or polygons <= 0):
        raise ValueError(f'{name}: invalid polygon count')
    parent = list(range(len(triangles)))
    rows, edges, seen, face_counts, face_material = {}, {}, set(), Counter(), {}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, row in enumerate(triangles):
        if not isinstance(row, (list, tuple)) or len(row) != 4:
            raise ValueError(f'{name}: invalid triangle row {i}')
        face, material, indices, uv = row
        if (type(face) is not int or face < 0 or not isinstance(indices, (list, tuple)) or len(indices) != 3
                or any(type(idx) is not int or not 0 <= idx < len(vertices) for idx in indices)
                or len(set(indices)) != 3):
            raise ValueError(f'{name}: invalid indexed triangle {i}')
        key = (face, tuple(sorted(indices)))
        if key in seen:
            raise ValueError(f'{name}: duplicate triangle {i} on face {face}')
        seen.add(key)
        face_counts[face] += 1
        if not isinstance(material, str) or material not in bindings:
            raise ValueError(f'{name} face {face}: unmapped material {material!r}')
        if face_material.setdefault(face, material) != material:
            raise ValueError(f'{name} face {face}: conflicting triangle materials')
        if 'exclude' in bindings[material]:
            excluded.setdefault((name, material, bindings[material]['exclude']), set()).add(face)
            continue
        if not isinstance(uv, (list, tuple)) or len(uv) != 3:
            raise ValueError(f'{name} face {face}: missing triangle UV corners')
        uv = tuple(_point(p, 2) for p in uv)
        a, b, c = (vertices[j] for j in indices)
        ab, ac = (tuple(y - x for x, y in zip(a, p)) for p in (b, c))
        area_m2 = math.hypot(*(ab[j] * ac[k] - ab[k] * ac[j] for j, k in ((0, 1), (1, 2), (2, 0)))) / 2
        if not math.isfinite(area_m2) or area_m2 <= 0:
            raise ValueError(f'{name} face {face}: unmeasurable world triangle area')
        # Edge-relative arithmetic avoids cancellation on high UDIMs and microscopic charts.
        a, b, c = uv
        signed_uv = ((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2
        if not math.isfinite(signed_uv) or any(not 0 <= x <= 10 for p in uv for x in p):
            raise ValueError(f'{name} face {face}: UV outside the regulated UDIM grid')
        rows[i] = (face, material, uv, area_m2, signed_uv)
        corners = tuple(zip(indices, uv))
        for j, corner in enumerate(corners):
            key = (material, *sorted((corner, corners[(j + 1) % 3])))
            neighbour = edges.setdefault(key, i)
            parent[root(i)] = root(neighbour)
    if polygons is not None:
        degrees = mesh.get('polygon_degrees')
        if (not isinstance(degrees, list) or len(degrees) != polygons or len(face_counts) != polygons
                or any(type(n) is not int or n < 3 or face_counts[i] != n - 2 for i, n in enumerate(degrees))):
            raise ValueError(f'{name}: incomplete or invalid triangulation of {polygons} polygons')
    components = defaultdict(list)
    for i, row in rows.items():
        components[root(i)].append(row)
    return components.values()


def _comparison(findings, label, actual, reference):
    if math.isclose(actual, reference, abs_tol=1e-9, rel_tol=0):
        findings.append(label + '_at_threshold')
    elif actual < reference:
        findings.append(label)


def _shell(name, component, bindings, shell_id, profile):
    from shapely import MultiPoint, union_all
    from twinqa.uv import DENSITY_MAX_PX_PER_M, DENSITY_MIN_PX_PER_M, udim_of

    faces, materials, triangles, world, signed = zip(*component)
    material = materials[0]
    shape = union_all([MultiPoint(triangle).convex_hull for triangle in triangles])
    x, y, X, Y = shape.bounds
    u, v = min(math.floor(x), 9), min(math.floor(y), 9)
    crossing = X > u + 1 or Y > v + 1
    findings = []
    area = math.fsum(abs(a) for a in signed)
    overlap = not math.isclose(area, shape.area, rel_tol=1e-10, abs_tol=0) and area > shape.area
    flipped = sorted({face for face, a in zip(faces, signed) if a < 0})
    if flipped:
        findings.append('flipped')
    if overlap:
        findings.append('self_overlap')
    shell = {'id': shell_id, 'object': name, 'faces': sorted(set(faces)), 'material': material,
             'tile': None, 'tile_px': None, 'padding_reference_px': None, 'tile_edge_px': None,
             'nearest_gap_px': None, 'nearest_shell': None, 'extent_px': None,
             'density_px_per_m': None, 'bounds_uv': [x, y, X, Y], 'area_uv2': shape.area, 'flipped_faces': flipped,
             'findings': findings}
    if crossing:
        findings.append('tile_crossing')
        return shell, shape
    tile = udim_of(((u + .25, v + .25), (u + .75, v + .25), (u + .25, v + .75)))
    size = bindings[material]['tiles'].get(str(tile))
    if size is None:
        raise ValueError(f'{name} faces {shell["faces"][:5]}: unmapped tile {tile} for {material!r}')
    span = [(X - x) * size, (Y - y) * size]
    margin = min(x - u, y - v, u + 1 - X, v + 1 - Y) * size
    padding = PADDING_BY_PROFILE[profile][size]
    shell.update(tile=tile, tile_px=size, padding_reference_px=padding, extent_px=span, tile_edge_px=margin)
    _comparison(findings, 'subpixel', min(*span, shape.area * size**2), 1)
    if padding is not None:  # 256² is the VPM placeholder; no density or gap threshold.
        _comparison(findings, 'tile_edge', margin, padding)
        density = math.sqrt(area / math.fsum(world)) * size
        if not math.isfinite(density):
            raise ValueError(f'{name}: unmeasurable density on shell {shell_id}')
        shell['density_px_per_m'] = density
        if profile == 'vpm':
            if math.isclose(density, DENSITY_MAX_PX_PER_M, rel_tol=0, abs_tol=1e-9):
                findings.append('density_at_threshold')
            elif density > DENSITY_MAX_PX_PER_M:
                findings.append('density_high')
            elif math.isclose(density, DENSITY_MIN_PX_PER_M, rel_tol=0, abs_tol=1e-9):
                findings.append('density_at_threshold')
            elif density < DENSITY_MIN_PX_PER_M:
                findings.append('density_low')
    return shell, shape


def _footprint_groups(shells, shapes, bindings):
    from collections import defaultdict

    groups, geometry = [], []
    bounds_index = defaultdict(list)
    for i, (shell, shape) in enumerate(zip(shells, shapes)):
        material, tile = shell['material'], shell['tile']
        candidates = bounds_index[material, shape.bounds]
        index = next((j for j in candidates if shape.equals(geometry[j])), None)
        if index is None:
            index = len(groups)
            groups.append({'id': index, 'material': material, 'tile': tile, 'eligible': [], 'other': []})
            geometry.append(shape)
            candidates.append(index)
        eligible = (tile is not None and shape.area > 0 and bindings[material]['stackable']
                    and not {'flipped', 'self_overlap'}.intersection(shell['findings']))
        groups[index]['eligible' if eligible else 'other'].append(i)
    return groups, geometry


def _group_members(group):
    return sorted(group['eligible'] + group['other'])


def _shell_contacts(shells, groups, geometry):
    from collections import defaultdict
    import numpy as np
    from shapely import STRtree, relate_pattern

    contacts, counts = [], dict.fromkeys(('stack', 'tileable_overlap', 'overlap', 'touch'), 0)
    retained, omitted = counts.copy(), counts.copy()
    by_material, external_overlap = defaultdict(list), set()
    first = [min(_group_members(group)) for group in groups]
    zero_neighbours = {}

    def add(kind, i, j, partition, n, area):
        if not n:
            return
        counts[kind] += n
        if retained[kind] >= CONTACT_LIMIT:
            omitted[kind] += 1
            return
        a = shells[first[i]]
        same_tile = a['tile'] is not None and a['tile'] == groups[j]['tile']
        measured_area = area() if callable(area) else area
        contacts.append({'groups': [i, j], 'partition': partition, 'kind': kind, 'pair_count': n,
                         'area_uv2': measured_area, 'area_px2': measured_area * a['tile_px']**2 if same_tile else None})
        retained[kind] += 1

    def zero(i, partition, shell_id):
        key = (i, partition)
        zero_neighbours[key] = min(zero_neighbours.get(key, shell_id), shell_id)

    for i, group in enumerate(groups):
        by_material[group['material']].append(i)
        eligible, other = group['eligible'], group['other']
        e, o = len(eligible), len(other)
        area = geometry[i].area
        add('stack', i, i, 'eligible', math.comb(e, 2), area)
        add('overlap' if area > 0 else 'touch', i, i, 'not_both_eligible', math.comb(o, 2) + e * o, area)
        if area > 0 and o and e + o > 1:
            external_overlap.update(((i, 'eligible'), (i, 'other')))
    for ids in by_material.values():
        geoms = np.array([geometry[i] for i in ids], dtype=object)
        tree = STRtree(geoms)
        for local, (i, shape) in enumerate(zip(ids, geoms)):
            candidates = tree.query(shape, predicate='intersects')
            candidates = np.sort(candidates[candidates > local])
            # Two-dimensional interior intersection includes equality and containment,
            # but never counts an edge or point touch as a positive overlap.
            overlaps = relate_pattern(shape, geoms[candidates], '2********') if shape.area > 0 else (
                np.zeros(len(candidates), dtype=bool))
            for other, overlap in zip(candidates, overlaps):
                j = ids[other]
                a, b = groups[i], groups[j]
                same_tile = a['tile'] is not None and a['tile'] == b['tile']
                total = (len(a['eligible']) + len(a['other'])) * (len(b['eligible']) + len(b['other']))
                allowed = len(a['eligible']) * len(b['eligible']) if overlap and same_tile else 0
                if not overlap:
                    add('touch', i, j, 'all', total, 0)
                else:
                    area = lambda: shape.intersection(geoms[other]).area
                    add('tileable_overlap', i, j, 'eligible', allowed, area)
                    add('overlap', i, j, 'not_both_eligible' if allowed else 'all', total - allowed, area)
                if allowed == total:
                    continue
                for src, dst in ((i, j), (j, i)):
                    for partition in ('eligible', 'other'):
                        if not groups[src][partition]:
                            continue
                        # An eligible shell cannot use an eligible positive-area neighbour.
                        neighbours = groups[dst]['other'] if allowed and partition == 'eligible' else [first[dst]]
                        if neighbours:
                            if overlap:
                                external_overlap.add((src, partition))
                            if same_tile:
                                zero(src, partition, neighbours[0])
    for i, partition in external_overlap:
        for j in groups[i][partition]:
            shells[j]['findings'].append('overlap')
    return contacts, counts, omitted, zero_neighbours


def _nearest_gaps(shells, groups, geometry, zero_neighbours):
    from collections import defaultdict
    import numpy as np
    from shapely import STRtree, distance

    by_tile = defaultdict(list)
    for i, group in enumerate(groups):
        if group['tile'] is not None:
            by_tile[group['material'], group['tile']].append(i)
    first = [min(group['eligible'] + group['other']) for group in groups]
    for ids in by_tile.values():
        geoms = np.array([geometry[i] for i in ids], dtype=object)
        tree = STRtree(geoms)
        for i, shape in zip(ids, geoms):
            group = groups[i]
            members = _group_members(group)
            for partition, same_shape_candidates in (('eligible', group['other']), ('other', members)):
                subset = group[partition]
                if not subset:
                    continue
                key = (i, partition)
                if key in zero_neighbours:
                    hit = (0.0, zero_neighbours[key])
                else:
                    nearest, distances = tree.query_nearest(shape, exclusive=True, return_distance=True)
                    if partition == 'eligible' and len(distances) and distances[0] == 0:
                        # With no admissible zero neighbour, all intersecting footprints
                        # are excluded for this partition. Find the closest remaining one.
                        keep = np.ones(len(ids), dtype=bool)
                        keep[tree.query(shape, predicate='intersects')] = False
                        nearest = np.flatnonzero(keep)
                        distances = distance(shape, geoms[nearest])
                    hit = min(((float(d), first[ids[k]]) for k, d in zip(nearest, distances)), default=None)
                for shell_id in subset:
                    other = next((j for j in same_shape_candidates[:2] if j != shell_id), None)
                    equivalent = (0.0, other) if other is not None else None
                    best = min((pair for pair in (hit, equivalent) if pair is not None), default=None)
                    if best is None:
                        continue
                    shell = shells[shell_id]
                    gap = best[0] * shell['tile_px']
                    shell.update(nearest_gap_px=gap, nearest_shell=best[1])
                    if shell['padding_reference_px'] is not None:
                        _comparison(shell['findings'], 'shell_gap', gap, shell['padding_reference_px'])


def observe_uv_shells(readback, bindings, *, profile='vpm'):
    """Observe exact UV footprint contact and nearest gap; never return a delivery verdict.

    Scope is one material/atlas and, for numeric gap/edge/density, one tile. Crossing
    shells still participate in contact observations but have no single-resolution metrics.
    Density is the area-equivalent average, not a directional stretch certification.
    A subpixel finding means either axis extent <1 px or footprint area <1 px².
    Contact counts include every shell pair; contact rows are compact samples with
    explicit omission counts. Group partitions identify members without expanding stacks.
    Equal eligible footprints are stacks; unequal eligible overlaps are tileable_overlap.
    Neither is a gap neighbour. Touches and overlaps involving ineligible shells still are.
    """
    if not isinstance(profile, str) or profile not in PADDING_BY_PROFILE:
        raise ValueError(f'unsupported UV observation profile {profile!r}')
    _binding_table(bindings, PADDING_BY_PROFILE[profile])
    if (not isinstance(readback, dict) or readback.get('schema') != INPUT_SCHEMA
            or readback.get('readback_ok') is not True or not isinstance(readback.get('meshes'), list)
            or not readback['meshes']):
        raise ValueError('expected a successful non-empty UV shell readback')
    shells, shapes, excluded, names = [], [], {}, set()
    try:
        for mesh in readback['meshes']:
            name = mesh['name']
            if not isinstance(name, str) or not name or name in names:
                raise ValueError(f'invalid or duplicate object name: {name!r}')
            names.add(name)
            if name.upper().startswith('UCX_') and 'triangles' not in mesh:
                count = mesh['polygons']
                if type(count) is not int or count <= 0:
                    raise ValueError(f'{name}: invalid collision polygon inventory')
                excluded[name, None, 'collision mesh'] = set(range(count))
                continue
            for component in _components(mesh, bindings, excluded):
                shell, shape = _shell(name, component, bindings, len(shells), profile)
                shells.append(shell)
                shapes.append(shape)
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError(f'malformed UV shell readback: {exc}') from exc
    if not shells:
        raise ValueError('no measurable render shell in UV readback')
    groups, geometry = _footprint_groups(shells, shapes, bindings)
    contacts, counts, omitted, zero = _shell_contacts(shells, groups, geometry)
    _nearest_gaps(shells, groups, geometry, zero)
    return {'schema': 'uv-shell-observations-v1', 'mode': 'OBSERVE', 'profile': profile, 'shells': shells,
            'contact_groups': groups, 'contacts': contacts, 'contact_counts': counts,
            'omitted_contact_rows': omitted,
            'excluded': [{'object': name, 'material': mat, 'reason': reason,
                                               'faces': sorted(ids)} for (name, mat, reason), ids in excluded.items()]}


def _unique_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key!r}')
        result[key] = value
    return result


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description='Report-only UV shell observations (no model writes)')
    parser.add_argument('--profile', choices=('vpm', 'npm'), default='vpm')
    for name in ('readback', 'bindings', 'report'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args(argv)
    try:
        if (args.report.exists() or args.report.is_symlink()
                or args.report.resolve() in (args.readback.resolve(), args.bindings.resolve())):
            raise ValueError('report must be a new path, distinct from both inputs')
        if args.readback.samefile(args.bindings):
            raise ValueError('readback and bindings must be distinct files')
        paths = (args.readback, args.bindings)
        inputs = [path.read_bytes() for path in paths]
        readback, bindings = (json.loads(raw, object_pairs_hook=_unique_json_keys) for raw in inputs)
        report = observe_uv_shells(readback, bindings, profile=args.profile)
        report['readback_sha256'], report['bindings_sha256'] = (hashlib.sha256(raw).hexdigest() for raw in inputs)
        report['model_sha256'] = readback.get('source_sha256')
        payload = json.dumps(report, ensure_ascii=False, allow_nan=False)
        if any(path.read_bytes() != raw for path, raw in zip(paths, inputs)):
            raise ValueError('input changed while measuring UV shells')
        with args.report.open('x', encoding='utf-8') as stream:
            stream.write(payload)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'UV observation error: {exc}\n')


if __name__ == '__main__':
    main()
