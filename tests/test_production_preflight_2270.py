"""new-case: replay the AIE first-detail, shared-brief and stage-resume gates."""
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'tools/qa/production_preflight.py'
FIXTURE = Path(__file__).with_name('fixtures') / 'first_detail_2241.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
    return sha(path)


def pinned(root, name):
    (root / name).write_bytes(b'evidence for ' + name.encode())
    return {'path': name, 'sha256': sha(root / name)}


def invoke(command, plan):
    proc = subprocess.run([sys.executable, str(CLI), command, str(plan)],
                          capture_output=True, encoding='utf-8', cwd=plan.parent, timeout=30)
    assert proc.stdout, f'no decision (exit {proc.returncode}): {proc.stderr}'
    return proc.returncode, json.loads(proc.stdout)


@pytest.fixture
def detail(tmp_path):
    def facts():
        return {'piece': 'pier-a', 'frame': 'MSK-77', 'datum': 'site-datum',
                'xy_m': {'a': [12000, 6000], 'b': [12004, 6000], 'c': [12000, 6002]},
                'levels_m': {'sill': 103.2}, 'finishes': {'wall': 'brick-red', 'base': 'granite'}}

    data = {'schema': 'first-detail/1', 'xy_limit_m': 0.125, 'z_limit_m': 0.125,
            'reference': {**facts(), 'files': [pinned(tmp_path, 'survey.dwg'), pinned(tmp_path, 'crop.png')]},
            'observed': {**facts(), 'files': [pinned(tmp_path, 'pilot.fbx')]}}
    return tmp_path / 'first.json', data


def test_first_detail_requires_all_three_on_exact_piece(detail):
    path, data = detail
    expected_hash = put(path, data)
    code, out = invoke('first-detail', path)
    assert code == 0 and out['checks'] == dict(frame='pass', elevation='pass', finishes='pass')
    assert out['plan_sha256'] == expected_hash and 'approval' not in out
    for field, value, check in [('piece', 'pier-b', None), ('frame', 'local', 'frame'),
                                ('datum', 'local-zero', 'elevation'), ('levels_m', {'sill': 104}, 'elevation'),
                                ('xy_m', {'a': [12000, 6000], 'b': [12000, 6004], 'c': [11998, 6000]}, 'frame'),
                                ('finishes', {'wall': 'brick-blue', 'base': 'granite'}, 'finishes')]:
        put(path, {**data, 'observed': {**data['observed'], field: value}})
        code, out = invoke('first-detail', path)
        assert code != 0 and out['status'] == 'hold'
        if check:
            assert out['checks'][check] == 'fail'
    put(path, data)
    (path.parent / 'pilot.fbx').write_bytes(b'substituted first piece')
    code, out = invoke('first-detail', path)
    assert code != 0 and 'pilot.fbx' in out['error']


def test_measurement_boundary_grid(detail):
    from tools.qa.production_preflight import measure_deltas

    _, data = detail
    ref = data['reference']
    count = 0
    for axis, sign, magnitude in itertools.product(range(3), [-1, 1], [0.0625, 0.125, 0.25]):
        value = sign * magnitude
        if axis < 2:
            points = {k: p.copy() for k, p in ref['xy_m'].items()}
            for point in points.values():
                point[axis] += value
            found = measure_deltas(ref['xy_m'], points, 2, 0.125)
        else:
            found = measure_deltas({'sill': 103}, {'sill': 103 + value}, 1, 0.125)
        assert bool(found) is (magnitude >= 0.125)
        count += 1
    assert count == 18
    assert measure_deltas({'z': 103.2}, {'z': 103.3}, 1, 0.1)  # decimal threshold, not binary slack


@pytest.mark.parametrize('field,value', [('xy_m', {}), ('xy_m', {'a': [0, 0]}),
    ('xy_m', {'a': [0, 0], 'b': [1, 1], 'c': [2, 2]}), ('levels_m', {'sill': float('nan')}),
    ('levels_m', {'sill': float('inf')}), ('levels_m', {'sill': True}), ('levels_m', {'sill': '103.2'}),
    ('finishes', {'wall': 'brick-red'}), ('finishes', {'wall': 'brick-red', 'unknown': 'granite'}), ('files', [])])
def test_first_detail_invalid_input(detail, field, value):
    path, data = detail
    data['observed'][field] = value
    put(path, data)
    assert invoke('first-detail', path)[0] != 0


def test_swarm_frame_replay():
    from tools.qa.production_preflight import measure_deltas

    # Historical delivery bounding points, not a first-piece readback or finish certificate.
    def points(bounds):
        (x0, y0), (x1, y1) = bounds
        return {'sw': [x0, y0], 'nw': [x0, y1], 'se': [x1, y0]}

    cases = json.loads(FIXTURE.read_bytes())
    assert set(cases) == {'cod22', 'ogorodniy', 'skolkovo'}
    for record in cases.values():
        assert measure_deltas(points(record['key']['bounds_xy_m']), points(record['cand']['bounds_xy_m']), 2, 0.1)
    control = points(cases['cod22']['key']['bounds_xy_m'])
    assert not measure_deltas(control, control, 2, 0.1)


def briefs():
    claims = {'frame': 'site', 'finish-authority': 'album', 'scope': 'building-only'}
    return {'schema': 'fan-out/1', 'decisions': {k: {'value': v, 'ref': 'intake#' + k, 'status': 'resolved'}
                                                  for k, v in claims.items()},
            'briefs': [{'worker': worker, 'claims': claims.copy()} for worker in ['body', 'facade']]}


def test_shared_conflicts_hold_whole_batch(tmp_path):
    path = tmp_path / 'fan-out.json'
    all_dispatches = []
    for field, conflicting in [('frame', 'local'), ('finish-authority', 'fbx'), ('scope', 'with-ground')]:
        for index in [0, 1]:
            data = briefs()
            data['briefs'][index]['claims'][field] = conflicting
            put(path, data)
            code, result = invoke('fan-out', path)
            all_dispatches.extend(result['admitted'])
            assert code == 1 and result['conflicts'][0]['key'] == field
            assert result['conflicts'][0]['worker'] == data['briefs'][index]['worker']
    assert all_dispatches == []
    put(path, briefs())
    code, result = invoke('fan-out', path)
    assert code == 0 and result['admitted'] == ['body', 'facade']


@pytest.fixture
def resume(tmp_path):
    path = tmp_path / 'resume.json'
    data = {'schema': 'verified-resume/1', 'run_id': 'run-v001', 'inputs': [pinned(tmp_path, 'source.dwg')],
            'stages': [{'id': stage, 'artifact': stage + '.fbx', 'receipt': stage + '.json',
                        'checks': ['readback', 'dimensions']} for stage in ['body', 'facade', 'export']]}
    put(path, data)
    return path, data


def certify(plan, stage, previous=None):
    root = plan.parent
    output = root / (stage + '.fbx')
    output.write_bytes(stage.encode())
    return put(root / (stage + '.json'), {'stage': stage, 'plan_sha256': sha(plan),
               'previous_receipt_sha256': previous, 'artifact_sha256': sha(output), 'status': 'pass',
               'checks': {'readback': 'pass', 'dimensions': 'pass'}})


def test_interrupt_resume_and_stale_checkpoint(resume):
    plan, _ = resume
    root = plan.parent
    body = certify(plan, 'body')
    # The child crosses the artifact-write boundary but cannot write a receipt until released.
    pending = root / 'facade-attempt-001.fbx'
    writer = subprocess.Popen([sys.executable, '-c',
        "from pathlib import Path; Path('facade-attempt-001.fbx').write_bytes(b'partial'); input()"],
        cwd=root, stdin=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 20
        while not pending.exists() and writer.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert pending.is_file() and writer.poll() is None
    finally:
        writer.terminate()
        writer.communicate(timeout=20)
    assert writer.returncode != 0 and not (root / 'facade.json').exists()
    code, out = invoke('resume', plan)
    assert code == 0 and out['next_stage'] == 'facade'
    assert out['checkpoint']['stage'] == 'body' and out['checkpoint']['artifact'] == 'body.fbx'
    assert out['checkpoint']['receipt_sha256'] == body
    for target in ['body.fbx', 'source.dwg']:
        p = root / target
        original = p.read_bytes()
        p.write_bytes(b'stale ' + original)
        code, out = invoke('resume', plan)
        assert code != 0 and target in out['error'] and 'checkpoint' not in out
        p.write_bytes(original)
    facade = certify(plan, 'facade', body)
    certify(plan, 'export', facade)
    code, out = invoke('resume', plan)
    assert code == 0 and out['next_stage'] is None and out['checkpoint']['stage'] == 'export'
    assert pending.read_bytes() == b'partial'


def test_resume_starts_without_reusing_unverified_file(resume):
    plan, _ = resume
    output = plan.parent / 'body.fbx'
    output.write_bytes(b'unverified')
    code, result = invoke('resume', plan)
    assert code == 0 and result['checkpoint'] is None and result['next_stage'] == 'body'
    assert output.read_bytes() == b'unverified'


def test_resume_refuses_out_of_order_or_relinked_receipt(resume):
    plan, _ = resume
    certify(plan, 'facade')
    for _ in range(2):
        code, out = invoke('resume', plan)
        assert code != 0 and 'out of order' in out['error']
    body = certify(plan, 'body')
    certify(plan, 'facade', body)
    assert invoke('resume', plan)[0] == 0
    receipt = plan.parent / 'body.json'
    receipt.write_bytes(receipt.read_bytes() + b'\n')
    code, out = invoke('resume', plan)
    assert code != 0 and 'previous receipt' in out['error']


@pytest.mark.parametrize('field,value', [('status', 'not_run'), ('status', 'fail'), ('checks', {}),
    ('checks', {'readback': 'pass', 'dimensions': 'review'}), ('checks', {'readback': 'pass'}),
    ('plan_sha256', '0' * 64), ('artifact_sha256', '0' * 64)])
def test_resume_refuses_partial_or_failing_receipts(resume, field, value):
    plan, _ = resume
    certify(plan, 'body')
    assert invoke('resume', plan)[0] == 0
    path = plan.parent / 'body.json'
    data = json.loads(path.read_bytes())
    put(path, {**data, field: value})
    code, out = invoke('resume', plan)
    assert code != 0 and 'checkpoint' not in out
    put(path, data)
    assert invoke('resume', plan)[0] == 0


def test_bad_plans_fail_closed(tmp_path, resume):
    path = tmp_path / 'fan-out.json'
    missing = briefs()
    del missing['briefs'][0]['claims']['finish-authority']
    unresolved = briefs()
    unresolved['decisions']['frame']['status'] = 'unresolved'
    bad_briefs = [[], [briefs()['briefs'][0]] * 2, [{'worker': 'body', 'claims': {'other': 'site'}}]]
    variants = [{**briefs(), 'briefs': value} for value in bad_briefs]
    for variant in [*variants, missing, unresolved]:
        put(path, variant)
        code, out = invoke('fan-out', path)
        assert code != 0 and not out.get('admitted')
    path.write_text('{"schema":"fan-out/1","schema":"fan-out/1"}', encoding='utf-8')
    assert invoke('fan-out', path)[0] != 0
    put(path, briefs())
    assert invoke('fan-out', path)[0] == 0
    plan, data = resume
    put(plan, {**data, 'stages': []})
    assert invoke('resume', plan)[0] != 0


def test_alias_and_snapshot_guards(resume, monkeypatch, capsys):
    from tools.qa import production_preflight as guard

    plan, _ = resume
    root = plan.parent
    certify(plan, 'body')
    decoy = root / 'body.partial'
    decoy.write_bytes(b'foreign temp')
    alias = root / 'facade.fbx'
    alias.hardlink_to(root / 'body.fbx')
    code, out = invoke('resume', plan)
    assert code != 0 and 'alias' in out['error']
    assert alias.read_bytes() == (root / 'body.fbx').read_bytes()
    alias.unlink()
    saved_plan = plan.read_bytes()
    proc = subprocess.run([sys.executable, str(CLI), 'resume', str(plan), '--out', str(plan)],
                          capture_output=True, timeout=20)
    assert proc.returncode != 0 and plan.read_bytes() == saved_plan
    original = guard.Snapshot.finish
    for name in ['source.dwg', 'body.json', 'facade.json']:
        file = root / name
        saved = file.read_bytes() if file.exists() else None

        def change(snapshot):
            file.write_bytes((saved or b'') + b' ')
            original(snapshot)

        monkeypatch.setattr(guard.Snapshot, 'finish', change)
        assert guard.main(['resume', str(plan)]) != 0
        assert 'changed' in json.loads(capsys.readouterr().out)['error']
        if saved is None:
            file.unlink()
        else:
            file.write_bytes(saved)
    assert decoy.read_bytes() == b'foreign temp'
    assert invoke('resume', plan)[0] == 0
