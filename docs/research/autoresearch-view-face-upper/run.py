"""Research-only replay of the #175 raster matcher with an upper-band refusal."""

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
SOURCE = 'f5106a62b66dec8046acd072656e3b4f508b1b8f'
SOURCE_DIR = 'docs/research/autoresearch-view-face-absent'
LOCK_SHA = 'ba1bb998b19d50e1a066042e6362a9ec581949f0fe928433af2008060df4d5ea'
BLOBS = {
    'run.py': '9eaa5b96402c1b0364fb32e755bbc0cd53ab363d',
    'fixture.json': '2c5a173d9bfc9d6ebff1fa1ffe0b197248a96d4d',
    'receipt.json': '8f7083801feae1ea465ae8b6ba19ee6befa469d9',
}
INPUTS = Path('G:/Мой диск/AGR-evidence/175-view-face-absent/inputs')


def upper_band(edges):
    rows = 2 * edges.shape[0] // 3
    return edges[:rows, :], int(np.count_nonzero(edges[rows:, :]))


def corroborated(baseline, upper):
    return baseline if baseline == upper else None


def git(*args, data=None):
    return subprocess.run(['git', *args], cwd=ROOT, input=data, capture_output=True, check=True).stdout


def digest(data):
    return sha256(data).hexdigest()


def preflight(out):
    if digest((ROOT / 'uv.lock').read_bytes().replace(b'\r\n', b'\n')) != LOCK_SHA:
        raise ValueError('uv.lock drift')
    source = out / 'upstream175'
    source.mkdir()
    for name, expected in BLOBS.items():
        data = git('show', f'{SOURCE}:{SOURCE_DIR}/{name}')
        if git('hash-object', '--stdin', data=data).decode().strip() != expected:
            raise ValueError(f'Git blob mismatch: {name}')
        (source / name).write_bytes(data)
    old = runpy.run_path(str(source / 'run.py'))
    old['stage'].__globals__['REPO'] = ROOT
    fx = json.loads((source / 'fixture.json').read_bytes())
    history = json.loads((source / 'receipt.json').read_bytes())
    fx['pdf_dir'] = str(INPUTS / 'pdf')
    for model in fx['models'].values():
        model['path'] = str(INPUTS / 'fbx' / Path(model['path']).name)
        old['check'](model['path'], model['sha256'])
    for label, expected in fx['pdfs_sha256'].items():
        old['check'](INPUTS / 'pdf' / f'{label}.pdf', expected)
    old['check'](fx['blender']['path'], fx['blender']['sha256'])
    staged = old['stage'](out, fx)
    return old, fx, history, staged


def paired(out, fx, old, sc, history, tag):
    votes, pending = [], []

    def score(crop, model, occupied, slack):
        band, removed = upper_band(crop)
        pending.append((sc['face_score'](band, model, occupied, slack), removed))
        return sc['face_score'](crop, model, occupied, slack)

    def decide(scores):
        support = dict(zip(scores, pending, strict=True))
        pending.clear()
        upper = sc['decide']({face: pair[0] for face, pair in support.items()})
        baseline = sc['decide'](scores)
        votes.append(dict(upper_vote=upper, answer=corroborated(baseline, upper),
                          scores={k: round(v[0], 6) for k, v in support.items()},
                          removed_ink={k: v[1] for k, v in support.items()}))
        return baseline

    views = old['load_views'](fx)
    if {k: v['samples_sha256'] for k, v in views.items()} != history['view_samples_sha256']:
        raise ValueError('PDF sample parity failed')
    baseline, meta = old['measure'](out, fx, tag, {**sc, 'face_score': score, 'decide': decide}, views)
    expected = [{k: v for k, v in row.items() if k != 'class'} for row in history['rows']]
    if baseline != expected or meta != history['runs'][0]['meta'] or pending:
        raise ValueError('Historical baseline row or native readback parity failed')
    return [dict(baseline=row, upper=vote, decision_changes=int(row['answer'] != vote['answer']))
            for row, vote in zip(baseline, votes, strict=True)]


def summarize(old, fx, rows):
    baseline = [r['baseline'] for r in rows]
    upper = [dict(r['baseline'], answer=r['upper']['answer']) for r in rows]
    a = old['summarize'](baseline, fx['gt']['views'])
    u = old['summarize'](upper, fx['gt']['views'])
    full = {r['baseline']['view']: r for r in rows if r['baseline']['case'] == 'full'}
    mirrors = [r for r in baseline if r['case'] == 'mirror']
    bounds = {
        '7_full_refuses': full['7']['upper']['answer'] is None,
        'absent_full_no_wrong': u['absent_full']['wrong'] == 0,
        'absent_crop_at_most_one_wrong': u['absent_crop']['wrong'] <= 1,
        'exact_positive_A_retained': full['A']['upper']['answer'] == 'L270'
        and full['A']['upper']['removed_ink']['L270'] > 0,
        'exact_positive_C_retained': full['C']['upper']['answer'] == 'L090'
        and full['C']['upper']['removed_ink']['L090'] > 0,
        'mirrors_exercised': len(mirrors) == 16 and all(min(r['changed_pixels'].values()) > 0 for r in mirrors),
        'no_new_wrongs': all(u[k]['wrong'] <= a[k]['wrong'] for k in a),
    }
    return a, u, bounds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    out = parser.parse_args().out.resolve()
    start = monotonic()
    out.mkdir(parents=True, exist_ok=False)
    old, fx, history, staged = preflight(out)
    sc = runpy.run_path(str(out / 'score.py'))
    runs, status = [], 'finished'
    for i in range(3):
        if i and monotonic() - start + 1.5 * runs[0]['seconds'] * (3 - i) > 480:
            status = 'inconclusive_budget'
            break
        ts = monotonic()
        tag = f'run{i + 1}'
        rows = paired(out, fx, old, sc, history, tag)
        blob = json.dumps(rows, ensure_ascii=False, sort_keys=True).encode('utf-8')
        (out / f'{tag}.json').write_bytes(blob)
        runs.append(dict(seconds=round(monotonic() - ts, 3), rows_sha256=digest(blob)))
        print(tag, runs[-1], flush=True)
        if runs[-1]['rows_sha256'] != runs[0]['rows_sha256']:
            status = 'parity_failed'
            break
    rows = json.loads((out / 'run1.json').read_bytes())
    a, u, bounds = summarize(old, fx, rows)
    top = dict(status=status, hypothesis=('confirmed' if all(bounds.values()) else 'refuted')
               if status == 'finished' else 'inconclusive', baseline=a, upper=u, bounds=bounds)
    times = [r['seconds'] for r in runs]
    receipt = dict(**top, runs=runs, median_s=median(times), spread_s=round(max(times) - min(times), 3),
                   elapsed_s=round(monotonic() - start, 3), measured_head=git('rev-parse', 'HEAD').decode().strip(),
                   runner_lf_sha256=digest(Path(__file__).read_bytes().replace(b'\r\n', b'\n')),
                   source=SOURCE, source_blobs=BLOBS, staged=staged, lock_lf_sha256=LOCK_SHA, rows=rows)
    (out / 'receipt.json').write_bytes((json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=1) + '\n').encode('utf-8'))
    print(json.dumps(top, sort_keys=True))
    return int(status != 'finished')


if __name__ == '__main__':
    raise SystemExit(main())
