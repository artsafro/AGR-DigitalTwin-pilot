"""new-case: explicit decision and accepted-object telemetry at the offline CLI boundary."""

import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'tools/state/aie_observations.py'


def run_cli(command, path, *args):
    return subprocess.run([sys.executable, str(CLI), command, str(path), *args],
                          capture_output=True, text=True, encoding='utf-8', cwd=path.parent)


def invoke(tmp_path, command, record):
    path = tmp_path / 'snapshot.json'
    raw = json.dumps(record, ensure_ascii=False).encode('utf-8')
    path.write_bytes(raw)
    result = run_cli(command, path)
    assert path.read_bytes() == raw
    return result, hashlib.sha256(raw).hexdigest()


def request(key, source, *, priority='batch', opened_at=100):
    return dict(key=key, source=source, priority=priority, opened_at=opened_at,
                choice='A or B?', recommendation='A', why='Сохраняет согласованный состав')


def decision_record(rows, answers=None):
    return dict(schema='aie-decisions/1', as_of=600, requests=rows,
                answers={} if answers is None else answers)


def test_decisions_rank_and_account_for_sources(tmp_path):
    rows = [request('JOB/finish-v1', 'STOP:01', opened_at=60),
            request('JOB/budget-v2', 'card:budget', priority='urgent', opened_at=120),
            request('JOB/budget-v2', 'STOP:02'),
            request('JOB/frame-v1', 'STOP:03'), request('JOB/frame-v1', 'card:frame')]
    result, digest = invoke(tmp_path, 'decisions', decision_record(rows, {'JOB/frame-v1': 'comment:42'}))
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['input_sha256'] == digest
    budget, finish = report['decisions']
    assert (budget['key'], finish['key']) == ('JOB/budget-v2', 'JOB/finish-v1')
    assert budget == dict(key='JOB/budget-v2', sources=['STOP:02', 'card:budget'],
                          priority='urgent', opened_at=100, urgent_since=120,
                          choice=rows[1]['choice'], recommendation='A', why=rows[1]['why'])
    assert report['suppressed'] == [dict(key='JOB/frame-v1', sources=['STOP:03', 'card:frame'],
                                         reason='answered', evidence='comment:42')]
    assert report['request_count'] == 5


def test_decision_permutations_repeat_and_reset():
    from tools.state.aie_observations import decisions

    rows = [request('JOB/z-v1', 'STOP:03'), request('JOB/a-v2', 'card:x', priority='urgent'),
            request('JOB/z-v1', 'card:z'), request('JOB/b-v1', 'STOP:04'),
            request('JOB/a-v2', 'STOP:04')]
    answers = {'JOB/a-v1': 'old answer'}
    expected = decisions(decision_record(rows, answers))
    assert [item['key'] for item in expected['decisions']] == ['JOB/a-v2', 'JOB/b-v1', 'JOB/z-v1']
    for order in itertools.permutations(rows):
        assert decisions(decision_record(list(order), answers)) == expected
    assert decisions(decision_record([], answers))['decisions'] == []
    assert decisions(decision_record(rows + rows, answers))['decisions'] == expected['decisions']


@pytest.mark.parametrize('change,error', [
    ({'choice': 'other options'}, 'conflicting'), ({'opened_at': 601}, 'opened_at'),
    ({'priority': 'later'}, 'priority'), ({'why': ''}, 'why'), ({'why': None}, 'why'),
    ({'opened_at': float('nan')}, 'nonfinite'), ({'opened_at': float('inf')}, 'nonfinite'),
    ({'recommendation': 'guess'}, 'conflicting'),
])
def test_decisions_reject_malformed_mixed_snapshot(tmp_path, change, error):
    row = request('JOB/item-v1', 'STOP:01')
    altered = dict(row, source='card:x', **change)
    result, _ = invoke(tmp_path, 'decisions', decision_record([row, altered]))
    assert result.returncode == 2 and not result.stdout
    assert result.stderr.startswith('aie observations: ') and error in result.stderr


def test_held_out_recurring_authority_friction():
    from tools.state.aie_observations import decisions

    # Classification/evidence frozen from decision-authority-2001.md STOP table;
    # timestamps here are ordinal stand-ins, not a wall-clock saving claim.
    known = '2001/revit-fbx-authority-v1'
    control = {'STOP:03': '2001/roof-finish-v1', 'STOP:16': '2001/higher-budget-v1'}
    rows = [request(known, 'STOP:09'), request(known, 'STOP:36')]
    rows += [request(key, source, priority='urgent') for source, key in control.items()]
    baseline = {row['source'] for row in rows}
    report = decisions(decision_record(rows, {known: '2001:comment-1/STOP-02'}))
    after = {source for row in report['decisions'] for source in row['sources']}
    repeated = {'STOP:09', 'STOP:36'}
    assert (len(baseline & repeated), len(after & repeated), after) == (2, 0, set(control))
    assert report['suppressed'][0]['sources'] == sorted(repeated)


def event(kind, at, ref, **extra):
    return dict(kind=kind, at=at, ref=ref, **extra)


def delivery(key, start, end=None, interventions=()):
    events = [event('start', start, f'{key}:start')]
    events.extend(event('intervention', at, f'{key}:comment:{at}', actor='Artem') for at in interventions)
    if end is not None:
        events.append(event('ACCEPTED', end, f'{key}:accept', actor='Artem',
                            artifact_sha256='a' * 64, coverage_ref=f'{key}:capture'))
    return dict(object_id=key, events=events)


def costs_record(*objects):
    return dict(schema='aie-acceptance-events/1', as_of=7200, objects=list(objects))


def test_costs_from_explicit_acceptance_only(tmp_path):
    first = delivery('JOB/a', 100, 5500, (120, 5000))
    first['events'].reverse()  # input order does not determine the clock
    result, digest = invoke(tmp_path, 'costs', costs_record(delivery('JOB/open', 500),
                             delivery('JOB/b', 3600, 5400), first))
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['input_sha256'] == digest
    assert report['status'] == 'measured'
    assert report['totals'] == dict(accepted_objects=2, wall_minutes=120, interventions=4,
                                   wall_minutes_per_accepted_object=60, interventions_per_accepted_object=2)
    assert [(row['object_id'], row['wall_minutes'], row['interventions'])
            for row in report['accepted']] == [('JOB/a', 90, 3), ('JOB/b', 30, 1)]
    assert report['excluded'] == [dict(object_id='JOB/open', reason='no_explicit_acceptance')]
    assert report['accepted'][0]['acceptance_ref'] == 'JOB/a:accept'
    assert report['accepted'][0]['coverage_ref'] == 'JOB/a:capture'
    assert report['accepted'][0]['artifact_sha256'] == 'a' * 64


@pytest.mark.parametrize('case,error', [
    ('empty', 'objects'), ('duplicate object', 'duplicate object'), ('duplicate ref', 'duplicate ref'),
    ('wrong actor', 'actor'), ('partial capture', 'coverage_ref'), ('false approval', 'kind'),
    ('missing start', 'start'), ('equal start', 'after start'), ('equal acceptance', 'outside'),
    ('future', 'as_of'), ('nan', 'nonfinite'), ('inf', 'nonfinite'), ('overflow', 'at'),
    ('duplicate acceptance', 'ACCEPTED'), ('empty events', 'events'), ('no hash', 'artifact_sha256'),
])
def test_cost_rejects_malformed_mixed_snapshot(tmp_path, case, error):
    good = delivery('JOB/good', 1, 91)
    other = delivery('JOB/other', 10, 100, (30,))
    start, intervention, accepted = other['events']
    match case:
        case 'duplicate object': other['object_id'] = good['object_id']
        case 'duplicate ref': intervention['ref'] = accepted['ref']
        case 'wrong actor': accepted['actor'] = 'dt-reviewer'
        case 'partial capture': del accepted['coverage_ref']
        case 'false approval': accepted['kind'] = 'passed'
        case 'missing start': other['events'].remove(start)
        case 'equal start': accepted['at'] = start['at']
        case 'equal acceptance': intervention['at'] = accepted['at']
        case 'future': accepted['at'] = 7201
        case 'nan': accepted['at'] = float('nan')
        case 'inf': accepted['at'] = float('inf')
        case 'overflow': accepted['at'] = 10**100
        case 'duplicate acceptance': other['events'].append(dict(accepted, ref='conflicting acceptance'))
        case 'empty events': other['events'] = []
        case 'no hash': del accepted['artifact_sha256']
    payload = costs_record() if case == 'empty' else costs_record(good, other)
    result, _ = invoke(tmp_path, 'costs', payload)
    assert result.returncode == 2 and not result.stdout
    assert result.stderr.startswith('aie observations: ') and error in result.stderr


def test_cost_no_denominator_and_reset(tmp_path):
    valid = costs_record(delivery('JOB/a', 100, 130))
    before, _ = invoke(tmp_path, 'costs', valid)
    assert before.returncode == 0, before.stderr
    empty, _ = invoke(tmp_path, 'costs', costs_record(delivery('JOB/a', 100)))
    report = json.loads(empty.stdout)
    assert empty.returncode == 0 and report['status'] == 'no_accepted_objects'
    assert report['totals'] == dict(accepted_objects=0, wall_minutes=0, interventions=0,
                                   wall_minutes_per_accepted_object=None, interventions_per_accepted_object=None)
    after, _ = invoke(tmp_path, 'costs', valid)
    assert after.returncode == 0 and before.stdout == after.stdout


@pytest.mark.parametrize('data,error', [
    ('{"schema":"aie-acceptance-events/1","schema":"other"}', 'duplicate key'),
    ('{"schema":"aie-acceptance-events/2","as_of":600,"objects":[]}', 'schema'),
    ('', 'JSON'), ('{"schema":', 'JSON'),
])
def test_strict_json_and_unsupported_version(tmp_path, data, error):
    path = tmp_path / 'snapshot.json'
    path.write_text(data, encoding='utf-8')
    result = run_cli('costs', path)
    assert result.returncode == 2 and not result.stdout
    assert result.stderr.startswith('aie observations: ') and error in result.stderr


def test_input_mutation_refused(tmp_path, monkeypatch, capsys):
    from tools.state.aie_observations import main

    path = tmp_path / 'snapshot.json'
    original = json.dumps(costs_record(delivery('JOB/a', 100, 130))).encode('utf-8')
    path.write_bytes(original)
    read_bytes = Path.read_bytes
    seen = 0

    def change_before_read(file):
        nonlocal seen
        if file == path:
            seen += 1
            if seen == 2:
                path.write_bytes(original + b' ')
        return read_bytes(file)

    monkeypatch.setattr(Path, 'read_bytes', change_before_read)
    assert main(['costs', str(path)]) == 2
    captured = capsys.readouterr()
    assert 'input changed' in captured.err and not captured.out


def test_cli_has_no_output_path(tmp_path):
    path = tmp_path / 'snapshot.json'
    raw = json.dumps(costs_record(delivery('JOB/a', 100, 130))).encode('utf-8')
    path.write_bytes(raw)
    alias = tmp_path / 'existing.partial'
    alias.hardlink_to(path)
    result = run_cli('costs', path, '--out', str(alias))
    assert result.returncode == 2 and 'unrecognized arguments' in result.stderr and not result.stdout
    assert path.read_bytes() == alias.read_bytes() == raw
    assert set(tmp_path.iterdir()) == {path, alias}
