"""new-case: #2025 Methods-only Ground output carries a non-delivery marker; `agr package-vpm` refuses it and keeps the
Ground FBX helper's `.placement.json` / `.derivation.json` beside the FBX, outside the ZIP.

Generated fixtures only (the binary Ground FBX of tests/max_tools/test_agr_tools_package.py). No DCC: the Blender
helper runs here against stub bpy/bmesh/mathutils modules, so its argument and record contract is checked without
starting Blender.
"""
import hashlib
import importlib.util
import json
import subprocess
import sys
import types
import zipfile
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from adapters.max.agr_tools import export_meta as em  # noqa: E402

sys.path.insert(0, str(ROOT / 'tests' / 'max_tools'))
import test_agr_tools_package as tp  # noqa: E402

sys.path.pop(0)

FBX = 'SM_X_Ground.fbx'
HELPER = (FBX + '.placement.json', FBX + '.derivation.json')
CMD = [sys.executable, '-m', 'dt_ai.cli.agr', 'package-vpm']
MARK_WHY = 'build_variant.py builder-methods-only: Ground gates recorded, not enforced; never a delivery'


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _tree(root):
    return {str(p.relative_to(root)): _sha(p) for p in sorted(root.rglob('*')) if p.is_file()}


def _package(tmp_path, *, delivery=None, helper=True, canonical=False):
    """Ground package + external textures + the helper's legacy-default record (optionally Methods-only marked)."""
    folder = tp.ground_package(tmp_path / 'source')
    tex = tmp_path / 'textures'
    tex.mkdir()
    for p in folder.glob('*.png'):
        p.rename(tex / p.name)
    (folder / 'SM_X_Ground.geojson').unlink()
    profile, why = em.resolve_export_profile(None, folder / FBX, legacy_default='vpm', source='mesh.json')
    kw = {'delivery': False, 'delivery_provenance': MARK_WHY} if delivery is False else {}
    path = em.record_export(folder / FBX, source='mesh.json', top=0.2, address='X_Ground', profile=profile,
                            profile_provenance=why, **kw,
                            metadata_path=folder / 'export_meta.json' if canonical else None)
    if helper:
        (folder / HELPER[0]).write_text(json.dumps({'fbx': FBX, 'crs': 'SYNTHETIC_LOCAL'}), encoding='utf-8')
        (folder / HELPER[1]).write_text(json.dumps({'role': 'ground', 'artifacts': [FBX]}), encoding='utf-8')
    return folder, tex, path


def _run(folder, tex, *extra):
    return subprocess.run(CMD + [str(folder), str(tex), '--no-geojson', *extra], capture_output=True, text=True,
                          cwd=ROOT)


# ---- packager refusal ------------------------------------------------------------------------------------------
@pytest.mark.parametrize('canonical', [False, True], ids=['fbx_sidecar', 'canonical_record'])
@pytest.mark.usefixtures("admitted_writer_fixture")
def test_methods_only_fbx_signed_by_hash_is_refused_before_any_write(tmp_path, canonical):
    folder, tex, record = _package(tmp_path, delivery=False, canonical=canonical)
    meta = em.load_meta(record)
    assert meta['exported_sha256'][FBX] == _sha(folder / FBX)  # signed by hash: binding alone would pass
    before = _tree(tmp_path)
    run = _run(folder, tex)
    assert run.returncode == 1, run.stdout
    assert 'non-delivery' in run.stderr and FBX in run.stderr and MARK_WHY in run.stderr
    assert _tree(tmp_path) == before  # no PNG copy, ZIP, receipt, UDIM table or .partial


@pytest.mark.usefixtures("admitted_writer_fixture")
def test_marker_on_a_second_record_claiming_the_packed_fbx_is_refused(tmp_path):
    """The unmarked address record does not hide a marked record that binds the same FBX bytes."""
    folder, tex, _ = _package(tmp_path, delivery=False)
    (folder / 'export_meta.json').write_text(json.dumps({
        'address': 'X_Ground', 'h_otn_model_max_z_m': 0.2, 'thumbnail': 'unknown',
        'exported_files': [FBX], 'exported_sha256': {FBX: _sha(folder / FBX)}}), encoding='utf-8')
    before = _tree(tmp_path)
    run = _run(folder, tex)
    assert run.returncode == 1 and 'non-delivery' in run.stderr, run.stderr
    assert _tree(tmp_path) == before


# ---- helper sidecars outside the ZIP -----------------------------------------------------------------------------
@pytest.mark.usefixtures("admitted_writer_fixture")
def test_ground_package_has_maps_but_not_the_helper_sidecars(tmp_path):
    folder, tex, _ = _package(tmp_path)
    sidecars = {n: (folder / n).read_bytes() for n in HELPER}
    run = _run(folder, tex)
    assert run.returncode == 0, run.stderr
    with zipfile.ZipFile(tmp_path / 'SM_X_Ground.zip') as packed:
        names = set(packed.namelist())
    assert names == {FBX, *(p.name for p in tex.iterdir())}
    assert {n: (folder / n).read_bytes() for n in HELPER} == sidecars  # byte-identical, still beside the FBX
    report = json.loads((tmp_path / 'SM_X_Ground.zip.delivery.json').read_text(encoding='utf-8'))
    assert {row['item'] for row in report['skipped']} == set(HELPER)
    assert (tmp_path / 'ground-udim.json').is_file()


@pytest.mark.usefixtures("admitted_writer_fixture")
def test_other_json_and_alternate_names_stay_members(tmp_path):
    """Only the two exact companions of the packed FBX are skipped; other JSON is not silently dropped."""
    folder, tex, _ = _package(tmp_path)
    kept = ['notes.json', 'SM_Other_Ground.fbx.placement.json', FBX + '.placement.json.bak',
            FBX + '.derivation.json.partial', 'SM_X_Ground.placement.json']
    for name in kept:
        (folder / name).write_text('{}', encoding='utf-8')
    run = _run(folder, tex)
    assert run.returncode == 0, run.stderr
    with zipfile.ZipFile(tmp_path / 'SM_X_Ground.zip') as packed:
        names = set(packed.namelist())
    assert set(kept) <= names and not set(HELPER) & names


@pytest.mark.usefixtures("admitted_writer_fixture")
def test_case_variant_helper_names_are_the_same_companions(tmp_path):
    folder, tex, _ = _package(tmp_path, helper=False)
    upper = [n.replace('placement', 'PLACEMENT').replace('derivation', 'Derivation') for n in HELPER]
    for name in upper:
        (folder / name).write_text('{}', encoding='utf-8')
    assert _run(folder, tex).returncode == 0
    with zipfile.ZipFile(tmp_path / 'SM_X_Ground.zip') as packed:
        assert not {n.casefold() for n in packed.namelist()} & {n.casefold() for n in HELPER}
    assert all((folder / n).read_text(encoding='utf-8') == '{}' for n in upper)


def test_marker_for_an_fbx_outside_the_archive_does_not_refuse(tmp_path):
    """The marker binds by the FBX a record claims; a marked record of another FBX is not this package's FBX."""
    folder, tex, record = _package(tmp_path)
    other = tmp_path / 'other'
    other.mkdir()
    (other / 'SM_Y_Ground.fbx').write_bytes(b'other')
    marked = em.load_meta(em.record_export(other / 'SM_Y_Ground.fbx', source='m.json', profile='vpm', delivery=False,
                                           delivery_provenance=MARK_WHY))
    assert em.non_delivery_problems([{'name': FBX}], [('other', marked)]) == []
    assert em.non_delivery_problems([{'name': 'sm_y_ground.FBX'}], [('other', marked)])  # case alias still refused


@pytest.mark.usefixtures("admitted_writer_fixture")
def test_legitimate_vpm_ground_export_without_sidecars_is_accepted(tmp_path):
    folder, tex, _ = _package(tmp_path, helper=False)
    run = _run(folder, tex)
    assert run.returncode == 0, run.stderr
    report = json.loads((tmp_path / 'SM_X_Ground.zip.delivery.json').read_text(encoding='utf-8'))
    assert 'skipped' not in report and report['export_binding']['members'][0]['status'] == 'match'


# ---- export-metadata contract --------------------------------------------------------------------------------------
def test_marker_is_recorded_with_provenance_and_matches_the_schema(tmp_path):
    from jsonschema import Draft202012Validator
    fbx = tmp_path / FBX
    fbx.write_bytes(b'synthetic')
    meta = em.load_meta(em.record_export(fbx, source='m.json', profile='vpm', delivery=False,
                                         delivery_provenance=MARK_WHY))
    assert meta['delivery'] is False and meta['provenance']['delivery'] == MARK_WHY
    schema = json.loads((ROOT / 'schemas/ExportMeta.schema.json').read_text(encoding='utf-8'))
    assert not list(Draft202012Validator(schema).iter_errors(meta))
    assert list(Draft202012Validator(schema).iter_errors({**meta, 'delivery': True}))


@pytest.mark.parametrize('value', [True, 0, 'false', None, 'unknown'])
def test_only_a_literal_false_marker_is_readable(value):
    meta = {'address': 'X_Ground', 'h_otn_model_max_z_m': 0.2, 'thumbnail': 'unknown', 'delivery': value}
    with pytest.raises(ValueError, match='delivery'):
        em.validate_meta(meta)


def test_historical_legacy_records_stay_readable():
    assert em.validate_meta({'address': 'X_Ground', 'h_otn_model_max_z_m': 0.2, 'thumbnail': 'unknown'})


@pytest.mark.parametrize('kw', [{'delivery': True}, {'delivery': False}, {'delivery_provenance': 'x'},
                                {'delivery': 0, 'delivery_provenance': 'x'},
                                {'delivery': False, 'delivery_provenance': ' '}])
def test_record_export_refuses_an_incomplete_or_positive_marker(tmp_path, kw):
    fbx = tmp_path / FBX
    fbx.write_bytes(b'synthetic')
    with pytest.raises(ValueError, match='delivery'):
        em.record_export(fbx, source='m.json', profile='vpm', **kw)
    assert sorted(p.name for p in tmp_path.iterdir()) == [FBX]


@pytest.mark.parametrize('argv, rest, mo', [
    (['m.json', 'o.fbx', 'X'], ['m.json', 'o.fbx', 'X'], False),
    (['m.json', '--methods-only', 'o.fbx', 'X'], ['m.json', 'o.fbx', 'X'], True),
])
def test_pop_methods_only_option(argv, rest, mo):
    assert em.pop_methods_only_option(argv) == (rest, mo)


@pytest.mark.parametrize('argv', [['--methods-only', '--methods-only'], ['--methods-only=1'], ['--methods-only=']])
def test_pop_methods_only_option_fails_closed(argv):
    with pytest.raises(ValueError, match='methods-only'):
        em.pop_methods_only_option(argv)


# ---- Blender helper and Methods-only driver, without Blender ----------------------------------------------------------
def _run_helper(tmp_path, *flags):
    mesh = tmp_path / 'mesh.json'
    mesh.write_text(json.dumps({'verts': [[0, 0, 0], [1, 0, 0], [0, 1, 0.5]], 'faces': [[0, 1, 2]],
                                'slots': ['1'], 'mat': [0], 'uv': [[[0, 0], [1, 0], [0, 1]]]}), encoding='utf-8')
    out = tmp_path / 'out' / FBX
    out.parent.mkdir()
    bpy = mock.MagicMock()
    bpy.ops.export_scene.fbx.side_effect = lambda filepath, **_: Path(filepath).write_bytes(b'stub FBX')
    stubs = {'bpy': bpy, 'bmesh': mock.MagicMock(), 'mathutils': types.SimpleNamespace(Vector=mock.MagicMock())}
    argv = ['blender', '--', 'build', str(mesh), str(out), 'X', 'SYNTHETIC_LOCAL', *flags]
    spec = importlib.util.spec_from_file_location('ground_json_to_fbx_2025', ROOT / 'tools/blender/ground_json_to_fbx.py')
    with mock.patch.dict(sys.modules, stubs), mock.patch.object(sys, 'argv', argv):
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
    assert bpy.ops.export_scene.fbx.call_count == 1  # the stub, not Blender, received the export
    return em.load_meta(str(out) + '.export_meta.json')


@pytest.mark.usefixtures("admitted_writer_inprocess_dcc")
def test_helper_methods_only_flag_writes_the_marker(tmp_path):
    meta = _run_helper(tmp_path, '--methods-only')
    assert meta['delivery'] is False and 'never a delivery' in meta['provenance']['delivery']
    assert meta['profile'] == 'vpm' and 'legacy default' in meta['provenance']['profile']


@pytest.mark.usefixtures("admitted_writer_inprocess_dcc")
def test_helper_without_the_flag_writes_no_marker(tmp_path):
    assert 'delivery' not in _run_helper(tmp_path)


def _driver():
    spec = importlib.util.spec_from_file_location('methods_ground_build_2025', ROOT / 'tools/methods/ground/build_variant.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize('variant, marked', [('builder-methods-only', True), ('builder', False), ('cdt', False)])
def test_driver_passes_the_marker_only_for_methods_only(tmp_path, monkeypatch, variant, marked):
    drv = _driver()
    adapter = tmp_path / 'adapter.json'
    adapter.write_text('{}', encoding='utf-8')
    calls = []

    def fake_blender(command, **kwargs):
        rest = command[command.index('--') + 1:]
        calls.append(rest)
        rest, mo = em.pop_methods_only_option(list(rest))
        fbx = Path(rest[2])
        fbx.write_bytes(b'stub FBX')
        Path(str(fbx) + '.placement.json').write_bytes(b'{}')
        kw = {'delivery': False, 'delivery_provenance': MARK_WHY} if mo else {}
        em.record_export(fbx, source=rest[1], profile='vpm', **kw)
        return subprocess.CompletedProcess([], 0, '', '')

    facts = {'methods_only': {'delivery': False, 'failed_gates': []}} if marked else {}
    monkeypatch.setattr(subprocess, 'run', fake_blender)
    monkeypatch.setattr(drv, 'build_mesh', lambda *a: (tmp_path / 'mesh.json', facts))
    out = tmp_path / 'out'
    assert drv.main([variant, str(adapter), '--cell', '1', '--out', str(out), '--address', 'X']) == 0
    assert ('--methods-only' in calls[0]) is marked
    assert (em.load_meta(out / (FBX + '.export_meta.json')).get('delivery') is False) is marked


def test_driver_fails_a_methods_only_build_whose_record_lacks_the_marker(tmp_path, monkeypatch):
    drv = _driver()
    adapter = tmp_path / 'adapter.json'
    adapter.write_text('{}', encoding='utf-8')

    def unmarked_blender(command, **kwargs):
        rest, _ = em.pop_methods_only_option(command[command.index('--') + 1:])
        Path(rest[2]).write_bytes(b'stub FBX')
        Path(rest[2] + '.placement.json').write_bytes(b'{}')
        em.record_export(Path(rest[2]), source=rest[1], profile='vpm')  # an old helper ignoring the flag
        return subprocess.CompletedProcess([], 0, '', '')

    monkeypatch.setattr(subprocess, 'run', unmarked_blender)
    monkeypatch.setattr(drv, 'build_mesh', lambda *a: (tmp_path / 'mesh.json',
                                                         {'methods_only': {'delivery': False, 'failed_gates': []}}))
    out = tmp_path / 'out'
    assert drv.main(['builder-methods-only', str(adapter), '--cell', '1', '--out', str(out), '--address', 'X']) == 1
    report = json.loads((out / (FBX + '.variant.json')).read_text(encoding='utf-8'))
    assert not report['ok'] and 'non-delivery' in report['error']
    assert not (out / FBX).exists() and (out / (FBX + '.failed')).exists()
