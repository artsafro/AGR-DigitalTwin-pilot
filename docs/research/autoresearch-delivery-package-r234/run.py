"""R234 OBSERVE replay; pinned R233 reader and unmodified official validator."""

import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import time
from types import ModuleType

ROOT = Path(__file__).resolve().parents[3]
REV = 'f56651c0d19a85a056fcdabfa4e2cd54a6cd6ed4'
EVIDENCE = Path('G:/Мой диск/AGR-evidence/233-source-plan-dims')
PIN = {
    'manifest.json': 'da73f8f309b13f0b762954047d71ecee6dfaab9303c48fc98d142ea72f03cf03',
    'result.json': '74e7959bcbaea963abf95e5d8b7bd09bdcf3fb92d4ceaf399b85a8364d50616b',
}


def area_spans(faces):
    def endpoint(rows, threshold):
        accumulated = 0.0
        for coord, area in rows:
            accumulated += area
            if accumulated >= threshold:
                return coord
        raise ValueError('area tail not reached')

    result = []
    for axis in range(3):
        rows = sorted((c[axis], a) for n, a, c in faces if abs(n[axis]) >= 0.99)
        if not rows:
            result.append(None)
            continue
        threshold = 0.05 * math.fsum(a for _, a in rows)
        result.append(endpoint(reversed(rows), threshold) - endpoint(rows, threshold))
    return result


def checked(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f'input hash drift: {path}')
    return data


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    if git('status', '--porcelain'):
        raise ValueError('replay requires a clean worktree and external output directory')
    head = git('rev-parse', 'HEAD').decode().strip()
    r233 = ModuleType('r233')
    r233.__file__ = __file__  # the inherited relative repository root is unchanged
    blob = git('show', f'{REV}:docs/research/autoresearch-delivery-package-r233/run.py')
    exec(compile(blob, f'{REV}:R233/run.py', 'exec'), r233.__dict__)
    pinned = {name: checked(EVIDENCE / name, digest) for name, digest in PIN.items()}
    manifest = json.loads(pinned['manifest.json'])
    baseline = json.loads(pinned['result.json'])
    for name, data in pinned.items():
        (out / ('r233-' + name)).write_bytes(data)
    fixtures = manifest['fixtures']
    items = {f"corpus:{r['rel']}": (r233.DRIVE / r['rel'], r['sha256']) for r in manifest['corpus']}
    for fid, fixture in fixtures.items():
        name = Path(fixture['rel']).name
        for arm, entry in fixture['arms'].items():
            rel = Path('fixtures', fid, arm, name)
            path = out / rel
            path.parent.mkdir(parents=True, exist_ok=False)
            path.write_bytes(checked(EVIDENCE / rel, entry['sha256']))
            items[f'{fid}:{arm}'] = (path, entry['sha256'])
    if len(items) != 75:
        raise ValueError('wrong frozen inventory')
    model, fbx = r233.load_r229(out)
    c3 = r233.spans
    rounds, official = [], {}
    state = {'head': head, 'r233': REV, 'status': 'inconclusive', 'rounds': rounds, 'official_rows': official}
    start = phase = time.monotonic()
    projection = ('flag', 'spans_m', 'excess_m')
    expected = {f'corpus:{k}': v for k, v in baseline['corpus'].items()} | baseline['arms']
    try:
        for rnd in range(1, 4):
            rows = {}
            rounds.append(rows)
            for key, (path, digest) in items.items():
                if time.monotonic() - phase > 120:
                    raise TimeoutError('census cap')
                checked(path, digest)
                pair = {}
                for label, measure in [('c3', c3), ('c4', area_spans)]:
                    r233.__dict__['spans'] = measure
                    pair[label] = r233.c3_zip(model, fbx, path)
                checked(path, digest)
                rows[key] = pair
                if any(pair['c3'][k] != expected[key][k] for k in projection):
                    raise ValueError(f'c3 parity mismatch: {key}')
            print(f'census round {rnd} ({time.monotonic() - phase:.1f}s)', flush=True)
        state['census_wall_s'] = round(time.monotonic() - phase, 3)
        if any(rows != rounds[0] for rows in rounds[1:]):
            raise ValueError('unstable readback')
        phase = time.monotonic()
        for rnd in range(1, 4):
            reports = out / 'runs' / f'r{rnd}'
            reports.mkdir(parents=True)
            for fid, fixture in fixtures.items():
                for arm in r233.OFFICIAL_ARMS:
                    left = 600 - (time.monotonic() - phase)
                    if left <= 0:
                        raise TimeoutError('official cap')
                    key = f'{fid}:{arm}'
                    path, digest = items[key]
                    assert list(path.parent.iterdir()) == [path], key
                    checked(path, digest)
                    rep = reports / f'{fid}_{arm}.json'
                    t0 = time.monotonic()
                    with rep.open('wb') as so, rep.with_suffix('.err').open('wb') as se:
                        proc = subprocess.run(['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(path),
                                               '--scene', '--profile', fixture['profile'], '--json'], cwd=ROOT,
                                              stdout=so, stderr=se, timeout=left, check=False)
                    checked(path, digest)
                    assert list(path.parent.iterdir()) == [path], key
                    vec = r233.stage_vector(rep)
                    official.setdefault(key, []).append({'vector': vec, 'rc': proc.returncode,
                                                         'wall_s': round(time.monotonic() - t0, 3)})
                    if vec != baseline['official'][key]['vector_r1'] or proc.returncode not in (0, 1):
                        raise ValueError(f'official parity mismatch: {rnd} {key} {vec} (rc {proc.returncode})')
            print(f'official round {rnd} ({time.monotonic() - phase:.1f}s)', flush=True)
        state['official_wall_s'] = round(time.monotonic() - phase, 3)
        assert git('rev-parse', 'HEAD').decode().strip() == head and not git('status', '--porcelain')
        first = rounds[0]
        flags = {key: row['c4']['flag'] for key, row in first.items()}
        if None in flags.values() or first['F3:C']['c3']['spans_m'] == first['F3:C']['c4']['spans_m']:
            raise ValueError('no active accepted witness or unmeasured row')
        state['span_changes'] = {key: sum(a != b for a, b in zip(row['c3']['spans_m'], row['c4']['spans_m']))
                                 for key, row in first.items()}
        state['corpus_flags'] = [k for k, flag in flags.items() if k.startswith('corpus:') and flag]
        state['clean_flags'] = [f'{f}:{a}' for f in fixtures for a in ('C', 'R', 'P03') if flags[f'{f}:{a}']]
        state['bad_missed'] = [f'{f}:{a}' for f in fixtures for a in r233.BAD if not flags[f'{f}:{a}']]
        counts = {key: [sum(status == 'fail' for status in row['vector'].values()) for row in values]
                  for key, values in official.items()}
        state['official_summary'] = {}
        for key, vals in counts.items():
            comp = counts[key.split(':')[0] + ':C']
            deltas = [v - c for v, c in zip(vals, comp)]
            state['official_summary'][key] = {'counts': vals, 'median': statistics.median(vals),
                                              'paired_delta_range': [min(deltas), max(deltas)]}
        state['status'] = 'complete'
        state['hypothesis'] = 'refuted' if any(state[k] for k in ('corpus_flags', 'clean_flags', 'bad_missed')) else 'confirmed'
    except (TimeoutError, subprocess.TimeoutExpired):
        state['status'] = 'budget_stop'
        raise
    except Exception as exc:
        state['error'] = repr(exc)
        raise
    finally:
        state['wall_s'] = round(time.monotonic() - start, 3)
        write(out / 'receipt.json', state)
    print(state['hypothesis'], 'flags:', len(state['corpus_flags']), len(state['clean_flags']),
          'bad missed:', len(state['bad_missed']), flush=True)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
