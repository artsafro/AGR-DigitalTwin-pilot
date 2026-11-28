"""Observe side rank on fresh #171 replays without changing fused decisions."""

import argparse
import hashlib
import json
import math
import statistics
import subprocess
import types
from pathlib import Path
from time import monotonic

HERE = Path(__file__).resolve()
REPO = HERE.parents[3]
PUBLISHED = '0722e6af7c0ebc077fc0d7f47a2fb4a9dddb0f7d'
MEASURED = 'ce0825cfa6bbcf1e3d73f99e1f2659c0f0531c70'
R171 = 'docs/research/autoresearch-view-face-askset/'
TIE = 1e-12
BUDGET = 360


def side_rank(scores, sides, truth):
    by_side = {}
    for wall, score in scores.items():
        if math.isfinite(score) and score > 0:
            side = sides[wall]
            by_side[side] = max(by_side.get(side, 0), score)
    ordered = sorted(by_side, key=lambda side: (-by_side[side], side))
    options = ordered[:2]
    if len(ordered) > 2 and by_side[ordered[1]] - by_side[ordered[2]] <= TIE:
        options = []
    rank = None
    if truth in by_side:
        score = by_side[truth]
        rank = [1 + sum(v - score > TIE for v in by_side.values()),
                sum(score - v <= TIE for v in by_side.values())]
    return dict(scores=by_side, options=options, rank=rank)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=REPO)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def run_pair(r171, r170, setup, root, manifest, i):
    evidence = {}

    def compare(*args):
        body, trace = r170.compare(*args)
        sides = {wall['id']: wall['az'] for wall in args[1]['walls']}
        for row in body['rows']:
            for state in r170.STATES:
                cell = row[state]
                scores = cell['scores']
                rank = side_rank(scores, sides, row['truth'])
                reverse = dict(reversed(list(scores.items())))
                evidence[row['name'], state] = rank | dict(
                    changed=cell['changed'], reversal_changed=sum(a != b for a, b in zip(scores, reverse)),
                    reversal_parity=rank == side_rank(reverse, sides, row['truth']),
                )
        return body, trace

    observer = types.SimpleNamespace(member=r170.member, STATES=r170.STATES, compare=compare)
    base = r171.pair(observer, root, manifest, i, setup)
    rows = []
    for row in base['rows']:
        item = evidence[row['view'], row['state']]
        # Diagnostic ranks are retained on all states; questions only on fused refusals.
        options = item['options'] if row['f'] is None else []
        rows.append({**row, **item, 'options': options, 'side_hit': row['truth'] in options})
    return sha(encode(base)), rows


def grade(rows):
    clean = [row for row in rows if row['state'] == 'clean']
    refused = [row for row in clean if row['f'] is None]
    blank = [row for row in rows if row['state'] == 'blank']
    witness = 'p24 frag 8-9'
    a = sum(row['ask_grade']['hit'] for row in refused)
    b = sum(row['side_hit'] for row in refused)
    counts = dict(clean=len(clean), abstained=len(refused), a_hits=a, b_hits=b,
                  positive_truth=sum(row['rank'] is not None for row in refused),
                  correct=sum(row['outcome'] == 'correct' for row in clean),
                  blank_exercised=sum(any(row['changed'].values()) for row in blank),
                  reversal_exercised=sum(row['reversal_changed'] > 0 for row in rows))
    checks = dict(
        recall=len(refused) == 6 and b >= 5 and b > a,
        size=all(len(row['options']) <= 2 for row in rows),
        positive=any(row['view'] == witness and row['options'] for row in refused),
        collateral=len(clean) == 10 and len(refused) == 6 and counts['correct'] == 4,
        mirror=any(row['view'] == witness and row['state'] == 'mirror' and row['outcome'] == 'wrong'
                   and any(row['changed'].values()) for row in rows),
        blanks=len(blank) == 10 and all(row['f'] is None and not row['options'] for row in blank),
        reversal=all(row['reversal_parity'] for row in rows),
    )
    return counts, checks


def main(root, pdf, out):
    runner_raw = git('show', f'{MEASURED}:{R171}run.py')
    reference_raw = git('show', f'{PUBLISHED}:{R171}receipt.json')
    reference = json.loads(reference_raw)
    head = git('rev-parse', 'HEAD').decode().strip()
    runner_sha = file_sha(HERE)
    if runner_sha != sha(git('show', f'{head}:{HERE.relative_to(REPO).as_posix()}')):
        raise ValueError('Run the committed candidate bytes')
    if sha(runner_raw) != reference['runner_sha256'] or reference['measured_head'] != MEASURED:
        raise ValueError('#171 runner pin mismatch')
    r171 = types.ModuleType('ask171')
    r171.__file__ = str(REPO / R171 / 'run.py')
    exec(compile(runner_raw, r171.__file__, 'exec'), r171.__dict__)
    r170 = r171.load_r170()
    manifest_path = root / 'SHA256SUMS.txt'
    raw = manifest_path.read_bytes()
    if sha(raw) != reference['inputs']['manifest_sha256']:
        raise ValueError('Manifest pin mismatch')
    manifest = dict((name, digest) for digest, name in
                    (line.split('  ', 1) for line in raw.decode().splitlines()))

    def preflight():
        if file_sha(manifest_path) != sha(raw) or file_sha(pdf) != reference['inputs']['pdf_sha256']:
            raise ValueError('Evidence manifest or PDF changed')
        for name, expected in manifest.items():
            path = (root / name).resolve()
            if not path.is_relative_to(root) or file_sha(path) != expected:
                raise ValueError(f'Evidence member mismatch: {name}')

    preflight()
    setup = r170.setup(pdf)
    inputs = setup[-1] | dict(manifest_sha256=sha(raw), r170=r171.R170,
                              r170_runner_sha256=sha(git('show', f'{r171.R170}:{r171.R170_RUN}')),
                              r170_receipt_sha256=sha(git('show', f'{r171.R170}:{r171.R170_RECEIPT}')),
                              lock_sha256=file_sha(REPO / 'uv.lock'))
    if inputs != reference['inputs']:
        raise ValueError('#171 transitive input pins changed')
    out.mkdir(parents=True, exist_ok=False)
    times, hashes, baselines, rows = [], [], [], []
    status = 'finished'
    start = monotonic()
    for i in range(1, 4):
        began = monotonic()
        base_sha, rows = run_pair(r171, r170, setup, root, manifest, i)
        data = encode(rows)
        times.append(monotonic() - began)
        hashes.append(sha(data))
        baselines.append(base_sha)
        (out / f'pair-{i}.json').write_bytes(data)
        print(f'pair {i}: {times[-1]:.3f}s A={base_sha} B={hashes[-1]}', flush=True)
        if base_sha != reference['pair_sha256'][i - 1] or len(rows) != 30 or len(set(hashes)) != 1:
            status = 'parity_stop'
            break
        if i < 3 and monotonic() - start + 1.25 * times[0] * (3 - i) > BUDGET:
            status = 'budget_stop'
            break
    elapsed = monotonic() - start
    preflight()
    counts, checks = grade(rows)
    verdict = ('confirmed' if all(checks.values()) else 'refuted') if status == 'finished' else 'inconclusive'
    receipt = dict(status=status, hypothesis=verdict, measured_head=head, runner_sha256=runner_sha,
                   r171_revision=PUBLISHED, r171_runner_revision=MEASURED, r171_runner_sha256=sha(runner_raw),
                   r171_receipt_sha256=sha(reference_raw), inputs=inputs, manifest_members=len(manifest),
                   budget_seconds=BUDGET, elapsed_seconds=elapsed, pair_seconds=times, pair_sha256=hashes,
                   baseline_sha256=baselines, median_seconds=statistics.median(times) if len(times) == 3 else None,
                   spread_seconds=max(times) - min(times) if len(times) == 3 else None,
                   counts=counts, checks=checks, rows=rows)
    (out / 'receipt.json').write_bytes(json.dumps(receipt, indent=2, sort_keys=True).encode() + b'\n')
    print(status, verdict, counts, checks)
    return 0 if status == 'finished' else 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('evidence', 'pdf', 'output'):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    raise SystemExit(main(args.evidence.resolve(), args.pdf.resolve(), args.output.resolve()))
