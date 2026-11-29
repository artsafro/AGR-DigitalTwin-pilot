"""#190 new-case: pair the sealed PSU275 readback with a title-blind horizontal crop."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
from statistics import median
import subprocess
import sys
from time import monotonic
from types import SimpleNamespace

import numpy as np

RESEARCH = 'docs/research/'
OLD = '09de3e53ce6c54dfaeb729b1e07cb8ee838ad0bc'
OLD_SHA = '6aa5fc5a3f1025319f6b3f9611b31c2016a0da95e86771ed1723d6b7c2ecbab2'
REF = '7a2e0daf25b9176e413850b8cd9789a08543f3ff'
REF_SHA = '208a792af79596a2469024acb8a489d8891e2f8579f5a35759c37ae22fe5855d'
ARTIFACTS = {'rays.py': ('UPSTREAM', 'autoresearch-view-face-harness'),
             'view_face.py': ('UPSTREAM', 'autoresearch-view-face-harness'),
             'score.py': ('SCORER', 'autoresearch-view-face-2d')}


def checked_blob(rev, name, checksum):
    raw = subprocess.check_output(['git', 'show', f'{rev}:{RESEARCH}{name}'])
    if sha256(raw).hexdigest() != checksum:
        raise ValueError(f'Changed git blob: {rev}:{name}')
    return raw


def axis_span(centres, left, right):
    xs = sorted({x for x, y in centres if left <= x < right and -343 <= y <= -338})
    return (max(left, xs[0] - 2), min(right, xs[-1] + 2)) if len(xs) >= 2 else None


def clip_vectors(vectors, box):
    left, bottom, right, top = box
    x0, y0, x1, y1 = vectors.T
    ok = ((y0 >= bottom) & (y1 >= bottom) & (y0 <= top) & (y1 <= top)
          & (np.maximum(x0, x1) >= left) & (np.minimum(x0, x1) <= right))
    v = vectors[ok].copy()
    a, b, c, d = v.T
    dx, dy = c - a, d - b
    start, end = np.clip(a, left, right), np.clip(c, left, right)
    start_y = b + np.divide(start - a, dx, out=np.zeros_like(dx), where=dx != 0) * dy
    end_y = d + np.divide(end - c, dx, out=np.zeros_like(dx), where=dx != 0) * dy
    v[:, 0], v[:, 1], v[:, 2], v[:, 3] = start, start_y, end, end_y
    return v


def markers(doc):
    for ent in doc.modelspace().query('ACAD_PROXY_ENTITY'):
        if ent.dxf.layer != 'Ось':
            continue
        virtual = list(ent.virtual_entities())
        circles = [v for v in virtual if v.dxftype() == 'CIRCLE' and v.dxf.radius == 1000]
        if len(circles) != 1:
            continue
        x, y, _ = circles[0].dxf.center
        labels = [v.dxf.text for v in virtual if v.dxftype() == 'TEXT']
        yield (x / 1000, y / 1000, labels, ent.dxf.handle)


def measure(out, pair):
    historical = runpy.run_path(str(out / 'historical.py'))
    state = historical['measure'].__globals__
    cache = {}
    api = runpy.run_path(str(out / 'view_face.py'))
    load_dxf, segments = api['load_dxf'], api['segments']

    def load_once(path):
        if 'doc' not in cache:
            cache['doc'] = load_dxf(path)
        return cache['doc']

    def segments_once(*args):
        if 'segments' not in cache:
            cache['segments'] = segments(*args)
        return cache['segments']

    api.update(load_dxf=load_once, segments=segments_once)
    state['runpy'] = SimpleNamespace(run_path=lambda path: api if Path(path).name == 'view_face.py'
                                    else runpy.run_path(path))
    reference = json.loads((out / 'reference.json').read_bytes())
    start = monotonic()
    historical['measure'](out, pair)
    baseline_time = monotonic() - start
    baseline_file = out / f'pair-{pair}.json'
    historical['require'](baseline_file, reference['pair_sha256'][0])
    baseline = json.loads(baseline_file.read_bytes())
    baseline_file.rename(out / f'baseline-{pair}.json')
    print(f'Pair {pair} baseline parity: {baseline_time:.3f} s', flush=True)
    start = monotonic()
    observed = list(markers(cache['doc']))
    views, spans = [], []
    for idx, (view_id, truth, left, right) in enumerate(historical['VIEWS']):
        left = 2240 if idx == 0 else left
        seen = sorted(m for m in observed if left <= m[0] < right and -343 <= m[1] <= -338)
        bounds = axis_span([(m[0], m[1]) for m in seen], left, right)
        # A missing bound sends no drawing vectors to the matcher, never the unbounded ROI.
        views.append((view_id, truth, *(bounds if bounds else (left, left))))
        extremes = [m for m in seen if m[0] in (seen[0][0], seen[-1][0])]
        labels = [m[2][0] for m in extremes if len(m[2]) == 1]
        spans.append(dict(view=view_id, bounds=bounds, markers=seen,
                          verified=bool(bounds) and len(extremes) == 2 and labels == view_id.split('-')))
    state.update(VIEWS=tuple(views), select_vectors=lambda seg, box:
                 clip_vectors(seg, box) if box[0] < box[2] else seg[:0])
    state['subprocess'] = SimpleNamespace(STDOUT=subprocess.STDOUT, run=lambda *a, **kw: None)
    # Only the Blender call is suppressed; measure must read the same fresh rays from this pair.
    (out / f'blender-{pair}.log').rename(out / f'native-{pair}.log')
    historical['measure'](out, pair)
    candidate = json.loads(baseline_file.read_bytes())
    if any(baseline[k] != candidate[k] for k in ('native', 'total_segments')):
        raise ValueError('Native readback/segment-census parity failed')
    changed = {a['title']: a['ink_sha256'] != b['ink_sha256'] for a, b in
               zip(baseline['rows'], candidate['rows'], strict=True) if a['kind'] == 'clean'}
    historical['write_json'](out / f'comparison-{pair}.json',
                             dict(candidate=candidate, axis=spans, clean_changed=changed))
    historical['write_json'](out / f'timing-{pair}.json',
                             dict(baseline_s=round(baseline_time, 3), candidate_s=round(monotonic()-start, 3)))


def series(out):
    start = monotonic()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'historical.py').write_bytes(checked_blob(OLD, 'autoresearch-view-face-psu275-lines/run.py', OLD_SHA))
    ref = checked_blob(REF, 'autoresearch-view-face-psu275-lines-r189/receipt.json', REF_SHA)
    (out / 'reference.json').write_bytes(ref)
    reference = json.loads(ref)
    old = runpy.run_path(str(out / 'historical.py'))
    require, digest, write_json = (old[name] for name in ('require', 'digest', 'write_json'))
    manifest = old['SOURCE'] / 'SHA256SUMS.txt'
    require(manifest, reference['source_manifest_sha256'])
    require(old['BLENDER'], reference['blender_sha256'])
    require(Path('uv.lock'), reference['lock_sha256'])
    for name, h in reference['input_sha256'].items():
        require(old['SOURCE'] / name, h)
        shutil.copyfile(old['SOURCE'] / name, out / name)
        require(out / name, h)
    for name, (rev, directory) in ARTIFACTS.items():
        (out / name).write_bytes(checked_blob(old[rev], f'{directory}/{name}', reference['engineering_sha256'][name]))
    times, hashes = [], []
    status, error = 'finished', None
    for pair in (1, 2, 3):
        then = monotonic()
        remaining = 3600 - (then - start)
        if remaining <= 0:
            status = 'budget_stop'
            break
        try:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), str(out), '--pair', str(pair)],
                           check=True, timeout=min(1050, remaining))
        except subprocess.TimeoutExpired:
            status = 'pair_timeout'
        except subprocess.CalledProcessError as exc:
            status, error = 'pair_error', exc.returncode
        elapsed = monotonic() - then
        times.append(round(elapsed, 3))
        print(f'Pair {pair}: {elapsed:.3f}s ({status})', flush=True)
        if status != 'finished':
            break
        hashes.append(digest(out / f'comparison-{pair}.json'))
        if pair == 1 and monotonic()-start + 3*elapsed > 3600:
            status = 'budget_stop'
            break
    require(manifest, reference['source_manifest_sha256'])
    require(old['BLENDER'], reference['blender_sha256'])
    require(Path('uv.lock'), reference['lock_sha256'])
    for name, h in reference['input_sha256'].items():
        require(old['SOURCE'] / name, h)
        require(out / name, h)
    first = json.loads((out / 'comparison-1.json').read_bytes()) if hashes else None
    hypothesis, summaries = 'inconclusive', None
    if first:
        summaries = {policy: {arm: old['summarize'](data['rows'], arm) for arm in ('A', 'B')}
                     for policy, data in (('coarse', reference['pair']), ('bounded', first['candidate']))}
    if status == 'finished' and first is not None and summaries is not None:
        primary = first['candidate']['rows'][0]
        b = summaries['bounded']['B']
        if len(hashes) != 3 or len(set(hashes)) != 1:
            status = 'nonidentical_repeats'
        elif (not all(s['verified'] for s in first['axis']) or not first['clean_changed'][primary['title']]
              or primary['scores_B']['270'] < 0 or b['injected']['not_exercised']):
            status = 'primary_or_control_not_exercised'
        else:
            n = b['clean']['correct']
            hypothesis = ('confirmed' if n >= 2 and n > summaries['coarse']['B']['clean']['correct']
                          and not b['clean']['wrong'] and not b['injected']['answered'] else 'refuted')
    write_json(out / 'receipt.json', dict(status=status, error=error, hypothesis=hypothesis, pair_seconds=times,
               median_s=median(times) if times else None, spread_s=round(max(times)-min(times), 3) if len(times)==3 else None,
               total_s=round(monotonic()-start, 3), comparison_sha256=hashes, comparison=first, summaries=summaries,
               reference_sha256=REF_SHA, historical_sha256=OLD_SHA, runner_sha256=digest(Path(__file__)),
               head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()))
    print(hypothesis, status, out / 'receipt.json', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--pair', type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    (series(args.out.resolve()) if args.pair is None else measure(args.out.resolve(), args.pair))
