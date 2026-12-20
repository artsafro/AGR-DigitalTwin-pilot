"""new-case: first-piece window synthesis and source section admission (#2288)."""

import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


def samples():
    return importlib.import_module('tools.windows.samples')


def row(name, width=1.0, panes=((.06, .06, .94, .94),)):
    return dict(source_name=name, width_m=width, height_m=1.0, panes_m=panes,
                sash_outer_m=[None]*len(panes), frame_profile_m={
                    'face_m': .06, 'depth_m': .1, 'impost_m': .12})


def test_grouping_is_form_and_size_and_picks_one():
    rows = [row('a'), row('b'), row('c', 1.04, ((.06, .06, .98, .94),)),
            row('d', panes=((.06, .06, .44, .94), (.56, .06, .94, .94)))]
    groups = samples().group_types(rows)
    assert [len(g['instances']) for g in groups] == [2, 1, 1]
    assert [g['source_name'] for g in groups] == ['a', 'c', 'd']


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), 0., -1.])
def test_bad_record_not_dropped(bad):
    with pytest.raises(ValueError, match='width'):
        samples().group_types([row('valid'), row('bad', bad)])


def test_catalogue_match_requires_a_real_passing_asset():
    source = row('a')
    good = {'id': 'WT-A', **row('irrelevant')}
    wrong = {'id': 'WT-B', **row('irrelevant', 1.02)}
    result = samples().choose(source, [wrong, good], lambda _: True)
    assert result['route'] == 'library' and result['asset'] == 'WT-A'
    assert result['candidates'][1]['reasons'] == ['size']
    rejected = samples().choose(source, [wrong, good], lambda _: False)
    assert rejected['route'] == 'windowgen'
    assert rejected['candidates'][0]['reasons'] == ['physical D322 readback']


@pytest.mark.skipif(sys.platform not in ('win32', 'linux'), reason='requires atomic no-replace rename')
@pytest.mark.parametrize('root_kind', ['missing', 'directory', 'nonfile', 'empty-catalogue', 'env', 'flag',
                                       'explicit-missing', 'explicit-empty', 'bad-inventory', 'unmapped'])
def test_catalogue_check_agrees_in_cli_receipt_and_sheet(tmp_path, monkeypatch, capsys, root_kind):
    from PIL import Image, ImageDraw
    core = importlib.import_module('tools.windows.generate').core
    app = samples()
    root = tmp_path/'installed'
    monkeypatch.setattr(app, 'DEFAULT_CATALOGUE', root)
    monkeypatch.delenv('AGR_WINDOW_CATALOGUE_ROOT', raising=False)
    inventory = root/'catalogue.json'
    checked = root_kind in ('empty-catalogue', 'env', 'flag')
    matching = root_kind in ('env', 'flag')
    flags = []
    if root_kind not in ('missing', 'explicit-missing'):
        root.mkdir()
    if root_kind == 'nonfile':
        inventory.mkdir()

    def placed(r, x):
        return dict(r, origin_xyz=[x, 0, 0], tangent_xy=[1, 0], inward_xy=[0, 1],
                    opening_width_m=r['width_m'], opening_bottom_m=-.03, opening_top_m=r['height_m'],
                    front_setback_m=.252, reveal_m=.247)

    rows: list[dict] = [placed(row('no match'), 0)]
    assets = []
    asset_id = 'KPP1-W01'
    if matching:
        lib = core.load_library(str(app.ROOT/'library/windows'))
        asset = lib['by_id'][asset_id]
        family, profile = core.family_of(asset, lib['standard'])
        rows.append(placed(dict(asset, source_name='match', family=family, frame_profile_m=profile), 5))
        native_asset = root/'candidate.blend'
        native_asset.write_bytes(b'fixture asset')
        assets.append(dict(id=asset_id, status='ready', confirmation='confirmed',
                           variants={'vpm': dict(path=native_asset.name, sha256=app.sha(native_asset))}))
        monkeypatch.setattr(app, 'DEFAULT_CATALOGUE', tmp_path/'unused-default')
        if root_kind == 'env':
            monkeypatch.setenv('AGR_WINDOW_CATALOGUE_ROOT', str(root))
        else:
            monkeypatch.setenv('AGR_WINDOW_CATALOGUE_ROOT', str(tmp_path/'unused-env'))
            flags = ['--catalogue-root', str(root)]
    if checked:
        app.write(inventory, dict(library='windows', assets=assets))
    error = {'explicit-missing': 'каталог не подключён', 'explicit-empty': 'каталог не подключён',
             'bad-inventory': 'unsupported or duplicate catalogue inventory',
             'unmapped': 'unmapped catalogue ID: UNKNOWN'}.get(root_kind)
    if error:
        flags = ['--catalogue-root', str(root)]
    if root_kind == 'bad-inventory':
        app.write(inventory, dict(library='flora', assets=[]))
    if root_kind == 'unmapped':
        app.write(inventory, dict(library='windows', assets=[dict(id='UNKNOWN')]))

    body, source, report = [tmp_path/f for f in ('body.blend', 'source.blend', 'openings.json')]
    body.write_bytes(b'fixture body')
    source.write_bytes(b'fixture source')
    app.write(report, dict(schema='agr-window-sample-input/1', body_sha256=app.sha(body),
                           source_sha256=app.sha(source), openings=rows))

    def native(stage, packet, blender, name):
        if packet['action'] == 'audit':
            return dict(status='pass', fields=[])
        records = []
        for s in packet['samples']:
            r, choice = s['row'], s['choice']
            assert ('asset' in s['geometry']) == (choice['route'] == 'library')
            for phase in ('source', 'sample'):
                Image.new('RGB', (4, 4)).save(stage/f"{r['id']}-{phase}.png")
            records.append(dict(id=r['id'], row=r, choice=choice, member_names=r['instances'],
                                gaps_mm=dict.fromkeys(('left', 'right', 'top', 'bottom'), 0),
                                native={'frame_depth_mm': 100}, reveal_back_to_frame_mm=0,
                                source_section={}, sample_section={}))
        return dict(samples=records)

    headers = []
    draw_text = ImageDraw.ImageDraw.text

    def capture_header(draw, xy, text, *args, **kwargs):
        if xy == (18, 51):
            headers.append(text.split('   ·   ')[-1])
        return draw_text(draw, xy, text, *args, **kwargs)

    monkeypatch.setattr(app, '_native', native)
    monkeypatch.setattr(ImageDraw.ImageDraw, 'text', capture_header)
    version = tmp_path/'v001'
    args = ['DEMO', '--body', str(body), '--source', str(source), '--openings', str(report), *flags]
    rc = app.main([*args, '--out', str(version)])
    captured = capsys.readouterr()
    if error:
        assert rc == 2 and error in captured.err and not captured.out
        assert not version.exists() and not headers
        return
    assert rc == 0, captured.err
    output = json.loads(captured.out)
    receipt = app.read(version/'decision.json')
    label = ('подходящего каталожного типа нет' if checked else 'каталог не подключён')
    expected: list[tuple[str, str | None, str]] = [('windowgen', None, f'сгенерирован · {label}')]
    if matching:
        expected.append(('library', asset_id, asset_id))
    assert headers == [label for _, _, label in expected]
    for sample, (route, asset, label), image in zip(receipt['samples'], expected, output['images'], strict=True):
        choice = sample['choice']
        assert (choice['route'], choice['asset'], choice['catalogue_checked']) == (route, asset, checked)
        assert output['choices'][sample['id']] == dict(route=route, asset=asset, catalogue_checked=checked,
                                                        label=label)
        assert app.sha(Path(image)) == receipt['artifacts'][Path(image).name]
        with Image.open(image) as png:
            png.verify()

    if root_kind == 'missing':
        # A newly installed catalogue must not retroactively relabel a pending receipt or sheet.
        root.mkdir()
        app.write(inventory, dict(library='windows', assets=[]))
        frozen = app.sha(version/'decision.json')
        assert app.main([*args, '--out', str(tmp_path/'unused')]) == 0
        resumed = json.loads(capsys.readouterr().out)
        assert resumed['resumed'] is True and resumed['choices'] == output['choices']
        assert resumed['decision_sha256'] == app.sha(version/'decision.json') == frozen
        assert resumed['sheet_sha256'] == app.sha(Path(resumed['image'])) == output['sheet_sha256']
        assert not (tmp_path/'unused').exists()


def test_fresh_process_repeat_refuses_without_decision():
    result = subprocess.run([sys.executable, '-m', 'dt_ai.cli.agr', 'window-samples', 'repeat', 'job'],
                            capture_output=True, text=True)
    assert result.returncode != 0
    assert 'decision required' in result.stderr


def box(y0,z0,y1,z1):
    return [(y0,z0),(y1,z0),(y1,z1),(y0,z1),(y0,z0)]


def test_lower_section_extracts_unique_profile_and_gap():
    result = samples().lower_profile([box(-.3,-.2, .3,-.03), box(-.2,-.03,.08,0),
                                      box(0, .003, .1,.063)], [box(0,.004,.1,.064)])
    assert result['profile_m'] == box(-.2,-.03,.08,0)
    assert result['gap_mm'] == pytest.approx(4)


def test_ambiguous_section_requests_exact_drawing_without_geometry():
    result = samples().lower_profile([box(-.2,-.03,.08,0), box(-.2,-.06,.08,-.03),
                                     box(0,.003,.1,.063)], [])
    assert result['status'] == 'drawing_required'
    assert 'узел' in result['request'] and 'profile_m' not in result


def test_integral_bottom_section_is_cut_at_verified_frame_datum():
    # Bottom integrated into a taller source component, with an inward lip.
    loop = box(0,-.03,.22,.05)
    lines = list(zip(loop,loop[1:]))
    clipped = samples().cut_below(lines, 0)
    assert set(clipped) == {tuple(sorted(e)) for e in zip(box(0,-.03,.22,0),box(0,-.03,.22,0)[1:])}
    assert samples().cut_below(lines[:-1], 0) is None


def test_legacy_pane_reseat_uses_measured_light_and_depth():
    original=[(.1,.08,.1),(.4,.08,.1),(.4,.08,.3),(.1,.08,.3)]
    new=samples().reseat_pane(original, (.1,.1,.4,.3), 0, .1)
    assert {p[1] for p in new}=={.05}
    assert min(p[0] for p in new)==pytest.approx(.0825)
    assert max(p[2] for p in new)==pytest.approx(.3175)
    assert original[0]==(.1,.08,.1)


@pytest.mark.parametrize('n', [2,4,8,16,32])
def test_generated_type_partition_has_no_lost_members(n):
    rows=[row(str(i),1+(i%2)*.04,((.06,.06,.94+(i%2)*.04,.94),)) for i in range(n)]
    groups=samples().group_types(rows)
    assert len(groups)==2
    assert sorted(name for g in groups for name in g['instances'])==sorted(r['source_name'] for r in rows)


def test_size_exactly_at_threshold_is_not_a_match():
    candidate={'id':'WT-A',**row('catalogue',1.001)}
    assert samples().choose(row('source'),[candidate],lambda _: True)['route']=='windowgen'


def test_body_plan_join_uses_observed_width_and_refuses_stale_input(tmp_path):
    app=samples()
    body,source,report,sidecar=[tmp_path/n for n in ('body.blend','source.blend','measure.json','types.json')]
    body.write_bytes(b'accepted body fixture')
    source.write_bytes(b'source scene fixture')
    app.write(report,dict(schema='agr-body-measurement/1',unmatched_windows=[],unmatched_wall_openings=[],
        openings=[dict(window='source-a',width_m=.96,bottom_m=1.2,top_m=2.1,reveal_m=.25)]))
    app.write(sidecar,dict(schema='agr-window-source-observations/1',openings_sha256=app.sha(report),
        body_sha256=app.sha(body),source_sha256=app.sha(source),windows=[row('source-a')]))
    rows,bound=app.adapt(body,report,source,sidecar)
    assert rows[0]['opening_width_m']==.96 and rows[0]['width_m']==1
    assert set(bound)=={str(p) for p in (body,source,report,sidecar)}
    report.write_bytes(report.read_bytes()+b'\n')
    with pytest.raises(ValueError,match='differ'):
        app.adapt(body,report,source,sidecar)


@pytest.mark.skipif(sys.platform not in ('win32', 'linux'), reason='requires atomic no-replace rename')
def test_publish_detects_input_mutation_and_ignores_foreign_partial(tmp_path):
    app=samples()
    original=tmp_path/'input.json'
    original.write_bytes(b'original')
    foreign=tmp_path/'version.partial'
    os.link(original,foreign)
    final=tmp_path/'version'
    def after_start(stage):
        assert stage.parent==tmp_path and stage!=foreign
        app.write(stage/'result.json',{'status':'ok'})
        original.write_bytes(b'external late mutation')
        return {'images':['unused.png']}
    with pytest.raises(ValueError,match='stale'):
        app._publish(final,{str(original):app.sha(original)},after_start)
    assert not final.exists() and foreign.samefile(original)
    assert set(tmp_path.iterdir())=={original,foreign}


@pytest.fixture(scope='module')
def native_packet(tmp_path_factory):
    from dt_ai.core.blender_runner import blender_executable, run_blender
    if sys.platform not in ('win32', 'linux') or not Path(blender_executable()).is_file():
        pytest.skip('Blender and atomic no-replace rename required')
    work=tmp_path_factory.mktemp('window-samples')
    script=Path(__file__).with_name('fixtures')/'window_samples_2288_blender.py'
    app=samples()
    dimensions=[[1,1],[1,1],[1.2,1]]
    run_blender(script.resolve(),[work,json.dumps(dimensions)],outputs=[work/'source.blend',work/'body.blend'],
                log_path=work/'fixture.log')
    rows=[row(f'Reference {i}',w,((.06,.06,round(w-.06,6),.94),)) | dict(
        source_glass_name=f'Glazing {i}',origin_xyz=[i*5,0,0],tangent_xy=[1,0],inward_xy=[0,1],
        opening_width_m=w,opening_bottom_m=-.03,opening_top_m=h,front_setback_m=.252,reveal_m=.247)
        for i,(w,h) in enumerate(dimensions)]
    app.write(work/'openings.json',dict(schema='agr-window-sample-input/1',openings=rows,
        body_sha256=app.sha(work/'body.blend'),source_sha256=app.sha(work/'source.blend')))
    return work


@pytest.fixture(scope='module')
def native_samples(native_packet):
    work=native_packet
    root = work/'installed'
    root.mkdir()
    samples().write(root/'catalogue.json', dict(library='windows', assets=[]))
    args=[sys.executable,'-m','dt_ai.cli.agr','window-samples','DEMO','--body',str(work/'body.blend'),
          '--source',str(work/'source.blend'),'--openings',str(work/'openings.json'),'--catalogue-root',str(root)]
    result=subprocess.run([*args,'--out',str(work/'v001')],capture_output=True,text=True,timeout=120)
    assert result.returncode==0,result.stderr
    return work,json.loads(result.stdout),args


def test_native_paired_sheet_per_type_not_per_position(native_samples):
    from PIL import Image
    work,display,_=native_samples
    app=samples()
    version=work/'v001'
    d=app.read(version/'decision.json')
    assert display['status']=='awaiting_decision' and display['repetition'] is False
    assert d['opening_count']==3 and d['decision'] is None and len(d['samples'])==2
    assert d['sheet_sha256']==app.sha(Path(display['image']))
    assert [Path(p).name for p in display['images']]==d['images']
    for s in d['samples']:
        k=s['id']
        assert s['bottom'] and abs(s['gaps_mm']['bottom'])<.1
        assert s['choice']['route']=='windowgen' and s['choice']['catalogue_checked'] is True
        assert display['choices'][k] == dict(route='windowgen', asset=None, catalogue_checked=True,
                                             label='сгенерирован · подходящего каталожного типа нет')
        for phase in ('source','sample','review'):
            path=version/f'{k}-{phase}.png'
            assert app.sha(path)==d['artifacts'][path.name]
            with Image.open(path) as image:
                assert image.verify() is None
    assert sum(len(d['member_names']) for d in d['samples'])==3


def test_native_revise_preserves_other_samples_and_refuses_unreadable(native_samples):
    work,_,_=native_samples
    app=samples()
    old=work/'v001'
    first=app.read(old/'decision.json')
    frozen=app.sha(old/'samples.blend')
    fixed=app.revise('DEMO','W-001','lower bottom junction',work/'v002',from_version=old)
    assert fixed['revision']['result']['status']=='awaiting_decision', fixed['revision']
    assert fixed['revision']['result']['gap_mm']==pytest.approx(0,abs=.1)
    assert fixed['samples'][1]==first['samples'][1]
    assert 'junction' in fixed['samples'][0]['objects']
    assert app.sha(old/'samples.blend')==frozen
    assert app.sha(work/'v002/W-002-review.png')==app.sha(old/'W-002-review.png')
    # v001 is no longer the pending head: a second revision from it is the operator's explicit supersede.
    open_case=app.revise('DEMO','W-002','bottom junction',work/'v003',from_version=old,
                         supersede=app.sha(work/'v002/decision.json'))
    assert open_case['revision']['result']['status']=='drawing_required'
    assert app.sha(work/'v003/samples.blend')==frozen


def test_native_rejects_output_alias_without_mutation(native_samples):
    work,_,args=native_samples
    app=samples()
    model=work/'source.blend'
    alias=work/'source-link.blend'
    os.link(model,alias)
    h=app.sha(model)
    files=set(work.iterdir())
    result=subprocess.run([*args,'--out',str(alias)],capture_output=True,text=True,timeout=30)
    assert result.returncode!=0 and 'new, unaliased' in result.stderr
    assert set(work.iterdir())==files and app.sha(model)==app.sha(alias)==h
