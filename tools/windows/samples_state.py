"""new-case: verify and resume a pending `agr-window-samples/1` version (no second store).

The published version directories and their `decision.json` receipts are the job state. A
revision names its parent version and the parent's receipt hash, so the chain back to the first
proposal is checked byte for byte. Model-bound inputs (accepted body, wall acceptance, source,
openings, catalogue assets) and sample artifacts fail closed with itemized evidence. Repository
scenario files (`library/windows/*.json`) are resolved in the CURRENT checkout: a moved or updated
HEAD is reported as `scenario_drift`, never as a model change and never as an approval.
"""
from __future__ import annotations

import json
from hashlib import file_digest, sha256
from math import isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCENARIO = frozenset({'standard.json', 'window_types.json', 'confirmations.json', 'catalogue.json'})
ACCEPTANCE = 'window-task.json'


class ResumeRefused(ValueError):
    """Fail closed; `evidence` lists every checked path with expected and actual SHA-256."""

    def __init__(self, what, evidence):
        self.evidence = evidence
        super().__init__(f'{what}; fail closed: ' + json.dumps(evidence, ensure_ascii=False))


def scenario_file(path):
    """Repo-relative name of a scenario file pinned by `create`, else None."""
    parts = Path(path).parts
    if len(parts) >= 3 and parts[-3:-1] == ('library', 'windows') and parts[-1] in SCENARIO:
        return f'library/windows/{parts[-1]}'
    return None


FORMAT = 'agr-window-samples/1'


def sha(path):
    with Path(path).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def number(value, key):
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError(f'invalid {key}: {value!r}')
    return value


def read_bound(path):
    from tools.windows.generate import unique_object
    data=Path(path).read_bytes()
    payload=json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique_object,
                       parse_constant=lambda token: number(token, 'JSON numeric constant'))
    return payload,sha256(data).hexdigest()


def _actual(path):
    p = Path(path)
    return sha(p) if p.is_file() else 'missing'


def _record(version):
    path = Path(version)/'decision.json'
    if not path.is_file():
        raise ResumeRefused('no pending version receipt', [dict(path=str(path), expected='decision.json',
                                                                actual='missing')])
    record, digest = read_bound(path)
    if record.get('schema') != FORMAT or record.get('stage') != 'window-samples':
        raise ResumeRefused('not a window-samples receipt', [dict(path=str(path), expected=FORMAT,
                                                                  actual=str(record.get('schema')))])
    return record, digest


def state(version, *, expect_sha256=None):
    """Return the verified binding of `version`; raise ResumeRefused with all mismatches."""
    version = Path(version).absolute()
    record, digest = _record(version)
    bad, drift, chain = [], [], []
    if expect_sha256 is not None and digest != expect_sha256:
        bad.append(dict(path=str(version/'decision.json'), expected=expect_sha256, actual=digest))
    for path, expected in record['inputs'].items():
        name = scenario_file(path)
        if name:
            actual = _actual(ROOT/name)
            if actual != expected:
                drift.append(dict(file=name, pinned=path, expected=expected, actual=actual))
        elif (actual := _actual(path)) != expected:
            bad.append(dict(path=path, expected=expected, actual=actual))
    current, current_digest = version, digest
    while True:
        rec, _ = _record(current) if current != version else (record, digest)
        for name, expected in rec['artifacts'].items():
            if Path(name).name != name:
                bad.append(dict(path=str(current/name), expected=expected, actual='invalid artifact path'))
            elif (actual := _actual(current/name)) != expected:
                bad.append(dict(path=str(current/name), expected=expected, actual=actual))
        chain.append(dict(version=str(current), decision_sha256=current_digest, artifacts=rec['artifacts']))
        revision = rec.get('revision')
        if not revision:
            break
        if 'parent' not in revision:  # receipts before the resume contract carry no parent path
            bad.append(dict(path=str(current/'decision.json'), expected='revision.parent',
                            actual='missing'))
            break
        parent = Path(revision['parent'])
        actual = _actual(parent/'decision.json')
        if actual != revision['parent_sha256']:
            bad.append(dict(path=str(parent/'decision.json'), expected=revision['parent_sha256'],
                            actual=actual))
            break
        current, current_digest = parent, actual
        if len(chain) > 64:
            raise ResumeRefused('revision chain too long or cyclic', bad)
    if bad:
        raise ResumeRefused(f'pending window-samples version {version} changed', bad)
    acceptance = [h for p, h in record['inputs'].items() if Path(p).name == ACCEPTANCE]
    revision = record.get('revision')
    pending = None if not revision else dict(sample=revision['sample'], remark=revision['remark'],
                                            status=revision['result']['status'],
                                            parent_sha256=revision['parent_sha256'])
    return dict(job=record['job'], version=str(version), decision_sha256=digest, status=record['status'],
                decision=record['decision'], body=record['body'],
                body_sha256=record['inputs'].get(record['body']), source=record['source'],
                acceptance_sha256=acceptance[0] if len(acceptance) == 1 else None,
                pending_revision=pending,
                samples={s['id']: {n: h for n, h in record['artifacts'].items() if n.startswith(s['id']+'-')}
                         for s in record['samples']},
                chain=chain, scenario_drift=drift)


def pending_versions(folder, job):
    """Pending receipts of `job` among the sibling versions in `folder` (the job's version store)."""
    found = {}
    folder = Path(folder)
    if not folder.is_dir():
        return found
    for receipt in sorted(folder.glob('*/decision.json')):
        try:
            record, digest = read_bound(receipt)
        except (ValueError, OSError):
            continue  # not a receipt of this owner; partial staging dirs have no decision.json
        if (isinstance(record, dict) and record.get('schema') == FORMAT and record.get('job') == str(job)
                and record.get('status') == 'awaiting_decision' and record.get('decision') is None):
            found[receipt.parent.absolute()] = (record, digest)
    return found


def pending_head(folder, job):
    """The one pending version of `job` that no other pending revision continues, or None."""
    found = pending_versions(folder, job)
    parents = {r['revision']['parent_sha256'] for r, _ in found.values() if r.get('revision')}
    parents |= {r['supersedes'] for r, _ in found.values() if r.get('supersedes')}
    heads = [v for v, (_, digest) in found.items() if digest not in parents]
    if len(heads) > 1:
        raise ResumeRefused(f'ambiguous pending window-samples heads for job {job}; operator decision required',
                            [dict(path=str(v/'decision.json'), expected='single head',
                                  actual=found[v][1]) for v in heads])
    return (heads[0], *found[heads[0]]) if heads else None


def main(argv):
    import argparse
    p = argparse.ArgumentParser(prog='agr window-samples state',
                                description='Verify a pending version and print its binding (read-only).')
    p.add_argument('version')
    p.add_argument('--expect-sha256')
    args = p.parse_args(argv)
    try:
        print(json.dumps(state(args.version, expect_sha256=args.expect_sha256), ensure_ascii=True))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f'ERROR: {exc}', file=__import__('sys').stderr)
        return 2
