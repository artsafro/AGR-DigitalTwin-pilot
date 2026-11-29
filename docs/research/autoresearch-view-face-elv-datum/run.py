"""#192 OBSERVE: PDF datum against frozen #145 face proposals."""
import argparse
from collections import Counter, defaultdict
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import monotonic

import pymupdf
from dt_ai.album import binding as B, reader as R

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
BASE = 'e8faa2974b863921a51a4d1c7b0150ea005a16cf'
R191 = '455c56ee4e1745b3acb6f9da4e78e72ef76dea32'
ELV = 'docs/research/autoresearch-view-face-elv/'


def sha(raw):
    return sha256(raw).hexdigest()


def blob(rev, path):
    return subprocess.check_output(['git', 'show', f'{rev}:{path}'], cwd=ROOT)


def load(raw, path):
    ns = {'__file__': path, '__name__': '_pinned_research'}
    exec(compile(raw, path, 'exec'), ns)
    return ns


@cache
def estimator():
    path = 'docs/research/autoresearch-view-face-psu275-datum/run.py'
    raw = blob(R191, path)
    if sha(raw) != '72493ad712f86ed49963ff4ec833faa7d607da7d9902ed093a09cb9d8db360c7':
        raise ValueError('#191 estimator mismatch')
    return load(raw, path)['theil_sen']


def tip_owner(boxes, x, y):
    hits = [name for name, (x0, y0, x1, y1) in boxes.items()
            if x0 - 50 <= x <= x1 + 50 and y0 - 12 <= y <= y1 + 12]
    return hits[0] if len(hits) == 1 else None


def page_marks(page):
    _, segments, raw = R._primitives(page)
    runs = R._text_runs(pymupdf, page)
    numeric = [(v, r) for r in runs if (v := R.parse_level_text(r.text)) is not None]
    tips = B._level_tips(segments, max([15.0] + [2.0 * r.size for _, r in numeric]))
    spot_segments = list(segments)
    for x0, y0, x1, y1 in B._rects(raw):
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        spot_segments.extend(R.Segment(a, b, 0.0, None, -1)
                             for a, b in zip(corners, corners[1:] + corners[:1]))
    claims = []
    for value, run in numeric:
        if not B._spot_box(run, spot_segments, runs):
            points = B._level_line(run, segments, tips)
            if len(points) == 1:
                claims.append((value, points[0]))
    count = Counter(point for _, point in claims)
    return [(v, x, y) for v, (x, y) in claims if count[(x, y)] == 1]


def states(marks, box, scale):
    x0, y0, x1, y1 = box
    variants = {'clean': marks, 'mirror': [(v, x0 + x1 - x, y) for v, x, y in marks],
                'flip': [(v, x, y0 + y1 - y) for v, x, y in marks], 'erase': []}
    result = {}
    for kind, moved in variants.items():
        changed = len(marks) if kind == 'erase' else sum(a != b for a, b in zip(marks, moved, strict=True))
        points = {} if scale is None else {
            (round(v, 3), round(x / scale, 2), round(-y / scale, 2)): (v, -y / scale) for v, x, y in moved
        }
        distinct = len({v for v, _ in points.values()})
        slope = estimator()([(y, v) for v, y in points.values()]) if distinct >= 3 else None
        result[kind] = dict(changed=changed, marks=len(moved), distinct=distinct,
                            passed=slope is not None and 0.9 <= slope <= 1.1,
                            slope=None if slope is None else round(slope, 8))
    return result


def inputs(pdf):
    files = {k: blob(BASE, ELV + k) for k in ('fixture.json', 'receipt.json', 'run.py')}
    for path, live in [('src/dt_ai/album/reader.py', R.__file__), ('src/dt_ai/album/binding.py', B.__file__),
                       ('uv.lock', ROOT / 'uv.lock')]:
        files[path] = blob(BASE, path)
        if Path(live).read_bytes().replace(b'\r\n', b'\n') != files[path]:
            raise ValueError(f'Changed support: {path}')
    fx = json.loads(files['fixture.json'])
    source = fx['inputs']['pdf']
    files['pdf'] = (pdf or Path(source['path'])).read_bytes()
    if sha(files['pdf']) != source['sha256']:
        raise ValueError('ELV PDF digest mismatch')
    estimator()
    pins = {k: sha(v) for k, v in files.items()}
    pins.update(candidate=sha(HERE.read_bytes()), base=BASE, gate_rev=R191, pymupdf=pymupdf.VersionBind)
    return fx, files, pins


def measure(fx, files):
    pages, output = defaultdict(dict), {}
    for name, view in fx['views'].items():
        pages[view['page']][name] = view['box_pt']
    baseline = {(r['view'], r['case']): r for r in json.loads(files['receipt.json'])['rows']}
    get_scale = load(files['run.py'], ELV + 'run.py')['scale_pt_per_m']
    with pymupdf.open(stream=files['pdf'], filetype='pdf') as doc:
        for number, boxes in pages.items():
            page, routed = doc[number - 1], defaultdict(list)
            for v, x, y in page_marks(page):
                owner = tip_owner(boxes, x, y)
                if owner is not None:
                    routed[owner].append((v, x, y))
            for name, box in boxes.items():
                view = fx['views'][name]
                clean, mirror = baseline[name, view['kind']], baseline.get((name, 'mirror'))
                scale = get_scale(page, view) if 'scale' in view else None
                if (scale is not None and round(scale, 4) != clean['pt_per_m']) or (
                        clean['gt_az'], clean['page']) != (view['gt_az'], number):
                    raise ValueError(f'#145 parity failed: {name}')
                marks = sorted(routed[name])
                gates = states(marks, box, scale)
                picks = {}
                for kind, g in gates.items():
                    prior = mirror if kind == 'mirror' else clean
                    picks[kind] = prior['pick'] if prior and g['passed'] else None
                output[name] = dict(clean_A=clean, mirror_A=mirror, B=picks, gates=gates, marks=marks,
                                    scale=None if scale is None else round(scale, 4))
    return output


def grade(rows):
    clean = dict(correct=0, wrong=0, abstain=0)
    injections = {k: Counter() for k in ('flip', 'erase', 'mirror')}
    for row in rows.values():
        a, b = row['clean_A'], row['B']['clean']
        clean['abstain' if b is None else 'correct' if b == a['gt_az'] else 'wrong'] += 1
        for kind, counts in injections.items():
            prior = row['mirror_A'] if kind == 'mirror' else a
            g = row['gates'][kind]
            counts['changed' if g['changed'] else 'not_exercised'] += 1
            if prior is not None and prior['pick'] is not None and g['changed']:
                counts['answered' if row['B'][kind] is not None else 'vetoed'] += 1
            if g['changed'] and g['passed']:
                counts['gate_passed'] += 1
    witness = rows['p23 frag D-G']
    ok = (clean == dict(correct=6, wrong=0, abstain=4)
          and witness['B']['clean'] == witness['clean_A']['gt_az']
          and witness['gates']['flip']['changed'] > 0
          and all(not injections[k]['gate_passed'] for k in ('flip', 'erase')))
    return ok, clean, injections


def encode(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out', type=Path)
    ap.add_argument('--pdf', type=Path)
    ap.add_argument('--pair', type=int, choices=(1, 2, 3))
    args = ap.parse_args()
    start = monotonic()
    fx, files, pins = inputs(args.pdf)
    if args.pair:
        with (args.out / f'pair-{args.pair}.json').open('xb') as handle:
            handle.write(encode(measure(fx, files)))
        return
    args.out.mkdir(parents=True, exist_ok=False)
    times, hashes, status = [], [], 'finished'
    for i in (1, 2, 3):
        then = monotonic()
        left = 300 - (then - start)
        if left <= 0:
            status = 'budget_stop'
            break
        cmd = [sys.executable, str(HERE), str(args.out), '--pair', str(i)]
        if args.pdf is not None:
            cmd += ['--pdf', str(args.pdf)]
        try:
            subprocess.run(cmd, check=True, timeout=min(90, left))
        except subprocess.TimeoutExpired:
            status = 'pair_timeout'
        except subprocess.CalledProcessError:
            status = 'pair_error'
        times.append(round(monotonic() - then, 6))
        print(f'Pair {i}: {times[-1]:.3f}s {status}', flush=True)
        if status != 'finished':
            break
        hashes.append(sha((args.out / f'pair-{i}.json').read_bytes()))
        if i == 1 and monotonic() - start + 3 * times[-1] > 300:
            status = 'budget_stop'
            break
    if inputs(args.pdf)[2] != pins:
        raise ValueError('Input drift')
    stable = len(hashes) == 3 and len(set(hashes)) == 1
    if status == 'finished' and not stable:
        status = 'pair_drift'
    rows = json.loads((args.out / 'pair-1.json').read_bytes()) if hashes else None
    ok, clean, injections = grade(rows) if rows is not None else (False, None, None)
    receipt = dict(status=status, hypothesis=('confirmed' if ok else 'refuted') if stable else 'inconclusive',
                   pins=pins, pair_sha256=hashes, pair_s=times, total_s=round(monotonic() - start, 6),
                   median_s=median(times) if stable else None, spread_s=round(max(times)-min(times), 6) if stable else None,
                   clean_B=clean, injections=injections, rows=rows)
    (args.out / 'receipt.json').write_bytes(encode(receipt))
    print({k: receipt[k] for k in ('status', 'hypothesis', 'clean_B', 'median_s', 'spread_s')})


if __name__ == '__main__':
    main()
