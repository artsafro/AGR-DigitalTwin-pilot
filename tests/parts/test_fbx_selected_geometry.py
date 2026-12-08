"""new-case: source-ID geometry measurement receipts and fail-closed selections."""
import hashlib
import json
import os
import runpy
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest
from PIL import Image, ImageChops

from test_fbx_source_mesh_index import EXTRACTOR, binary, connection, ident, node, record, run, string


def property_node(name, *values):
    fields = (name, 'Vector3D' if len(values) == 3 else 'Number', '', '')
    return node('P', *map(string, fields), *(b'I' + struct.pack('<i', v) if type(v) is int
                                           else b'D' + struct.pack('<d', v) for v in values))


def properties(*rows):
    return node('Properties70', children=rows)


def array_node(name, code, values, compressed=False, suffix=b''):
    payload = struct.pack(f'<{len(values)}{code}', *values)
    if compressed:
        payload = zlib.compress(payload) + suffix
    return node(name, code.encode() + struct.pack('<III', len(values), compressed, len(payload)) + payload)


def specimen(version=7400, *, reverse=False, issue=None, extra_objects=(), extra_links=()):
    coords = (0., 0., 0., 1., 0., 0., 0., 1., 0.)
    # A separate geometry lets the selected set mix a positive with a bad payload.
    bad_coords = (*coords[:-1], float(issue)) if issue in ('nan', 'inf') else coords
    bad_corners = {'unterminated': (0, 1, 2), 'bad-index': (0, 1, -4),
                   'repeated-corner': (0, 1, -2)}.get(issue or '', (0, 1, -3))

    def mesh(key, points, corners, suffix=b''):
        arrays = [array_node('Vertices', 'd', points, version == 7700, suffix),
                  array_node('PolygonVertexIndex', 'i', corners)]
        # Header declarations alone hit the aggregate boundary; do not decode their fake payloads.
        if key == 11 and issue == 'vertex-cap':
            arrays[0] = node('Vertices', b'd' + struct.pack('<III', (250_000 - 3) * 3, 1, 1) + b'x')
        if key == 11 and issue == 'corner-cap':
            arrays[1] = node('PolygonVertexIndex', b'i' + struct.pack('<III', 750_000 - 3, 1, 1) + b'x')
        return node('Geometry', ident(key), string('Shared\x00\x01Geometry'), string('Mesh'), children=tuple(arrays))

    def model(key, kind, *p):
        name, fields, _ = record('Model', key, 'Duplicate', kind)
        return name, fields, (properties(*p),)

    trs = [property_node('Lcl Translation', 1., 0., 0.), property_node('Lcl Rotation', 0., 0., 90.)]
    if issue == 'pivot':
        trs.append(property_node('RotationPivot', 1., 0., 0.))
    elif issue == 'scaling-limit':
        trs.append(property_node('ScalingActive', 1))
    elif issue == 'inheritance':
        trs.append(property_node('InheritType', 3))
    elif issue == 'geom-scale':
        trs.append(property_node('GeometricScaling', 2., 1., 1.))
    elif issue == 'custom-rotation-order':
        trs.append(property_node('RotationOrder', 1))
    elif issue == 'nonfinite-transform':
        trs[1] = property_node('Lcl Rotation', 0., 0., float('inf'))
    ancestor_scale = [property_node('Lcl Scaling', 2., 1., 1.)] if issue == 'parent-scale' else []
    nodes = [model(20, 'Mesh', property_node('Lcl Translation', 4., 5., 6.),
                   property_node('Lcl Scaling', 2., 3., 1.)), model(30, 'Mesh', *trs),
             model(40, 'Null', property_node('Lcl Translation', 10., 20., 30.),
                   property_node('Lcl Rotation', 0., 0., 90.), *ancestor_scale),
             mesh(10, coords, (0, 1, -3))]
    target = 10
    if issue in ('nan', 'inf', 'unterminated', 'bad-index', 'repeated-corner', 'compression-trailing',
                 'vertex-cap', 'corner-cap'):
        target = 11
        nodes.append(mesh(11, bad_coords, bad_corners, b'junk' if issue == 'compression-trailing' else b''))
    links = [connection(10, 20), connection(target, 30), connection(20, 0), connection(30, 40), connection(40, 0)]
    if issue == 'deformer':
        nodes.append(record('Deformer', 88, 'Skin', 'Skin'))
        links.append(connection(88, 10))
    nodes.extend(extra_objects)
    links.extend(extra_links)
    if reverse:
        nodes.reverse()
        links.reverse()
    axes = dict(UpAxis=2, UpAxisSign=1, CoordAxis=0, CoordAxisSign=1, FrontAxis=1, FrontAxisSign=-1)
    if issue == 'invalid-axes':
        axes['FrontAxis'] = 0
    global_settings = node('GlobalSettings', children=(properties(property_node('UnitScaleFactor', 25.),
                           *(property_node(k, v) for k, v in axes.items())),))
    definitions = []
    if issue == 'template-pivot':
        # A non-default template affects both instances even though neither declares a pivot.
        definitions.append(node('Definitions', children=(node('ObjectType', string('Model'), children=(
            node('PropertyTemplate', string('FbxNode'), children=(properties(
                property_node('RotationPivot', 1., 0., 0.)),)),)),)))
    return binary(global_settings, *definitions, node('Objects', children=nodes),
                  node('Connections', children=links), version=version)


def make_inputs(tmp_path, *, data=None, limit=2):
    src, idx = tmp_path / 'copy.fbx', tmp_path / 'index.json'
    src.write_bytes(data if data is not None else specimen())
    indexed = run(src, idx, limit)
    assert indexed.returncode == 0, indexed.stderr
    return src, idx, tmp_path / 'out.json'


def measure(src, idx, dst, *ids):
    args = [str(EXTRACTOR), str(src), str(dst), '--measure-index', str(idx)]
    for key in ids:
        args += ['--model-id', key]
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding='utf-8', timeout=20,
                          env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})


def _write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


@pytest.fixture
def approve_synthetic_scope(monkeypatch):
    from dt_ai.intake import stage_sheet_selection

    def approve(config):
        selection = config['selection']
        fields = ('source_sha256', 'boundary_sha256', 'reference', 'section_ru', 'xy_m', 'xy_margin_m', 'transform')
        scope = {key: selection[key] for key in fields}
        scope['xy_m'] = list(scope['xy_m'])
        scope['floor_z_m'] = list(config['floor_z_m'])
        monkeypatch.setattr(stage_sheet_selection, '_APPROVED_SCOPES', (('test-approval', scope),))

    return approve


@pytest.fixture
def bounded_sheet(tmp_path, approve_synthetic_scope):
    source, index, selected = make_inputs(tmp_path)
    assert measure(source, index, selected, '20').returncode == 0
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    boundary = tmp_path / 'accepted-datum.txt'
    boundary.write_text('Synthetic accepted section: XY=0,0,2,3; Z=1..2 m', encoding='utf-8')
    options = ['Уточнить группу']
    config = dict(source=source.name, floor_z_m=[1, 2], inventory_only=True,
                  questions=[dict(names=['Duplicate'], question='Деталь на месте?',
                                  proposal='Проверить положение', reply_options=options)],
                  selection=dict(index=index.name, measurements=[selected.name], boundary_source=boundary.name,
                                 boundary_sha256=hashlib.sha256(boundary.read_bytes()).hexdigest(),
                                 source_sha256=digest, reference='https://example.org/accepted-synthetic-section',
                                 section_ru='Секция один', xy_m=[0, 0, 2, 3], xy_margin_m=0,
                                 transform='Identity in FBX world XYZ metres'))
    approve_synthetic_scope(config)
    _write(tmp_path / 'stage-sheet.json', config)
    return config, index, selected


def test_bounded_stage_sheet_matches_full_review(tmp_path, bounded_sheet, monkeypatch):
    from dt_ai.intake import stage_sheet as sheets

    config, index, _ = bounded_sheet
    output = tmp_path / 'bounded'
    monkeypatch.setattr(sheets.sp, '_blender', lambda *args: pytest.fail('bounded sheet launched Blender'))
    assert not output.exists()
    bounded = sheets.stage_sheet(tmp_path, '0', out=output)
    assert bounded['status'] == 'proposed' and bounded['stage'] == '0'
    assert bounded['coverage']['kind'] == 'selected_geometry'
    assert bounded['coverage']['counts'] == dict(total=2, measured=1, unmeasured=1, inside=1, outside=0, borderline=0)
    assert bounded['questions'][0]['mode'] == 'plan'
    validated = sheets.validate_sheet(tmp_path, '0', bounded['sha256'], receipt=bounded['receipt'])
    assert validated['coverage'] == bounded['coverage']
    assert sheets.stage_decision(tmp_path, '0', bounded['sha256'], 'Принимаю', who='tester',
                                 session='synthetic', source='chat', receipt=bounded['receipt'])['status'] == 'local'
    assert not (tmp_path / 'stage-sheets/split-decision.json').exists()
    alias = tmp_path / 'alias.json'
    os.link(index, alias)
    before = alias.read_bytes()
    with pytest.raises(sheets.StageSheetError):
        sheets.stage_sheet(tmp_path, '0', out=alias)
    assert index.read_bytes() == before
    config.pop('selection')
    config['dump'] = 'full.json'
    # Independent analytic full-dump facts: transform of the input triangle in each Mesh Model.
    _write(tmp_path / config['dump'], dict(schema='revit-fbx-dump/1', source=str(tmp_path / config['source']),
           sha256=hashlib.sha256((tmp_path / config['source']).read_bytes()).hexdigest(), objects=[
               dict(name='Duplicate', verts=3, tris=1, materials=[], z=[1.5, 1.5],
                    hull=[[1.0, 1.25], [1.5, 1.25], [1.0, 2.0]]),
               dict(name='Duplicate.002', verts=3, tris=1, materials=[], z=[7.5, 7.5],
                    hull=[[2.5, 5.0], [2.5, 5.25], [2.25, 5.25]])]))
    _write(tmp_path / 'stage-sheet.json', config)
    full = sheets.stage_sheet(tmp_path, '0', out=tmp_path / 'full', plan_only=True)
    assert full['objects'] == bounded['objects'] == 1 and 'coverage' not in full
    with Image.open(full['png']) as a, Image.open(bounded['png']) as b:
        assert 'не измерено: 1' in b.info['review_caption']
        assert ImageChops.difference(a.crop(full['questions'][0]['panel_box']),
                                    b.crop(bounded['questions'][0]['panel_box'])).getbbox() is None
    with pytest.raises(sheets.StageSheetError, match='устарел'):
        sheets.validate_sheet(tmp_path, '0', bounded['sha256'], receipt=bounded['receipt'])


@pytest.mark.parametrize(('case', 'reason'), [
    ('source-sha', 'SHA-256'), ('index-sha', 'Привязка индекса'), ('bad-index', 'index objects'),
    ('capped-index', 'полный непустой индекс'), ('boundary-sha', 'SHA-256'), ('no-band', 'floor_z_m'),
    ('empty', 'Неполный'), ('partial', 'Неполный'), ('duplicate', 'повторный Model ID'),
    ('nonfinite', 'NaN'), ('inf', 'Infinity'), ('unsupported', 'Неполный'),
    ('touch', 'пограничные записи'), ('binding', 'Model ID 20 не совпадает'),
    ('stale-geometry', 'Model ID 30 не совпадает'), ('aliased-batch', 'Повтор входного файла'),
])
def test_bounded_stage_sheet_refuses_bad_evidence(tmp_path, bounded_sheet, approve_synthetic_scope, case, reason):
    from dt_ai.intake import stage_sheet as sheets

    config, index, selected = bounded_sheet
    selection = config['selection']
    doc = json.loads(selected.read_bytes())
    if case == 'source-sha':
        selection['source_sha256'] = '0' * 64
    elif case == 'index-sha':
        doc['index']['sha256'] = '0' * 64
    elif case in ('bad-index', 'capped-index'):
        idx = json.loads(index.read_bytes())
        if case == 'bad-index':
            idx['objects'][1]['name'] = 'Stale sibling'
        else:
            idx['coverage'].update(complete=False, returned=1, omitted_by_limit=1, limit=1)
            idx['objects'].pop()
        _write(index, idx)
        doc['index']['sha256'] = hashlib.sha256(index.read_bytes()).hexdigest()
    elif case == 'boundary-sha':
        (tmp_path / selection['boundary_source']).write_text('Changed decision', encoding='utf-8')
    elif case == 'no-band':
        config.pop('floor_z_m')
    elif case == 'empty':
        doc['objects'] = []
    elif case == 'partial':
        doc['status'] = 'partial'
    elif case == 'duplicate':
        doc['objects'].append(doc['objects'][0])
        doc['coverage'].update(selected=2, measured=2, omitted=0, omitted_by_reason={'not_selected': 0})
    elif case in ('nonfinite', 'inf'):
        doc['objects'][0]['vertices_m'][0][0] = float('nan' if case == 'nonfinite' else 'inf')
    elif case == 'unsupported':
        doc['format'] = 'revit-fbx-dump/1'
    elif case == 'touch':
        config['floor_z_m'] = [1.5, 2]
        approve_synthetic_scope(config)  # Valid scope, but this measurement only touches the band.
    elif case == 'binding':
        doc['objects'][0]['geometry_id'] = '999'
    elif case == 'stale-geometry':
        both = tmp_path / 'two-ids.json'
        assert measure(tmp_path / config['source'], index, both, '20', '30').returncode == 0
        doc = json.loads(both.read_bytes())
        doc['objects'][1]['vertices_m'][0][0] += 1
    elif case == 'aliased-batch':
        alias = tmp_path / 'alias.json'
        os.link(selected, alias)
        selection['measurements'].append(alias.name)
    _write(selected, doc)
    _write(tmp_path / 'stage-sheet.json', config)
    out = tmp_path / 'new-sheet'
    with pytest.raises(ValueError, match=reason):
        sheets.stage_sheet(tmp_path, '0', out=out)
    assert not out.exists()


def test_bounded_stage_sheet_rechecks_inputs(tmp_path, bounded_sheet, monkeypatch):
    from dt_ai.intake import stage_sheet as sheets

    _, _, selected = bounded_sheet
    make_sheet = sheets.sp.make_sheet

    def mutate(*args, **kwargs):
        make_sheet(*args, **kwargs)
        selected.write_bytes(selected.read_bytes() + b' ')

    monkeypatch.setattr(sheets.sp, 'make_sheet', mutate)
    with pytest.raises(sheets.StageSheetError, match='изменились'):
        sheets.stage_sheet(tmp_path, '0', out=tmp_path / 'raced')
    assert not (tmp_path / 'raced').exists()


@pytest.mark.parametrize(('field', 'value'), [
    ('section_ru', 'Секция два'), ('xy_m', [-1, -1, 9, 9]), ('floor_z_m', [0, 9]),
    ('xy_margin_m', 1), ('transform', 'Unverified identity'),
    ('reference', 'https://example.org/not-a-scope-confirmation'),
    ('boundary_sha256', None), ('source_sha256', None),
])
def test_bounded_stage_sheet_refuses_scope_override(tmp_path, bounded_sheet, field, value):
    from dt_ai.intake import stage_sheet as sheets

    config, index, selected = bounded_sheet
    target = config if field == 'floor_z_m' else config['selection']
    if field == 'boundary_sha256':
        boundary = tmp_path / target['boundary_source']
        boundary.write_text('Unrelated decision', encoding='utf-8')
        value = hashlib.sha256(boundary.read_bytes()).hexdigest()
    elif field == 'source_sha256':
        index.unlink()
        selected.unlink()
        source, index, selected = make_inputs(tmp_path, data=specimen(7700))
        assert measure(source, index, selected, '20').returncode == 0
        value = hashlib.sha256(source.read_bytes()).hexdigest()
    target[field] = value
    _write(tmp_path / 'stage-sheet.json', config)
    out = tmp_path / 'overridden-scope'
    with pytest.raises(ValueError, match='Неподтверждённый охват'):
        sheets.stage_sheet(tmp_path, '0', out=out)
    assert not out.exists()


def test_bounded_stage_sheet_revalidates_scope_approval(tmp_path, bounded_sheet, monkeypatch):
    from dt_ai.intake import stage_sheet as sheets

    result = sheets.stage_sheet(tmp_path, '0', out=tmp_path / 'approved')
    monkeypatch.setattr(sheets.selection_input, '_APPROVED_SCOPES', ())
    with pytest.raises(sheets.StageSheetError, match='устарел'):
        sheets.validate_sheet(tmp_path, '0', result['sha256'], receipt=result['receipt'])


def test_g22_stage_sheet_requires_approved_scope(tmp_path):
    from dt_ai.intake.stage_sheet import validate_sheet

    evidence = os.environ.get('AGR_TEST_G22_STAGE_SHEET_JOB', '')
    if not evidence:
        pytest.skip('G22 same-SHA evidence is external; set AGR_TEST_G22_STAGE_SHEET_JOB')
    archived = Path(evidence)
    config = json.loads((archived / 'stage-sheet.json').read_bytes())
    selection = config['selection']
    for key in ('index', 'boundary_source'):
        selection[key] = str(archived / selection[key])
    selection['measurements'] = [str(archived / item) for item in selection['measurements']]
    config['source'] = str(archived / config['source'])
    job_file = tmp_path / 'stage-sheet.json'
    out = tmp_path / 'sheet'

    def cli(step, output):
        return subprocess.run([sys.executable, '-m', 'dt_ai.cli.agr', 'stage-sheet', str(tmp_path), step,
                               '--out', str(output), '--blender', str(tmp_path / 'ABSENT.exe')],
                              capture_output=True, encoding='utf-8', timeout=120,
                              env={**os.environ, 'PYTHONUTF8': '1'})

    _write(job_file, config)
    good = cli('0', out)
    assert good.returncode == 0, good.stderr
    result = json.loads(good.stdout)
    assert result['stage'] == '0' and result['status'] == 'proposed'
    coverage = validate_sheet(tmp_path, '0', result['sha256'], receipt=result['receipt'])['coverage']
    assert coverage['counts'] == dict(total=64167, measured=297, unmeasured=63870,
                                      inside=33, outside=231, borderline=33)
    assert not coverage['full_dump']
    assert coverage['scope_approval'] == 'G22-body2-D474-2339'
    assert 'корпус 2' in coverage['section_ru']
    wrong_step = tmp_path / 'step3'
    refused = cli('3', wrong_step)
    assert refused.returncode != 0 and 'явного Шага 0' in refused.stderr
    assert not wrong_step.exists() and not (tmp_path / 'gate1').exists()

    selection.update(section_ru='корпус 9', xy_m=[0, 0, 2000, 2000], transform='Unverified identity',
                     reference='https://example.org/not-a-scope-confirmation')
    config['floor_z_m'] = [0, 100]
    _write(job_file, config)
    wrong_scope = tmp_path / 'wrong-scope'
    refused = cli('0', wrong_scope)
    assert refused.returncode != 0 and 'Неподтверждённый охват' in refused.stderr
    assert not wrong_scope.exists()


def test_bounded_stage_sheet_reports_measured_exclusions(tmp_path, bounded_sheet, approve_synthetic_scope):
    from dt_ai.intake import stage_sheet as sheets

    config, index, selected = bounded_sheet
    options = ('outside', 'borderline')
    outside = tmp_path / 'outside.json'
    assert measure(tmp_path / config['source'], index, outside, '30').returncode == 0
    config['selection']['measurements'] = [selected.name, outside.name]
    for status, upper in zip(options, (2, 7.5), strict=True):
        config['floor_z_m'] = [1, upper]
        config['selection']['xy_m'] = [0, 0, 9, 9]
        approve_synthetic_scope(config)
        _write(tmp_path / 'stage-sheet.json', config)
        receipt = sheets.stage_sheet(tmp_path, '0', out=tmp_path / status)
        assert receipt['objects'] == 1 and receipt['coverage']['counts'][status] == 1
        assert receipt['coverage']['counts']['unmeasured'] == 0
        assert receipt['dropped'] == [dict(model_id='30', name='Duplicate', reason=status)]
    with pytest.raises(sheets.StageSheetError, match='явного Шага 0'):
        sheets.stage_sheet(tmp_path, '3', out=tmp_path / 'wrong-stage')


@pytest.mark.parametrize(('side', 'delta', 'status'), [
    (side, delta, status) for side in range(6)
    for delta, status in [(-0.001, 'outside'), (0, 'borderline'), (0.001, None)]
])
def test_bounded_membership_at_each_face(side, delta, status):
    from dt_ai.intake.stage_sheet_selection import _classify

    axis = side % 3
    lower = side < 3
    lo, hi = [4., 4., 4.], [6., 6., 6.]
    lo[axis], hi[axis] = (-1., delta) if lower else (10-delta, 11.)
    assert _classify((lo, hi), (0, 0, 10, 10), (0, 10)) == (status or ('inside' if axis == 2 else 'borderline'))


@pytest.mark.parametrize('version,reverse', [(7400, False), (7700, True)])
def test_named_proxy_preserves_model_world_coordinates(tmp_path, version, reverse):
    proxy = asset_proxy(88, label='ProxyObject_12_Алюминий')
    inputs = make_inputs(tmp_path, data=specimen(version, reverse=reverse, extra_objects=(proxy,),
                                                extra_links=(connection(88, 20), connection(88, 30),
                                                             connection(88, 40))))
    got = measure(*inputs, '30', '20')
    assert got.returncode == 0, got.stdout + got.stderr
    rows = json.loads(inputs[-1].read_bytes())['objects']
    assert [r['model_id'] for r in rows] == ['30', '20']
    assert [r['parent']['model_id'] if r['parent'] else None for r in rows] == ['40', None]
    assert rows[0]['vertices_m'][1] == pytest.approx([2.25, 5.25, 7.5], abs=1e-12)
    assert rows[1]['vertices_m'][1] == pytest.approx([1.5, 1.25, 1.5], abs=1e-12)


def asset_proxy(key, label='ProxyObject_Glass', subtype='', *, payload='asset'):
    prop = node('P', *map(string, ('ADSKAssetReferenceID', 'KString', '', '',
                                  '54A1F9D6-B04B-46FE-8F01-DF0F9AFB9AD2')))
    children = {
        'asset': (properties(prop),),
        'missing': (),
        'empty': (properties(),),
        'short': (properties(node('P', string('ADSKAssetReferenceID'), string('KString'))),),
        'empty-id': (properties(node('P', *map(string, ('ADSKAssetReferenceID', 'KString', '', '', ''))),),),
        'trs': (properties(prop, property_node('Lcl Translation', 1., 2., 3.)),),
        'extra-child': (properties(prop), node('Transform')),
    }[payload]
    return node('Object', ident(key), string(label), string(subtype), children=children)


@pytest.mark.parametrize('variant,reason', [
    ('name', 'UnclassifiedGlass'), ('subtype', 'Constraint'), ('missing', 'ProxyObject_Glass'),
    ('empty', 'ProxyObject_Glass'), ('short', 'ProxyObject_Glass'), ('empty-id', 'ProxyObject_Glass'),
    ('trs', 'ProxyObject_Glass'), ('extra-child', 'ProxyObject_Glass'),
    ('reversed', 'outgoing Object/ProxyObject'), ('property', 'OP Lcl Translation'),
])
def test_unknown_proxy_link_is_named_and_omitted(tmp_path, variant, reason):
    valid = asset_proxy(88, label='ProxyObject_')
    suspect = asset_proxy(89, label='UnclassifiedGlass' if variant == 'name' else 'ProxyObject_Glass',
                          subtype='Constraint' if variant == 'subtype' else '',
                          payload=variant if variant in {'missing', 'empty', 'short', 'empty-id', 'trs',
                                                         'extra-child'} else 'asset')
    bad_link = {'reversed': connection(30, 89),
                'property': node('C', string('OP'), ident(89), ident(30), string('Lcl Translation'))
                }.get(variant, connection(89, 30))
    inputs = make_inputs(tmp_path, data=specimen(7700, extra_objects=(valid, suspect),
                                                extra_links=(connection(88, 20), connection(88, 30), bad_link)))
    got = measure(*inputs, '20', '30')
    assert got.returncode == 2 and 'FBX_SELECTED_GEOMETRY_OK' not in got.stdout
    receipt = json.loads(inputs[-1].read_bytes())
    assert receipt['status'] == 'partial' and receipt['coverage']['measured'] == 1
    accepted, refused = receipt['objects']
    assert accepted['model_id'] == '20' and accepted['status'] == 'measured'
    assert refused['model_id'] == '30' and refused['status'] == 'omitted'
    assert reason in refused['reason'] and 'vertices_m' not in refused and 'polygons' not in refused


@pytest.mark.parametrize('reverse', [False, True])
@pytest.mark.parametrize('edge,reason', [
    ('incoming-op', 'OP Lcl Translation 89 -> 88'),
    ('incoming-oo', 'incoming OO AnimationCurveNode 89 -> 88'),
    ('outgoing-oo', 'outgoing OO 88 -> AnimationCurveNode 89'),
])
def test_proxy_incident_link_is_named_and_omitted(tmp_path, reverse, edge, reason):
    animation = record('AnimationCurveNode', 89, 'T', '')
    offending_link = {
        'incoming-op': node('C', string('OP'), ident(89), ident(88), string('Lcl Translation')),
        'incoming-oo': connection(89, 88),
        'outgoing-oo': connection(88, 89),
    }[edge]
    inputs = make_inputs(tmp_path, data=specimen(reverse=reverse, extra_objects=(asset_proxy(88), animation),
                                                extra_links=(connection(88, 30), offending_link)))
    got = measure(*inputs, '20', '30')
    assert got.returncode == 2, got.stdout + got.stderr
    receipt = json.loads(inputs[-1].read_bytes())
    assert receipt['status'] == 'partial' and receipt['coverage']['measured'] == 1
    accepted, refused = receipt['objects']
    assert accepted['model_id'] == '20' and accepted['status'] == 'measured'
    assert refused['model_id'] == '30' and refused['status'] == 'omitted'
    assert reason in refused['reason'] and 'ProxyObject_Glass' in refused['reason']
    assert 'vertices_m' not in refused and 'polygons' not in refused


def test_unknown_connection_code_is_named(tmp_path):
    proxy = asset_proxy(88)
    inputs = make_inputs(tmp_path, data=specimen(extra_objects=(proxy,), extra_links=(
        connection(88, 20), node('C', string('PP'), ident(88), ident(30), string('Lcl Translation')),
    )))
    got = measure(*inputs, '20', '30')
    assert got.returncode != 0 and "unsupported FBX connection 'PP'" in got.stderr
    assert not inputs[-1].exists()


@pytest.mark.parametrize('version', [7400, 7700])
@pytest.mark.parametrize('reverse', [False, True])
@pytest.mark.parametrize('ids', [('30',), ('20', '30'), ('30', '20')])
def test_shared_geometry_world_receipt(tmp_path, version, reverse, ids):
    inputs = make_inputs(tmp_path, data=specimen(version, reverse=reverse))
    got = measure(*inputs, *ids)
    assert got.returncode == 0, got.stderr
    receipt = json.loads(inputs[-1].read_bytes())
    assert receipt['format'] == 'fbx_selected_geometry/1'
    assert receipt['status'] == 'measured' and receipt['frame']['coordinate_unit'] == 'm'
    assert receipt['coverage'] == {'total': 2, 'selected': len(ids), 'measured': len(ids), 'omitted': 2-len(ids),
                                  'omitted_by_reason': {'not_selected': 2-len(ids)}}
    expected = {'20': [(1., 1.25, 1.5), (1.5, 1.25, 1.5), (1., 2., 1.5)],
                '30': [(2.5, 5.25, 7.5), (2.25, 5.25, 7.5), (2.5, 5., 7.5)]}
    assert [r['model_id'] for r in receipt['objects']] == list(ids)
    for row in receipt['objects']:
        assert row['status'] == 'measured' and row['geometry_id'] == '10'
        assert row['polygons'] == [[0, 1, 2]]
        for actual, target in zip(row['vertices_m'], expected[row['model_id']], strict=True):
            assert actual == pytest.approx(target, abs=1e-12)


@pytest.mark.parametrize('issue,reason', [
    ('empty', 'requires 1'), ('duplicate', 'duplicate'), ('unknown', '999'), ('exact-cap', 'requires 1'),
    ('outside-index', '30'), ('stale-source', 'SHA-256'), ('stale-row', 'index'), ('bad-coverage', 'index'),
    ('invalid-axes', 'axis'), ('alternate-id', '020'), ('duplicate-index-key', 'duplicate'),
    ('stale-units', 'index units'), ('vertex-cap', 'cap'), ('corner-cap', 'cap'),
])
def test_invalid_selection_or_index(tmp_path, issue, reason):
    src, idx, dst = make_inputs(tmp_path, limit=1 if issue == 'outside-index' else 2,
                                data=specimen(issue=issue))
    ids = {'empty': (), 'duplicate': ('20', '20'), 'unknown': ('20', '999'),
           'exact-cap': tuple(str(i) for i in range(1, 33)), 'outside-index': ('20', '30'),
           'alternate-id': ('020',), 'vertex-cap': ('20', '30'), 'corner-cap': ('20', '30')}.get(issue, ('20',))
    if issue == 'stale-source':
        src.write_bytes(specimen(reverse=True))
    elif issue in ('stale-row', 'bad-coverage', 'stale-units'):
        j = json.loads(idx.read_bytes())
        if issue == 'stale-row':
            j['objects'][1]['geometry_id'] = '42'
        elif issue == 'bad-coverage':
            j['coverage']['total'] = 42
        else:
            j['units']['fbx']['unit_scale_factor'] = 42
        idx.write_text(json.dumps(j), encoding='utf-8')
    elif issue == 'duplicate-index-key':
        idx.write_bytes(b'{"format": null,' + idx.read_bytes()[1:])
    result = measure(src, idx, dst, *ids)
    assert result.returncode != 0 and reason in result.stderr and not dst.exists()


@pytest.mark.parametrize('issue,reason', [
    ('pivot', 'RotationPivot'), ('inheritance', 'InheritType'), ('parent-scale', 'ancestor'),
    ('scaling-limit', 'ScalingActive'), ('geom-scale', 'GeometricScaling'),
    ('custom-rotation-order', 'RotationOrder'), ('nonfinite-transform', 'Lcl Rotation'),
    ('template-pivot', 'RotationPivot'), ('deformer', 'Deformer'), ('nan', 'non-finite'), ('inf', 'non-finite'),
    ('unterminated', 'unterminated'), ('bad-index', 'index'), ('repeated-corner', 'repeated'),
    ('compression-trailing', 'compressed'),
])
def test_partial_selection_is_not_success(tmp_path, issue, reason):
    inputs = make_inputs(tmp_path, data=specimen(7700, issue=issue))
    got = measure(*inputs, '20', '30')
    assert got.returncode == 2 and 'FBX_SELECTED_GEOMETRY_OK' not in got.stdout, got.stderr
    receipt = json.loads(inputs[-1].read_bytes())
    none = issue in ('deformer', 'template-pivot')
    assert receipt['status'] == ('unmeasured' if none else 'partial')
    assert receipt['coverage']['omitted'] == (2 if none else 1)
    row = receipt['objects'][1]
    assert row['model_id'] == '30' and row['status'] == 'omitted' and reason in row['reason']
    assert 'vertices_m' not in row and 'polygons' not in row


def test_output_alias_stale_receipt_and_temp_are_preserved(tmp_path):
    src, idx, dst = make_inputs(tmp_path)
    sentinel = dst.with_suffix('.json.partial')
    sentinel.write_bytes(b'keep')
    snapshots = {p: p.read_bytes() for p in (src, idx, sentinel)}
    for path in (src, idx):
        alias = tmp_path / (path.name + '.hardlink')
        os.link(path, alias)
        for bad in (path, alias):
            assert measure(src, idx, bad, '20').returncode != 0
            assert bad.read_bytes() == snapshots[path]
    assert measure(src, idx, dst, '20').returncode == 0
    old = dst.read_bytes()
    snapshots[dst] = old
    assert b'"model_id": "20"' in old
    assert measure(src, idx, dst, '30').returncode != 0
    assert all(p.read_bytes() == data for p, data in snapshots.items())


@pytest.mark.parametrize('which', ['source', 'index', 'same-stamp-source', 'same-stamp-index', 'late-alias'])
def test_changed_input_or_competing_output_before_publication(tmp_path, monkeypatch, which):
    src, idx, dst = make_inputs(tmp_path)
    command = runpy.run_path(str(EXTRACTOR))['main']
    g = command.__globals__
    original = g['json'].dumps
    snapshots = {p: p.read_bytes() for p in (src, idx)}
    stamps = {p: g['source_stamp'](p) for p in snapshots}
    if which.startswith('same-stamp'):
        # Model a same-length change on a filesystem where change metadata stays unchanged.
        monkeypatch.setitem(g, 'source_stamp', stamps.__getitem__)

    def race(obj, *args, **kwargs):
        if isinstance(obj, dict) and obj.get('format') == 'fbx_selected_geometry/1':
            if which == 'late-alias':
                os.link(idx, dst)
            else:
                path = src if which.endswith('source') else idx
                data = snapshots[path]
                path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]) if which.startswith('same-stamp')
                                 else data + b'changed')
        return original(obj, *args, **kwargs)

    monkeypatch.setattr(g['json'], 'dumps', race)
    monkeypatch.setattr(sys, 'argv', [str(EXTRACTOR), str(src), str(dst), '--measure-index', str(idx),
                                     '--model-id', '20'])
    if which == 'late-alias':
        with pytest.raises(FileExistsError):
            command()
        assert dst.samefile(idx) and idx.read_bytes() == snapshots[idx]
    else:
        with pytest.raises(ValueError, match='changed'):
            command()
        assert not dst.exists()
