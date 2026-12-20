"""Resume a pending window-sample revision after a scenario HEAD update or a repeated proposal.

Operator K3 control run 2026-12-04: `revise W-e1d68591` was rejected after the shared checkout
moved, and a later `propose` replaced the active job, losing the accepted walls and five samples.
The pending versions are the store: `agr-window-samples/1` receipts chained by hash.
"""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
TARGET = 'W-e1d68591'
REMARK = 'дострой нижнее примыкание у одного окна'
IDS = [TARGET, 'W-1a2b3c4d', 'W-5e6f7a8b', 'W-9c0d1e2f', 'W-3a4b5c6d']
SCENARIO = ('standard.json', 'window_types.json', 'confirmations.json', 'catalogue.json')
pytestmark = pytest.mark.skipif(sys.platform not in ('win32', 'linux'), reason='requires atomic no-replace rename')


def samples():
    return importlib.import_module('tools.windows.samples')


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    return path


def k3_inputs(base, tag=b''):
    """Accepted K3 wall/body version + OpenCode window observations, five types."""
    app = samples()
    base.mkdir(parents=True)
    body, scene = base/'body.blend', base/'scene_layers_revised.blend'
    body.write_bytes(b'accepted wall body v001' + tag)
    scene.write_bytes(b'source scene' + tag)
    common = dict(source_sha256='a'*64, selection_sha256='b'*64, plan_sha256='c'*64)
    spots = [dict(window=f'Окно {i}', ring=0, side=i, s0=i*3.0, s1=i*3.0+.96, bottom_m=.9, top_m=2.4,
                  reveal_m=.25) for i in range(5)]
    report = write_json(base/'measurements.json', dict(common, openings=spots))
    types = write_json(base/'window-types.json', dict(common, units='metres', geometry_sha256='d'*64,
        types=[dict(id=k, width_m=.96, height_m=1.5) for k in IDS],
        instances=[dict(source_name=s['window'], type_id=k, ring=0, side=s['side'], s0=s['s0'], s1=s['s1'])
                   for s, k in zip(spots, IDS)]))
    write_json(base/'window-task.json', dict(decision='Стены приняты', hashes=dict(
        scene=app.sha(body), working_scene=app.sha(scene), evidence=app.sha(report), geometry='d'*64)))
    return dict(body=body, source=scene, openings=report, window_types=types)


def pending_v001(work, inputs, old_checkout, scenario_sha=None):
    """Publish a V001 exactly as `create` records it: five pending samples, no decision."""
    app = samples()
    _, bound = app.adapt(inputs['body'], inputs['openings'], inputs['source'], inputs['window_types'])
    lib = ROOT/'library/windows'
    for name in SCENARIO:  # repo scenario files, pinned under the checkout that produced V001
        bound[str(old_checkout/'library/windows'/name)] = scenario_sha or app.sha(lib/name)
    version = work/'K3-SAMPLES-V001'
    version.mkdir(parents=True)
    rows = []
    for k in IDS:
        for phase in ('source', 'sample', 'review'):
            (version/f'{k}-{phase}.png').write_bytes(f'{k} {phase} png'.encode())
        rows.append(dict(id=k, member_names=[f'Окно {IDS.index(k)}'], choice=dict(route='windowgen')))
    (version/'samples-sheet-1.png').write_bytes(b'sheet 1')
    (version/'samples.blend').write_bytes(b'combined pending scene')
    rec = dict(schema=app.FORMAT, job='K3', stage='window-samples', status='awaiting_decision', decision=None,
               sheet_sha256=app.sha(version/'samples-sheet-1.png'), reply_options=['accept', 'revise', 'defer'],
               path='deviation', inputs=bound, source=str(inputs['source']), body=str(inputs['body']),
               images=['samples-sheet-1.png'], samples=rows, opening_count=5, repetition=False)
    rec['artifacts'] = {f.name: app.sha(f) for f in version.iterdir() if f.is_file()}
    app.write(version/'decision.json', rec)
    return version


def fake_blender(monkeypatch, calls):
    """Stand-in for the Blender revision stage; the real one is covered by test_window_samples_2288."""
    app = samples()
    sheet = importlib.import_module('tools.windows.samples_sheet')

    def native(stage, packet, blender, name):
        calls.append(name)
        (stage/f"{packet['sample']['id']}-review.png").write_bytes(b'revised lower junction')
        return dict(samples=[dict(packet['sample'], revised=True)], result=dict(status='awaiting_decision'))

    def sheets(stage, rows, revision=False):
        (stage/'revision-sheet-1.png').write_bytes(b'revision sheet')
        return ['revision-sheet-1.png']
    monkeypatch.setattr(app, '_native', native)
    monkeypatch.setattr(sheet, 'sheets', sheets)


def tree(*dirs):
    return {str(p): p.read_bytes() for d in dirs for p in sorted(d.rglob('*')) if p.is_file()}


@pytest.fixture
def k3(tmp_path):
    inputs = k3_inputs(tmp_path/'accepted-walls-v001')
    old = tmp_path/'checkout-at-old-HEAD'  # never exists any more: the shared HEAD moved
    return tmp_path, inputs, pending_v001(tmp_path/'job', inputs, old)


def test_revise_resumes_after_scenario_head_update_and_retry_is_idempotent(k3, monkeypatch):
    work, inputs, v1 = k3
    app, calls = samples(), []
    fake_blender(monkeypatch, calls)
    before = tree(v1, inputs['body'].parent)
    v2 = work/'job'/'K3-SAMPLES-V002'
    first = app.revise('K3', TARGET, REMARK, v2, from_version=v1)
    assert first['revision']['sample'] == TARGET and first['revision']['parent'] == str(v1)
    assert first['revision']['parent_sha256'] == app.sha(v1/'decision.json')
    snapshot = tree(v2)
    for _ in range(2):  # restart: same request on the same and on a fresh output
        again = app.revise('K3', TARGET, REMARK, v2, from_version=v1)
        assert again['resumed'] is True and again['decision_sha256'] == app.sha(v2/'decision.json')
        other = app.revise('K3', TARGET, REMARK, work/'job'/'K3-SAMPLES-V002-retry', from_version=v1)
        assert other['out'] == str(v2) and not (work/'job'/'K3-SAMPLES-V002-retry').exists()
    assert calls == ['revision'] and tree(v2) == snapshot and tree(v1, inputs['body'].parent) == before


def test_state_binds_job_acceptance_samples_and_previous_versions(k3, monkeypatch):
    work, inputs, v1 = k3
    app = samples()
    fake_blender(monkeypatch, [])
    v2 = work/'job'/'K3-SAMPLES-V002'
    app.revise('K3', TARGET, REMARK, v2, from_version=v1)
    state = importlib.import_module('tools.windows.samples_state').state(v2)
    assert state['job'] == 'K3' and state['version'] == str(v2) and state['status'] == 'awaiting_decision'
    assert state['decision_sha256'] == app.sha(v2/'decision.json')
    assert state['acceptance_sha256'] == app.sha(inputs['body'].parent/'window-task.json')
    assert state['body_sha256'] == app.sha(inputs['body'])
    assert state['pending_revision'] == dict(sample=TARGET, remark=REMARK, status='awaiting_decision',
                                             parent_sha256=app.sha(v1/'decision.json'))
    assert sorted(state['samples']) == sorted(IDS)
    assert state['samples'][IDS[1]] == {f'{IDS[1]}-{p}.png': app.sha(v1/f'{IDS[1]}-{p}.png')
                                        for p in ('source', 'sample', 'review')}
    assert [c['version'] for c in state['chain']] == [str(v2), str(v1)]
    assert state['chain'][1]['artifacts'] == app.read(v1/'decision.json')['artifacts']
    assert state['scenario_drift'] == []


def test_repeated_proposal_resumes_the_pending_head_without_new_job(k3, monkeypatch):
    work, inputs, v1 = k3
    app, calls = samples(), []
    fake_blender(monkeypatch, calls)
    v2 = work/'job'/'K3-SAMPLES-V002'
    app.revise('K3', TARGET, REMARK, v2, from_version=v1)
    before = tree(work)
    for n in (3, 4):
        out = work/'job'/f'K3-SAMPLES-V00{n}'
        again = app.create('K3', inputs['body'], inputs['openings'], out, source=inputs['source'],
                           window_types=inputs['window_types'])
        assert again['resumed'] is True and again['out'] == str(v2) and not out.exists()
        assert again['decision_sha256'] == app.sha(v2/'decision.json')
    assert tree(work) == before and calls == ['revision']


def test_scenario_file_change_is_itemized_drift_not_a_model_change(tmp_path, monkeypatch):
    inputs = k3_inputs(tmp_path/'walls')
    v1 = pending_v001(tmp_path/'job', inputs, tmp_path/'old', scenario_sha='e'*64)
    fake_blender(monkeypatch, [])
    result = samples().revise('K3', TARGET, REMARK, tmp_path/'job'/'V002', from_version=v1)
    drift = importlib.import_module('tools.windows.samples_state').state(Path(result['out']))['scenario_drift']
    assert {d['file'] for d in drift} == {f'library/windows/{n}' for n in SCENARIO}
    assert all(d['expected'] == 'e'*64 and len(d['actual']) == 64 for d in drift)


@pytest.mark.parametrize('break_it,item', [
    (lambda inputs, v1: inputs['body'].write_bytes(b'changed body'), 'body.blend'),
    (lambda inputs, v1: (v1/f'{TARGET}-sample.png').unlink(), f'{TARGET}-sample.png'),
    (lambda inputs, v1: (v1/f'{IDS[3]}-review.png').write_bytes(b'x'), f'{IDS[3]}-review.png'),
    (lambda inputs, v1: (inputs['body'].parent/'window-task.json').write_bytes(b'{}'), 'window-task.json'),
])
def test_changed_or_missing_inputs_fail_closed_with_itemized_evidence(k3, monkeypatch, break_it, item):
    work, inputs, v1 = k3
    app, calls = samples(), []
    fake_blender(monkeypatch, calls)
    break_it(inputs, v1)
    before = tree(work)
    state = importlib.import_module('tools.windows.samples_state')
    with pytest.raises(state.ResumeRefused) as refused:
        state.state(v1)
    assert any(Path(e['path']).name == item and e['actual'] != e['expected'] for e in refused.value.evidence)
    with pytest.raises(ValueError, match=item.replace('.', r'\.')):
        app.revise('K3', TARGET, REMARK, work/'job'/'V002', from_version=v1)
    with pytest.raises(ValueError):  # a proposal never silently replaces the broken pending job
        app.create('K3', inputs['body'], inputs['openings'], work/'job'/'V003', source=inputs['source'],
                   window_types=inputs['window_types'])
    assert calls == [] and tree(work) == before


def test_competing_proposal_needs_explicit_operator_supersede(k3, monkeypatch):
    work, inputs, v1 = k3
    app = samples()
    rival = k3_inputs(work/'other-walls', tag=b' rival')
    before = tree(work)
    args = ('K3', rival['body'], rival['openings'], work/'job'/'V002')
    kw = dict(source=rival['source'], window_types=rival['window_types'])
    with pytest.raises(ValueError, match='pending') as refused:
        app.create(*args, **kw)
    assert app.sha(v1/'decision.json') in str(refused.value)
    with pytest.raises(ValueError, match='supersede'):
        app.create(*args, **kw, supersede='0'*64)
    assert tree(work) == before

    class Admitted(Exception):
        pass

    def admitted(rows):
        raise Admitted
    monkeypatch.setattr(app, 'group_types', admitted)
    with pytest.raises(Admitted):  # the operator's explicit decision names the exact pending head
        app.create(*args, **kw, supersede=app.sha(v1/'decision.json'))
    other_job = app.create  # a different job id is never blocked by K3's pending revision
    with pytest.raises(Admitted):
        other_job('K3-B', *args[1:], **kw)


def test_revise_from_a_stale_version_needs_explicit_operator_supersede(k3, monkeypatch):
    """Review r1 P1: a revise from a non-head version must not fork a second pending head."""
    work, inputs, v1 = k3
    app, calls = samples(), []
    fake_blender(monkeypatch, calls)
    v2, v3 = work/'job'/'K3-SAMPLES-V002', work/'job'/'K3-SAMPLES-V003'
    app.revise('K3', TARGET, REMARK, v2, from_version=v1)
    head = app.sha(v2/'decision.json')
    before = tree(work)
    for supersede in (None, '0'*64, app.sha(v1/'decision.json')):
        with pytest.raises(ValueError, match='pending head') as refused:
            app.revise('K3', IDS[1], REMARK, v3, from_version=v1,
                       **({} if supersede is None else dict(supersede=supersede)))
        assert str(v2) in str(refused.value) and head in str(refused.value)
    assert not v3.exists() and tree(work) == before and calls == ['revision']
    again = app.revise('K3', TARGET, REMARK, v3, from_version=v1)  # same retry still resumes V002
    assert again['resumed'] is True and again['out'] == str(v2) and not v3.exists()
    with pytest.raises(ValueError, match='pending head'):  # no head to replace when revising the head
        app.revise('K3', IDS[1], REMARK, v3, from_version=v2, supersede=head)
    admitted = app.revise('K3', IDS[1], REMARK, v3, from_version=v1, supersede=head)
    assert admitted['supersedes'] == head and admitted['revision']['parent_sha256'] == app.sha(v1/'decision.json')
    assert calls == ['revision', 'revision'] and tree(v2) == {k: v for k, v in before.items() if k.startswith(str(v2))}
    sm = importlib.import_module('tools.windows.samples_state')
    assert sm.pending_head(work/'job', 'K3')[0] == v3  # one head: V002 superseded by the operator
    assert sm.state(v3)['pending_revision']['sample'] == IDS[1]


PRODUCER = '''
import importlib, json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
app = importlib.import_module("tools.windows.samples")
sheet = importlib.import_module("tools.windows.samples_sheet")
def native(stage, packet, blender, name):
    (stage/(packet["sample"]["id"]+"-review.png")).write_bytes(b"revised lower junction")
    return dict(samples=[dict(packet["sample"], revised=True)], result=dict(status="awaiting_decision"))
def sheets(stage, rows, revision=False):
    (stage/"revision-sheet-1.png").write_bytes(b"revision sheet")
    return ["revision-sheet-1.png"]
app._native, sheet.sheets = native, sheets
r = app.revise("K3", sys.argv[2], sys.argv[3], Path(sys.argv[5]), from_version=Path(sys.argv[4]))
print(json.dumps(dict(out=r["out"])))
'''


def test_fresh_process_producer_then_consumer_cli(k3):
    work, inputs, v1 = k3
    app = samples()
    v2 = work/'job'/'K3-SAMPLES-V002'
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    made = subprocess.run([sys.executable, '-c', PRODUCER, str(ROOT), TARGET, REMARK, str(v1), str(v2)],
                          capture_output=True, text=True, encoding='utf-8', timeout=120, env=env, cwd=ROOT)
    assert made.returncode == 0, made.stderr
    agr = [sys.executable, '-m', 'dt_ai.cli.agr', 'window-samples']

    def cli(*args):
        return subprocess.run([*agr, *map(str, args)], capture_output=True, text=True, encoding='utf-8',
                              timeout=120, env=env, cwd=ROOT)
    snapshot = tree(work)
    for _ in range(2):
        state = cli('state', v2)
        assert state.returncode == 0, state.stderr
        bound = json.loads(state.stdout)
        assert bound['job'] == 'K3' and bound['version'] == str(v2)
        assert bound['acceptance_sha256'] == app.sha(inputs['body'].parent/'window-task.json')
        assert bound['pending_revision']['sample'] == TARGET and len(bound['samples']) == 5
        retry = cli('revise', 'K3', '--from-version', v1, '--sample', TARGET, '--remark', REMARK, '--out', v2)
        assert retry.returncode == 0 and json.loads(retry.stdout)['out'] == str(v2), retry.stderr
        repeat = cli('K3', '--body', inputs['body'], '--openings', inputs['openings'], '--source',
                     inputs['source'], '--window-types', inputs['window_types'], '--out', work/'job'/'V003')
        assert repeat.returncode == 0 and json.loads(repeat.stdout)['out'] == str(v2), repeat.stderr
    assert tree(work) == snapshot
    (v1/f'{IDS[2]}-source.png').unlink()
    broken = cli('state', v2)
    assert broken.returncode == 2 and f'{IDS[2]}-source.png' in broken.stderr and 'missing' in broken.stderr
