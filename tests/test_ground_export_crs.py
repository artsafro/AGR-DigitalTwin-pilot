"""new-case: Ground CRS declarations do not change geometry or promote a relative frame."""
import itertools
import json
import os
import runpy
import subprocess
import sys
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from adapters.max.agr_tools import export_meta
from dt_ai.core import blender_runner
from dt_ai.placement.site import SpecError, bound_readback
from tools.blender import ground_readback_match as match
from tools.methods import methods_metrics
from tools.methods.ground import build_variant as driver

ROOT = Path(__file__).resolve().parents[1]
EXPORTER = ROOT / 'tools/blender/ground_json_to_fbx.py'
MESH = dict(verts=[[10, 20, 169.65], [12, 20, 171.05], [10, 22, 170.0]], faces=[[0, 1, 2]],
            slots=['Tile'], mat=[0], level=[0], uv=[[[0, 0], [1, 0], [0, 1]]])
PIVOT = [11, 21, 0]
LOCAL = [[-1, -1, 169.65], [1, -1, 171.05], [-1, 1, 170.0]]
UNKNOWN = 'UNVERIFIED'
REL = 'mesh_xyz = msk77_xyz - origin_msk77_xyz'
Point = namedtuple('Point', 'x y z')


def _json(path, data):
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


def _side(fbx):
    return fbx.with_suffix('.fbx.placement.json')


@pytest.fixture
def launch(monkeypatch, admitted_writer_inprocess_dcc):
    """Run the real script and CLI, replacing just DCC modules and FBX serialization."""
    bpy = MagicMock()
    matrix = MagicMock()

    def translation(offset):
        transform = MagicMock()

        transform.to_3x3.return_value = matrix
        transform.__matmul__.side_effect = lambda value: (
            Point(*(a + b for a, b in zip(value, offset))) if isinstance(value, Point) else transform)
        return transform

    matrix.__matmul__.side_effect = lambda value: value

    def import_fbx(filepath):
        points = json.loads(Path(filepath).read_text())
        face = SimpleNamespace(vertices=[0, 1, 2], center=Point(*(sum(col) / 3 for col in zip(*points))),
                               normal=Point(0, 0, 1), material_index=0)
        polygons = MagicMock()
        polygons.__iter__.return_value = [face]
        polygons.__len__.return_value = 1
        mesh = SimpleNamespace(polygons=polygons, materials=[SimpleNamespace(name='M_X_Ground_Tile')],
                               vertices=[SimpleNamespace(co=Point(*v)) for v in points], uv_layers=MagicMock())
        mesh.uv_layers.active = None
        obj = SimpleNamespace(name='SM_X_Ground', type='MESH', data=mesh, matrix_world=matrix,
                              scale=[1, 1, 1], location=[0, 0, 0], rotation_euler=[0, 0, 0])
        bpy.context.scene.objects = [obj]

        bpy.data.objects.__getitem__.return_value = obj
        return {'FINISHED'}

    def export(filepath, **_):
        points, _, _ = bpy.data.meshes.new.return_value.from_pydata.call_args.args
        _json(Path(filepath), points)
        return {'FINISHED'}

    bpy.ops.export_scene.fbx.side_effect = export
    bpy.ops.import_scene.fbx.side_effect = import_fbx

    def invoke(*args):
        with monkeypatch.context() as m:
            m.setitem(sys.modules, 'bpy', bpy)
            m.setitem(sys.modules, 'bmesh', MagicMock())
            m.setitem(sys.modules, 'mathutils', SimpleNamespace(Vector=tuple,
                      Matrix=SimpleNamespace(Translation=translation)))
            m.setattr(sys, 'argv', ['blender', '--', *map(str, args)])
            m.setattr(sys, 'path', list(sys.path))
            runpy.run_path(str(EXPORTER), run_name='__main__')
        return bpy

    return invoke


def _placement(target):
    return match.load_placement(str(_side(target)), export_meta._sha256(target), str(target))


def _report(tmp_path, target, placement):
    return _json(tmp_path / 'readback.json', {'fbx_sha256': export_meta._sha256(target), 'placement': placement,
                                             'placement_offset': placement['offset']})


@pytest.mark.parametrize('args, label, status', [
    ((), UNKNOWN, 'unverified_crs'), (('SYNTHETIC_LOCAL',), 'SYNTHETIC_LOCAL', 'recorded'),
    (('MSK-77',), 'MSK-77', 'recorded'),
])
def test_ground_export_coordinate_label(tmp_path, launch, args, label, status):
    source, target = _json(tmp_path / 'mesh.json', MESH), tmp_path / 'SM_X_Ground.fbx'
    launch('build', source, target, 'X', *args)
    record = json.loads(_side(target).read_text())
    print(f'argv=build <mesh> <fbx> X {" ".join(args)}; crs={record["crs"]}; '
          f'origin={record["origin_msk77_xyz"]}; crs_explicit={record.get("crs_explicit")}')
    assert record['crs'] == label and record['origin_msk77_xyz'] == PIVOT
    assert json.loads(target.read_text()) == LOCAL and json.loads(source.read_text()) == MESH
    assert export_meta.load_meta(str(target) + '.export_meta.json')['h_otn_model_max_z_m'] == 171.05
    assert record.get('crs_explicit') is (True if args else None)
    facts = _placement(target)
    assert facts['status'] == status
    report = tmp_path / 'readback.json'
    launch('readback', target, source, report)
    measured = json.loads(report.read_text())
    assert measured['centre_match']['complete'] is True
    if args:
        assert measured['world_bbox'] == {'x': [10, 12], 'z': [169.65, 171.05]}
        assert bound_readback(report, target, 'test')['offset'] == PIVOT
    else:
        assert measured['placement_offset'] is None and measured['world_bbox'] is None
        assert measured['comparison_frame'] == 'unverified_source'
        assert measured['source_bbox'] == {'x': [10, 12], 'z': [169.65, 171.05]}
        with pytest.raises(SpecError, match='unverified_crs'):
            bound_readback(report, target, 'test')


@pytest.mark.parametrize('label', ['DWG WCS metres; CRS unspecified', '', 'msk-77', 'WGS84', UNKNOWN])
def test_export_refuses_unsupported_explicit_label(tmp_path, launch, label):
    src = _json(tmp_path / 'mesh.json', MESH)
    with pytest.raises(ValueError, match='unsupported crs'):
        launch('build', src, tmp_path / 'mesh.fbx', 'X', label)
    assert list(tmp_path.iterdir()) == [src]


@pytest.mark.parametrize('variant', ['builder', 'builder-methods-only', 'cdt', 'bgrid'])
def test_methods_build_without_crs_evidence(tmp_path, monkeypatch, launch, variant):
    adapter = _json(tmp_path / 'adapter.json', {})
    out = tmp_path / 'out'
    target = out / 'SM_X_Ground.fbx'
    calls = []

    def blender(command, **kwargs):
        assert Path(command[command.index('--python') + 1]) == EXPORTER
        assert kwargs['stdin'] == subprocess.DEVNULL
        argv = tuple(command[command.index('--') + 1:])
        calls.append(argv)
        launch(*argv)
        return subprocess.CompletedProcess(command, 0, '', '')

    monkeypatch.setattr(blender_runner, 'subprocess', SimpleNamespace(
        run=blender, TimeoutExpired=subprocess.TimeoutExpired, DEVNULL=subprocess.DEVNULL))
    monkeypatch.setattr(driver, 'build_mesh', lambda *args: (_json(args[-1] / 'mesh.json', MESH), {}))
    assert driver.main([variant, str(adapter), '--cell', '1', '--out', str(out), '--address', 'X']) == 0
    methods_only = variant == 'builder-methods-only'
    flags = ['--methods-only'] if methods_only else []
    assert calls == [('build', str(out / 'work/mesh.json'), str(target), 'X', *flags)]
    record = json.loads(_side(target).read_text())
    print(f'Methods {variant}: build <mesh> <fbx> X {flags}; crs={record["crs"]}; origin={record["origin_msk77_xyz"]}')
    assert record['crs'] == UNKNOWN
    assert (export_meta.load_meta(str(target) + '.export_meta.json').get('delivery') is False) is methods_only
    offset, reason = methods_metrics.placement_offset(target)
    assert offset.tolist() == PIVOT and reason is None
    assert (json.loads(target.read_text()) + offset).tolist() == MESH['verts']
    readback = _placement(target)
    assert readback['status'] == 'unverified_crs' and readback['offset'] is None
    with pytest.raises(SpecError, match='unverified_crs'):
        bound_readback(_report(tmp_path, target, readback), target, 'test')


@pytest.mark.parametrize('case', ['origin-only', 'old-msk-77', 'old-msk-77-bound', 'old-dwg'])
def test_legacy_placement_is_not_crs_evidence(tmp_path, launch, case):
    source, target = _json(tmp_path / 'mesh.json', MESH), tmp_path / 'SM_X_Ground.fbx'
    launch('build', source, target, 'X', 'MSK-77')
    path = _side(target)
    record = json.loads(path.read_text())
    record.pop('crs_explicit', None)
    if case == 'origin-only':
        record = {'origin_msk77_xyz': PIVOT, REL: True, 'note': 'old MSK-77 export'}
    elif case == 'old-dwg':
        record['crs'] = 'DWG WCS metres; CRS unspecified by user, no transform'
    elif case == 'old-msk-77-bound':
        record['fbx_sha256'] = export_meta._sha256(target)
    _json(path, record)
    original = path.read_bytes()
    readback = _placement(target)
    assert readback['status'] == ('invalid' if case == 'origin-only' else 'unverified_crs')
    assert readback['offset'] is None
    assert methods_metrics.placement_offset(target)[0].tolist() == PIVOT
    report = _report(tmp_path, target, {'status': 'recorded', 'offset': PIVOT})  # old/forged status
    with pytest.raises(SpecError, match='receipt beside the chosen FBX'):
        bound_readback(report, target, 'test')
    assert path.read_bytes() == original


def test_crs_receipt_matrix(tmp_path):
    """Exhaust 60 cases, interleaving refusals with valid rows."""
    target = tmp_path / 'SM_X_Ground.fbx'
    target.write_bytes(b'stub FBX')
    digest = export_meta._sha256(target)
    labels = ['MSK-77', 'SYNTHETIC_LOCAL', UNKNOWN, '', 'WGS84', 'msk-77']
    accepted = {('MSK-77', True), ('SYNTHETIC_LOCAL', True), ('SYNTHETIC_LOCAL', None)}
    relative = {('MSK-77', None), (UNKNOWN, None)}
    for label, marker, sha in itertools.product(labels, [None, True, False, 1, 'true'], [digest, 'f' * 64]):
        payload = {'fbx': str(target), 'crs': label, REL: True, 'origin_msk77_xyz': PIVOT,
                   'object_location': [0, 0, 0], 'fbx_sha256': sha}
        if marker is not None:
            payload['crs_explicit'] = marker
        _json(_side(target), payload)
        facts = _placement(target)
        key = (label, marker)
        expected = 'invalid'
        if sha == digest and type(marker) is not int:
            expected = 'recorded' if key in accepted else 'unverified_crs' if key in relative else 'invalid'
        assert facts['status'] == expected, (payload, facts)
        assert facts['offset'] == (PIVOT if expected == 'recorded' else None)


@pytest.mark.parametrize('verts', [[], [[0, 0]], [[0, 0, float('nan')]], [[float('inf'), 0, 0]],
                                   [[1e308, 0, 0], [1.1e308, 0, 0], [1e308, 1, 0]]])
def test_invalid_vertices_refused_before_export(tmp_path, launch, verts):
    source = _json(tmp_path / 'mesh.json', dict(MESH, verts=verts))
    with pytest.raises(ValueError, match='finite'):
        launch('build', source, tmp_path / 'mesh.fbx', 'X')
    assert list(tmp_path.iterdir()) == [source]


@pytest.mark.parametrize('collision', ['same', 'fbx-link', 'placement-link', 'metadata-link', 'partial'])
def test_export_protects_input_and_partial(tmp_path, launch, collision):
    target = tmp_path / 'mesh.fbx'
    source = _json(target if collision == 'same' else tmp_path / 'mesh.json', MESH)
    if collision in ('fbx-link', 'placement-link', 'metadata-link'):
        os.link(source, {'fbx-link': target, 'placement-link': _side(target),
                         'metadata-link': Path(str(target) + '.export_meta.json')}[collision])
    if collision == 'partial':
        Path(str(target) + '.derivation.json.partial').write_bytes(b'foreign partial')
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    with pytest.raises((ValueError, SystemExit), match='alias|already exists|is the input mesh JSON|overwrite'):
        launch('build', source, target, 'X')
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_changed_fbx_during_import_cannot_produce_readback(tmp_path, launch):
    src = _json(tmp_path / 'mesh.json', MESH)
    fbx, report = tmp_path / 'mesh.fbx', tmp_path / 'readback.json'
    bpy = launch('build', src, fbx, 'X', 'MSK-77')
    original_import = bpy.ops.import_scene.fbx.side_effect

    def change(filepath):
        result = original_import(filepath)
        Path(filepath).write_bytes(b'changed FBX during import')
        return result

    bpy.ops.import_scene.fbx.side_effect = change
    with pytest.raises(ValueError, match='FBX changed during Ground readback'):
        launch('readback', fbx, src, report)
    assert not report.exists()
