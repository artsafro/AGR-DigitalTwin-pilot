"""Replay the standing #174 OBSERVE series; no production changes."""


import argparse
from collections import defaultdict
from hashlib import file_digest, sha256
import json
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys
from time import monotonic


REPO = Path(__file__).resolve().parents[3]
REVISIONS = {
    'raster': ('1f7d15d4134f21d4dbefb10418f7256704a240f2', 'raster'),
    'cad': ('ab33b7e4249f41232501d0c05534bd2793a15358', '2d'),
}
LOCK_REV = 'a7aba37705bb37207378f0a6ee6b7bc98b73aa5d'


def refuse(pick, scores):
    if pick is None:
        return None
    cells = {int(az): round(score * 1_000_000) for az, score in scores.items()}
    other = [(score, az) for az, score in cells.items() if az != pick]
    other.sort(reverse=True)
    if other:
        runner, az = other[0]
        if (len(other) == 1 or runner > other[1][0]) and az == (pick + 180) % 360:
            if cells[pick] - runner <= 150_000:
                return None
    return pick


def blob(rev, path):
    return subprocess.check_output(['git', 'show', f'{rev}:{path}'], cwd=REPO)


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def stage(out, name, members):
    rev, suffix = REVISIONS[name]
    path = out / name
    path.mkdir()
    pins = {}
    for member in ('run.py', 'receipt.json', *members):
        data = blob(rev, f'docs/research/autoresearch-view-face-{suffix}/{member}')
        (path / member).write_bytes(data)
        pins[member] = sha256(data).hexdigest()
    return path, pins


def require_parity(name, live, frozen):
    if len(live) != len(frozen):
        raise ValueError(f'{name}: baseline denominator differs: {len(live)} != {len(frozen)}')
    for i, (actual, expected) in enumerate(zip(live, frozen, strict=True)):
        if actual != expected:
            raise ValueError(f'{name}: baseline mismatch at row {i}: {actual!r} != {expected!r}')


def decisions(rows, project):
    result = []
    for row in rows:
        pick = row['B']
        gated = refuse(pick, row['scores_B'])
        klass = row['case'] if row['case'] in ('full', 'mirror') else 'crop'
        pixel_changes = row.get('changed_pixels_B', row.get('changed_pixels'))
        result.append({
            'project': project or row['fixture'], 'title': row['title'], 'case': row['case'],
            'class': klass, 'truth_direction': row['gt_az'], 'scores': row['scores_B'],
            'A': pick, 'V': gated, 'decision_changes': int(gated != pick),
            'veto_triggered': gated != pick, 'changed_mirror_pixels': pixel_changes,
            'exercise': ('exercised' if pixel_changes else 'not_exercised') if klass == 'mirror' else 'clean',
        })
    return result


def summarize(rows):
    stats = defaultdict(lambda: {'correct': 0, 'wrong': 0, 'abstain': 0})
    for row in rows:
        if row['exercise'] == 'not_exercised':
            continue
        for arm in ('A', 'V'):
            pick = row[arm]
            label = 'abstain' if pick is None else 'correct' if pick == row['truth_direction'] else 'wrong'
            stats[f'{row["project"]}.{row["class"]}.{arm}'][label] += 1
    result = {}
    for key, counts in stats.items():
        answers = counts['correct'] + counts['wrong']
        result[key] = dict(counts, accuracy_answered=counts['correct'] / answers if answers else None,
                           abstain_rate=counts['abstain'] / (answers + counts['abstain']))
    return result


def checks(rows, summary):
    focus = {row['case']: row for row in rows if row['project'] == 'skolkovo' and row['title'] == 'Фасад в осях 1-7'}
    refusal = focus['partial60@0.0']
    parity = next(row for row in rows if row['project'] == 'skolkovo'
                  and row['title'] == 'Фасад в осях 7-1' and row['case'] == 'full')
    return {
        'crop_witness_refused': refusal['A'] == 90 and refusal['V'] is None,
        'zero_clean_wrong': all(not s['wrong'] for k, s in summary.items() if k.endswith(('.full.V', '.crop.V'))),
        'retain_full': all(row['V'] == row['A'] for row in rows if row['class'] == 'full'
                           and row['A'] == row['truth_direction']),
        'crop_loss_at_most_one_per_project': all(summary[f'{p}.crop.A']['correct'] - summary[f'{p}.crop.V']['correct'] <= 1
                                                 for p in ('skolkovo', 'kpp1', 'ac08')),
        'parity_witness': parity['A'] == parity['V'] == parity['truth_direction'],
        'ac08_clean_stays_abstained': sum(row['project'] == 'ac08' and row['class'] != 'mirror'
                                         and row['A'] is None and row['V'] is None for row in rows) == 40,
        'no_new_exercised_mirror_wrong': all(row['V'] is None or row['V'] == row['A']
                                             for row in rows if row['exercise'] == 'exercised'),
    }


def series(out):
    start = monotonic()
    lock = blob(LOCK_REV, 'uv.lock')
    if (REPO / 'uv.lock').read_bytes().replace(b'\r\n', b'\n') != lock:
        raise ValueError('uv.lock drift')
    out.mkdir(parents=True, exist_ok=False)
    rp, rp_pins = stage(out, 'raster', ('fixture.json',))
    cp, cp_pins = stage(out, 'cad', ('score.py',))
    rf = json.loads((rp / 'fixture.json').read_bytes())
    rh = json.loads((rp / 'receipt.json').read_bytes())
    ch = json.loads((cp / 'receipt.json').read_bytes())
    raster = runpy.run_path(str(rp / 'run.py'))
    # The staged upstream module would otherwise derive the repository from the output path.
    raster['stage'].__globals__['REPO'] = REPO
    sys.path.insert(0, str(cp))
    try:
        cad = runpy.run_path(str(cp / 'run.py'))
    finally:
        sys.path.pop(0)
    for role in ('pdf', 'fbx', 'blender'):
        raster['check'](rf[role]['path'], rf[role]['sha256'])
    rays_pins = raster['stage'](rp, rf)
    sc = runpy.run_path(str(rp / 'score.py'))
    cad_out = out / 'cad-native'
    cad['check'](cad['KPP_ZIP'], ch['inputs']['kpp1.fbx']['source_sha256'])
    cinputs = cad['prepare'](cad_out)
    if cinputs != ch['inputs']:
        raise ValueError('CAD input manifest drift')
    runs, last = [], []
    status = 'finished'
    for pair in range(1, 4):
        t0 = monotonic()
        rendered, raster_meta = raster['measure'](rp, rf, f'pair{pair}', sc, raster['load_images'](rf))
        require_parity('Skolkovo', rendered, rh['rows'])
        cad['measure'](cad_out, pair)
        drawn = json.loads((cad_out / f'pair-{pair}.json').read_bytes())
        require_parity('KPP1/AC08', drawn, ch['views'])
        last = decisions(rendered, 'skolkovo') + decisions(drawn, None)
        raw = json.dumps(last, sort_keys=True, ensure_ascii=False).encode('utf-8')
        (out / f'pair-{pair}.json').write_bytes(raw)
        wall = round(monotonic() - t0, 3)
        runs.append({'wall_s': wall, 'row_sha256': sha256(raw).hexdigest(), 'baseline_parity_rows': len(last),
                     'raster_meta': raster_meta})
        print(f'Pair {pair}: {len(last)} exact baseline rows; {wall:.3f} s', flush=True)
        if pair < 3 and monotonic() - start + 1.5 * runs[0]['wall_s'] * (3 - pair) > 1200:
            status = 'budget_stop'
            break
    if len({r['row_sha256'] for r in runs}) != 1:
        status = 'repeat_parity_failed'
    for role in ('pdf', 'fbx', 'blender'):
        raster['check'](rf[role]['path'], rf[role]['sha256'])
    for name, row in cinputs.items():
        cad['check'](cad_out / name, row['sha256'])
        cad['check'](Path(row['source']), row['source_sha256'])
    summary = summarize(last)
    bounds = checks(last, summary)
    hypothesis = ('confirmed' if all(bounds.values()) else 'refuted') if status == 'finished' else 'inconclusive'
    times = [run['wall_s'] for run in runs]
    receipt = dict(status=status, hypothesis=hypothesis, bounds=bounds, summary=summary, runs=runs,
                   wall_median_s=median(times), wall_spread_s=round(max(times) - min(times), 3),
                   total_wall_s=round(monotonic() - start, 3), runner_sha256=digest(Path(__file__)),
                   measured_head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip(),
                   uv_lock_sha256=sha256(lock).hexdigest(), upstream=REVISIONS, raster_pins=rp_pins,
                   rays_pins=rays_pins, cad_pins=cp_pins, cad_inputs=cinputs, rows=last)
    (out / 'receipt.json').write_bytes((json.dumps(receipt, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))
    print(status, hypothesis, bounds)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    series(parser.parse_args().out.resolve())
