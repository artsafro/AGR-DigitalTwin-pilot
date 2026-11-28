"""#171 OBSERVE: candidate set shown to the user when the ELV wall stack abstains (ask-set)."""

import argparse
import hashlib
import json
import statistics
import subprocess
import types
from pathlib import Path
from time import monotonic

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
R170 = '799f5c0c966bf8bf0614d6491d99a9241d87b816'
R170_RUN = 'docs/research/autoresearch-view-face-support-replay/run.py'
R170_RECEIPT = 'docs/research/autoresearch-view-face-support-replay/receipt.json'
DELTA, FLOOR, K = 0.10, 0.30, 3  # #140 decide constants, frozen; K = diagnostic arm B
BUDGET_S = 360


def sha(data):
    return hashlib.sha256(data).hexdigest()


def ask_set(scores, glass, delta=DELTA, floor=FLOOR):
    """Arm A: walls >= floor and within delta of the best finish score, plus a conflicting glass answer."""
    best = max(scores.values(), default=-1.0)
    walls = [w for w, v in scores.items() if v >= floor and v >= best - delta - 1e-12]
    if glass is not None and glass not in walls:
        walls.append(glass)
    return sorted(walls, key=lambda w: (-scores.get(w, -1.0), w))


def top_k(scores, k=K):
    """Arm B (diagnostic): the k best finish scores, no thresholds."""
    return sorted(scores, key=lambda w: (-scores[w], w))[:k]


def grade_set(walls, sides, truth):
    return dict(size=len(walls), sides=len({sides[w] for w in walls}), hit=any(sides[w] == truth for w in walls))


def git(*args):
    return subprocess.check_output(['git', *args], cwd=REPO)


def load_r170():
    mod = types.ModuleType('support170')
    mod.__file__ = str(REPO / R170_RUN)
    exec(compile(git('show', f'{R170}:{R170_RUN}'), 'support170', 'exec'), mod.__dict__)
    return mod


def pair(r170, root, manifest, i, setup_result):
    fusion, _d, dp, fill, ctx, _, _ = setup_result
    files = {name: r170.member(root, manifest, f'pair-{i}/{name}')
             for name in ('body.json', 'walls.json', 'wall_types.npz')}
    frozen = json.loads(files['body.json'].read_bytes())
    walls = json.loads(files['walls.json'].read_bytes())['walls']
    sides = {row['id']: row['az'] for row in walls}
    base = {'walls': walls, 'rows': [
        {'view': row['name'], 'gt_az': ctx[6]['views'][row['name']]['gt_az'], 'states': {
            state: {'changed_cells': row[state]['changed']['glass'], 'answers': {'C166': row[state]['a']}}
            for state in r170.STATES}} for row in frozen['rows']]}
    body, trace = r170.compare(fusion, base, ctx, fill, dp, files['walls.json'].parent)
    rows = []
    for row in body['rows']:
        for state in r170.STATES:
            cell = row[state]
            entry = dict(view=row['name'], kind=row['kind'], state=state, truth=row['truth'], f=cell['f'],
                         outcome=cell['f_outcome'], route=cell['route'], glass=cell['a'],
                         exercised=state == 'clean' or any(cell['changed'].values()))
            if cell['f'] is None:
                a, b = ask_set(cell['scores'], cell['a']), top_k(cell['scores'])
                entry |= dict(best=max(cell['scores'].values()), ask=a, ask_grade=grade_set(a, sides, row['truth']),
                              ask_scores=[cell['scores'][w] if w in cell['scores'] else None for w in a],
                              top3=b, top3_grade=grade_set(b, sides, row['truth']),
                              support=[trace.get((row['name'], state, w)) for w in a])
            rows.append(entry)
    return dict(rows=rows, candidate_sha256=sha(fusion.canonical(body)))


def grade(rows, reference):
    ref = {(r['view'], r['state']): r for r in reference['payload']['ledger']}
    parity = all(ref[r['view'], r['state']]['f_prime'] == r['f'] and ref[r['view'], r['state']]['new'] == r['outcome']
                 for r in rows) and len(rows) == len(ref)
    clean = [r for r in rows if r['state'] == 'clean' and r['f'] is None]
    blank = [r for r in rows if r['state'] == 'blank']
    mirror = [r for r in rows if r['state'] == 'mirror' and r['exercised'] and r['f'] is None]
    sizes = [r['ask_grade']['size'] for r in clean]

    def summary(group, arm):
        return dict(n=len(group), hit=sum(r[f'{arm}_grade']['hit'] for r in group),
                    sizes=[r[f'{arm}_grade']['size'] for r in group], sides=[r[f'{arm}_grade']['sides'] for r in group])

    counts = {f'{state}_{arm}': summary(group, arm) for state, group in (('clean', clean), ('mirror', mirror))
              for arm in ('ask', 'top3')}
    counts['blank_ask'] = summary([r for r in blank if r['f'] is None], 'ask')
    checks = dict(parity=parity,
                  witness=len(clean) == 6 and any(r['ask_grade']['size'] > 1 for r in clean),
                  recall=len(clean) == 6 and sum(r['ask_grade']['hit'] for r in clean) >= 5,
                  size=bool(sizes) and statistics.median(sizes) <= 3,
                  blanks=len(blank) == 10 and all(r['f'] is None and r['ask'] == [] for r in blank))
    return counts, checks


def main(root, out, pdf_override):
    r170 = load_r170()
    raw = (root / 'SHA256SUMS.txt').read_bytes()
    if sha(raw) != r170.MANIFEST:
        raise ValueError('Evidence manifest changed')
    manifest = {name: digest for digest, name in (line.split('  ', 1) for line in raw.decode().splitlines())}
    ref = git('rev-parse', 'HEAD').decode().strip()
    runner = sha(Path(__file__).read_bytes())
    if runner != sha(git('show', f'{ref}:{Path(__file__).resolve().relative_to(REPO).as_posix()}')):
        raise ValueError('Runner differs from committed bytes')
    reference = json.loads(git('show', f'{R170}:{R170_RECEIPT}'))
    result = r170.setup(pdf_override)
    inputs = result[-1] | dict(manifest_sha256=r170.MANIFEST, r170=R170, r170_runner_sha256=sha(git('show', f'{R170}:{R170_RUN}')),
                              r170_receipt_sha256=sha(git('show', f'{R170}:{R170_RECEIPT}')),
                              lock_sha256=sha((REPO / 'uv.lock').read_bytes()))
    out.mkdir(parents=True, exist_ok=False)
    times, digests, payload, status, error = [], [], None, 'finished', None
    start = monotonic()
    for i in range(1, 4):
        began = monotonic()
        try:
            payload = pair(r170, root, manifest, i, result)
        except (ValueError, OSError) as exc:
            status, error = 'invalid_pair', str(exc)
            break
        times.append(monotonic() - began)
        data = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
        digests.append(sha(data))
        (out / f'pair-{i}.json').write_bytes(data)
        print(f'pair {i}: {times[-1]:.3f}s {digests[-1]}', flush=True)
        if len(set(digests)) != 1:
            status = 'parity_stop'
            break
        if i < 3 and monotonic() - start + 1.25 * times[0] * (3 - i) > BUDGET_S:
            status = 'budget_stop'
            break
    counts, checks = grade(payload['rows'], reference) if payload else ({}, {})
    receipt = dict(status=status, error=error, measured_head=ref, runner_sha256=runner, inputs=inputs,
                   constants=dict(delta=DELTA, floor=FLOOR, k=K), pair_seconds=times, pair_sha256=digests,
                   elapsed_seconds=monotonic() - start,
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
