"""Byte-surgical FBX n-gon triangulation (OBSERVE prototype for #217).

Parses a binary FBX into a node tree that keeps every property's raw bytes, rewrites only the
PolygonVertexIndex / Edges and per-polygon-vertex / per-polygon layer arrays of Geometry nodes that
contain faces of degree >= 4, and re-serialises.  Every other property is copied byte for byte; only
node headers (absolute end offsets) and the footer padding are recomputed.

Triangulation is a fan from the first corner of each polygon (convex planar faces only; a non-convex or
non-planar polygon is reported and the geometry is left unchanged so the caller can refuse).
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field

MAGIC = b'Kaydara FBX Binary  \x00\x1a\x00'
ARR = {'f': ('f', 4), 'd': ('d', 8), 'l': ('q', 8), 'i': ('i', 4), 'b': ('b', 1)}
SCAL = {'Y': 2, 'C': 1, 'I': 4, 'F': 4, 'D': 8, 'L': 8}


@dataclass
class Node:
    name: bytes
    props: list  # list of raw property byte strings (type code included)
    children: list = field(default_factory=list)
    has_null: bool = False  # nested list terminated by a null record


def _prop_end(data, at):
    code = chr(data[at])
    if code in SCAL:
        return at + 1 + SCAL[code]
    if code in 'SR':
        return at + 5 + struct.unpack_from('<I', data, at + 1)[0]
    if code in ARR:
        return at + 13 + struct.unpack_from('<I', data, at + 9)[0]
    raise ValueError(f'unknown property type {code!r} at {at}')


def _parse(data, at, end, wide):
    hlen = 25 if wide else 13
    nodes = []
    while at < end:
        if data[at:at + hlen] == b'\x00' * hlen:
            return nodes, at + hlen, True
        stop, count, plen = struct.unpack_from('<QQQ' if wide else '<III', data, at)
        nlen = data[at + hlen - 1]
        name = data[at + hlen:at + hlen + nlen]
        p = at + hlen + nlen
        props = []
        for _ in range(count):
            q = _prop_end(data, p)
            props.append(data[p:q])
            p = q
        node = Node(name, props)
        if p < stop:
            node.children, after, node.has_null = _parse(data, p, stop, wide)
            if after != stop:
                raise ValueError(f'node {name!r} children end {after} != {stop}')
        nodes.append(node)
        at = stop
    return nodes, at, False


def parse(data: bytes):
    if data[:23] != MAGIC:
        raise ValueError('not a binary FBX')
    version = struct.unpack_from('<I', data, 23)[0]
    wide = version >= 7500
    hlen = 25 if wide else 13
    # top level: nodes until a null record
    nodes, at, _ = _parse(data, 27, len(data), wide)
    return {'version': version, 'wide': wide, 'nodes': nodes, 'footer': data[at:], 'hlen': hlen, 'body_len': at}


def _ser(node, start, wide, out):
    hlen = 25 if wide else 13
    body = b''.join(node.props)
    head_at = len(out)
    out += b'\x00' * hlen + node.name + body
    for child in node.children:
        _ser(child, start, wide, out)
    if node.children or node.has_null:
        out += b'\x00' * hlen
    stop = start + len(out)
    fmt = '<QQQ' if wide else '<III'
    out[head_at:head_at + hlen - 1] = struct.pack(fmt, stop, len(node.props), len(body))
    out[head_at + hlen - 1] = len(node.name)


def serialise(doc) -> bytes:
    out = bytearray()
    for node in doc['nodes']:
        _ser(node, 27, doc['wide'], out)
    hlen = doc['hlen']
    out += b'\x00' * hlen
    footer = bytearray(doc['footer'])
    # footer = 16-byte id, padding to 16 alignment, version(4), 120 zero, 16-byte magic
    head = bytearray(MAGIC) + struct.pack('<I', doc['version'])
    fid, tail = footer[:16], footer[16:]
    if len(tail) < 140:
        return bytes(head + out + footer)  # unknown footer layout: copy verbatim
    # tail = pad + version(4) + 120 zeros + 16 magic; writers differ in pad (+16 when aligned, or always +16):
    # keep the source writer's extra over the minimal alignment pad.
    rest = tail[-140:]
    old_pad = len(tail) - 140
    old_end = doc['body_len'] + 16
    extra = old_pad - (((old_end + 15) & ~15) - old_end)
    body_end = len(head) + len(out) + 16
    pad = ((body_end + 15) & ~15) - body_end + extra
    return bytes(head + out + fid + b'\x00' * pad + rest)


def array(raw: bytes):
    code = chr(raw[0])
    n, enc, size = struct.unpack_from('<III', raw, 1)
    blob = raw[13:13 + size]
    if enc:
        blob = zlib.decompress(blob)
    fmt, width = ARR[code]
    return code, list(struct.unpack(f'<{n}{fmt}', blob)), enc


def pack_array(code, values, enc):
    fmt, width = ARR[code]
    blob = struct.pack(f'<{len(values)}{fmt}', *values)
    if enc:
        blob = zlib.compress(blob, 9)
    return code.encode() + struct.pack('<III', len(values), 1 if enc else 0, len(blob)) + blob


def string(raw: bytes):
    return raw[5:].decode('utf-8', 'replace') if raw[:1] == b'S' else None


def child(node, name):
    return next((c for c in node.children if c.name == name), None)


def polygons(pvi):
    polys, cur = [], []
    for v in pvi:
        if v < 0:
            cur.append(~v)
            polys.append(cur)
            cur = []
        else:
            cur.append(v)
    return polys


def geometries(doc):
    objects = next((n for n in doc['nodes'] if n.name == b'Objects'), None)
    return [n for n in (objects.children if objects else []) if n.name == b'Geometry']


def geometry_name(geo):
    name = string(geo.props[1]) if len(geo.props) > 1 else ''
    return (name or '').split('\x00\x01')[0]


def _fan_ok(points, poly, tol):
    """Return (ok, max_off_plane_m) for fanning `poly` from corner 0 (convex + planar)."""
    import math
    p = [points[i] for i in poly]
    nx = ny = nz = 0.0
    for a, b in zip(p, p[1:] + p[:1]):  # Newell normal
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    ln = math.sqrt(nx * nx + ny * ny + nz * nz)
    if ln == 0:
        return False, float('inf')
    n = (nx / ln, ny / ln, nz / ln)
    c = [sum(q[k] for q in p) / len(p) for k in range(3)]
    off = max(abs(sum((q[k] - c[k]) * n[k] for k in range(3))) for q in p)
    for i in range(len(p)):  # convexity: every corner turns the same way as the Newell normal
        a, b, d = p[i - 1], p[i], p[(i + 1) % len(p)]
        u = [b[k] - a[k] for k in range(3)]
        v = [d[k] - b[k] for k in range(3)]
        cr = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        if sum(cr[k] * n[k] for k in range(3)) < -1e-12:
            return False, off
    return off <= tol, off


def triangulate_geometry(geo, tol=1e-4):
    """Rewrite one Geometry node in place. Returns a report dict; changes nothing on refusal."""
    pvi_node = child(geo, b'PolygonVertexIndex')
    verts_node = child(geo, b'Vertices')
    code, pvi, enc = array(pvi_node.props[0])
    polys = polygons(pvi)
    hist = {}
    for p in polys:
        hist[len(p)] = hist.get(len(p), 0) + 1
    rep = {'geometry': geometry_name(geo), 'degrees_before': {str(k): v for k, v in sorted(hist.items())}}
    if all(len(p) == 3 for p in polys):
        rep['action'] = 'unchanged_all_triangles'
        return rep
    _, flat, _ = array(verts_node.props[0])
    points = [tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)]
    max_off, refused = 0.0, []
    for k, p in enumerate(polys):
        if len(p) > 3:
            ok, off = _fan_ok(points, p, tol)
            max_off = max(max_off, off)
            if not ok:
                refused.append(k)
    rep['max_off_plane_m'] = max_off
    if refused:
        rep['action'] = 'refused_nonconvex_or_nonplanar'
        rep['refused_polygons'] = refused[:20]
        return rep
    # corner maps: new polygon-vertex -> old polygon-vertex; new polygon -> old polygon
    pv_map, poly_map, new_pvi, starts = [], [], [], []
    at = 0
    for k, p in enumerate(polys):
        corners = list(range(at, at + len(p)))
        for j in range(1, len(p) - 1):
            tri = (corners[0], corners[j], corners[j + 1])
            pv_map.extend(tri)
            poly_map.append(k)
            new_pvi.extend([pvi_index(pvi, tri[0]), pvi_index(pvi, tri[1]), ~pvi_index(pvi, tri[2])])
        at += len(p)
    pvi_node.props[0] = pack_array(code, new_pvi, enc)
    # Edges: recompute as first occurrence of each undirected edge, in polygon-vertex order
    edges_node = child(geo, b'Edges')
    if edges_node is not None:
        ecode, _old, eenc = array(edges_node.props[0])
        seen, edges = set(), []
        base = 0
        tris = polygons(new_pvi)
        for t in tris:
            for j in range(3):
                a, b = t[j], t[(j + 1) % 3]
                key = (min(a, b), max(a, b))
                if key not in seen:
                    seen.add(key)
                    edges.append(base + j)
            base += 3
        edges_node.props[0] = pack_array(ecode, edges, eenc)
        rep['edges_before_after'] = [len(_old), len(edges)]
    layers = []
    for layer in geo.children:
        if not layer.name.startswith(b'LayerElement'):
            continue
        mapping = child(layer, b'MappingInformationType')
        refmode = child(layer, b'ReferenceInformationType')
        mtype = string(mapping.props[0]) if mapping else ''
        rtype = string(refmode.props[0]) if refmode else ''
        idx_names = {b'UVIndex', b'NormalsIndex', b'BinormalsIndex', b'TangentsIndex', b'ColorIndex'}
        direct_names = {b'UV', b'Normals', b'NormalsW', b'Binormals', b'BinormalsW', b'Tangents', b'TangentsW',
                        b'Colors', b'Smoothing', b'Materials'}
        for arr in layer.children:
            if not arr.props or chr(arr.props[0][0]) not in ARR:
                continue
            acode, vals, aenc = array(arr.props[0])
            if mtype == 'ByPolygonVertex':
                if arr.name in idx_names or (rtype == 'Direct' and arr.name in direct_names):
                    width = len(vals) // len(pvi) if len(pvi) else 0
                    if width * len(pvi) != len(vals):
                        raise ValueError(f'{layer.name!r}/{arr.name!r}: {len(vals)} not a multiple of {len(pvi)}')
                    new = [vals[m * width + w] for m in pv_map for w in range(width)]
                    arr.props[0] = pack_array(acode, new, aenc)
                    layers.append(f'{layer.name.decode()}/{arr.name.decode()}:pv')
            elif mtype == 'ByPolygon':
                if arr.name in idx_names or arr.name in direct_names:
                    width = len(vals) // len(polys) if polys else 0
                    if width * len(polys) != len(vals):
                        raise ValueError(f'{layer.name!r}/{arr.name!r}: {len(vals)} not a multiple of {len(polys)}')
                    new = [vals[m * width + w] for m in poly_map for w in range(width)]
                    arr.props[0] = pack_array(acode, new, aenc)
                    layers.append(f'{layer.name.decode()}/{arr.name.decode()}:poly')
            elif mtype == 'ByEdge' and arr.name == b'Smoothing':
                raise ValueError('ByEdge smoothing not supported by the prototype')
    rep['layers_remapped'] = layers
    rep['triangles_after'] = len(poly_map)
    rep['action'] = 'triangulated'
    return rep


def pvi_index(pvi, corner):
    v = pvi[corner]
    return ~v if v < 0 else v


def triangulate(data: bytes, only=None, tol=1e-4):
    """Return (new_bytes, reports). `only(name)` restricts which geometries may change."""
    doc = parse(data)
    reports = []
    for geo in geometries(doc):
        name = geometry_name(geo)
        if only is not None and not only(name):
            reports.append({'geometry': name, 'action': 'out_of_scope'})
            continue
        reports.append(triangulate_geometry(geo, tol))
    if not any(r['action'] == 'triangulated' for r in reports):
        return data, reports  # byte-identical no-op
    return serialise(doc), reports
