"""#1837: Ground FBX readback matches quads (and triangles) to the source mesh by the degree-aware centre.

Native Blender 5.1 headless build + readback of synthetic, non-origin fixtures (no mocked Blender API).
"""
import hashlib
import json
import subprocess
from pathlib import Path

import pytest
from dt_ai.core.blender_runner import blender_executable

BLENDER = Path(blender_executable())
SCRIPT = 'tools/blender/ground_json_to_fbx.py'

# SYNTHETIC: planar slope z = 150 + 0.1 x, far from the origin (placement offset is non-zero).
X0, Y0 = 1000.5, 2000.25
_XY = [(0, 0), (2, 0), (2, 2), (0, 2), (4, 1)]
VERTS = [[X0 + x, Y0 + y, round(150 + 0.1 * (X0 + x), 6)] for x, y in _XY]
QUAD, TRI = [0, 1, 2, 3], [1, 4, 2]


def mesh(quad=QUAD, mat=(0, 1)) -> dict:
    return dict(verts=VERTS, faces=[list(quad), TRI], slots=['Tile', 'Lawn'], mat=list(mat), level=[0, 0],
                uv=[[[0, 0], [1, 0], [1, 1], [0, 1]], [[1, 0], [1, 0.5], [1, 1]]])


def _blender(*args):
    return subprocess.run([str(BLENDER), '--background', '--factory-startup', '--threads', '1',
                           '--python-exit-code', '1', '--python', SCRIPT, '--', *map(str, args)],
                          capture_output=True, text=True)


def _build(tmp_path, name, data, *extra):
    src, fbx = tmp_path / f'{name}.json', tmp_path / f'{name}.fbx'
    src.write_text(json.dumps(data))
    run = _blender('build', src, fbx, 'Synthetic', 'SYNTHETIC_LOCAL', *extra)
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    return fbx


def _readback(tmp_path, fbx, name, data, *extra):
    run, rep = _readback_run(tmp_path, fbx, name, data, *extra)
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    return json.loads(rep.read_text())


def _readback_run(tmp_path, fbx, name, data, *extra):
    src, rep = tmp_path / f'{name}.src.json', tmp_path / f'{name}.readback.json'
    src.write_text(json.dumps(data))
    return _blender('readback', fbx, src, rep, *extra), rep


def _mutate(fbx, dst, body, *, placement=True):
    """Synthetic fault injection only: import <fbx>, run <body> on the scene, export <dst>, and bind the VPM
    profile record of <fbx> to the mutated bytes (and copy its placement record unless placement=False)."""
    script = dst.with_suffix('.mutate.py')
    script.write_text(f'import bpy\nbpy.ops.import_scene.fbx(filepath={str(fbx)!r})\n{body}\n'
                      f'bpy.ops.export_scene.fbx(filepath={str(dst)!r})\n', encoding='utf-8')
    run = subprocess.run([str(BLENDER), '--background', '--factory-startup', '--threads', '1',
                          '--python-exit-code', '1', '--python-expr',
                          f'import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); '
                          f'exec(open({str(script)!r}).read())'], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    meta = json.loads(Path(str(fbx) + '.export_meta.json').read_text(encoding='utf-8'))
    meta.update(exported_files=[dst.name], exported_sha256={dst.name: hashlib.sha256(dst.read_bytes()).hexdigest()})
    Path(str(dst) + '.export_meta.json').write_text(json.dumps(meta), encoding='utf-8')
    if placement:
        # #1931: the mutated bytes get a #1922 byte-bound receipt of their own (as the UCX / bind producers write it)
        rec = json.loads(Path(str(fbx) + '.placement.json').read_text(encoding='utf-8'))
        rec.update(fbx=str(dst), fbx_sha256=hashlib.sha256(dst.read_bytes()).hexdigest())
        Path(str(dst) + '.placement.json').write_text(json.dumps(rec), encoding='utf-8')
    return dst


def _add_ucx(n, *, rename_ground=None):
    body = ''.join(f'bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, {150 + i}))\n'
                   f'bpy.context.active_object.name = "UCX_SM_Synthetic_Ground_{i:03d}"\n' for i in range(1, n + 1))
    if rename_ground:
        body += f'bpy.data.objects["SM_Synthetic_Ground"].name = {rename_ground!r}\n'
    return body


@pytest.fixture(scope="module", autouse=True)
def staged_exporter(native_checkout):
    import sys
    root, env = native_checkout
    with pytest.MonkeyPatch.context() as patch:
        for key, value in env.items():
            patch.setenv(key, value)
        patch.setattr(sys.modules[__name__], "SCRIPT", str(root / SCRIPT))
        yield


@pytest.fixture(scope='module')
def built(tmp_path_factory):
    if not BLENDER.exists():
        pytest.skip('Blender 5.1.2 required')
    tmp = tmp_path_factory.mktemp('gr1837')
    return tmp, _build(tmp, 'good', mesh()), _build(tmp, 'flipped', mesh(quad=QUAD[::-1]))


def test_quad_and_triangle_fully_matched_off_origin(built):
    tmp, fbx, _ = built
    facts = _readback(tmp, fbx, 'good', mesh())
    assert facts['placement_offset'][:2] == pytest.approx([X0 + 2, Y0 + 1])
    assert facts['faces_matched_by_centre'] == 2
    cm = facts['centre_match']
    assert (cm['expected'], cm['matched'], cm['unmatched_source_faces'], cm['unmatched_imported_faces']) == (2, 2, [], [])
    assert cm['complete'] is True
    assert facts['material_mismatch'] == 0 and facts['material_by_centre'] == 'pass'
    assert facts['surface_faces_normal_down'] == 0 and facts['surface_normals_by_centre'] == 'pass'
    assert facts['material_mismatch_by_order'] == 0


def test_wrong_quad_material_is_caught_by_centre(built):
    tmp, fbx, _ = built
    facts = _readback(tmp, fbx, 'wrongmat', mesh(mat=(1, 1)))  # JSON says the quad is Lawn; FBX has Tile
    assert facts['material_mismatch'] == 1, facts['faces_matched_by_centre']
    assert facts['centre_match']['matched'] == 2 and facts['centre_match']['complete'] is True
    assert facts['material_by_centre'] == 'fail'
    assert facts['material_mismatch_by_order'] == 1  # the separate order-based check stays intact


def test_reversed_surface_quad_normal_is_caught(built):
    tmp, _, flipped = built
    data = mesh(quad=QUAD[::-1])
    facts = _readback(tmp, flipped, 'flipped', data)
    assert facts['surface_faces_normal_down'] == 1, facts['faces_matched_by_centre']
    assert facts['centre_match']['matched'] == 2 and facts['centre_match']['complete'] is True
    assert facts['surface_normals_by_centre'] == 'fail'
    assert facts['material_mismatch'] == 0


def test_unmatched_quad_is_reported_not_passed(built):
    tmp, fbx, _ = built
    data = mesh()
    verts = [list(v) for v in VERTS]
    verts[3][0] += 0.5  # SYNTHETIC: source quad no longer matches the exported quad
    data['verts'] = verts
    facts = _readback(tmp, fbx, 'moved', data)
    cm = facts['centre_match']
    assert (cm['matched'], cm['unmatched_source_faces'], cm['unmatched_imported_faces']) == (1, [0], [0])
    assert cm['complete'] is False
    assert facts['material_mismatch'] == 0 and facts['material_by_centre'] == 'incomplete'
    assert facts['surface_normals_by_centre'] == 'incomplete'


@pytest.fixture(scope='module')
def tile_exports(tmp_path_factory):
    if not BLENDER.exists():
        pytest.skip('Blender 5.1.2 required')
    tmp = tmp_path_factory.mktemp('gr1854')
    data = mesh()
    data['uv'][1] = [[1, 0], [2, 0], [1, 1]]
    swapped = {**data, 'uv': [
        [[u + shift, v] for u, v in face] for face, shift in zip(data['uv'], [1, -1])
    ]}
    return tmp, data, _build(tmp, '0001_Decoy_Ground', data, '--profile', 'vpm'), _build(
        tmp, 'swapped', swapped, '--profile', 'vpm')


@pytest.mark.parametrize('case,status', [
    ('matched', 'pass'), ('swapped', 'fail'), ('missing', 'not_measured'), ('empty', 'not_measured'),
    ('partial', 'fail'), ('crossing', 'fail'), ('nonfinite', 'fail'), ('infinite', 'fail'),
    ('unsupported', 'fail'), ('duplicate_slot', 'fail'), ('unmapped_material', 'fail'),
])
def test_vpm_readback_udim_by_material(tile_exports, case, status):
    tmp, data, fbx, swapped = tile_exports
    expected = dict(data)
    if case == 'missing':
        del expected['uv']
    elif case == 'empty':
        expected['uv'] = []
    elif case == 'partial':
        expected['uv'] = data['uv'][:1]
    elif case in {'crossing', 'nonfinite', 'infinite', 'unsupported'}:
        u = {'crossing': 2.25, 'nonfinite': float('nan'), 'infinite': float('inf'), 'unsupported': '2'}[case]
        expected['uv'] = [data['uv'][0], [[1, 0], [u, 0], [1, 1]]]
    elif case == 'duplicate_slot':
        expected['slots'] = ['Tile', 'Tile']
    elif case == 'unmapped_material':
        expected['slots'] = ['Tile', 'Other']
    report = _readback(tmp, swapped if case == 'swapped' else fbx, case, expected)
    tile, lawn = ('M_Synthetic_Ground_' + slot for slot in ('Tile', 'Lawn'))
    facts = report['uv_tiles']
    assert facts['tiles'] == [1001, 1002]
    assert facts['by_material'] == ({tile: [1002], lawn: [1001]} if case == 'swapped'
                                    else {tile: [1001], lawn: [1002]})
    assignment = facts['udim_assignment']
    assert assignment['status'] == status
    if case in ('matched', 'swapped'):
        assert assignment['differences'] == ({
            tile: {'expected': [1001], 'observed': [1002]},
            lawn: {'expected': [1002], 'observed': [1001]},
        } if case == 'swapped' else {})
    elif case == 'unmapped_material':
        assert set(assignment['differences']) == {lawn, 'M_Synthetic_Ground_Other'}
    else:
        assert assignment['reason']


def test_vpm_readback_straddling_face_is_named(tile_exports, tmp_path):
    _, data, _, _ = tile_exports
    crossing = {**data, 'uv': [data['uv'][0], [[1, 0], [2.25, 0], [1, 1]]]}
    fbx = _build(tmp_path, 'crossing', crossing, '--profile', 'vpm')
    uv = _readback(tmp_path, fbx, 'crossing', data)['uv_tiles']
    assert uv['straddling'] == 1
    assignment = uv['udim_assignment']
    assert assignment['status'] == 'fail'
    assert set(assignment['invalid_imported_faces_by_material']) == {'M_Synthetic_Ground_Lawn'}


def test_vpm_readback_without_an_imported_uv_layer(tile_exports, tmp_path):
    _, data, fbx, _ = tile_exports
    dst = tmp_path / 'no_uv.fbx'
    script = tmp_path / 'remove_uv.py'
    script.write_text(
        'import bpy\n'
        f'bpy.ops.import_scene.fbx(filepath={str(fbx)!r})\n'
        'mesh, = bpy.data.meshes\n'
        'mesh.uv_layers.remove(mesh.uv_layers.active)\n'
        f'bpy.ops.export_scene.fbx(filepath={str(dst)!r})\n', encoding='utf-8')
    run = subprocess.run([str(BLENDER), '--background', '--factory-startup', '--threads', '1',
                          '--python-exit-code', '1', '--python-expr',
                          f'import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); '
                          f'exec(open({str(script)!r}).read())'], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    # Synthetic fault injection only: bind the VPM profile to the mutated FBX bytes.
    meta = json.loads(Path(str(fbx) + '.export_meta.json').read_text(encoding='utf-8'))
    meta.update(exported_files=[dst.name], exported_sha256={dst.name: hashlib.sha256(dst.read_bytes()).hexdigest()})
    Path(str(dst) + '.export_meta.json').write_text(json.dumps(meta), encoding='utf-8')
    report = _readback(tmp_path, dst, 'no_uv', data, 4096, 0, 5000)
    assert report['uv_layers'] == []
    uv = report['uv_tiles']
    assert uv['by_material'] == {}
    assert uv['udim_assignment']['status'] == 'not_measured'
    assert uv['udim_assignment']['reason'] == 'imported Ground has no applicable UV evidence'


@pytest.mark.parametrize('case', ['missing_profile', 'stale_profile', 'npm'])
def test_readback_without_vpm_profile_evidence(tile_exports, tmp_path, case):
    _, data, fbx, _ = tile_exports
    copied = tmp_path / ('SM_Synthetic_Ground.fbx' if case == 'missing_profile' else fbx.name)
    copied.write_bytes(fbx.read_bytes())
    if case != 'missing_profile':
        meta = json.loads(Path(str(fbx) + '.export_meta.json').read_text(encoding='utf-8'))
        if case == 'stale_profile':
            meta['exported_sha256'][fbx.name] = '0' * 64
        else:
            # Explicit NPM atlas: deliberately shares tile 1001 across source slots.
            atlas = {**data, 'uv': [data['uv'][0], [[0, 0], [1, 0], [0, 1]]]}
            copied = _build(tmp_path, 'SM_Synthetic_Ground', atlas, '--profile', 'npm')
        if case == 'stale_profile':
            Path(str(copied) + '.export_meta.json').write_text(json.dumps(meta))
    facts = _readback(tmp_path, copied, case, data, 4096, 0, 5000)['uv_tiles']
    if case == 'npm':
        assert facts == {'tiles': [1001], 'straddling': 0, 'mirrored_faces': 0}
    else:
        assert facts['udim_assignment']['status'] == 'not_measured'
        assert facts['tiles'] == [1001, 1002]


def test_readback_report_cannot_alias_source(tile_exports):
    tmp, data, fbx, _ = tile_exports
    src = tmp / 'alias.src.json'
    src.write_text(json.dumps(data))
    original = src.read_bytes()
    alias = tmp / 'hardlink.json'
    alias.hardlink_to(src)
    for dst in (src, alias):
        run = _blender('readback', fbx, src, dst)
        assert run.returncode != 0
        assert src.read_bytes() == alias.read_bytes() == original


# #1921: one Ground surface selected by name, independent of UCX; placement record; opt-in strict UDIM exit.
@pytest.mark.parametrize('n_ucx', [0, 1, 3])
@pytest.mark.parametrize('which,status', [('matched', 'pass'), ('swapped', 'fail')])
def test_vpm_readback_selects_ground_beside_ucx(tile_exports, tmp_path, n_ucx, which, status):
    _, data, fbx, swapped = tile_exports
    src = swapped if which == 'swapped' else fbx
    dst = _mutate(src, tmp_path / src.name, _add_ucx(n_ucx))
    report = _readback(tmp_path, dst, f'{which}{n_ucx}', data)
    ucx = [f'UCX_SM_Synthetic_Ground_{i:03d}' for i in range(1, n_ucx + 1)]
    sel = report['ground_selection']
    assert (sel['status'], sel['selected']) == ('selected', 'SM_Synthetic_Ground'), sel
    assert sorted(e['name'] for e in sel['excluded']) == ucx
    assert report['centre_match']['complete'] is True and report['faces_expected'] == 2
    assignment = report['uv_tiles']['udim_assignment']
    assert assignment['status'] == status, assignment  # the per-material negative control is preserved
    assert 'strict_udim' not in report  # legacy invocation: unchanged, exit 0


@pytest.mark.parametrize('case,result,code', [
    ('matched', 'measured_pass', 0), ('swapped', 'measured_fail', 1), ('missing', 'insufficient_evidence', 2),
    ('no_ground', 'insufficient_evidence', 2), ('npm', 'insufficient_evidence', 2)])
def test_strict_udim_exit_after_writing_the_report(tile_exports, tmp_path, case, result, code):
    _, data, fbx, swapped = tile_exports
    expected = {k: v for k, v in data.items() if not (case == 'missing' and k == 'uv')}
    target = {'swapped': swapped}.get(case, fbx)
    if case == 'no_ground':
        target = _mutate(fbx, tmp_path / fbx.name, _add_ucx(1, rename_ground='UCX_SM_Synthetic_Ground_002'))
    elif case == 'npm':
        target = _build(tmp_path, 'SM_Synthetic_Ground', data, '--profile', 'npm')
    run, rep = _readback_run(tmp_path, target, case, expected, '--strict-udim')
    assert run.returncode == code, run.stdout[-2000:] + run.stderr[-2000:]
    report = json.loads(rep.read_text())  # written and retained before the strict nonzero exit
    assert (report['strict_udim']['result'], report['strict_udim']['exit']) == (result, code)
    if case == 'no_ground':
        assert report['ground_selection']['status'] == 'missing'
        assert report['uv_tiles']['udim_assignment']['status'] == 'not_measured'
        legacy, legacy_rep = _readback_run(tmp_path, target, 'no_ground_legacy', expected)
        assert legacy.returncode == 1 and json.loads(legacy_rep.read_text())['ground_selection']['status'] == 'missing'


def test_legacy_readback_exit_zero_on_measured_mismatch(tile_exports, tmp_path):
    _, data, _, swapped = tile_exports
    run, rep = _readback_run(tmp_path, swapped, 'legacy', data)
    report = json.loads(rep.read_text())
    assert run.returncode == 0 and report['uv_tiles']['udim_assignment']['status'] == 'fail'
    assert 'strict_udim' not in report


@pytest.mark.parametrize('placement', ['missing', 'zero', 'invalid', 'stale', 'origin_only', 'copied_legacy'])
def test_missing_placement_is_not_a_zero_offset(tile_exports, tmp_path, placement):
    _, data, fbx, _ = tile_exports
    dst = tmp_path / fbx.name
    dst.write_bytes(fbx.read_bytes())
    Path(str(dst) + '.export_meta.json').write_bytes(Path(str(fbx) + '.export_meta.json').read_bytes())
    digest = hashlib.sha256(dst.read_bytes()).hexdigest()
    receipt = {'fbx': str(dst), 'crs': 'SYNTHETIC_LOCAL', 'origin_msk77_xyz': [0, 0, 0],
               'mesh_xyz = msk77_xyz - origin_msk77_xyz': True, 'object_location': [0.0, 0.0, 0.0],
               'fbx_sha256': digest}
    if placement != 'missing':
        Path(str(dst) + '.placement.json').write_text(
            {'zero': json.dumps(receipt), 'invalid': '{"origin_msk77_xyz": [0, 0]}',
             # #1931: a byte-bound receipt (#1922) of other FBX bytes is not a recorded offset
             'stale': json.dumps({**receipt, 'fbx_sha256': '0' * 64}),
             # #1931 r1: three finite numbers alone, or a legacy receipt naming another FBX, are not a receipt
             'origin_only': '{"origin_msk77_xyz": [1000, 2000, 150]}',
             'copied_legacy': Path(str(fbx) + '.placement.json').read_text(encoding='utf-8')}[placement])
    report = _readback(tmp_path, dst, placement, data)
    assert report['fbx_sha256'] == digest  # #1931: binds the FBX bytes
    assert report['placement']['status'] == {'zero': 'recorded', 'missing': 'missing'}.get(placement, 'invalid')
    if placement == 'zero':  # a recorded zero is used as recorded: the off-origin source does not match
        assert report['placement_offset'] == [0.0, 0.0, 0.0]
        assert report['centre_match']['complete'] is False and report['material_by_centre'] == 'incomplete'
    else:  # no guessed offset: the off-origin comparison is not measured
        assert report['placement_offset'] is None and report['centre_match'] is None
        assert report['material_by_centre'] == report['surface_normals_by_centre'] == 'not_measured'
        assert report['world_bbox'] is None
    assert report['uv_tiles']['udim_assignment']['status'] == 'pass'  # UV evidence does not need placement
