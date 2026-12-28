"""Ground NPM preflight on synthetic relief. Pattern: new-case (#2431)."""
import copy
import hashlib
import json
import subprocess

import pytest

from dt_ai.geometry.ground_texel import check_fbx, check_mesh, repair_unpacked_uv


def patch(size=20):
    side = size / 2048
    return dict(verts=[[9800, 0, 0], [9801, 0, 0], [9801, 1, 0], [9800, 1, 0]],
                faces=[[0, 1, 2], [0, 2, 3]],
                uv=[[[0, 0], [side, 0], [side, side]], [[0, 0], [side, side], [0, side]]])


@pytest.mark.parametrize('density,ok,standard', [(9.999, False, False), (10, True, True), (20, True, True),
                                                  (40, False, True), (40.001, False, False)])
def test_upper_edge_distinguishes_observed_checker_risk(density, ok, standard):
    report = check_mesh(patch(density), 2048)
    assert report['ok'] is ok and report['standards_ok'] is standard
    assert report['min_px_m'] == pytest.approx(density)
    assert report['max_px_m'] == pytest.approx(density)
    if density == 40:
        assert [f['reason'] for f in report['findings']] == ['upper_edge_risk'] * 2


def test_collinear_and_narrow_georeferenced_triangles_are_not_dropped():
    mesh = patch()
    mesh['verts'] = [[9800, 0, 0], [9800, 5, 0], [9800, 10, 0], [9800.018, 10, 0]]
    report = check_mesh(mesh, 2048)
    assert not report['ok'] and report['triangles'] == 2
    assert [f['face'] for f in report['findings']] == [0, 1]
    assert report['findings'][0]['px_m'] is None
    assert report['max_px_m'] == pytest.approx(20 / (10 * .018)**.5)
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize('key,bad', [
    ('verts', [[None, 1, 1]] * 4), ('verts', [[True, 1., 1.]] * 4),
    ('uv', [[[float('nan'), 1]] * 3] * 2), ('uv', []),
    ('faces', [[True, 1, 2]] * 2), ('faces', [[-1, 1, 2]] * 2),
    ('faces', [[0, 1, 4]] * 2), ('faces', [[0, 1, 2, 3]]),
])
def test_refuse_partial_or_non_numeric_mesh(key, bad):
    with pytest.raises(ValueError):
        check_mesh({**patch(), key: bad}, 2048)


def test_uv_repair_is_reversible_and_preserves_shared_edges():
    original = patch(40)
    before = copy.deepcopy(original)
    updated, receipt = repair_unpacked_uv(original, 2048)
    assert receipt['changed_faces'] == [0, 1] and not receipt['before']['ok'] and receipt['after']['ok']
    assert check_mesh(updated, 2048)['max_px_m'] == pytest.approx(25)
    assert updated['uv'][0][2] == updated['uv'][1][1]
    assert original == before and updated['verts'] == original['verts']
    updated['verts'][0][0] = 0
    assert original == before


def test_partial_chart_repair_returns_original_without_side_effects():
    mesh = patch(50)
    mesh['verts'][3][1] = 4
    before = copy.deepcopy(mesh)
    candidate, receipt = repair_unpacked_uv(mesh, 2048)
    assert not receipt['after']['ok'] and receipt['changed_faces'] == []
    assert 'partial' in receipt['reason']
    assert candidate == mesh == before


@pytest.mark.blender
def test_real_fbx_keeps_world_scale_corner_uv_and_hash(tmp_path):
    from twinqa.scene import find_blender

    blender = find_blender()
    if not blender:
        pytest.skip('requires Blender')
    fbx = tmp_path / 'relief.fbx'
    script = tmp_path / 'sample.py'
    script.write_text("""
import bpy
import sys
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new('relief')
mesh.from_pydata([(0,0,0), (1,0,0), (1,1,0), (0,1,0)], [], [(0,1,2), (0,2,3)])
obj = bpy.data.objects.new('SM_Test_Ground', mesh)
bpy.context.collection.objects.link(obj)
obj.scale = (2, 2, 2)
obj.location.x = 9800
uv = mesh.uv_layers.new()
for i, (u,v) in enumerate([(0,0),(50,0),(50,50),(0,0),(8,8),(0,8)]):
    uv.data[i].uv = (u/2048, v/2048)
bpy.ops.export_scene.fbx(filepath=sys.argv[-1], object_types={'MESH'})
""", encoding='utf-8')
    subprocess.run([blender, '--background', '--factory-startup', '--python-exit-code', '1',
                    '--python', str(script), '--', str(fbx)], check=True, timeout=120)
    digest = hashlib.sha256(fbx.read_bytes()).hexdigest()
    report = check_fbx(fbx, 2048, model='SM_Test_Ground', blender=blender)
    assert report['source_sha256'] == digest == hashlib.sha256(fbx.read_bytes()).hexdigest()
    assert report['max_px_m'] == pytest.approx(25, rel=.001)
    assert report['min_px_m'] == pytest.approx(4, rel=.001)
    assert [f['face'] for f in report['findings']] == [1]


def test_uv_change_does_not_republish_stale_evidence():
    mesh = dict(patch(8), report={"approval": True})
    candidate, receipt = repair_unpacked_uv(mesh, 2048)
    assert receipt['after']['ok'] and 'report' not in candidate and 'report' in mesh
    with pytest.raises(ValueError, match='metadata'):
        repair_unpacked_uv(dict(mesh, atlas_cells=[0]), 2048)


def test_degenerate_uv_cannot_be_repaired_by_scaling():
    mesh = patch(0)
    candidate, receipt = repair_unpacked_uv(mesh, 2048)
    assert candidate == mesh and receipt['rolled_back'] and not receipt['after']['ok']


@pytest.mark.parametrize('side', [None, True, 0, -2, 10.2, 2**90])
def test_invalid_texture_size_refuses_before_readback(side):
    with pytest.raises(ValueError):
        check_mesh(patch(), side)


@pytest.mark.parametrize('fault', ['incomplete', 'stale', 'units', 'channel', 'model', 'partial', 'count'])
def test_reject_bad_fbx_readback(tmp_path, monkeypatch, fault):
    from twinqa import scene

    path = tmp_path / 'model.fbx'
    path.write_bytes(b'mock')
    p = patch()
    row = dict(name='relief', uv_channels=1, polygons=2, triangles=2,
               face_geometry=dict(vertices=p['verts'], polygons=p['faces'], polygon_uv=p['uv']))
    report = dict(readback_ok=True, meshes=[row], fbx_units={'unit_scale_factor': 100},
                  source=str(path.resolve()), blender='mock')

    def readback(path, blender):
        if fault == 'incomplete':
            return None
        if fault == 'stale':
            path.write_bytes(b'changed')
        if fault == 'units':
            report['fbx_units'] = {'unit_scale_factor': True}
        if fault == 'channel':
            row['uv_channels'] = 2
        if fault == 'model':
            report['meshes'].append(row)
        if fault == 'partial':
            row['face_geometry'].pop('polygon_uv')
        if fault == 'count':
            row['polygons'] = 3
        return report

    monkeypatch.setattr(scene, 'readback', readback)
    with pytest.raises(ValueError):
        check_fbx(path, 2048, model='relief')


def test_declared_side_must_match_assigned_diffuse_not_other_meshes(tmp_path, monkeypatch):
    from twinqa import scene

    path = tmp_path / 'model.fbx'
    path.write_bytes(b'mock')
    p = patch()
    row = dict(name='relief', uv_channels=1, polygons=2, triangles=2,
               face_geometry=dict(vertices=p['verts'], polygons=p['faces'], polygon_uv=p['uv'],
                                  polygon_material=['Relief', 'Relief']))
    slots = [dict(name=name, maps=[dict(image=name, socket='Base Color')]) for name in ('Relief', 'Flora')]
    images = [dict(name='Relief', size=[2048, 2048]), dict(name='Flora', size=[512, 512])]
    report = dict(readback_ok=True, meshes=[row], fbx_units={'unit_scale_factor': 100},
                  source=str(path.resolve()), blender='mock', materials=slots, images=images)
    monkeypatch.setattr(scene, 'readback', lambda *a, **kw: report)
    assert check_fbx(path, 2048, model='relief')['ok']
    with pytest.raises(ValueError, match='diffuse'):
        check_fbx(path, 1024, model='relief')
    images[0]['size'] = [2048, 1024]
    with pytest.raises(ValueError, match='diffuse'):
        check_fbx(path, 2048, model='relief')
    images[0]['size'] = [2048, 2048]
    slots[1]['maps'][0]['socket'] = 'Roughness'
    for assigned in (['Relief', 'Flora'], ['Relief'], ['Relief', None], ['Relief', 'missing']):
        row['face_geometry']['polygon_material'] = assigned
        with pytest.raises(ValueError):
            check_fbx(path, 2048, model='relief')
    row['face_geometry']['polygon_material'] = ['Relief', 'Flora']
    slots[1]['maps'][0]['socket'] = 'Base Color'
    images[1]['size'] = [2048, 2048]
    assert check_fbx(path, 2048, model='relief')['ok']


def test_diffuse_side_requires_consistent_bound_square_images():
    from twinqa.scene import diffuse_side_px

    images = [{"name": "a", "size": [2048, 2048]}, {"name": "b", "size": [4096, 4096]}]
    maps = [{"socket": "Base Color", "image": "a"}, {"socket": "Normal", "image": "b"}]
    assert diffuse_side_px(materials=[{"maps": maps}], images=images) == 2048
    assert diffuse_side_px(materials=[], images=images) is None
    assert diffuse_side_px(materials=[], images=images[:1]) == 2048
    for other in ("b", "missing"):
        second = {"maps": [{"socket": "Diffuse", "image": other}]}
        assert diffuse_side_px(materials=[{"maps": maps}, second], images=images) is None
    assert diffuse_side_px(materials=[], images=[{"name": "a", "size": [1024, 512]}]) is None
