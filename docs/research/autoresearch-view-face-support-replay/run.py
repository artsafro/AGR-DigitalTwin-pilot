"""Read-only #170 replay of finish-score support on sealed ELV evidence."""

import argparse
import hashlib
import importlib.metadata
import json
import statistics
import subprocess
import types
from pathlib import Path
from time import monotonic

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PREFIX = 'docs/research/autoresearch-view-face-'
R169 = '92155ba32505b71a2616f816da1d1e84e9754688'
MANIFEST = 'e82a82807a4f45ac9aa75c9e5f2dc7940b73ace7cf5000dab809834187f3bc02'
STATES = ('clean', 'blank', 'mirror')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def member(root, manifest, name):
    path = root / name
    if name not in manifest or not path.is_file() or sha(path.read_bytes()) != manifest[name]:
        raise ValueError(f'Evidence member missing or changed: {name}')
    return path


def supports(module, view, model, slack):
    """Trace the earliest strict maximum of the exact scorer being evaluated."""
    best, labels = -1.0, 0
    original = module.uncertainty

    def tap(v, m):
        nonlocal best, labels
        value = original(v, m)
        if value > best:
            best, labels = value, int(np.unique(v).size)
        return value

    module.uncertainty = tap
    try:
        actual = module.face_score(view, model, slack)
    finally:
        module.uncertainty = original
    if actual != best:
        raise ValueError('Winning trace disagrees with scorer')
    return float(best), labels


def mirror_witness(old, new):
    return any(old['changed'].values()) and old['f_outcome'] == 'wrong' and new['f_outcome'] == 'abstain'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=REPO)


def load(name, data):
    mod = types.ModuleType(name)
    mod.__file__ = str(HERE / f'{name}.py')
    exec(compile(data, name, 'exec'), mod.__dict__)
    return mod


def setup(pdf_override):
    prior = load('support169', git('show', f'{R169}:{PREFIX}support/run.py'))
    fusion = load('fusion168', prior.pin('168/run.py'))
    source = fusion.pin('149/score.py')
    variant = prior.variant_source(source)
    d, dp = load('score149', source), load('score169', variant)
    fill = load('fill149', fusion.pin('149/run.py').replace(b'import score as S  # noqa: E402', b''))
    fill.S = d
    elv = load('elv167', fusion.pin('167/run.py'))
    draw = load('draw145', elv.blob('145/run.py'))
    fx = json.loads(elv.blob('145/fixture.json'))
    pdf = Path(pdf_override or fx['inputs']['pdf']['path']).resolve()
    expected = fx['inputs']['pdf']['sha256']
    member(pdf.parent, {pdf.name: expected}, pdf.name)
    fx['inputs']['pdf']['path'] = str(pdf)
    inputs = dict(pdf_sha256=expected, original_sha256=sha(source), candidate_sha256=sha(variant),
                  revisions=[prior.R168, R169], upstream=fusion.PINS | prior.PINS,
                  extraction={key: elv.BLOBS[key][2] for key in ('145/run.py', '145/fixture.json')})
    return fusion, d, dp, fill, (None,) * 5 + (draw, fx), pdf, inputs


def compare(fusion, base, ctx, fill, module, directory):
    log = []

    def score(view, model, slack):
        value, labels = supports(module, view, model, slack)
        log.append((round(value, 9), labels))
        return value

    shim = types.SimpleNamespace(face_score=score, decide=module.decide)
    body = fusion.compare(directory, base, ctx, fill, shim)
    scores = [(row['name'], state, wall, value) for row in body['rows'] for state in STATES
              for wall, value in row[state]['scores'].items()]
    trace = {}
    for (name, state, wall, expected), (value, labels) in zip(scores, log, strict=True):
        if expected != value:
            raise ValueError(f'Score alignment drift: {name} {state} {wall}')
        trace[name, state, wall] = labels
    return body, trace


def pair(root, manifest, i, setup_result):
    fusion, d, dp, fill, ctx, _, _ = setup_result
    files = {name: member(root, manifest, f'pair-{i}/{name}')
             for name in ('body.json', 'walls.json', 'wall_types.npz')}
    frozen = json.loads(files['body.json'].read_bytes())
    base = {'walls': json.loads(files['walls.json'].read_bytes())['walls'], 'rows': [
        {'view': row['name'], 'gt_az': ctx[6]['views'][row['name']]['gt_az'], 'states': {
            state: {'changed_cells': row[state]['changed']['glass'], 'answers': {'C166': row[state]['a']}}
            for state in STATES}} for row in frozen['rows']]}
    old, trace = compare(fusion, base, ctx, fill, d, files['walls.json'].parent)
    if fusion.canonical(old) != files['body.json'].read_bytes():
        raise ValueError('Baseline fusion parity failed')
    new, trace_prime = compare(fusion, base, ctx, fill, dp, files['walls.json'].parent)
    ledger, deltas = [], []
    for a, b in zip(old['rows'], new['rows'], strict=True):
        for state in STATES:
            aa, bb = a[state], b[state]
            name = a['name']
            ledger.append(dict(view=name, kind=a['kind'], state=state, truth=a['truth'], changed=aa['changed'],
                               exercised=(state == 'clean' or any(aa['changed'].values())),
                               f=aa['f'], f_prime=bb['f'], old=aa['f_outcome'], new=bb['f_outcome'],
                               witness=state == 'mirror' and mirror_witness(aa, bb),
                               support=trace.get((name, state, aa['d'])),
                               support_prime=trace_prime.get((name, state, bb['d']))))
            for wall, value in aa['scores'].items():
                if value != bb['scores'][wall]:
                    key = (name, state, wall)
                    deltas.append(dict(view=name, state=state, wall=wall, score=value,
                                       score_prime=bb['scores'][wall], labels=trace[key], labels_prime=trace_prime[key]))
    return dict(ledger=ledger, deltas=deltas, baseline_sha256=sha(fusion.canonical(old)),
                score_pairs=len(trace), candidate_sha256=sha(fusion.canonical(new)))


def grade(data):
    rows = data['ledger']
    clean = [r for r in rows if r['state'] == 'clean']
    mirror = [r for r in rows if r['state'] == 'mirror' and r['exercised']]
    blanks = [r for r in rows if r['state'] == 'blank']
    by_key = {(r['view'], r['state']): r for r in rows}
    ctl = by_key['p19 6-1', 'clean']
    witness = by_key['p20 frag 9-10', 'mirror']
    wrong = by_key['p24 frag 8-9', 'mirror']
    counts = {state: {group: {arm: {result: sum(r['state'] == state and r['exercised'] and
                                               (r['kind'] == 'full') == (group == 'full') and r[arm] == result
                                               for r in rows) for result in ('correct', 'wrong', 'abstain')}
                             for arm in ('old', 'new')} for group in ('full', 'fragments')} for state in STATES}
    checks = dict(clean=len(clean) == 10 and all(r['f'] == r['f_prime'] and r['new'] != 'wrong' for r in clean),
                  coverage=(counts['clean']['full']['new'] == dict(correct=3, wrong=0, abstain=4) and
                            counts['clean']['fragments']['new'] == dict(correct=1, wrong=0, abstain=2)),
                  control=ctl['f'] == ctl['f_prime'] == 'W16' and ctl['support'] == 1 and
                  (ctl['support_prime'] or 0) >= 2 and by_key['p18 I-A', 'clean']['f_prime'] == 'W08',
                  witness=witness['f'] == 'W12' and witness['witness'] and witness['support'] == 1,
                  mirror=(sum(r['old'] == 'wrong' for r in mirror), sum(r['new'] == 'wrong' for r in mirror)) == (2, 1)
                  and wrong['exercised'] and wrong['new'] == 'wrong' and (wrong['support_prime'] or 0) >= 2,
                  blanks=len(blanks) == 10 and all(r['old'] == r['new'] == 'abstain' for r in blanks),
                  changes=bool(data['deltas']) and all(d['labels'] < 2 for d in data['deltas']))
    return counts, checks


def main(root, out, pdf_override):
    raw = (root / 'SHA256SUMS.txt').read_bytes()
    if sha(raw) != MANIFEST:
        raise ValueError('Evidence manifest changed')
    manifest = {name: digest for digest, name in (line.split('  ', 1) for line in raw.decode().splitlines())}
    ref = git('rev-parse', 'HEAD').decode().strip()
    runner = sha(Path(__file__).read_bytes())
    if runner != sha(git('show', f'{ref}:{Path(__file__).resolve().relative_to(REPO).as_posix()}')):
        raise ValueError('Runner differs from committed bytes')
    result = setup(pdf_override)
    inputs = result[-1] | dict(manifest_sha256=MANIFEST, lock_sha256=sha((REPO / 'uv.lock').read_bytes()),
                              evidence_members={k: v for k, v in manifest.items()
                                                if k.startswith('pair-') and k.rsplit('/', 1)[-1] in
                                                ('body.json', 'walls.json', 'wall_types.npz')})
    out.mkdir(parents=True, exist_ok=False)
    times, digests = [], []
    start = monotonic()
    status, error, payload = 'finished', None, None
    for i in range(1, 4):
        began = monotonic()
        try:
            next_payload = pair(root, manifest, i, result)
            pdf = result[-2]
            member(pdf.parent, {pdf.name: inputs['pdf_sha256']}, pdf.name)
        except (ValueError, OSError) as exc:
            status, error = 'invalid_pair', str(exc)
            break
        payload = next_payload
        times.append(monotonic() - began)
        data = result[0].canonical(payload)
        digests.append(sha(data))
        (out / f'pair-{i}.json').write_bytes(data)
        print(f'pair {i}: {times[-1]:.3f}s {digests[-1]}', flush=True)
        if len(set(digests)) != 1:
            status = 'parity_stop'
            break
        if monotonic() - start + 1.25 * times[0] * (3 - i) > 360:
            status = 'budget_stop'
            break
    counts, checks = grade(payload) if payload else ({}, {})
    receipt = dict(status=status, error=error, measured_head=ref, runner_sha256=runner, inputs=inputs,
                   runtime={p: importlib.metadata.version(p) for p in ('numpy', 'pymupdf', 'Pillow')},
                   pair_seconds=times, pair_sha256=digests, elapsed_seconds=monotonic() - start,
                   median_seconds=statistics.median(times) if len(times) == 3 else None,
                   spread_seconds=max(times) - min(times) if len(times) == 3 else None,
                   hypothesis=('confirmed' if all(checks.values()) else 'refuted') if status == 'finished' else 'inconclusive',
                   counts=counts, checks=checks, payload=payload)
    (out / 'receipt.json').write_bytes(json.dumps(receipt, indent=2, ensure_ascii=False).encode('utf-8') + b'\n')
    print(status, receipt['hypothesis'], checks, error)
    return 0 if status == 'finished' else 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--pdf', type=Path, help='Byte-identical copy of the pinned ELV PDF')
    args = parser.parse_args()
    raise SystemExit(main(args.evidence.resolve(), args.output.resolve(), args.pdf))
