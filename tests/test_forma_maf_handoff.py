"""New-case: one-command native handoff refuses aliases and proves FBX readback."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

import pytest
from PIL import Image, ImageDraw

from dt_ai.core.blender_runner import blender_executable
from tools.blender import forma_maf_handoff as driver


ROOT = Path(__file__).resolve().parents[1]


def split_cube(path):
    corners = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
               (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    quads = [(3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]
    blob = bytearray()
    views, accessors, primitives = [], [], []

    def accessor(data, count, shape, component, **extra):
        views.append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)})
        blob.extend(data)
        accessors.append({'bufferView': len(views)-1, 'count': count, 'type': shape,
                          'componentType': component, **extra})
        return len(accessors)-1

    for material, group in enumerate([quads[:5], quads[5:]]):
        points = [corners[i] for quad in group for i in quad]
        pos = accessor(b''.join(struct.pack('<fff', x, z, -y) for x, y, z in points),
                       len(points), 'VEC3', 5126,
                       min=[0, material, -1], max=[1, 1, 0])
        indices = [4*n + i for n in range(len(group)) for i in (0, 1, 2, 0, 2, 3)]
        idx = accessor(struct.pack(f'<{len(indices)}H', *indices), len(indices), 'SCALAR', 5123)
        primitives.append({'attributes': {'POSITION': pos}, 'indices': idx, 'material': material})
    model = {'asset': {'version': '2.0'}, 'buffers': [{'byteLength': len(blob)}],
             'bufferViews': views, 'accessors': accessors, 'meshes': [{'primitives': primitives}],
             'materials': [{'name': 'CubeMaterial'}, {'name': 'TopMaterial'}],
             'nodes': [{'mesh': 0, 'name': 'Cube'}], 'scenes': [{'nodes': [0]}], 'scene': 0}
    data = json.dumps(model).encode()
    data += b' ' * (-len(data) % 4)
    path.write_bytes(struct.pack('<4sIII4s', b'glTF', 2, 28 + len(data) + len(blob), len(data), b'JSON')
                     + data + struct.pack('<I4s', len(blob), b'BIN\0') + blob)
    return path


def invoke(source, mapping, output):
    return subprocess.run([sys.executable, '-m', 'tools.blender.forma_maf_handoff',
                           str(source), str(mapping), str(output)], cwd=ROOT,
                          capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90)


def write_map(path, source, materials):
    path.write_text(json.dumps({'schema': 'forma-maf-handoff/1',
                               'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                               'project': 'fixture', 'scheme_ref': 'fixture/approved finishes',
                               'materials': materials}), encoding='utf-8')


def test_cli_refuses_output_alias(tmp_path):
    source = tmp_path / 'mesh.glb'
    source.write_bytes(b'read only')
    mapping = tmp_path / 'map.json'
    write_map(mapping, source, {'CubeMaterial': 'MAF_ID34_paint_ral1015'})
    paths = [source, mapping, tmp_path / 'hardlink.fbx']
    os.link(source, paths[-1])
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    for alias in paths:
        result = invoke(source, mapping, alias)
        assert result.returncode != 0 and 'alias' in result.stderr, result.stderr
        assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_cli_refuses_stale_hash(tmp_path):
    source = tmp_path / 'mesh.glb'
    source.write_bytes(b'before')
    mapping = tmp_path / 'map.json'
    write_map(mapping, source, {'CubeMaterial': 'MAF_ID34_paint_ral1015'})
    source.write_bytes(b'after!')
    result = invoke(source, mapping, tmp_path / 'new')
    assert result.returncode != 0 and 'source_sha256' in result.stderr, result.stderr
    assert set(tmp_path.iterdir()) == {source, mapping}


@pytest.mark.parametrize('mutation,reason', [
    ('empty', 'complete GLB'), ('partial', 'complete GLB'), ('mode', 'unsupported GLB primitive'),
    ('infinite', 'nonfinite JSON'), ('duplicate-key', 'duplicate JSON key'), ('duplicate-input', 'path alias'),
])
def test_preflight_fail_closed_sources(tmp_path, mutation, reason):
    source = split_cube(tmp_path / 'split.glb')
    mapping = tmp_path / 'config.json'
    old = source.read_bytes()
    if mutation == 'empty':
        source.write_bytes(b'')
    elif mutation == 'partial':
        source.write_bytes(old[:-4])
    elif mutation == 'mode':
        # Set a nontriangle primitive while keeping both GLB chunk lengths valid.
        json_len = int.from_bytes(old[12:16], 'little')
        spec = json.loads(old[20:20+json_len])
        spec['meshes'][0]['primitives'][0]['mode'] = 1
        data = json.dumps(spec).encode()
        data += b' ' * (-len(data) % 4)
        suffix = old[20+json_len:]
        source.write_bytes(struct.pack('<4sIII4s', b'glTF', 2, 20+len(data)+len(suffix), len(data), b'JSON')
                           + data + suffix)
    if mutation == 'duplicate-input':
        os.link(source, mapping)
    else:
        write_map(mapping, source, {'CubeMaterial': 'MAF_ID34_paint_ral1015', 'TopMaterial': 'MAF_ID35_paint_ral1002'})
        if mutation in {'infinite', 'duplicate-key'}:
            raw = mapping.read_text(encoding='utf8')
            raw = raw.replace('"project": "fixture"', '"project": Infinity' if mutation == 'infinite'
                              else '"project": "fixture", "project": "duplicate"')
            mapping.write_text(raw, encoding='utf8')
    before = {f.name: f.read_bytes() for f in tmp_path.iterdir()}
    result = invoke(source, mapping, tmp_path/'new')
    assert result.returncode != 0 and reason in result.stderr, result.stderr
    assert {f.name: f.read_bytes() for f in tmp_path.iterdir()} == before


@pytest.mark.parametrize('mutation,diagnostic', [
    ('native-fail', 'successful native'), ('false-zero', 'successful native'),
    ('input-drift', 'changed during'), ('late-output', 'exists'),
])
def test_stage_publication_refuses_failed_receipt_drift_and_race(tmp_path, monkeypatch, mutation, diagnostic):
    source = split_cube(tmp_path / 'split.glb')
    config = tmp_path / 'map.json'
    output = tmp_path / 'out'
    write_map(config, source, {'CubeMaterial': 'MAF_ID34_paint_ral1015', 'TopMaterial': 'MAF_ID35_paint_ral1002'})
    original = source.read_bytes()

    def native(_script, args, **options):
        _, _, fbx, _, mesh = args
        fbx.write_bytes(b'native-test-fbx')
        mesh.write_bytes(b'native-test-array')
        options['log_path'].write_bytes(b'native-test-log')
        if mutation == 'input-drift':
            source.write_bytes(original[::-1])
        elif mutation == 'late-output':
            output.mkdir()
            (output / 'model.fbx').write_bytes(b'foreign writer')
        return {'schema': 'forma-maf-readback/1', 'drop_list': [], 'readback': {'triangles': 12},
                'status': 'fail' if mutation == 'native-fail' else 'pass',
                'manual_fixes': False if mutation == 'false-zero' else 0}

    monkeypatch.setattr(driver, 'run_blender', native)
    with pytest.raises((ValueError, FileExistsError), match=f'(?i){diagnostic}'):
        driver.handoff(source, config, output)
    assert source.read_bytes() == (original[::-1] if mutation == 'input-drift' else original)
    if mutation == 'late-output':
        assert {p.name: p.read_bytes() for p in output.iterdir()} == {'model.fbx': b'foreign writer'}
    else:
        assert not output.exists()


@pytest.mark.skipif(not Path(blender_executable()).is_file(), reason='Blender not installed')
@pytest.mark.usefixtures("staged_writer")
def test_headless_glb_roundtrip(tmp_path):
    glb = split_cube(tmp_path / 'split.glb')
    mapping = tmp_path / 'map.json'
    materials = {'CubeMaterial': 'MAF_ID34_paint_ral1015', 'TopMaterial': 'MAF_ID35_paint_ral1002'}
    # An unchanged source is used after rejection; stale failure must not be taken as success.
    write_map(mapping, glb, {'CubeMaterial': materials['CubeMaterial']})
    output = tmp_path / 'output'
    failed = invoke(glb, mapping, output)
    assert failed.returncode != 0 and 'TopMaterial' in failed.stderr, failed.stderr
    assert not output.exists()
    write_map(mapping, glb, materials)
    passed = invoke(glb, mapping, output)
    assert passed.returncode == 0, passed.stderr
    report = json.loads((output / 'report.json').read_text(encoding='utf-8'))
    assert report['status'] == 'pass' and report['manual_fixes'] == 0
    assert report['face_binding_preserved'] is True
    assert report['readback']['triangles'] == 12
    assert report['readback']['face_materials'] == {materials['CubeMaterial']: 10, materials['TopMaterial']: 2}
    assert report['readback']['bounds_m'] == pytest.approx([0, 0, 0, 1, 1, 1], abs=1e-5)
    assert report['weld']['removed_vertices'] == 16
    assert report['readback']['uv_layers'] == 1
    assert report['fbx_sha256'] == hashlib.sha256((output / 'model.fbx').read_bytes()).hexdigest()
    assert report['readback_sha256'] == hashlib.sha256((output / 'readback.npz').read_bytes()).hexdigest()
    repeated = invoke(glb, mapping, output)
    assert repeated.returncode != 0 and 'exists' in repeated.stderr
    assert report['fbx_sha256'] == hashlib.sha256((output / 'model.fbx').read_bytes()).hexdigest()

    manifest = tmp_path/'reference.json'
    mask_path = tmp_path/'elevation.png'
    mask = Image.new('1', (4,4))
    ImageDraw.Draw(mask).rectangle((1,1,2,2), fill=1)
    mask.save(mask_path)
    manifest.write_text(json.dumps({'schema': 'forma-maf-observe/1', 'source_ref': '1 m cube front',
                                    'fbx_sha256': report['fbx_sha256'], 'bends': {},
                                    'no_bends_reason': 'only straight edges',
                                    'views': {'front': {'path': mask_path.name,
                                                        'sha256': hashlib.sha256(mask_path.read_bytes()).hexdigest(),
                                                        'u': [1,0,0], 'v': [0,0,1],
                                                        'bounds': [-.5,-.5,1.5,1.5], 'threshold': .8}}}), encoding='utf8')
    argv = [sys.executable, '-m', 'tools.blender.forma_maf_checks', str(output), str(manifest)]
    observed = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding='utf8', timeout=30)
    assert observed.returncode == 0 and json.loads(observed.stdout)['views']['front']['iou'] == 1.0
    mask_path.write_bytes(mask_path.read_bytes()+b'stale')
    refused = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding='utf8', timeout=30)
    assert refused.returncode == 2 and 'stale or unbound evidence' in refused.stderr


@pytest.fixture
def staged_writer(native_writer, monkeypatch):
    import sys
    monkeypatch.setattr(sys.modules[__name__], "ROOT", native_writer)
