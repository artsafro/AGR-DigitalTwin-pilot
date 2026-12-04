"""new-case: byte-surgical delivery triangulation and no-clobber publication probes."""
import json
import math
import os
from pathlib import Path
import shlex
import struct
import subprocess
import sys
from zipfile import ZipFile
import zlib

import pytest

from twinqa import fbx_header as header

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("admitted_writer_fixture")
MAGIC = b'Kaydara FBX Binary  \x00\x1a\x00'


def s(text):
    raw = text.encode()
    return b'S' + struct.pack('<I', len(raw)) + raw


def i(value):
    return b'I' + struct.pack('<i', value)


def uid(value):
    return b'L' + struct.pack('<q', value)


def arr(code, values):
    blob = struct.pack(f'<{len(values)}{code}', *values)
    compressed = zlib.compress(blob, 9)
    return code.encode() + struct.pack('<III', len(values), 1, len(compressed)) + compressed


def node(name, props=(), children=()):
    return name.encode(), props, children


def fbx(points=None, ring=None, defect=None):
    if points is None:
        points = [(0., 0., 0.), (1., 0., 0.), (1., 1., 0.), (0., 1., 0.)]
    if ring is None:
        ring = list(range(len(points)))
    pvi = [*ring[:-1], ~ring[-1]]
    if defect == 'partial': pvi += [0]
    if defect == 'empty': pvi = []
    if defect == 'index': pvi[0] = len(points)
    if defect == 'nan': points[0] = (math.nan, 0, 0)
    if defect == 'inf': points[0] = (math.inf, 0, 0)
    if defect == 'threshold': points = [(0, 0, 0.0001), (1, 0, -0.0001), (1, 1, 0.0001), (0, 1, -0.0001)]
    if defect == 'concave': points = [(0, 0, 0), (2, 0, 0), (0.5, 0.5, 0), (0, 2, 0)]
    if defect == 'collinear': points = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0)]
    if defect == 'star':
        points = [(math.cos(j * math.tau / 5), math.sin(j * math.tau / 5), 0) for j in range(5)]
        ring = [0, 2, 4, 1, 3]
        pvi = [*ring[:-1], ~ring[-1]]
    n = len(ring)

    def layer(kind, mapping, ref, *arrays):
        return node('LayerElement' + kind, [i(0)], [node('MappingInformationType', [s(mapping)]),
                    node('ReferenceInformationType', [s(ref)]), *arrays])

    geometry = node('Geometry', [uid(43), s('Mesh.042\0\1Geometry'), s('Mesh')], [
        node('Vertices', [arr('d', [c for p in points for c in p])]),
        node('PolygonVertexIndex', [arr('i', pvi)]),
        node('Edges', [arr('i', list(range(n)))]),
        layer('UV', 'ByEdge' if defect == 'mapping' else 'ByPolygonVertex', 'IndexToDirect',
              node('UV', [arr('d', [v for j in range(n) for v in (j * 0.125, j * 0.0625)])]),
              node('UVIndex', [arr('i', [n if defect == 'uv_index' else n-1, *range(n-2, -1, -1)])])),
        layer('Normal', 'ByPolygonVertex', 'Direct', node('Normals', [arr('d', [c for j in range(n) for c in (0, j, 1)])])),
        layer('Material', 'ByPolygon', 'IndexToDirect', node('Materials', [arr('i', [1 if defect == 'material' else 0])])),
        *([layer('Mystery', 'ByPolygon', 'Direct', node('Other', [arr('i', [8])]))] if defect == 'layer' else []),
        *([node('UnsupportedPolygonPayload', [arr('i', [8])])] if defect == 'unknown_payload' else []),
    ])
    connect = node('C', [s('OO'), uid(43), uid(44)])
    top = [node('GlobalSettings', [], [node('Properties70', [], [node('P', [s('UnitScaleFactor'), s('double'),
            s('Number'), s(''), b'D' + struct.pack('<d', 100.0)])])]),
           node('Objects', [], [geometry, node('Model', [uid(44), s('OKS_Main\0\1Model'), s('Mesh')]),
                                 node('Material', [uid(45), s('finish'), s('')])]),
           node('Connections', [], [node('C', [s('OO'), uid(45), uid(44)]),
                *([] if defect == 'owner' else [connect]), *([connect] if defect == 'double_owner' else [])])]
    if defect == 'empty_scene':
        top[1:] = [node('Objects'), node('Connections')]
    data = bytearray(MAGIC + struct.pack('<I', 7400))

    def write(element):
        name, props, children = element
        offset = len(data)
        body = b''.join(props)
        data.extend(b'\0' * 13 + name + body)
        for child in children:
            write(child)
        if children:
            data.extend(b'\0' * 13)
        struct.pack_into('<IIIB', data, offset, len(data), len(props), len(body), len(name))

    for element in top:
        write(element)
    data += b'\0' * 13 + b'02uXBbdummyNonce'
    data += b'\0' * (-len(data) % 16)
    data += struct.pack('<I', 7400) + b'\0' * 120 + bytes.fromhex('f85a8c6adef5d97eece90ce3758f290b')
    return bytes(data)


def payloads(data):
    result = {}

    def walk(a, b):
        for n in header._iter_nodes(data, a, b, 7400):
            prop = data[n['props_at']:n['props_end']]
            name = n['name']
            if name in ('Vertices', 'PolygonVertexIndex', 'UV', 'UVIndex', 'Normals', 'Materials', 'Edges'):
                num, enc, size = struct.unpack_from('<III', prop, 1)
                values = zlib.decompress(prop[13:13 + size]) if enc else prop[13:13 + size]
                result[name] = (prop, struct.unpack(f'<{num}{chr(prop[0])}', values))
            walk(n['props_end'], n['end_offset'])

    walk(27, len(data))
    return result


def pack(path, **members):
    with ZipFile(path, 'w') as zip_out:
        zip_out.comment = b'preserve me'
        for name, data in members.items():
            zip_out.writestr(name, data)
    return path


def cli(src, out, command=None):
    words = command or ['agr', 'package', 'triangulate']
    assert words[0] == 'agr'
    return subprocess.run([sys.executable, '-m', 'dt_ai.cli.agr', *words[1:], '--in', str(src), '--out', str(out)],
                          cwd=src.parent, capture_output=True, encoding='utf-8', env={**os.environ, 'PYTHONUTF8':'1'})


@pytest.mark.parametrize('n', range(4, 10))
@pytest.mark.parametrize('reverse', [False, True])
def test_polygon_arrays_only(tmp_path, n, reverse):
    ring = list(range(n))[::(-1 if reverse else 1)]
    data = fbx([(math.cos(j * math.tau / n), math.sin(j * math.tau / n), 0) for j in range(n)], ring)
    source = pack(tmp_path/'SM_Test.zip', **{'mesh.fbx': data, 'map.png': b'opaque', 'untouched.fbx': fbx(ring=[0,1,2])})
    original = source.read_bytes()
    dest = tmp_path/'first.zip'
    result = cli(source, dest)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert [obj['object'] for obj in report['changed_objects']] == ['OKS_Main']
    assert report['max_vertex_move_m'] == 0
    assert report['triangles_before'] == 1 and report['triangles_after'] == n - 1
    with ZipFile(dest) as zipped, ZipFile(source) as old:
        assert zipped.namelist() == old.namelist() and zipped.comment == old.comment
        assert zipped.read('map.png') == b'opaque' and zipped.read('untouched.fbx') == old.read('untouched.fbx')
        output = payloads(zipped.read('mesh.fbx'))
    corners = [j for k in range(1,n-1) for j in (0,k,k+1)]
    assert output['Vertices'] == payloads(data)['Vertices']
    assert output['UV'] == payloads(data)['UV']
    assert output['UVIndex'][1] == tuple(n-1-j for j in corners)
    assert output['Normals'][1] == tuple(c for j in corners for c in (0,j,1))
    assert output['Materials'][1] == (0,) * (n-2)
    assert output['PolygonVertexIndex'][1] == tuple(~ring[j] if k%3==2 else ring[j] for k,j in enumerate(corners))
    assert len(output['Edges'][1]) == 2*n - 3
    second = tmp_path/'second.zip'
    repeat = cli(dest, second)
    assert repeat.returncode == 0, repeat.stderr
    assert json.loads(repeat.stdout)['changed_objects'] == []
    assert second.read_bytes() == dest.read_bytes()
    assert source.read_bytes() == original


@pytest.mark.parametrize(('defect','message'), [
    ('no_fbx','no FBX'), ('header','footer'), ('footer','footer'), ('empty','empty'), ('partial','unterminated'),
    ('index','index'), ('nan','finite'), ('inf','finite'), ('threshold','planar'), ('concave','convex'),
    ('star','convex'), ('collinear','convex'), ('mapping','ByEdge'), ('layer','Mystery'), ('owner','owner'),
    ('double_owner','owner'), ('uv_index','UVIndex'), ('material','Materials'), ('version','7400'),
    ('empty_scene','empty FBX'), ('unknown_payload','UnsupportedPolygonPayload'),
])
def test_invalid_member_is_not_copied(tmp_path, defect, message):
    bad = fbx(defect=defect)
    if defect == 'header': bad = bad[:27]
    if defect == 'footer': bad = bad[:-1]
    if defect == 'version': bad = bad[:23] + struct.pack('<I', 7500) + bad[27:]
    members = {'map.png': b'image'} if defect == 'no_fbx' else {'ok.fbx': fbx(), 'bad.fbx': bad}
    source = pack(tmp_path/'source.zip', **members)
    original = source.read_bytes()
    dest = tmp_path/'dest.zip'
    result = cli(source, dest)
    assert result.returncode != 0 and message in result.stderr and not result.stdout, result
    if defect != 'no_fbx': assert 'bad.fbx' in result.stderr
    assert not dest.exists() and list(tmp_path.iterdir()) == [source] and source.read_bytes() == original


@pytest.mark.parametrize('kind', ['same', 'relative', 'hardlink', 'occupied'])
def test_destination_aliases(tmp_path, kind):
    src = pack(tmp_path/'source.zip', **{'ok.fbx': fbx()})
    dest = tmp_path/'alias.zip'
    if kind == 'same': dest = src
    if kind == 'relative': dest = Path('source.zip')
    if kind == 'hardlink': os.link(src, dest)
    if kind == 'occupied': dest.write_bytes(b'sentinel')
    initial = {p: p.read_bytes() for p in tmp_path.iterdir()}
    result = cli(src, dest)
    assert result.returncode != 0 and 'already exists' in result.stderr, result
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == initial


def test_duplicate_members(tmp_path):
    src = pack(tmp_path/'source.zip', **{'ok.fbx': fbx()})
    with ZipFile(src, 'a') as archive, pytest.warns(UserWarning):
        archive.writestr('ok.fbx', fbx())
    result = cli(src, tmp_path/'out.zip')
    assert result.returncode != 0 and 'duplicate' in result.stderr.lower(), result
    assert list(tmp_path.iterdir()) == [src]


def test_racing_destination(tmp_path, monkeypatch):
    from dt_ai.geometry import package_triangulate as step
    src = pack(tmp_path/'source.zip', **{'ok.fbx': fbx()})
    before = src.read_bytes()
    out = tmp_path/'out.zip'
    sentinel = tmp_path/'out.zip.partial'
    os.link(src, sentinel)
    transform = step.triangulate_fbx

    def compete(data):
        os.link(src, out)
        return transform(data)

    monkeypatch.setattr(step, 'triangulate_fbx', compete)
    with pytest.raises((ValueError, FileExistsError), match='exists'):
        step.triangulate_package(src, out)
    assert out.samefile(src) and sentinel.samefile(src) and src.read_bytes() == before
    assert set(tmp_path.iterdir()) == {src, out, sentinel}


def test_changed_source(tmp_path, monkeypatch):
    from dt_ai.geometry import package_triangulate as step
    src = pack(tmp_path/'source.zip', **{'ok.fbx': fbx()})
    out = tmp_path/'out.zip'
    transform = step.triangulate_fbx

    def edit(data):
        original_stat = src.stat()
        with src.open('r+b') as stream:
            stream.seek(-1, 2)
            stream.write(b'!')
        os.utime(src, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
        return transform(data)

    monkeypatch.setattr(step, 'triangulate_fbx', edit)
    with pytest.raises(ValueError, match='source changed'):
        step.triangulate_package(src, out)
    assert list(tmp_path.iterdir()) == [src] and src.read_bytes().endswith(b'!')


def test_skeleton_step_reaches_cli(tmp_path):
    from tools.architecture.skeleton_guard import load_skeletons
    skeleton = load_skeletons(ROOT)
    sid = 'package-triangulate'
    # Read-only gates may sit between triangulation and V003: they inspect the
    # final ZIP and write only a new report, so triangulation stays the last
    # step that changes the package. zip-complete (#2229) checks atlas maps.
    read_only_gates = {'zip-complete'}
    for spec in skeleton['cells'].values():
        stages = spec['stages']
        if {'package-vpm','package-npm'}.intersection(stages):
            before = stages[:stages.index('validate')]
            while before and before[-1] in read_only_gates:
                before.pop()
            assert before[-1] == sid
    stage = skeleton['stages'][sid]
    assert stage['optional'] is True
    command = shlex.split(stage['calls'].split(' --in', 1)[0])
    src = pack(tmp_path/'source.zip', **{'ok.fbx': fbx()})
    result = cli(src, tmp_path/'out.zip', command)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['changed_objects'][0]['object'] == 'OKS_Main'
