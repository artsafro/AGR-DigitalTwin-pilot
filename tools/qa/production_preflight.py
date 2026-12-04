"""new-case: read-only production admission and checkpoint selection (#2270).

Compares explicit evidence; neither interprets source drawings nor launches workers.
Human approval, source authority and real verifier output remain upstream inputs.
"""
import argparse
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import stat


SHA256 = re.compile(r'[0-9a-f]{64}')
ID = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*')


def fields(value, keys, label):
    if not isinstance(value, dict) or value.keys() != set(keys.split()):
        raise ValueError(f'{label}: expected exactly {keys}')
    return value


def mapping(value, label):
    if not isinstance(value, dict) or not value:
        raise ValueError(f'{label}: expected a nonempty object')
    for key in value:
        identifier(key, label)
    distinct(list(value), label)
    return value


def rows(value, label):
    if not isinstance(value, list) or not value:
        raise ValueError(f'{label}: expected a nonempty list')
    return value


def text(value, label):
    if not isinstance(value, str) or not value or value != value.strip() or not value.isprintable():
        raise ValueError(f'{label}: expected nonempty printable text without outer whitespace')
    return value


def identifier(value, label):
    if not ID.fullmatch(text(value, label)):
        raise ValueError(f'{label}: invalid ID {value!r}')
    return value


def distinct(values, label):
    if len({v.casefold() for v in values}) != len(values):
        raise ValueError(f'{label}: duplicate identifier')


def exact_keys(expected, actual, label):
    missing, unknown = sorted(expected.keys() - actual.keys()), sorted(actual.keys() - expected.keys())
    if missing or unknown:
        raise ValueError(f'{label}: missing {missing}; unknown {unknown}')


def digest(value, label):
    if not isinstance(value, str) or not SHA256.fullmatch(value):
        raise ValueError(f'{label}: expected lowercase SHA-256')
    return value


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f'duplicate JSON key {key!r}')
        value[key] = item
    return value


def bad_number(name):
    raise ValueError(f'unsupported number {name}')


def file_sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class Snapshot:
    """Pin names and consumed bytes until a single read-only decision is emitted."""

    def __init__(self, plan):
        self.root = plan.absolute().parent.resolve(strict=True)
        self.paths = {}
        self.identities = set()
        self.digests = {}
        self.plan = self.add(plan.name)
        self.data = self.document(self.plan)
        self.plan_sha = self.digests[self.plan]

    def locate(self, name):
        name = text(name, 'path')
        if any(not part or part in ('.', '..') or part.endswith(('.', ' ')) or
               re.search(r'[\\:*?"<>|]', part) for part in name.split('/')):
            raise ValueError(f'{name}: expected an unambiguous relative path')
        path = (self.root / name).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError(f'{name}: path escapes the evidence directory')
        try:
            st = path.stat()
        except FileNotFoundError:
            return path, None
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f'{name}: not a regular file')
        return path, (st.st_dev, st.st_ino)

    def add(self, name):
        path, identity = self.locate(name)
        # Path comparison also handles case aliases on Windows, absent files included.
        if path in self.paths or (identity is not None and identity in self.identities):
            raise ValueError(f'{name}: input path alias or duplicate')
        self.paths[path] = (name, identity)
        if identity is not None:
            self.identities.add(identity)
        return path

    def present(self, path):
        return self.paths[path][1] is not None

    def document(self, path):
        raw = path.read_bytes()
        self.digests[path] = hashlib.sha256(raw).hexdigest()
        try:
            return json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object,
                              parse_float=Decimal, parse_constant=bad_number)
        except ValueError as exc:
            raise ValueError(f'{self.paths[path][0]}: {exc}') from exc

    def verify(self, path, expected):
        name = self.paths[path][0]
        if not self.present(path) or file_sha(path) != digest(expected, name):
            raise ValueError(f'{name}: missing file or SHA-256 mismatch')
        if path.stat().st_size == 0:
            raise ValueError(f'{name}: empty evidence file')
        self.digests[path] = expected

    def pins(self, value, label):
        for row in rows(value, label):
            fields(row, 'path sha256', label)
            self.verify(self.add(row['path']), row['sha256'])

    def finish(self):
        for path, (name, identity) in self.paths.items():
            if self.locate(name) != (path, identity) or (
                    path in self.digests and file_sha(path) != self.digests[path]):
                raise ValueError(f'{name}: evidence changed during preflight')


def number(value, label):
    if type(value) not in (int, float, Decimal):
        raise ValueError(f'{label}: expected a finite number in metres')
    approx = float(value)
    if not math.isfinite(approx) or (not approx and value):
        raise ValueError(f'{label}: nonfinite or unrepresentable number')
    # Compare exactly as written in the evidence, including an exact decimal limit.
    return Fraction(str(value)) if value else Fraction(0)


def coordinates(data, axes, label):
    result = {}
    for key, value in mapping(data, label).items():
        if axes == 1:
            value = [value]
        if not isinstance(value, list) or len(value) != axes:
            raise ValueError(f'{label}.{key}: expected {axes} coordinate(s)')
        result[key] = tuple(number(v, f'{label}.{key}') for v in value)
    if axes == 2:
        ax, ay = next(iter(result.values()))
        dx, dy = next(((x - ax, y - ay) for x, y in result.values() if (x, y) != (ax, ay)), (0, 0))
        if not any(dx * (y - ay) != dy * (x - ax) for x, y in result.values()):
            raise ValueError(f'{label}: need at least three noncollinear landmarks')
    return result


def measure_deltas(reference, observed, axes, limit_m):
    label = 'xy_m' if axes == 2 else 'levels_m'
    expected = coordinates(reference, axes, label)
    actual = coordinates(observed, axes, label)
    exact_keys(expected, actual, label)
    tolerance = number(limit_m, 'limit_m')
    if tolerance <= 0:
        raise ValueError(f'{label}: limit must be positive')
    return [f'{key}.{axis}' for key, ref in expected.items()
            for axis, (left, right) in zip('xy' if axes == 2 else 'z', zip(ref, actual[key]))
            if abs(right - left) >= tolerance]


def first_detail(snapshot):
    plan = fields(snapshot.data, 'schema xy_limit_m z_limit_m reference observed', 'first detail')
    sides = ('reference', 'observed')
    ref, obs = (fields(plan[k], 'piece frame datum xy_m levels_m finishes files', k) for k in sides)
    for name, facts in zip(sides, (ref, obs)):
        for key in ('piece', 'frame', 'datum'):
            text(facts[key], f'{name}.{key}')
        for key, value in mapping(facts['finishes'], 'finishes').items():
            text(value, f'{name}.finishes.{key}')
        snapshot.pins(facts['files'], f'{name}.files')
    if len(obs['files']) != 1:
        raise ValueError('observed.files: expected exactly one saved pilot artifact')
    if ref['piece'] != obs['piece']:
        raise ValueError('observed piece differs from reference piece')
    frame = measure_deltas(ref['xy_m'], obs['xy_m'], 2, plan['xy_limit_m'])
    elevation = measure_deltas(ref['levels_m'], obs['levels_m'], 1, plan['z_limit_m'])
    if ref['frame'] != obs['frame']:
        frame.append('frame ID')
    if ref['datum'] != obs['datum']:
        elevation.append('datum ID')
    exact_keys(ref['finishes'], obs['finishes'], 'finishes')
    finishes = [k for k, v in ref['finishes'].items() if obs['finishes'][k] != v]
    findings = dict(frame=frame, elevation=elevation, finishes=finishes)
    return (not any(findings.values()), dict(piece=ref['piece'], findings=findings,
            checks={k: 'fail' if v else 'pass' for k, v in findings.items()}))


def fan_out(snapshot):
    plan = fields(snapshot.data, 'schema decisions briefs', 'fan-out')
    decisions = mapping(plan['decisions'], 'decisions')
    for key, decision in decisions.items():
        fields(decision, 'value ref status', key)
        if decision['status'] != 'resolved':
            raise ValueError(f'{key}: shared decision is not resolved')
        text(decision['value'], f'{key}.value')
        text(decision['ref'], f'{key}.ref')
    workers, conflicts = [], []
    for row in rows(plan['briefs'], 'briefs'):
        fields(row, 'worker claims', 'brief')
        worker = identifier(row['worker'], 'worker')
        workers.append(worker)
        claims = mapping(row['claims'], f'{worker}.claims')
        exact_keys(decisions, claims, f'{worker}.claims')
        for key, value in claims.items():
            expected = decisions[key]
            if text(value, f'{worker}.{key}') != expected['value']:
                conflicts.append(dict(key=key, worker=worker, claimed=value, expected=expected))
    distinct(workers, 'briefs')
    return not conflicts, dict(admitted=[] if conflicts else workers, conflicts=conflicts)


def resume(snapshot):
    plan = fields(snapshot.data, 'schema run_id inputs stages', 'resume plan')
    run = identifier(plan['run_id'], 'run_id')
    snapshot.pins(plan['inputs'], 'inputs')
    stages = []
    for row in rows(plan['stages'], 'stages'):
        fields(row, 'id artifact receipt checks', 'stage')
        name = identifier(row['id'], 'stage id')
        checks = [identifier(v, f'{name}.checks') for v in rows(row['checks'], f'{name}.checks')]
        distinct(checks, f'{name}.checks')
        stages.append((name, snapshot.add(row['artifact']), snapshot.add(row['receipt']), set(checks)))
    distinct([name for name, *_ in stages], 'stages')

    previous, checkpoint, next_stage = None, None, None
    for name, artifact, path, required in stages:
        if not snapshot.present(path):
            next_stage = next_stage or name
            continue
        if next_stage:
            raise ValueError(f'{name}: receipt out of order after missing {next_stage} receipt')
        receipt = fields(snapshot.document(path), 'stage plan_sha256 previous_receipt_sha256 artifact_sha256 '
                         'status checks', name)
        if receipt['stage'] != name or receipt['plan_sha256'] != snapshot.plan_sha:
            raise ValueError(f'{name}: wrong stage or stale plan/inputs receipt')
        if receipt['previous_receipt_sha256'] != previous:
            raise ValueError(f'{name}: stale previous receipt')
        checks = mapping(receipt['checks'], f'{name}.checks')
        exact_keys(dict.fromkeys(required), checks, f'{name}.checks')
        if receipt['status'] != 'pass' or any(status != 'pass' for status in checks.values()):
            raise ValueError(f'{name}: receipt contains failing or unmeasured checks')
        snapshot.verify(artifact, receipt['artifact_sha256'])
        previous = snapshot.digests[path]
        checkpoint = dict(stage=name, artifact=snapshot.paths[artifact][0],
                          artifact_sha256=receipt['artifact_sha256'], receipt=snapshot.paths[path][0],
                          receipt_sha256=previous)
    return True, dict(run_id=run, checkpoint=checkpoint, next_stage=next_stage)


COMMANDS = {'first-detail': ('first-detail/1', first_detail), 'fan-out': ('fan-out/1', fan_out),
            'resume': ('verified-resume/1', resume)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=COMMANDS)
    parser.add_argument('plan', type=Path)
    args = parser.parse_args(argv)
    schema, verify = COMMANDS[args.command]
    try:
        snapshot = Snapshot(args.plan)
        if not isinstance(snapshot.data, dict) or snapshot.data.get('schema') != schema:
            raise ValueError(f'expected schema {schema}')
        passed, result = verify(snapshot)
        snapshot.finish()
    except (OSError, ValueError, RuntimeError, ArithmeticError) as exc:
        print(json.dumps({'status': 'hold', 'error': str(exc)}))
        return 2
    print(json.dumps({'status': 'pass' if passed else 'hold', 'plan_sha256': snapshot.plan_sha, **result}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
