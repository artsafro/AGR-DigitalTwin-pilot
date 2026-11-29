"""#189: replay the unchanged #188 PSU275 line measurement under a re-frozen budget, with stage timings."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys
from time import monotonic

R188 = Path(__file__).resolve().parents[1] / 'autoresearch-view-face-psu275-lines' / 'run.py'
R188_SHA = '6aa5fc5a3f1025319f6b3f9611b31c2016a0da95e86771ed1723d6b7c2ecbab2'
PAIR_LIMIT_S = 900
TOTAL_BUDGET_S = 3600
FORECAST = 1.5


def digest(path):
    with Path(path).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def load_r188():
    if digest(R188) != R188_SHA:
        raise ValueError(f'Hash mismatch: {R188}')
    return runpy.run_path(str(R188))


class TimedSubprocess:
    """Proxy for the #188 module's `subprocess`: records the Blender call time, behaviour unchanged."""

    def __init__(self, real, sink):
        self._real, self._sink = real, sink

    def __getattr__(self, name):
        return getattr(self._real, name)

    def run(self, *args, **kwargs):
        start = monotonic()
        try:
            return self._real.run(*args, **kwargs)
        finally:
            self._sink.append(round(monotonic() - start, 3))


def measure(out, pair):
    start = monotonic()
    api = load_r188()
    blender = []
    api['measure'].__globals__['subprocess'] = TimedSubprocess(subprocess, blender)
    api['measure'](out, pair)
    total = round(monotonic() - start, 3)
    api['write_json'](out / f'timing-{pair}.json',
                      dict(measure_s=total, blender_s=blender, downstream_s=round(total - sum(blender), 3)))


def fits(began_offset, pair1_s, remaining_pairs):
    """Forecast rule frozen before measuring: the rest must fit at FORECAST x pair 1."""
    return began_offset + remaining_pairs * FORECAST * pair1_s <= TOTAL_BUDGET_S


def decide(pairs, summary, status):
    """Identical to the #188 decision block."""
    if status != 'finished':
        return 'inconclusive', status
    primary = pairs[0]['rows'][0]
    if not (primary['ink'] and primary['scores_B']['270'] >= 0):
        return 'inconclusive', 'primary_not_exercised'
    b = summary[0]['B']
    correct_a = sum(row['A'] == row['truth'] for row in pairs[0]['rows'] if row['kind'] == 'clean')
    correct_b = sum(row['B'] == row['truth'] for row in pairs[0]['rows'] if row['kind'] == 'clean')
    ok = correct_b >= 2 and correct_b > correct_a and b['clean']['wrong'] == 0 and not b['injected']['answered']
    return ('confirmed' if ok else 'refuted'), status


def series(out):
    api = load_r188()
    began = monotonic()
    api['require'](api['BLENDER'], api['BLENDER_SHA'])
    manifest = api['SOURCE'] / 'SHA256SUMS.txt'
    api['require'](manifest, api['MANIFEST_SHA'])
    hashes = dict((name, checksum) for checksum, name in
                  (row.split(' *./') for row in manifest.read_text(encoding='utf-8').splitlines()))
    out.mkdir(parents=True, exist_ok=False)
    for name in api['INPUTS']:
        api['require'](api['SOURCE'] / name, hashes[name])
        api['shutil'].copyfile(api['SOURCE'] / name, out / name)
        api['require'](out / name, hashes[name])
    artifacts = {'rays.py': (api['UPSTREAM'], 'autoresearch-view-face-harness'),
                 'view_face.py': (api['UPSTREAM'], 'autoresearch-view-face-harness'),
                 'score.py': (api['SCORER'], 'autoresearch-view-face-2d')}
    for name, (rev, directory) in artifacts.items():
        (out / name).write_bytes(api['git']('show', f'{rev}:docs/research/{directory}/{name}'))
    timings, stages, digests, pairs = [], [], [], []
    status, error = 'finished', None
    for pair in (1, 2, 3):
        start = monotonic()
        remaining = TOTAL_BUDGET_S - (start - began)
        if remaining <= 0:
            status = 'budget_stop'
            break
        try:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), str(out), '--pair', str(pair)],
                           check=True, timeout=min(PAIR_LIMIT_S, remaining))
        except subprocess.TimeoutExpired:
            status = 'pair_timeout'
        except subprocess.CalledProcessError as exc:
            status, error = 'pair_error', str(exc.returncode)
        elapsed = monotonic() - start
        timings.append(round(elapsed, 3))
        print(f'Pair {pair}: {elapsed:.3f} s ({status})', flush=True)
        if status != 'finished':
            break
        file = out / f'pair-{pair}.json'
        pairs.append(json.loads(file.read_bytes()))
        digests.append(digest(file))
        stages.append(json.loads((out / f'timing-{pair}.json').read_bytes()))
        if pair == 1 and not fits(monotonic() - began, elapsed, 2):
            status = 'budget_stop'
            break
    for name in api['INPUTS']:
        api['require'](api['SOURCE'] / name, hashes[name])
        api['require'](out / name, hashes[name])
    api['require'](manifest, api['MANIFEST_SHA'])
    api['require'](api['BLENDER'], api['BLENDER_SHA'])
    if status == 'finished' and len(set(digests)) != 1:
        status = 'nonidentical_repeats'
    summary = [{arm: api['summarize'](p['rows'], arm) for arm in ('A', 'B')} for p in pairs]
    result, status = decide(pairs, summary, status)
    receipt = dict(status=status, error=error, hypothesis=result, durations_s=timings, stages=stages,
                   summaries=summary, median_s=median(timings) if timings else None,
                   spread_s=round(max(timings) - min(timings), 3) if len(timings) == 3 else None,
                   total_s=round(monotonic() - began, 3), pair_sha256=digests, pair=pairs[0] if pairs else None,
                   budget=dict(pair_limit_s=PAIR_LIMIT_S, total_s=TOTAL_BUDGET_S, forecast=FORECAST),
                   revisions=dict(upstream=api['UPSTREAM'], scorer=api['SCORER'],
                                  measured=api['git']('rev-parse', 'HEAD').decode().strip()),
                   source_manifest_sha256=api['MANIFEST_SHA'], source=str(api['SOURCE']),
                   input_sha256={name: hashes[name] for name in api['INPUTS']},
                   engineering_sha256={name: digest(out / name) for name in artifacts},
                   blender_sha256=api['BLENDER_SHA'], r188_runner_sha256=R188_SHA,
                   runner_sha256=digest(Path(__file__)), lock_sha256=digest(Path('uv.lock')))
    api['write_json'](out / 'receipt.json', receipt)
    print(result, status, out / 'receipt.json', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--pair', type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    (series(args.out.resolve()) if args.pair is None else measure(args.out.resolve(), args.pair))
