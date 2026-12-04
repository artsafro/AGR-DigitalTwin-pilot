"""new-case: read-only decision and explicit acceptance telemetry for the AIE pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


MAX_EPOCH = 253402300799  # Last second of year 9999, UTC.
QUESTION = ('choice', 'recommendation', 'why')


def _fields(value, required, label):
    if not isinstance(value, dict):
        raise ValueError(f'{label}: expected JSON object')
    missing, unknown = set(required) - value.keys(), value.keys() - set(required)
    if missing or unknown:
        raise ValueError(f'{label}: missing={sorted(missing)} unknown={sorted(unknown)}')


def _text(value, label):
    if (not isinstance(value, str) or not value or value.strip() != value
            or any(not ch.isprintable() for ch in value)):
        raise ValueError(f'{label}: expected nonempty single-line text without surrounding whitespace')
    return value


def _time(value, label):
    if type(value) is not int or not 0 <= value <= MAX_EPOCH:
        raise ValueError(f'{label}: expected integer UTC epoch second')
    return value


def _list(value, label, *, empty=False):
    if not isinstance(value, list) or not (value or empty):
        raise ValueError(f'{label}: expected {"a" if empty else "a nonempty"} list')
    return value


def _snapshot(data, schema, *body):
    _fields(data, ('schema', 'as_of', *body), 'snapshot')
    if data['schema'] != schema:
        raise ValueError(f'schema: expected {schema}')
    return _time(data['as_of'], 'as_of')


def decisions(data):
    """Group observations by exact, source-assigned decision revision, not prose similarity."""
    as_of = _snapshot(data, 'aie-decisions/1', 'requests', 'answers')
    requests = _list(data['requests'], 'requests', empty=True)
    answers = data['answers']
    if not isinstance(answers, dict):
        raise ValueError('answers: expected key-to-evidence mapping')
    for key, evidence in answers.items():
        _text(key, 'answer key')
        _text(evidence, f'{key} answer evidence')

    grouped = {}
    for i, row in enumerate(requests):
        _fields(row, ('key', 'source', 'priority', 'opened_at', *QUESTION), f'requests[{i}]')
        key = _text(row['key'], 'request key')
        source = _text(row['source'], f'{key} source')
        text = {field: _text(row[field], f'{key} {field}') for field in QUESTION}
        opened = _time(row['opened_at'], f'{key} opened_at')
        if opened > as_of:
            raise ValueError(f'{key} opened_at is later than as_of')
        if row['priority'] not in ('batch', 'urgent'):
            raise ValueError(f'{key} priority: expected batch or urgent')
        urgent = row['priority'] == 'urgent'
        entry = grouped.setdefault(key, dict(text, key=key, sources=set(), opened_at=opened, urgent_since=None))
        if any(entry[field] != text[field] for field in QUESTION):
            raise ValueError(f'{key}: conflicting decision text; reconcile or issue a new revision')
        entry['sources'].add(source)
        entry['opened_at'] = min(entry['opened_at'], opened)
        if urgent and (entry['urgent_since'] is None or opened < entry['urgent_since']):
            entry['urgent_since'] = opened

    pending, suppressed = [], []
    for key, entry in sorted(grouped.items()):
        entry['sources'] = sorted(entry['sources'])
        if key in answers:
            suppressed.append(dict(key=key, sources=entry['sources'], reason='answered', evidence=answers[key]))
            continue
        entry['priority'] = 'batch' if entry['urgent_since'] is None else 'urgent'
        pending.append(entry)
    pending.sort(key=lambda row: (row['urgent_since'] is None,
                                  row['opened_at'] if row['urgent_since'] is None else row['urgent_since'], row['key']))
    return dict(schema='aie-decision-list/1', as_of=as_of, request_count=len(requests),
                decisions=pending, suppressed=suppressed,
                unmatched_answers={key: answers[key] for key in sorted(answers.keys() - grouped.keys())})


def _object_cost(row, as_of):
    _fields(row, ('object_id', 'events'), 'object')
    key = _text(row['object_id'], 'object_id')
    start = acceptance = None
    actions, refs = [], set()
    for event in _list(row['events'], f'{key} events'):
        kind = event.get('kind') if isinstance(event, dict) else None
        base = ('kind', 'at', 'ref')
        if kind == 'start':
            fields = base
        elif kind == 'intervention':
            fields = (*base, 'actor')
        elif kind == 'ACCEPTED':
            fields = (*base, 'actor', 'artifact_sha256', 'coverage_ref')
        else:
            raise ValueError(f'{key} kind: unsupported event {kind!r}')
        _fields(event, fields, f'{key} {kind}')
        at = _time(event['at'], f'{key} {kind} at')
        if at > as_of:
            raise ValueError(f'{key} {kind}: event later than as_of')
        ref = _text(event['ref'], f'{key} {kind} ref')
        if ref in refs:
            raise ValueError(f'{key}: duplicate ref {ref}')
        refs.add(ref)
        if kind != 'start' and event['actor'] != 'Artem':
            raise ValueError(f'{key} {kind} actor: expected Artem')
        if kind == 'start':
            if start is not None:
                raise ValueError(f'{key}: duplicate start')
            start = event
        elif kind == 'intervention':
            actions.append((at, ref))
        else:
            if acceptance is not None:
                raise ValueError(f'{key}: duplicate ACCEPTED')
            if not re.fullmatch(r'[0-9a-f]{64}', _text(event['artifact_sha256'], f'{key} artifact_sha256')):
                raise ValueError(f'{key} artifact_sha256: expected lowercase sha256')
            _text(event['coverage_ref'], f'{key} coverage_ref')
            acceptance = event
    if start is None:
        raise ValueError(f'{key}: missing start')
    end = acceptance['at'] if acceptance else None
    if end is not None and end <= start['at']:
        raise ValueError(f'{key}: ACCEPTED must be after start')
    for at, ref in actions:
        if at < start['at'] or (end is not None and at >= end):
            raise ValueError(f'{key}: intervention {ref} outside work interval')
    if acceptance is None:
        return key, None, 0
    seconds = end - start['at']
    result = dict(object_id=key, wall_minutes=seconds / 60, interventions=len(actions) + 1,
                  started_at=start['at'], start_ref=start['ref'], accepted_at=end,
                  intervention_refs=[ref for _, ref in sorted(actions)] + [acceptance['ref']],
                  acceptance_ref=acceptance['ref'], artifact_sha256=acceptance['artifact_sha256'],
                  coverage_ref=acceptance['coverage_ref'])
    return key, result, seconds


def costs(data):
    """Measure wall clock and explicit Artem actions for a frozen object cohort."""
    as_of = _snapshot(data, 'aie-acceptance-events/1', 'objects')
    accepted, excluded, seen, wall_seconds = [], [], set(), 0
    for row in _list(data['objects'], 'objects'):
        key, result, seconds = _object_cost(row, as_of)
        if key in seen:
            raise ValueError(f'duplicate object: {key}')
        seen.add(key)
        if result is None:
            excluded.append(dict(object_id=key, reason='no_explicit_acceptance'))
        else:
            accepted.append(result)
            wall_seconds += seconds
    n = len(accepted)
    interventions = sum(row['interventions'] for row in accepted)
    totals = dict(accepted_objects=n, wall_minutes=wall_seconds / 60, interventions=interventions,
                  wall_minutes_per_accepted_object=wall_seconds / (60 * n) if n else None,
                  interventions_per_accepted_object=interventions / n if n else None)
    return dict(schema='aie-acceptance-cost/1', as_of=as_of, totals=totals,
                status='measured' if n else 'no_accepted_objects',
                accepted=sorted(accepted, key=lambda row: row['object_id']),
                excluded=sorted(excluded, key=lambda row: row['object_id']))


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate key: {key}')
        result[key] = value
    return result


def _constant(value):
    raise ValueError(f'nonfinite JSON value: {value}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = {'decisions': decisions, 'costs': costs}
    parser.add_argument('command', choices=commands)
    parser.add_argument('snapshot', type=Path, help='immutable UTF-8 JSON snapshot')
    args = parser.parse_args(argv)
    try:
        raw = args.snapshot.read_bytes()
        record = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs, parse_constant=_constant)
        report = commands[args.command](record)
        if args.snapshot.read_bytes() != raw:
            raise ValueError('input changed during measurement')
        report['input_sha256'] = hashlib.sha256(raw).hexdigest()
        print(json.dumps(report, allow_nan=False, sort_keys=True))
    except json.JSONDecodeError as exc:
        print(f'aie observations: invalid JSON: {exc}', file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f'aie observations: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
