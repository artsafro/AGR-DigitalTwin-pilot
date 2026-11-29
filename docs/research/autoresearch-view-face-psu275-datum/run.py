"""#191: native datum gate (level-mark slope) on the unchanged #190 bounded line matcher."""

import argparse
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import runpy
import shutil
from statistics import median
import subprocess
import sys
from time import monotonic

RESEARCH = 'docs/research/'
R190 = '0c642cfe075695c275240eb1070b7099b96c59b8'
R190_SHA = '7c579f6bfd8308658262281948757fd06846ee43f21db75d515828c559290a28'
R190_COMPARISON = '56432107730c3a2bca1869090566657ea0b844b4c0137a77e529b02a16b35a0e'
LEVEL = re.compile(r'^([+\-±]?)(\d{1,3})[.,](\d{3})$')
Y0, Y1 = -345, -258
PAIR_S, TOTAL_S = 1200, 3600


def level_value(text):
    match = LEVEL.match(text.strip())
    if not match:
        return None
    sign, whole, frac = match.groups()
    value = int(whole) + int(frac) / 1000
    return -value if sign == '-' else value


def theil_sen(points):
    slopes = sorted((v1 - v0) / (y1 - y0) for (v0, y0), (v1, y1) in combinations(points, 2) if y1 != y0)
    return median(slopes) if slopes else None


def datum_gate(marks, kind, left, right):
    """marks: (value, y, x) in metres; the injection gets the raster's geometric operation."""
    if not marks:
        return dict(passed=False, slope=None, distinct=0, marks=0)
    moved = [(v, Y0 + Y1 - y if kind == 'flip' else y, left + right - x if kind == 'mirror' else x)
             for v, y, x in marks]
    slope = theil_sen([(v, y) for v, y, _ in moved])
    distinct = len({v for v, _, _ in moved})
    return dict(passed=distinct >= 3 and slope is not None and 0.9 <= slope <= 1.1,
                slope=None if slope is None else round(slope, 6), distinct=distinct, marks=len(moved))


def level_marks(doc):
    seen = set()
    for ent in doc.modelspace().query('ACAD_PROXY_ENTITY'):
        if ent.dxf.layer != 'СПДС_СИМВОЛЫ':
            continue
        texts = [v for v in ent.virtual_entities() if v.dxftype() == 'TEXT']
        if len(texts) != 1:
            continue
        value = level_value(texts[0].dxf.text)
        if value is None:
            continue
        x, y = texts[0].dxf.insert[0] / 1000, texts[0].dxf.insert[1] / 1000
        key = (round(value, 3), round(x, 2), round(y, 2))
        if key not in seen:
            seen.add(key)
            yield value, y, x


def gated(rows, gates):
    out = []
    for row in rows:
        ok = gates[row['title']][row['kind']]['passed']
        out.append(dict(row, A=row['A'] if ok else None, B=row['B'] if ok else None))
    return out


def measure(out, pair):
    r190 = runpy.run_path(str(out / 'r190.py'))
    historical = runpy.run_path(str(out / 'historical.py'))
    start = monotonic()
    r190['measure'](out, pair)
    r190_time = monotonic() - start
    historical['require'](out / f'comparison-{pair}.json', R190_COMPARISON)
    start = monotonic()
    import ezdxf  # cad extra; fresh read of the staged, hash-checked DXF
    marks = list(level_marks(ezdxf.readfile(out / 'fasady_noobj.dxf')))
    gates, used = {}, {}
    for idx, (title, _truth, left, right) in enumerate(historical['VIEWS']):
        left = 2240 if idx == 0 else left
        inside = sorted(m for m in marks if left <= m[2] < right and Y0 <= m[1] <= Y1)
        used[title] = [list(m) for m in inside]
        gates[title] = {kind: datum_gate(inside, kind, left, right) for kind in ('clean', 'mirror', 'flip')}
    historical['write_json'](out / f'datum-{pair}.json', dict(gates=gates, marks=used, total_marks=len(marks)))
    historical['write_json'](out / f'datum-timing-{pair}.json',
                             dict(r190_s=round(r190_time, 3), datum_s=round(monotonic() - start, 3)))


def series(out):
    start = monotonic()
    out.mkdir(parents=True, exist_ok=False)
    raw = subprocess.check_output(['git', 'show', f'{R190}:{RESEARCH}autoresearch-view-face-psu275-axis/run.py'])
    if sha256(raw).hexdigest() != R190_SHA:
        raise ValueError('Changed #190 driver blob')
    (out / 'r190.py').write_bytes(raw)
    r190 = runpy.run_path(str(out / 'r190.py'))
    # #190 preflight, unchanged: pinned #188 driver, #189 reference, inputs and scorer blobs.
    (out / 'historical.py').write_bytes(r190['checked_blob'](r190['OLD'], 'autoresearch-view-face-psu275-lines/run.py',
                                                             r190['OLD_SHA']))
    ref = r190['checked_blob'](r190['REF'], 'autoresearch-view-face-psu275-lines-r189/receipt.json', r190['REF_SHA'])
    (out / 'reference.json').write_bytes(ref)
    reference = json.loads(ref)
    old = runpy.run_path(str(out / 'historical.py'))
    require, digest, write_json = (old[name] for name in ('require', 'digest', 'write_json'))
    manifest = old['SOURCE'] / 'SHA256SUMS.txt'

    def preflight(copy):
        require(manifest, reference['source_manifest_sha256'])
        require(old['BLENDER'], reference['blender_sha256'])
        require(Path('uv.lock'), reference['lock_sha256'])
        for name, h in reference['input_sha256'].items():
            require(old['SOURCE'] / name, h)
            if copy:
                shutil.copyfile(old['SOURCE'] / name, out / name)
            require(out / name, h)

    preflight(True)
    for name, (rev, directory) in r190['ARTIFACTS'].items():
        (out / name).write_bytes(r190['checked_blob'](old[rev], f'{directory}/{name}',
                                                      reference['engineering_sha256'][name]))
    times, hashes = [], []
    status, error = 'finished', None
    for pair in (1, 2, 3):
        then = monotonic()
        remaining = TOTAL_S - (then - start)
        if remaining <= 0:
            status = 'budget_stop'
            break
        try:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), str(out), '--pair', str(pair)],
                           check=True, timeout=min(PAIR_S, remaining))
        except subprocess.TimeoutExpired:
            status = 'pair_timeout'
        except subprocess.CalledProcessError as exc:
            status, error = 'pair_error', exc.returncode
        elapsed = monotonic() - then
        times.append(round(elapsed, 3))
        print(f'Pair {pair}: {elapsed:.3f}s ({status})', flush=True)
        if status != 'finished':
            break
        hashes.append(digest(out / f'datum-{pair}.json'))
        if pair == 1 and monotonic() - start + 2 * 1.5 * elapsed > TOTAL_S:
            status = 'budget_stop'
            break
    preflight(False)
    hypothesis, summaries, datum = 'inconclusive', None, None
    if hashes:
        rows = json.loads((out / 'comparison-1.json').read_bytes())['candidate']['rows']
        datum = json.loads((out / 'datum-1.json').read_bytes())
        rows_gated = gated(rows, datum['gates'])
        summaries = {name: {arm: old['summarize'](data, arm) for arm in ('A', 'B')}
                     for name, data in (('bounded', rows), ('bounded+datum', rows_gated))}
        preserved = {r['title']: ('not_exercised' if r['B'] is None else g['B'] == r['B'])
                     for r, g in zip(rows, rows_gated) if r['kind'] == 'clean'}
        summaries['clean_B_preserved'] = preserved
    if status == 'finished' and summaries:
        b = summaries['bounded+datum']['B']
        if len(hashes) != 3 or len(set(hashes)) != 1:
            status = 'nonidentical_repeats'
        elif b['injected']['not_exercised'] or any(not datum['gates'][t]['clean']['marks'] for t in datum['gates']):
            status = 'primary_or_control_not_exercised'
        else:
            hypothesis = ('confirmed' if b['clean']['correct'] >= 2 and not b['clean']['wrong']
                          and not b['injected']['answered'] else 'refuted')
    write_json(out / 'receipt.json', dict(
        status=status, error=error, hypothesis=hypothesis, pair_seconds=times,
        median_s=median(times) if times else None,
        spread_s=round(max(times) - min(times), 3) if len(times) == 3 else None,
        total_s=round(monotonic() - start, 3), datum_sha256=hashes, datum=datum, summaries=summaries,
        r190_sha256=R190_SHA, r190_comparison_sha256=R190_COMPARISON, runner_sha256=digest(Path(__file__)),
        head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()))
    print(hypothesis, status, out / 'receipt.json', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--pair', type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    (series(args.out.resolve()) if args.pair is None else measure(args.out.resolve(), args.pair))
