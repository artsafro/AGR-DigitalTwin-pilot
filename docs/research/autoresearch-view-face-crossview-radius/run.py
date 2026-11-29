"""Standalone OBSERVE runner for #194 (reuses #193's pinned cross-view scorer)."""
import argparse
import hashlib
import json
import subprocess
from functools import partial
from pathlib import Path
from statistics import median
from time import monotonic
from typing import Any

PREV = '6eb056443925b5ef064575faf558143303530be2'
PREV_DIR = 'docs/research/autoresearch-view-face-crossview'
ELV = '7f175843008e83a54b2216b2fab47d734dd05656'
ELV_DIR = 'docs/research/autoresearch-view-face-elv'
BASE = 'e8faa2974b863921a51a4d1c7b0150ea005a16cf'
PDF = Path('G:/Мой диск/AGR-evidence/145-view-face-elv/run1/elv.pdf')
PDF_SHA = '49c105275ea56f16f9f281b3586876818215d99544d82644a5aab8e1cfba9545'


def git_blob(rev, path):
    return subprocess.run(['git', 'show', f'{rev}:{path}'], check=True, capture_output=True).stdout


def scorer(radius, blob=None):
    path = f'{PREV_DIR}/run.py'
    namespace: dict[str, Any] = {'__name__': 'crossview193'}
    exec(compile(git_blob(PREV, path) if blob is None else blob, path, 'exec'), namespace)
    namespace['NOMINAL'] = ()  # #193 B is out of scope
    namespace['dilate'] = partial(namespace['dilate'], r=radius)
    return namespace


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode('utf-8')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def measure(arm, pdf, elv, fixture):
    rows, parity = arm['measure'](pdf, elv, fixture)
    return json.loads(encoded([r for r in rows if r['variant'] == 'A'])), parity


def compare(baseline, candidate, fixture):
    metadata = ('variant', 'view', 'gt_az', 'case', 'group', 'width_m', 'changed_pixels')
    sides = {key: view['gt_az'] for key, view in fixture['views'].items()}
    result = []
    for a, b in zip(baseline, candidate, strict=True):
        if any(a[key] != b[key] for key in metadata) or a['per_ref'].keys() != b['per_ref'].keys():
            raise ValueError('query or reference inventory drift')
        changed = sum(a['per_ref'][key][0] != b['per_ref'][key][0] for key in a['per_ref'])
        dropped = sum(sides[key] == a['gt_az'] for key in a['per_ref'])
        result.append(dict(
            view=a['view'], case=a['case'], changed_scores=changed,
            changed_argmax_offsets=sum(a['per_ref'][key][1] != b['per_ref'][key][1] for key in a['per_ref']),
            score_effect='exercised' if changed else 'not_exercised',
            absent_dropped_refs=dropped,
            absent_injection='exercised' if dropped else 'not_exercised',
            mirror_changed_pixels=a['changed_pixels'],
        ))
    return result


def assess(a, b):
    clean = [r for r in b if r['group'] != 'mirror']
    control = {(r['view'], r['case']) for r in a
               if r['view'].startswith('p18') and r['view'].endswith('I-A')
               and r['group'] == 'synthetic_crop' and r['outcome'] == 'correct'}
    if not control:
        raise ValueError('historical p18 I-A control missing')
    return dict(
        p23_correct=any(r['view'] == 'p23 frag D-G' and r['outcome'] == 'correct' for r in clean),
        p20_abstains=all(r['outcome'] == 'abstain' for r in clean if r['group'] == 'fragment_top_cut'),
        crops_quota=sum(r['group'] == 'synthetic_crop' and r['outcome'] == 'correct' for r in clean) >= 29,
        clean_zero_wrong=all(r['outcome'] != 'wrong' for r in clean),
        absent_zero_wrong=all(r['absent_outcome'] == 'abstain' for r in clean),
        control_survives=any((r['view'], r['case']) in control and r['outcome'] == 'correct' for r in clean),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--pdf', type=Path, default=PDF)
    args = parser.parse_args()
    t0 = monotonic()
    if sha(args.pdf.read_bytes()) != PDF_SHA or Path('uv.lock').read_bytes().replace(b'\r\n', b'\n') != git_blob(BASE, 'uv.lock'):
        raise ValueError('PDF or locked dependencies differ from frozen inputs')

    inputs = {
        'crossview_run': git_blob(PREV, f'{PREV_DIR}/run.py'),
        'crossview_receipt': git_blob(PREV, f'{PREV_DIR}/receipt.json'),
        'elv_run': git_blob(ELV, f'{ELV_DIR}/run.py'),
        'elv_fixture': git_blob(ELV, f'{ELV_DIR}/fixture.json'),
        'lock': git_blob(BASE, 'uv.lock'),
    }
    hist = json.loads(inputs['crossview_receipt'])
    expected = [r for r in hist['rows'] if r['variant'] == 'A']
    fixture = json.loads(inputs['elv_fixture'])
    elv: dict[str, Any] = {'__name__': 'elv145', '__file__': f'{ELV_DIR}/run.py'}
    exec(compile(inputs['elv_run'], f'{ELV_DIR}/run.py', 'exec'), elv)
    baseline, candidate = (scorer(radius, inputs['crossview_run']) for radius in (2, 1))
    args.out.mkdir(parents=True, exist_ok=False)
    walls, hashes = [], []
    a, b = [], []
    status = 'finished'
    for index in range(1, 4):
        start = monotonic()
        a, a_parity = measure(baseline, args.pdf, elv, fixture)
        b, b_parity = measure(candidate, args.pdf, elv, fixture)
        parity_ok = len(a) == 69 and a == expected and a_parity == b_parity == hist['parity']
        payload = encoded(dict(baseline=a, candidate=b, extraction=a_parity,
                               parity_ok=parity_ok, changes=compare(a, b, fixture)))
        walls.append(round(monotonic() - start, 3))
        hashes.append(sha(payload))
        (args.out / f'pair-{index}.json').write_bytes(payload)
        print(f'Pair {index}: {walls[-1]} s; historical parity={parity_ok}; SHA-256={hashes[-1]}', flush=True)
        elapsed = monotonic() - t0
        if not parity_ok or len(set(hashes)) != 1:
            status = 'inconclusive_parity'
        elif walls[-1] > 150 or elapsed > 540:
            status = 'inconclusive_timeout'
        elif index == 1 and elapsed + 2 * 1.5 * walls[0] > 540:
            status = 'inconclusive_forecast'
        if status != 'finished':
            break

    if sha(args.pdf.read_bytes()) != PDF_SHA:
        raise ValueError('PDF changed during run')
    checks = assess(a, b) if status == 'finished' else None
    result = 'inconclusive' if checks is None else 'confirmed' if all(checks.values()) else 'refuted'
    receipt = dict(status=status, hypothesis=result, checks=checks, pdf_sha256=PDF_SHA,
                   inputs={key: sha(value) for key, value in inputs.items()},
                   run_py_git_lf_sha256=sha(Path(__file__).read_bytes().replace(b'\r\n', b'\n')),
                   radii_px=[2, 1], walls_s=walls, median_s=median(walls),
                   spread_s=round(max(walls) - min(walls), 3), total_s=round(monotonic() - t0, 3),
                   pair_sha256=hashes, baseline=baseline['summarize'](a), candidate=candidate['summarize'](b))
    (args.out / 'receipt.json').write_bytes(encoded(receipt) + b'\n')
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
