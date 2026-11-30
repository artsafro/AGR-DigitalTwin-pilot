"""new-case: known-answer synthetic UV shell observations and read-only CLI (#2145)."""
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tools.blender import vpm_uv_policy as policy
from twinqa.scene import find_blender

ROOT = Path(__file__).resolve().parents[1]


def triangle(x, y, w: float = 512, h: float = 512, *, px=4096, metres: float = 1, flipped=False, name='mesh'):
    uv = [(x / px, y / px), ((x+w) / px, y / px), (x / px, (y+h) / px)]
    if flipped:
        uv.reverse()
    return {'name': name, 'vertices': [(0, 0, 0), (metres, 0, 0), (0, metres, 0)],
            'triangles': [[0, 'finish', [0, 1, 2], uv]]}


def readback(*meshes):
    return {'schema': 'uv-shell-input-v1', 'readback_ok': True, 'meshes': list(meshes)}


def bindings(*, px=4096, stackable=False):
    return {'finish': {'tiles': {'1001': px, '1002': px}, 'stackable': stackable}}


def observe(*meshes, profile='vpm', **kwargs):
    return policy.observe_uv_shells(readback(*meshes), bindings(**kwargs), profile=profile)


def test_gap_and_edge_in_texture_pixels():
    report = observe(triangle(16, 512), triangle(552, 512, name='b'))
    assert report.get('mode') == 'OBSERVE'
    assert report['shells'][0]['tile_edge_px'] == 16
    assert report['shells'][0]['nearest_gap_px'] == 24
    assert report['shells'][0]['padding_reference_px'] == 32
    assert {'shell_gap', 'tile_edge'} <= set(report['shells'][0]['findings'])


@pytest.mark.parametrize('profile,px,need', [('npm', 1024, 8), ('npm', 2048, 8),
                                             ('vpm', 2048, 16), ('vpm', 4096, 32)])
@pytest.mark.parametrize('offset,code', [(-1, 'shell_gap'), (0, 'shell_gap_at_threshold'), (1, None)])
def test_generated_padding_boundary(profile, px, need, offset, code):
    left = triangle(64, 64, 128, 128, px=px)
    right = triangle(192 + need + offset, 64, 128, 128, name='b', px=px)
    shell = observe(left, right, px=px, profile=profile)['shells'][0]
    assert shell['nearest_gap_px'] == need + offset
    assert [c for c in shell['findings'] if c.startswith('shell_gap')] == ([code] if code else [])
    if profile == 'npm':
        assert not any(c.startswith('density_') for c in shell['findings'])


@pytest.mark.parametrize('shift,stackable,kind', [(0, True, 'stack'), (0, False, 'overlap'),
                                                 (16, True, 'overlap'), (512, True, 'touch')])
def test_overlap_vs_stack(shift, stackable, kind):
    result = observe(triangle(64, 64), triangle(64+shift, 64, name='b'), stackable=stackable)
    assert [pair['kind'] for pair in result.get('contacts', [])] == [kind]
    assert result['shells'][0]['nearest_gap_px'] == (None if kind == 'stack' else 0)
    assert (result['contacts'][0]['area_uv2'] > 0) == (kind != 'touch')


def test_crossing_shell_and_exact_tile_border():
    first = triangle(0, 0, 4096, 2048)
    first['vertices'].append((2, 0, 0))
    first['triangles'][0][3] = [(0.5, .25), (1, .25), (1, .5)]
    exact = observe(first)['shells'][0]
    assert (exact['tile'], exact['tile_edge_px']) == (1001, 0)
    first['triangles'].append([1, 'finish', [2, 1, 3], [(1, .5), (1, .25), (1.5, .25)]])
    shell, = observe(first)['shells']
    assert shell['faces'] == [0, 1]
    assert shell['tile'] is None and shell['density_px_per_m'] is None
    assert 'tile_crossing' in shell['findings']


@pytest.mark.parametrize('mesh,expected', [
    (triangle(64, 64, flipped=True), 'flipped'),
    (triangle(64, 64, .5, 512), 'subpixel'),
    (triangle(64, 64, metres=2), 'density_low'),
    (triangle(64, 64, metres=.25), 'density_high'),
    (triangle(64, 64), 'density_at_threshold'),
])
def test_flip_subpixel_and_density(mesh, expected):
    shell, = observe(mesh).get('shells', [])
    assert expected in shell['findings']
    if expected == 'density_low':
        assert shell['density_px_per_m'] == 256


def test_folded_shell_is_not_a_stack():
    a = triangle(64, 64)
    u, v, w = a['triangles'][0][3]
    a['vertices'].append((1, 1, 0))
    a['triangles'].append([1, 'finish', [1, 0, 3], [v, u, w]])
    shell, = observe(a, stackable=True)['shells']
    assert {'self_overlap', 'flipped'} <= set(shell['findings'])


def test_dense_equal_footprints_are_counted_without_pair_expansion():
    meshes = [triangle(64, 64, name=f'copy-{i}') for i in range(80)]
    meshes.append(triangle(64, 64, flipped=True, name='mirrored'))
    meshes.append(triangle(592, 64, name='separate'))
    report = observe(*meshes, stackable=True)
    assert report['contact_counts'] == {'stack': 3160, 'overlap': 80, 'touch': 0}
    assert len(report['contacts']) == 2
    assert report['shells'][0]['nearest_gap_px'] == 0
    assert report['shells'][0]['nearest_shell'] == 80
    assert report['shells'][-1]['nearest_gap_px'] == 16


def test_partial_native_quad_is_rejected():
    mesh = triangle(64, 64)
    mesh.update(polygons=1, polygon_degrees=[4])
    with pytest.raises(ValueError, match='triangulation'):
        observe(mesh)


def test_contact_sampling_keeps_exhaustive_counts_and_findings(monkeypatch):
    monkeypatch.setattr(policy, 'CONTACT_LIMIT', 1)
    meshes = [triangle(64 + i, 64, name=f'part-{i}') for i in range(5)]
    report = observe(*meshes)
    assert report['contact_counts']['overlap'] == 10
    assert report['omitted_contact_rows']['overlap'] == 9
    assert len(report['contacts']) == 1
    assert all('overlap' in shell['findings'] and shell['nearest_gap_px'] == 0 for shell in report['shells'])


@pytest.mark.parametrize('case', ['empty', 'partial', 'stale', 'failed_status', 'nan', 'inf', 'unmapped',
                                  'tile', 'duplicate', 'unsupported'])
def test_invalid_input(case):
    good, bad = triangle(64, 64), triangle(256, 256, name='b')
    data = readback(good, bad)
    config = bindings()
    if case == 'empty':
        data['meshes'] = []
    elif case == 'partial':
        bad['triangles'][0][3] = []
    elif case == 'stale':
        data['schema'] = 'uv-shell-input-v0'
    elif case == 'failed_status':
        data['readback_ok'] = False
    elif case in ('nan', 'inf'):
        bad['triangles'][0][3][0] = (float(case), .25)
    elif case == 'unmapped':
        bad['triangles'][0][1] = 'unknown'
    elif case == 'tile':
        bad['triangles'][0][3] = [(3, .25), (3.5, .25), (3, .5)]
    elif case == 'unsupported':
        config = bindings(px=1024)
    else:
        bad['triangles'].append(copy.deepcopy(bad['triangles'][0]))
    with pytest.raises(ValueError):
        policy.observe_uv_shells(data, config)


def test_cli_in_fresh_process(tmp_path):
    source, config, output, alias = (tmp_path / p for p in ('source.json', 'config.json', 'out.json', 'alias.json'))
    source.write_text(json.dumps(readback(triangle(16, 512))), encoding='utf-8')
    config.write_text(json.dumps(bindings()), encoding='utf-8')
    alias.hardlink_to(source)
    source_bytes, config_bytes = source.read_bytes(), config.read_bytes()

    def run(source_path, out_path):
        return subprocess.run([sys.executable, str(ROOT / 'tools/blender/vpm_uv_policy.py'),
                               str(source_path), str(config), str(out_path)], capture_output=True, text=True)

    assert run(source, alias).returncode != 0
    config_alias = tmp_path / 'config-alias.json'
    config_alias.hardlink_to(config)
    assert run(config_alias, output).returncode != 0 and not output.exists()
    bad = tmp_path / 'bad.json'
    bad.write_text('{}', encoding='utf-8')
    assert run(bad, output).returncode != 0 and not output.exists()
    assert run(source, output).returncode == 0
    report = json.loads(output.read_text(encoding='utf-8'))
    assert report['mode'] == 'OBSERVE' and report['shells'][0]['tile_edge_px'] == 16
    assert report['shells'][0]['findings']  # observations do not drive the process exit
    assert run(bad, output).returncode != 0
    assert run(source, output).returncode != 0
    assert json.loads(output.read_text(encoding='utf-8')) == report
    assert source.read_bytes() == alias.read_bytes() == source_bytes and config.read_bytes() == config_bytes


def test_publication_rechecks_inputs_and_uses_exclusive_creation(tmp_path, monkeypatch):
    source, config, output = (tmp_path / p for p in ('source.json', 'bindings.json', 'report.json'))
    original = json.dumps(readback(triangle(64, 64)))
    source.write_text(original, encoding='utf-8')
    config.write_text(json.dumps(bindings()), encoding='utf-8')
    observe_input = policy.observe_uv_shells

    def mutate(*args, **kwargs):
        report = observe_input(*args, **kwargs)
        source.write_text(original + '\n', encoding='utf-8')
        return report

    argv = list(map(str, (source, config, output)))
    monkeypatch.setattr(policy, 'observe_uv_shells', mutate)
    with pytest.raises(SystemExit) as changed:
        policy.main(argv)
    assert changed.value.code == 2 and not output.exists()
    source.write_text(original, encoding='utf-8')

    def compete(*args, **kwargs):
        report = observe_input(*args, **kwargs)
        output.hardlink_to(source)
        return report

    monkeypatch.setattr(policy, 'observe_uv_shells', compete)
    with pytest.raises(SystemExit) as collision:
        policy.main(argv)
    assert collision.value.code == 2
    assert output.samefile(source) and output.read_text(encoding='utf-8') == original


@pytest.mark.blender
@pytest.mark.parametrize('suffix', ['.blend', '.fbx'])
def test_native_readback_drives_observe(tmp_path, suffix):
    exe = find_blender()
    if not exe:
        pytest.skip('Blender not found')
    source = tmp_path / ('mesh' + suffix)
    report = tmp_path / 'readback.json'
    script = tmp_path / 'write_fixture.py'
    script.write_text('''import bpy, sys
path = sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new('Mesh')
mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
obj = bpy.data.objects.new('Witness', mesh)
bpy.context.collection.objects.link(obj)
mesh.materials.append(bpy.data.materials.new('finish'))
uv = mesh.uv_layers.new()
for loop, point in zip(uv.data, [(16/4096, .125), (528/4096, .125), (528/4096, .25), (16/4096, .25)]):
    loop.uv = point
if path.endswith('.blend'):
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.scene.unit_settings.scale_length = 0.5
    bpy.ops.wm.save_as_mainfile(filepath=path)
else:
    bpy.ops.export_scene.fbx(filepath=path, object_types={'MESH'})
''', encoding='utf-8')

    def run(script_path, *args):
        return subprocess.run([str(exe), '--background', '--factory-startup', '--disable-autoexec', '--threads', '1',
                               '--python-exit-code', '1', '--python', str(script_path), '--', *map(str, args)],
                              capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)

    result = run(script, source)
    assert result.returncode == 0 and source.is_file(), result.stdout + result.stderr
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    result = run(ROOT / 'tools/blender/fbx_readback.py', source, report, '--observe-uv-input')
    assert result.returncode == 0 and report.is_file(), result.stdout + result.stderr
    raw = json.loads(report.read_text(encoding='utf-8'))
    assert raw['source_sha256'] == hashlib.sha256(source.read_bytes()).hexdigest() == before
    shell, = policy.observe_uv_shells(raw, bindings())['shells']
    assert shell['faces'] == [0]
    assert shell['tile_edge_px'] == 16
    assert shell['density_px_per_m'] == pytest.approx(1024 if suffix == '.blend' else 512)
