"""Replay #175 with a two-half building vote; never assign a new face."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
from statistics import median
import subprocess
from time import monotonic

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
UPPER_REV = '2b6031acb4dcb98760d55c85aeda08fd342898eb'
UPPER_BLOB = '98725482cbf7e89eda2026589fa2b5d00cec5726'


def split(edges):
    midpoint = edges.shape[1] // 2
    left, right = edges[:, :midpoint], edges[:, midpoint:]
    return left, right, [int(np.count_nonzero(right)), int(np.count_nonzero(left))]


def pool(scores):
    by_tower = {}
    for face, score in scores.items():
        tower = face[0]  # #175 IDs are L/R followed by the three-digit azimuth.
        by_tower[tower] = max(by_tower.get(tower, -1.0), score)
    return by_tower


def retain(answer, votes):
    return answer if answer is not None and votes == [answer[0], answer[0]] else None


def preflight(out):
    filename = 'docs/research/autoresearch-view-face-upper/run.py'
    blob = subprocess.check_output(['git', 'show', f'{UPPER_REV}:{filename}'], cwd=ROOT)
    identity = subprocess.check_output(['git', 'hash-object', '--stdin'], cwd=ROOT, input=blob)
    if identity.decode().strip() != UPPER_BLOB:
        raise ValueError('#176 preflight helper blob drift')
    local = out / 'preflight176.py'
    local.write_bytes(blob)
    helper = runpy.run_path(str(local))['preflight']
    helper.__globals__['ROOT'] = ROOT
    return helper(out)


def paired(out, fx, old, sc, historical, tag):
    verdicts, pending = [], []

    def score(crop, model, occupied, slack):
        pending.append((crop, model, occupied, slack))
        return sc['face_score'](crop, model, occupied, slack)

    def decide(scores):
        answer = sc['decide'](scores)
        inputs = dict(zip(scores, pending, strict=True))
        pending.clear()
        if answer is None:
            verdicts.append(dict(state='not_exercised', reason='baseline_abstained', answer=None))
            return answer
        left_scores, right_scores, removed = {}, {}, {}
        for face, (crop, model, occupied, slack) in inputs.items():
            left, right, removed[face] = split(crop)
            left_scores[face] = sc['face_score'](left, model, occupied, slack)
            right_scores[face] = sc['face_score'](right, model, occupied, slack)
        pooled = [pool(left_scores), pool(right_scores)]
        votes = [sc['decide'](scores) for scores in pooled]
        verdicts.append(dict(state='exercised' if min(removed[answer]) > 0 else 'not_exercised',
                            answer=retain(answer, votes), votes=votes, removed_ink=removed,
                            tower_scores=pooled))
        return answer

    views = old['load_views'](fx)
    if {name: view['samples_sha256'] for name, view in views.items()} != historical['view_samples_sha256']:
        raise ValueError('PDF sample parity failed')
    baseline, meta = old['measure'](out, fx, tag, {**sc, 'face_score': score, 'decide': decide}, views)
    expected = [{key: value for key, value in row.items() if key != 'class'} for row in historical['rows']]
    if baseline != expected or meta != historical['runs'][0]['meta'] or pending:
        raise ValueError('Historical baseline or native metadata parity failed')
    return [dict(baseline=row, split=trial, changed=int(row['answer'] != trial['answer']))
            for row, trial in zip(baseline, verdicts, strict=True)]


def summary(old, fx, rows):
    gt = fx['gt']['views']
    baseline = [row['baseline'] for row in rows]
    candidate = [dict(row['baseline'], answer=row['split']['answer']) for row in rows]
    a = old['summarize'](baseline, gt)
    b = old['summarize'](candidate, gt)
    full = {row['baseline']['view']: row for row in rows if row['baseline']['case'] == 'full'}
    return dict(baseline=a, candidate=b, bounds={
        '7_full_wrong_refused': old['classify'](full['7']['baseline'], gt) == 'wrong'
        and full['7']['split']['answer'] is None,
        'zero_absent_full_wrong': b['absent_full']['wrong'] == 0,
        'at_most_one_absent_crop_wrong': b['absent_crop']['wrong'] <= 1,
        'A_and_C_exact_survive': all(full[view]['split']['answer'] == expected
                                    for view, expected in [('A', 'L270'), ('C', 'L090')]),
        'all_witnesses_exercised': all(full[view]['split']['state'] == 'exercised' for view in ['7', 'A', 'C']),
        'no_new_wrong': all(old['classify'](after, gt) != 'wrong' or old['classify'](before, gt) == 'wrong'
                            for before, after in zip(baseline, candidate, strict=True)),
        '16_mirrors_exercised': sum('changed_pixels' in row and min(row['changed_pixels'].values()) > 0
                                   for row in baseline) == 16,
    })


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    start = monotonic()
    old, fixture, historical, staged = preflight(out)
    sc = runpy.run_path(str(out / 'score.py'))
    runs, status, hypothesis = [], 'finished', 'inconclusive'
    rows = None
    details = {}
    for pair in range(1, 4):
        pair_start = monotonic()
        trial = paired(out, fixture, old, sc, historical, f'h178-{pair}')
        wall = monotonic() - pair_start
        payload = encoded(trial)
        (out / f'pair-{pair}.json').write_bytes(payload)
        runs.append(dict(pair=pair, wall_s=round(wall, 3), rows_sha256=sha256(payload).hexdigest()))
        print(runs[-1], flush=True)
        if pair == 1:
            rows = trial
            if monotonic() - start + 1.5 * wall * 2 > 360:
                status = 'inconclusive_budget'
                break
        elif rows != trial:
            status = 'pair_parity_failed'
            break
    if status == 'finished':
        details = summary(old, fixture, rows)
        hypothesis = 'confirmed' if all(details['bounds'].values()) else 'refuted'
    times = [run['wall_s'] for run in runs]
    report = dict(status=status, hypothesis=hypothesis, runs=runs,
                  median_s=median(times) if len(runs) == 3 else None,
                  spread_s=round(max(times) - min(times), 3) if len(runs) == 3 else None,
                  elapsed_s=round(monotonic() - start, 3), staged_sha256=staged,
                  head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                  runner_sha256=sha256(HERE.joinpath('run.py').read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
                  rows=rows, **details)
    (out / 'receipt.json').write_bytes(encoded(report))
    print(status, hypothesis, details, flush=True)


if __name__ == '__main__':
    main()
