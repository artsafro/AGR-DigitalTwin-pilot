"""new-case: copy-only polygon-array triangulation for delivery ZIPs (#2171).

Port of H217's corner-zero fan and raw-property writer. H218 supplies the
Geometry -> Model naming rule. H225 is an independent Max 2024 readback of
H217's FBX bytes, not a claim that ZIP writing or validation ran in Max.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import copy
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import shutil
import struct
import sys
import tempfile
from typing import Literal, overload
import zipfile
import zlib

from twinqa import fbx_header as fbx

_OFF_PLANE_M = 0.0001  # Strict upper bound in unit-scaled object-local coordinates.
_FOOTER_MAGIC = bytes.fromhex('f85a8c6adef5d97eece90ce3758f290b')
_ARRAYS = {'f': ('f', 4), 'd': ('d', 8), 'l': ('q', 8), 'i': ('i', 4), 'b': ('b', 1)}
_SCALARS = {'Y': 2, 'C': 1, 'I': 4, 'F': 4, 'D': 8, 'L': 8}
_MAX_ARRAY_BYTES = 128 * 1024**2
_MAX_ZIP_BYTES = 1024**3
_MAX_EXPANDED_ZIP_BYTES = 4 * 10**9


@dataclass
class _Node:
    name: str
    props: list[bytes]
    children: list[_Node]
    terminated: bool = False

    @overload
    def one(self, name: str, *, optional: Literal[False] = False) -> _Node: ...

    @overload
    def one(self, name: str, *, optional: Literal[True]) -> _Node | None: ...

    def one(self, name: str, *, optional=False) -> _Node | None:
        nodes = [child for child in self.children if child.name == name]
        if not nodes and optional:
            return None
        if len(nodes) != 1:
            raise ValueError(f'{self.name}: require exactly one {name}')
        return nodes[0]

    def payload(self) -> bytes:
        if self.children or len(self.props) != 1:
            raise ValueError(f'{self.name}: require one data property')
        return self.props[0]


def _raw_props(data, start, end, count):
    # Same property spans as the shared FBX reader, without a decode/encode of
    # scalars, strings or compressed arrays that are not being changed.
    props = []
    for _ in range(count):
        fbx._need(start, 1, end)
        code = chr(data[start])
        if code in _SCALARS:
            size = 1 + _SCALARS[code]
        elif code in 'SR':
            fbx._need(start, 5, end)
            size = 5 + struct.unpack_from('<I', data, start + 1)[0]
        elif code in _ARRAYS:
            fbx._need(start, 13, end)
            size = 13 + struct.unpack_from('<I', data, start + 9)[0]
        else:
            raise ValueError(f'unsupported FBX property {code!r}')
        fbx._need(start, size, end)
        props.append(data[start:start + size])
        start += size
    if start != end:
        raise ValueError(f'partial FBX properties at offset {start}')
    return props


def _read_nodes(data, start, end, depth=0):
    if depth > 64:
        raise ValueError('unsupported FBX node nesting')
    nodes = []
    while start < end:
        span = fbx._read_header(data, start, end, fbx.REQUIRED_VERSION)
        if span is None:
            return nodes, start + 13, True
        stop = span['end_offset']
        props = _raw_props(data, span['props_at'], span['props_end'], span['num_props'])
        children, after, terminated = _read_nodes(data, span['props_end'], stop, depth + 1)
        if after != stop or (children and not terminated):
            raise ValueError(f'{span["name"]}: partial FBX child list')
        nodes.append(_Node(span['name'], props, children, terminated))
        start = stop
    return nodes, start, False


def _write_node(node, out):
    start = len(out)
    name = node.name.encode('latin-1')
    body = b''.join(node.props)
    out.extend(bytes(13) + name + body)
    for child in node.children:
        _write_node(child, out)
    if node.terminated:
        out.extend(bytes(13))
    struct.pack_into('<IIIB', out, start, len(out), len(node.props), len(body), len(name))


def _array(node, codes):
    raw = node.payload()
    code = chr(raw[0])
    if code not in codes:
        raise ValueError(f'{node.name}: unsupported array type {code}')
    count, encoding, size = struct.unpack_from('<III', raw, 1)
    fmt, width = _ARRAYS[code]
    expected = count * width
    if encoding not in (0, 1) or expected > _MAX_ARRAY_BYTES:
        raise ValueError(f'{node.name}: unsupported array encoding or size')
    blob = raw[13:13 + size]
    if encoding:
        decoder = zlib.decompressobj()
        blob = decoder.decompress(blob, expected + 1)
        if not decoder.eof or decoder.unused_data:
            raise ValueError(f'{node.name}: partial or overlong compressed array')
    if len(blob) != expected:
        raise ValueError(f'{node.name}: array length mismatch')
    vals = struct.unpack(f'<{count}{fmt}', blob)
    if code in 'fd' and not all(map(math.isfinite, vals)):
        raise ValueError(f'{node.name}: nonfinite array')
    return vals


def _replace_array(node, values):
    code = node.props[0][:1]
    encoding = struct.unpack_from('<I', node.props[0], 5)[0]
    fmt, width = _ARRAYS[code.decode()]
    if len(values) * width > _MAX_ARRAY_BYTES:
        raise ValueError(f'{node.name}: output array exceeds size limit')
    blob = struct.pack(f'<{len(values)}{fmt}', *values)
    if encoding:
        blob = zlib.compress(blob, 9)
    node.props[0] = code + struct.pack('<III', len(values), encoding, len(blob)) + blob


def _text(prop):
    if prop[:1] != b'S':
        raise ValueError('expected FBX string property')
    return prop[5:].decode('utf-8')


def _id(prop, code=b'L'):
    if prop[:1] != code:
        raise ValueError('expected FBX integer ID')
    return int.from_bytes(prop[1:], 'little', signed=True)


def _owners(root):
    objects = {}
    for node in root.one('Objects').children:
        if not node.props:
            raise ValueError(f'{node.name}: missing FBX object ID')
        oid = _id(node.props[0])
        if oid == 0 or oid in objects:
            raise ValueError(f'invalid or duplicate FBX object ID {oid}')
        objects[oid] = node
    owners, meshes, slots = defaultdict(list), Counter(), defaultdict(list)
    for conn in root.one('Connections').children:
        if conn.name != 'C' or len(conn.props) not in (3, 4):
            raise ValueError('unsupported FBX connection')
        kind, src, dst = _text(conn.props[0]), _id(conn.props[1]), _id(conn.props[2])
        if kind != 'OO':
            if src in objects and objects[src].name == 'Geometry':
                raise ValueError(f'Geometry {src}: unsupported {kind} connection')
            continue
        if len(conn.props) != 3:
            raise ValueError(f'invalid OO connection {src} -> {dst}')
        source, target = objects.get(src), objects.get(dst)
        if source is not None and source.name == 'Geometry':
            if target is None or target.name != 'Model':
                raise ValueError(f'Geometry {src}: unmapped Model owner {dst}')
            owners[src].append(dst)
            meshes[dst] += 1
        elif source is not None and source.name == 'Material' and target is not None and target.name == 'Model':
            slots[dst].append(src)
    seen = set()
    for oid, model in objects.items():
        if model.name != 'Model':
            continue
        if len(model.props) != 3:
            raise ValueError(f'Model {oid}: invalid record')
        if _text(model.props[2]) == 'Mesh' and meshes[oid] != 1:
            raise ValueError(f'Model {_text(model.props[1])!r}: require one mesh owner binding')
    for oid, geom in objects.items():
        if geom.name != 'Geometry':
            continue
        if len(geom.props) != 3 or _text(geom.props[2]) != 'Mesh':
            raise ValueError(f'Geometry {oid}: unsupported non-mesh geometry')
        if len(owners[oid]) != 1:
            raise ValueError(f'Geometry {_text(geom.props[1])!r}: require one Model owner')
        model_id = owners[oid][0]
        model = objects[model_id]
        name = _text(model.props[1]).split('\x00\x01', 1)[0].removeprefix('Model::')
        if not name or name in seen or _text(model.props[2]) != 'Mesh':
            raise ValueError(f'Geometry {oid}: unsupported or duplicate mesh owner {name!r}')
        seen.add(name)
        yield name, geom, slots[model_id]


def _polygons(pvi, vertex_count):
    if not pvi:
        raise ValueError('empty PolygonVertexIndex')
    start = 0
    for end, value in enumerate(pvi):
        index = ~value if value < 0 else value
        if index >= vertex_count:
            raise ValueError(f'PolygonVertexIndex: invalid vertex index {index}')
        if value < 0:
            face = (*pvi[start:end], index)
            if len(face) < 3 or len(face) != len(set(face)):
                raise ValueError('PolygonVertexIndex: short face or repeated vertex index')
            yield start, face
            start = end + 1
    if start != len(pvi):
        raise ValueError('unterminated PolygonVertexIndex')


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _cross(a, b):
    x, y, z = a
    u, v, w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _safe_fan(vertices, face, metres_per_unit, number):
    origin = vertices[face[0]]
    points = [tuple(x * metres_per_unit for x in _sub(vertices[i], origin)) for i in face]
    crosses = [_cross(a, b) for a, b in zip(points, points[1:])]
    normal = tuple(map(sum, zip(*crosses)))
    length = math.hypot(*normal)
    if not math.isfinite(length) or not length:
        raise ValueError(f'polygon {number}: not a finite strictly convex face')
    unit_normal = tuple(v / length for v in normal)
    centroid = tuple(sum(axis) / len(points) for axis in zip(*points))
    off = [_dot(_sub(p, centroid), unit_normal) for p in points]
    if not all(math.isfinite(v) and abs(v) < _OFF_PLANE_M for v in off):
        raise ValueError(f'polygon {number}: nonplanar or at 0.1 mm eligibility bound')
    # A same-turn test alone admits a self-crossing star. Require every other
    # corner to lie strictly on the interior side of every projected edge.
    for i, a in enumerate(points):
        j = (i + 1) % len(points)
        edge = _sub(points[j], a)
        for k, q in enumerate(points):
            if k not in (i, j):
                turn = _dot(_cross(edge, _sub(q, a)), unit_normal)
                if not math.isfinite(turn) or turn <= 0:
                    raise ValueError(f'polygon {number}: not strictly convex')


def _edge_keys(polys):
    for start, face in polys:
        for j, a in enumerate(face):
            b = face[(j + 1) % len(face)]
            yield start + j, (min(a, b), max(a, b))


# Direct table component width and optional corner/face index property.
_LAYER_LAYOUTS = {
    'UV': ('UV', 2, 'UVIndex', 'fd'),
    'Normal': ('Normals', 3, 'NormalsIndex', 'fd'),
    'Tangent': ('Tangents', 3, 'TangentsIndex', 'fd'),
    'Binormal': ('Binormals', 3, 'BinormalsIndex', 'fd'),
    'Color': ('Colors', 4, 'ColorIndex', 'fd'),
    'Smoothing': ('Smoothing', 1, None, 'ib'),
    'Material': ('Materials', 1, None, 'i'),
}


def _remap(node, vals, width, expected, lineage):
    if len(vals) != width * expected:
        raise ValueError(f'{node.name}: partial or extra rows (expected {expected} × {width})')
    if lineage is not None:
        _replace_array(node, [vals[old * width + i] for old in lineage for i in range(width)])


def _layer(layer, counts, maps, slots):
    kind = layer.name.removeprefix('LayerElement')
    if kind not in _LAYER_LAYOUTS:
        raise ValueError(f'unsupported {layer.name}')
    data_name, width, index_name, codes = _LAYER_LAYOUTS[kind]
    w_name = data_name + 'W' if kind in ('Normal', 'Tangent', 'Binormal') else None
    allowed = {'Version', 'Name', 'MappingInformationType', 'ReferenceInformationType', data_name, index_name, w_name}
    unknown = [c.name for c in layer.children if c.name not in allowed]
    if unknown:
        raise ValueError(f'{layer.name}: unsupported data {unknown}')
    mapping = _text(layer.one('MappingInformationType').payload())
    ref = _text(layer.one('ReferenceInformationType').payload())
    if mapping not in counts or (kind == 'Material' and mapping not in ('ByPolygon', 'AllSame')):
        raise ValueError(f'{layer.name}: unsupported mapping {mapping}')
    count, lineage = counts[mapping], maps.get(mapping)
    direct = layer.one(data_name)
    vals = _array(direct, codes)
    extra = layer.one(w_name, optional=True) if w_name else None
    indices = layer.one(index_name, optional=True) if index_name else None
    if not vals or len(vals) % width:
        raise ValueError(f'{data_name}: empty or partial data')
    if kind == 'Material':
        if ref not in ('IndexToDirect', 'Index') or len(set(slots)) != len(slots):
            raise ValueError('Materials: unsupported reference or duplicate slot')
        if any(not 0 <= v < len(slots) for v in vals):
            raise ValueError(f'Materials: unmapped slot {next(v for v in vals if not 0 <= v < len(slots))}')
    elif ref == 'IndexToDirect' and indices is not None:
        index_values = _array(indices, 'i')
        invalid = next((v for v in index_values if not 0 <= v < len(vals) // width), None)
        if invalid is not None:
            raise ValueError(f'{index_name}: unmapped direct index {invalid}')
        _remap(indices, index_values, 1, count, lineage)
        if extra is not None:
            _remap(extra, _array(extra, 'fd'), 1, len(vals) // width, None)
        return
    elif ref != 'Direct' or indices is not None:
        raise ValueError(f'{layer.name}: unsupported reference {ref}')
    _remap(direct, vals, width, count, lineage)
    if extra is not None:
        _remap(extra, _array(extra, 'fd'), 1, count, lineage)


def _geometry(geom, metres_per_unit, slots):
    xyz = _array(geom.one('Vertices'), 'fd')
    if not xyz or len(xyz) % 3:
        raise ValueError('empty or partial Vertices')
    pvi_node = geom.one('PolygonVertexIndex')
    pvi = _array(pvi_node, 'i')
    polys = list(_polygons(pvi, len(xyz) // 3))
    histogram = Counter(len(face) for _, face in polys)
    n = histogram[3]
    if len(histogram) == 1 and n:
        return n, n, None
    for node in geom.children:
        if (node.name not in ('Properties70', 'GeometryVersion', 'Vertices', 'PolygonVertexIndex', 'Edges', 'Layer')
                and not node.name.startswith('LayerElement')):
            raise ValueError(f'unsupported geometry child {node.name}')
    vertices = list(zip(xyz[::3], xyz[1::3], xyz[2::3]))
    corners, faces, new_pvi = [], [], []
    for number, (start, face) in enumerate(polys):
        if len(face) > 3:
            _safe_fan(vertices, face, metres_per_unit, number)
        for k in range(1, len(face) - 1):
            corners.extend((start, start + k, start + k + 1))
            faces.append(number)
            new_pvi.extend((face[0], face[k], ~face[k + 1]))
    edges = geom.one('Edges', optional=True)
    if edges is not None:
        original = dict(_edge_keys(polys))
        old = _array(edges, 'i')
        try:
            represented = [original[i] for i in old]
        except KeyError as exc:
            raise ValueError(f'Edges: unmapped corner {exc}') from exc
        if len(represented) != len(set(represented)) or set(represented) != set(original.values()):
            raise ValueError('Edges: incomplete or duplicate edge inventory')
        first = {}
        for corner, key in _edge_keys(_polygons(new_pvi, len(vertices))):
            first.setdefault(key, corner)
        _replace_array(edges, list(first.values()))
    counts = {'ByPolygonVertex': len(pvi), 'ByPolygon': len(polys), 'AllSame': 1,
              'ByVertex': len(vertices), 'ByVertice': len(vertices)}
    maps = {'ByPolygonVertex': corners, 'ByPolygon': faces}
    layer_keys = set()
    for layer in (c for c in geom.children if c.name.startswith('LayerElement')):
        if len(layer.props) != 1:
            raise ValueError(f'{layer.name}: invalid layer ID')
        key = layer.name, _id(layer.props[0], b'I')
        if key in layer_keys:
            raise ValueError(f'duplicate layer {key}')
        layer_keys.add(key)
        _layer(layer, counts, maps, slots)
    for table in (c for c in geom.children if c.name == 'Layer'):
        for element in (c for c in table.children if c.name == 'LayerElement'):
            key = _text(element.one('Type').payload()), _id(element.one('TypedIndex').payload(), b'I')
            if key not in layer_keys:
                raise ValueError(f'unmapped layer {key}')
    _replace_array(pvi_node, new_pvi)
    return n, len(faces), dict(sorted(histogram.items()))


def triangulate_fbx(data: bytes):
    """Return the FBX bytes and counts; refuse the entire member on an unsupported mesh."""
    if fbx.fbx_header(data) != ('binary', fbx.REQUIRED_VERSION):
        raise ValueError('require binary FBX 7400')
    try:
        nodes, end, terminated = _read_nodes(data, 27, len(data))
    except fbx._FbxError as exc:
        raise ValueError(f'partial FBX node tree: {exc}') from exc
    footer = data[end:]
    tail = data[23:27] + bytes(120) + _FOOTER_MAGIC
    pad = len(footer) - 16 - len(tail)
    extra = pad - (-(end + 16) % 16)
    if not terminated or extra not in (0, 16) or footer[16:] != bytes(pad) + tail:
        raise ValueError('missing, partial or unsupported FBX footer')

    def serialise():
        out = bytearray(data[:27])
        for node in nodes:
            _write_node(node, out)
        out.extend(bytes(13) + footer[:16])
        out.extend(bytes(-len(out) % 16 + extra) + tail)
        return bytes(out)

    if serialise() != data:
        raise ValueError('FBX parse/write parity failed')
    root = _Node('FBX', [], nodes)
    root.one('GlobalSettings')
    units = fbx.fbx_units(data)['unit_scale_factor']
    if units is None or not math.isfinite(units) or units / 100 <= 0:
        raise ValueError('missing, nonfinite or invalid UnitScaleFactor')
    before = after = 0
    changes = []
    for name, geom, slots in _owners(root):
        try:
            n, m, degrees = _geometry(geom, units / 100, slots)
        except (ValueError, zlib.error, struct.error) as exc:
            raise ValueError(f'{name}: {exc}') from exc
        before += n
        after += m
        if degrees is not None:
            changes.append({'object': name, 'faces_by_degree_before': degrees, 'triangles_after': m})
    if not after and not any(node.name == 'Model' and _text(node.props[2]) == 'Light'
                             for node in root.one('Objects').children):
        raise ValueError('empty FBX: no mesh faces or lighting Model')
    return (serialise() if changes else data), before, after, changes


def _zip_plan(archive):
    seen, members = set(), []
    expanded = 0
    for info in archive.infolist():
        name = info.filename
        parts = PurePosixPath(name).parts
        if len(parts) != 1 or name != parts[0] or any(c in name for c in '\\:') or name in ('.', '..'):
            raise ValueError(f'unsupported ZIP member path {info.orig_filename!r}')
        if info.orig_filename != name or name.casefold() in seen:
            raise ValueError(f'duplicate or invalid ZIP member {name!r}')
        if info.flag_bits & 1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError(f'{name}: unsupported ZIP encryption or compression')
        seen.add(name.casefold())
        members.append(info)
        expanded += info.file_size
    if expanded > _MAX_EXPANDED_ZIP_BYTES:
        raise ValueError('ZIP expanded size exceeds safety limit')
    if not any(info.filename.lower().endswith('.fbx') for info in members):
        raise ValueError('ZIP has no FBX member')
    return members


def _portable_extra(extra):
    """Keep extra records other than ZIP64, whose offsets/sizes are rebuilt."""
    parts = []
    at = 0
    while at < len(extra):
        key, size = struct.unpack_from('<HH', extra, at)
        stop = at + 4 + size
        if stop > len(extra):
            raise ValueError('partial ZIP extra record')
        if key != 1:
            parts.append(extra[at:stop])
        at = stop
    return b''.join(parts)


@lru_cache(maxsize=1)
def _package_core():
    path = Path(__file__).resolve().parents[3] / 'adapters/max/agr_tools/package_core.py'
    spec = importlib.util.spec_from_file_location('_agr_package_core', path)
    if spec is None or spec.loader is None:
        raise ValueError(f'cannot load shared package writer: {path}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rewrite_zip(raw, stage):
    before = after = 0
    changes = []
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = _zip_plan(archive)
        replacements = {}
        for info in members:
            if not info.filename.lower().endswith('.fbx'):
                continue
            try:
                if info.file_size > _MAX_ZIP_BYTES:
                    raise ValueError('FBX exceeds size limit')
                out, n, m, objects = triangulate_fbx(archive.read(info))
            except (ValueError, IndexError, zipfile.BadZipFile, zlib.error, struct.error) as exc:
                raise ValueError(f'{info.filename}: {exc}') from exc
            before += n
            after += m
            if objects:
                replacements[info.filename] = out
                changes.extend({'member': info.filename, **obj} for obj in objects)
        if not after:
            raise ValueError('ZIP has no mesh faces')
        if not changes:
            broken = archive.testzip()
            if broken is not None:
                raise ValueError(f'{broken}: ZIP CRC mismatch')
            stage.write_bytes(raw)
        else:
            with _package_core().open_package_zip(stage) as output:
                output.comment = archive.comment
                for info in members:
                    target = copy(info)
                    # ZIP64 offsets/sizes describe the old archive, not the new one.
                    target.extra = _portable_extra(target.extra)
                    if info.filename in replacements:
                        output.writestr(target, replacements[info.filename])
                    else:
                        with archive.open(info) as a, output.open(target, 'w') as b:
                            shutil.copyfileobj(a, b)
    return before, after, changes


def _stamp(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def _require_new_output(output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise ValueError(f'{output}: output already exists; choose a new ZIP')


def triangulate_package(source: Path, output: Path) -> dict:
    """Write a new ZIP atomically. A report is returned only for the published copy."""
    source, output = Path(source).absolute(), Path(output).absolute()
    _require_new_output(output)
    if source.suffix.lower() != '.zip' or output.suffix.lower() != '.zip':
        raise ValueError('input and output must be ZIP paths')
    if not source.is_file():
        raise ValueError(f'{source}: input is not a ZIP file')
    with source.open('rb') as stream:
        stamp = _stamp(os.fstat(stream.fileno()))
        if not 0 < stamp[2] <= _MAX_ZIP_BYTES:
            raise ValueError('empty ZIP or input exceeds ZIP size limit')
        raw = stream.read(_MAX_ZIP_BYTES + 1)
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) != stamp[2]:
        raise ValueError('source changed during snapshot')
    # A private directory ensures no predictable .partial path can alias an
    # input. No-replace publish also protects a destination created after preflight.
    with tempfile.TemporaryDirectory(prefix='.triangulate-', dir=output.parent) as directory:
        stage = Path(directory) / 'package.partial'
        before, after, changes = _rewrite_zip(raw, stage)
        with stage.open('rb') as stream:
            out_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
        with source.open('rb') as stream:
            if (_stamp(os.fstat(stream.fileno())) != stamp or hashlib.file_digest(stream, 'sha256').hexdigest() != digest
                    or _stamp(os.fstat(stream.fileno())) != stamp or _stamp(source.stat()) != stamp):
                raise ValueError('source changed before publication')
        try:
            _package_core()._publish(stage, output)
        except FileExistsError as exc:
            raise ValueError(f'{output}: output already exists; nothing replaced') from exc
    return {'input': str(source), 'output': str(output), 'input_sha256': digest, 'output_sha256': out_hash,
            'changed_objects': changes, 'max_vertex_move_m': 0, 'triangles_before': before, 'triangles_after': after}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='agr package triangulate', description='Triangulate a new copy of a delivery ZIP.')
    parser.add_argument('--in', dest='source', type=Path, required=True, help='input delivery ZIP (read-only)')
    parser.add_argument('--out', type=Path, required=True, help='new ZIP in an existing directory')
    args = parser.parse_args(argv)
    try:
        from dt_ai.parts.gate1 import require_bound_write
        _require_new_output(args.out)
        require_bound_write(args.source, outputs=(args.out,))
        result = triangulate_package(args.source, args.out)
    except (ValueError, OSError, zipfile.BadZipFile, EOFError, zlib.error, struct.error) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0
