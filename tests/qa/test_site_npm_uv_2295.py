"""new-case: site V006, D450 tiled exemptions and FBX-bound package sidecar (#2295)."""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[2]
FBX = '0000_MoskovskySosh1200_Ground.fbx'
TILED = 'M_MoskovskySosh1200_Ground_10'
ATLAS = 'M_MoskovskySosh1200_GroundEl_1'
SIDE = FBX + '.uv-layout.json'
ZIP = '0000_MoskovskySosh1200.zip'
ZIP_SIDE = ZIP + '.uv-layout.json'
DATA = b'export-bound synthetic FBX'


def _load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qa = _load(ROOT / 'tools/qa/validate_package.py')


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _face(x, y):
    return [[x / 512, 1 - y / 512], [(x + 4) / 512, 1 - y / 512], [x / 512, 1 - (y + 4) / 512],
            [(x + 4) / 512, 1 - (y + 4) / 512]]


def _rb(faces, *, tiled=False):
    mats = [ATLAS] * len(faces)
    names = {ATLAS: 'atlas.png'}
    if tiled:
        mats += [TILED, TILED]
        faces = [*faces, _face(0, 40), _face(508, 40)]
        names[TILED] = 'markings.png'
    return {'readback_ok': True, 'meshes': [{'name': 'SM_MoskovskySosh1200_GroundEl', 'uv_channels': 1,
             'face_geometry': {'polygons': [[4*i, 4*i+1, 4*i+3, 4*i+2] for i in range(len(faces))],
                               'polygon_uv': [[f[j] for j in (0, 1, 3, 2)] for f in faces],
                               'polygon_material': mats}}],
            'materials': [{'name': m, 'maps': [{'image': img}]} for m, img in names.items()],
            'images': [{'name': img, 'size': [512, 512], 'packed': True} for img in names.values()]}


def _recipe(regions):
    return {'schema': 1, 'images': {'atlas.png': {'size_px': 512, 'regions': regions}}}


def _sidecar(path, recipe, sha=None):
    path.write_text(json.dumps(dict(recipe, fbx_sha256=sha or _sha(DATA))), encoding='utf-8')


def _padding(monkeypatch, tmp_path, rb, recipe=None, *, sha=None):
    target = tmp_path / FBX
    target.write_bytes(DATA)
    if recipe is not None:
        _sidecar(tmp_path / SIDE, recipe, sha)
    monkeypatch.setattr(qa, 'readback', lambda _: rb)
    monkeypatch.setattr(qa, 'scene_findings', lambda *args, **kwargs: {})
    monkeypatch.setattr(qa, '_no_texture_findings', lambda *args: None)
    monkeypatch.setattr(qa, 'maf_dimensions_not_run', lambda *args: [])
    stages = {'V006': qa.Stage('V006', 'NPM textures', 'blocking', [9])}
    qa.add_scene(stages, 'npm', {}, {FBX: DATA}, [], target=target)
    findings = [f for f in stages['V006'].findings if f.name == 'UV atlas padding']
    assert len(findings) == 1
    return findings[0]


def test_layout_missing_stale_and_reset(monkeypatch, tmp_path):
    rb = _rb([_face(30, 30)])
    recipe = _recipe({'one': [24, 24, 40, 40]})
    missing = _padding(monkeypatch, tmp_path, rb)
    assert (missing.status, missing.data.get('code')) == ('fail', 'site_layout_missing')
    stale = _padding(monkeypatch, tmp_path, rb, recipe, sha='0' * 64)
    assert (stale.status, stale.data.get('code')) == ('fail', 'site_layout_hash_mismatch')
    assert _padding(monkeypatch, tmp_path, rb, recipe).status == 'pass'


def test_d450_seam_exemption_is_exact(monkeypatch, tmp_path):
    rb = _rb([_face(30, 30)], tiled=True)
    recipe = _recipe({'one': [24, 24, 40, 40]})
    finding = _padding(monkeypatch, tmp_path, rb, recipe)
    assert finding.status == 'pass'
    assert finding.data['tiled_materials'] == [TILED]
    unlisted = TILED + '0'
    rb['materials'][1]['name'] = unlisted
    rb['meshes'][0]['face_geometry']['polygon_material'][1:] = [unlisted] * 2
    failure = _padding(monkeypatch, tmp_path, rb)
    assert failure.status == 'fail' and 'markings.png' in failure.observed


@pytest.mark.parametrize('axis', ['u', 'v', 'corner'])
def test_distinct_regions_checked_across_atlas_seams(monkeypatch, tmp_path, axis):
    left, right = {'u': ((3, 40), (508, 40)), 'v': ((40, 3), (40, 508)),
                   'corner': ((3, 3), (508, 508))}[axis]
    rb = _rb([_face(*left), _face(*right)])
    recipe = _recipe({name: [x, y, x + 4, y + 4] for name, (x, y) in [('one', left), ('two', right)]})
    finding = _padding(monkeypatch, tmp_path, rb, recipe)
    assert finding.status == 'fail' and finding.data['code'] == 'site_atlas_gap'
    assert all(token in finding.observed for token in ['atlas.png', 'one', 'two', 'seam'])


@pytest.mark.parametrize('gap', range(5, 12))
def test_atlas_gap_boundary(monkeypatch, tmp_path, gap):
    x = 34 + gap
    rb = _rb([_face(30, 30), _face(x, 30)])
    recipe = _recipe({'one': [30, 30, 34, 34], 'two': [x, 30, x + 4, 34]})
    finding = _padding(monkeypatch, tmp_path, rb, recipe)
    assert finding.status == ('pass' if gap >= 8 else 'fail')


def test_same_region_islands_do_not_create_padding_pairs(monkeypatch, tmp_path):
    rb = _rb([_face(x, 30) for x in (30, 31, 36, 60)])
    recipe = _recipe({'one': [24, 24, 42, 40], 'two': [56, 24, 68, 40]})
    finding = _padding(monkeypatch, tmp_path, rb, recipe)
    assert finding.status == 'pass'
    assert finding.data['images']['atlas.png']['islands'] == 4


@pytest.mark.parametrize('bad, clue', [('empty', 'images'), ('partial', 'polygon_uv'), ('NaN', 'finite'),
                                       ('Infinity', 'finite'), ('version', 'schema'), ('owner', 'region'),
                                       ('unknown', 'wrong.png'), ('size', '512'), ('slot', 'unmapped'),
                                       ('duplicate', 'atlas.png')])
def test_invalid_site_inputs_fail_closed(monkeypatch, tmp_path, bad, clue):
    rb = _rb([_face(30, 30), _face(60, 30)])
    recipe = _recipe({'one': [24, 24, 40, 40], 'two': [56, 24, 68, 40]})
    geometry = rb['meshes'][0]['face_geometry']
    if bad == 'empty':
        recipe['images'].clear()
    elif bad == 'partial':
        geometry['polygon_uv'].pop()
    elif bad in ('NaN', 'Infinity'):
        geometry['polygon_uv'][1][0][0] = float(bad)
    elif bad == 'version':
        recipe['schema'] = 2
    elif bad == 'owner':
        del recipe['images']['atlas.png']['regions']['two']
    elif bad == 'unknown':
        recipe['images']['wrong.png'] = deepcopy(recipe['images']['atlas.png'])
    elif bad == 'size':
        recipe['images']['atlas.png']['size_px'] = 1024
    elif bad == 'slot':
        geometry['polygon_material'][1] = 'unmapped'
    elif bad == 'duplicate':
        rb['images'].append(deepcopy(rb['images'][0]))
    failure = _padding(monkeypatch, tmp_path, rb, recipe)
    assert failure.status == 'fail' and clue in failure.observed


def _package(tmp_path):
    pkg = tmp_path / 'fbx'
    pkg.mkdir()
    members = {FBX: DATA, '0000_MoskovskySosh1200_01.fbx': b'OKS'}
    for name, raw in members.items():
        (pkg / name).write_bytes(raw)
    meta = {'address': 'MoskovskySosh1200', 'h_otn_model_max_z_m': 3.5, 'thumbnail': 'unknown',
            'fbx_records': {n: {'bounds_m': [[0, 0, 0], [1, 1, 1]], 'fbx_sha256': _sha(raw)}
                            for n, raw in members.items()}}
    (pkg / 'export_meta.json').write_text(json.dumps(meta), encoding='utf-8')
    return pkg


def _run_package(pkg, recipe):
    return subprocess.run([sys.executable, '-m', 'dt_ai.cli.agr', 'package-npm', str(pkg),
                           '--site-layout-source', str(recipe)], cwd=ROOT, capture_output=True, text=True)


@pytest.fixture
def fresh_package(tmp_path, monkeypatch, capsys, admitted_writer_fixture):
    from test_scene import mesh, rb

    pkg = _package(tmp_path)
    source = tmp_path / 'regions.json'
    source.write_text(json.dumps(_recipe({'one': [24, 24, 40, 40]})), encoding='utf-8')
    pn = _load(ROOT / 'tools/derive/package_npm.py')
    assert pn.main([str(pkg), '--site-layout-source', str(source)]) == 0
    receipt = json.loads(capsys.readouterr().out)
    target = Path(receipt['zip'])
    assert target == tmp_path / ZIP

    scene = rb() | _rb([_face(30, 30)])
    site_mesh, = scene['meshes']
    site_mesh['face_geometry']['vertices'] = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]]
    scene['meshes'] = [mesh(tris=2, degrees={'4': 1}, materials=[ATLAS]) | site_mesh]

    def readback(path):
        return (scene if path.read_bytes() == DATA else rb(mesh())) | {'source': str(path)}

    monkeypatch.setattr(qa, 'readback', readback)
    return target, receipt


def _zip_padding(target, **kwargs):
    report = qa.validate(target, 'npm', qa.load_profiles(), scene=True, **kwargs).to_dict()
    stage = next(s for s in report['stages'] if s['id'] == 'V006')
    return [f for f in stage['findings'] if f['name'] == 'UV atlas padding' and f['evidence'].endswith('_Ground.fbx')]


def test_fresh_package_zip_measures_site_layout(fresh_package):
    target, receipt = fresh_package
    finding, = _zip_padding(target)
    assert finding['status'] == 'pass', finding
    assert finding['data']['images']['atlas.png']['islands'] == 1
    assert Path(receipt['site_uv_layout']['path']) == target.with_name(ZIP_SIDE)


@pytest.mark.parametrize(('replacement', 'code'), [
    (None, 'site_layout_missing'),
    (b'', 'site_layout_invalid'),
    (b'{"schema":1,', 'site_layout_invalid'),
    ('schema', 'site_layout_invalid'),
    ('hash', 'site_layout_hash_mismatch'),
])
def test_zip_site_layout_fails_closed(fresh_package, replacement, code):
    target, _ = fresh_package
    expected = target.with_name(ZIP_SIDE)
    original = expected.read_bytes()
    # Same valid bytes at plausible alternatives must never satisfy a ZIP lookup.
    for directory, name in [(target.parent, SIDE), (target.parent / 'fbx', SIDE),
                            (target.parent, 'other.zip.uv-layout.json')]:
        (directory / name).write_bytes(original)
    if replacement is None:
        expected.unlink()
    elif isinstance(replacement, bytes):
        expected.write_bytes(replacement)
    else:
        doc = json.loads(original)
        doc.update({'schema': 2} if replacement == 'schema' else {'fbx_sha256': '0' * 64})
        expected.write_text(json.dumps(doc), encoding='utf-8')
    for _ in range(2):
        finding, = _zip_padding(target)
        assert (finding['status'], finding['data']['code']) == ('fail', code)


def test_zip_site_layout_override_and_reset(fresh_package):
    target, _ = fresh_package
    default = target.with_name(ZIP_SIDE)
    override = target.with_name('explicit.json')
    original = default.read_bytes()
    override.write_bytes(original)
    _sidecar(default, _recipe({'one': [24, 24, 40, 40]}), sha='0' * 64)
    finding, = _zip_padding(target, site_layout=override)
    assert finding['status'] == 'pass'
    default.write_bytes(original)
    finding, = _zip_padding(target, site_layout=target.with_name('missing.json'))
    assert (finding['status'], finding['data']['code']) == ('fail', 'site_layout_missing')
    finding, = _zip_padding(target)
    assert finding['status'] == 'pass'


def test_zip_site_layout_rejects_multiple_ground_members(fresh_package):
    target, _ = fresh_package
    with ZipFile(target, 'a') as archive:
        archive.writestr('0001_Other_Ground.fbx', DATA)
    findings = _zip_padding(target)
    assert len(findings) == 2
    assert {(f['status'], f['data']['code']) for f in findings} == {('fail', 'site_layout_ambiguous')}


@pytest.mark.usefixtures("admitted_writer_fixture")
def test_package_writes_member_bound_site_layout(monkeypatch, tmp_path):
    pkg = _package(tmp_path)
    source = tmp_path / 'regions.json'
    source.write_text(json.dumps(_recipe({'one': [24, 24, 40, 40]})), encoding='utf-8')
    result = _run_package(pkg, source)
    assert result.returncode == 0, result.stderr
    sidecar = tmp_path / ZIP_SIDE
    layout = json.loads(sidecar.read_bytes())
    with ZipFile(json.loads(result.stdout)['zip']) as z:
        assert all(name.endswith('.fbx') for name in z.namelist())
        assert layout['fbx_sha256'] == _sha(z.read(FBX)) == _sha((pkg / FBX).read_bytes())
    # Standalone FBX still supports its own adjacent sidecar.
    (pkg / SIDE).write_bytes(sidecar.read_bytes())
    assert _padding(monkeypatch, pkg, _rb([_face(30, 30)])).status == 'pass'


@pytest.mark.parametrize('suffix', ['', '.partial'])
@pytest.mark.usefixtures("admitted_writer_fixture")
def test_package_refuses_site_layout_output_alias(tmp_path, suffix):
    pkg = _package(tmp_path)
    source = tmp_path / (ZIP_SIDE + suffix)
    raw = json.dumps(_recipe({'one': [24, 24, 40, 40]})).encode()
    source.write_bytes(raw)
    result = _run_package(pkg, source)
    assert result.returncode == 1 and 'already exists' in result.stderr
    assert source.read_bytes() == raw and not (tmp_path / ZIP).exists()
    assert not (tmp_path / (ZIP + '.partial')).exists()


@pytest.mark.usefixtures("admitted_writer_fixture")
def test_package_refuses_late_site_layout_hardlink(tmp_path, monkeypatch):
    pn = _load(ROOT / 'tools/derive/package_npm.py')
    pkg = _package(tmp_path)
    source = tmp_path / 'regions.json'
    raw = json.dumps(_recipe({'one': [24, 24, 40, 40]})).encode()
    source.write_bytes(raw)
    publish = pn.package_core._publish

    def race(partial, target):
        if Path(target).name == ZIP_SIDE:
            os.link(source, target)
        return publish(partial, target)

    monkeypatch.setattr(pn.package_core, '_publish', race)
    with pytest.raises(FileExistsError):
        pn.main([str(pkg), '--site-layout-source', str(source)])
    assert (tmp_path / ZIP_SIDE).samefile(source) and source.read_bytes() == raw
    assert (pkg / FBX).read_bytes() == DATA
    assert sorted(p.name for p in tmp_path.glob('*.zip*')) == [ZIP_SIDE]


@pytest.mark.usefixtures("admitted_writer_fixture")
def test_package_refuses_changed_ground_after_layout_bound(tmp_path, monkeypatch):
    pn = _load(ROOT / 'tools/derive/package_npm.py')
    pkg = _package(tmp_path)
    source = tmp_path / 'regions.json'
    source.write_text(json.dumps(_recipe({'one': [24, 24, 40, 40]})), encoding='utf-8')
    write = pn.package_core._write_zip

    def race(*args, **kwargs):
        (pkg / FBX).write_bytes(b'replacement')
        return write(*args, **kwargs)

    monkeypatch.setattr(pn.package_core, '_write_zip', race)
    with pytest.raises(ValueError, match='FBX bytes changed'):
        pn.main([str(pkg), '--site-layout-source', str(source)])
    assert (pkg / FBX).read_bytes() == b'replacement'
    assert not list(tmp_path.glob('*.zip*'))


def test_rejects_duplicate_layout_key(monkeypatch, tmp_path):
    doc = dict(_recipe({'one': [24, 24, 40, 40]}), fbx_sha256=_sha(DATA))
    (tmp_path / SIDE).write_text(json.dumps(doc).replace('"schema": 1', '"schema": 0, "schema": 1'),
                                encoding='utf-8')
    finding = _padding(monkeypatch, tmp_path, _rb([_face(30, 30)]))
    assert finding.status == 'fail' and "duplicate key 'schema'" in finding.observed
