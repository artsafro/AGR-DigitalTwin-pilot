"""#193 OBSERVE: cross-view localisation - ELV fragments/crops matched to the album's own full elevations (2D lines).

Research only; no product code, no delivery edits, no model. Replay from the repository root (pilot host):
    uv run --offline --extra pdf-review python docs/research/autoresearch-view-face-crossview/run.py <new_out_dir> [--pdf <copy>] [--pairs 3]
Contract: docs/research/autoresearch-view-face-crossview.md (frozen before scoring).
"""
import hashlib
import json
import runpy
import subprocess
import sys
from collections import Counter
from pathlib import Path
from time import monotonic

import numpy as np
import pymupdf

BASE_REV = 'e8faa2974b863921a51a4d1c7b0150ea005a16cf'
ELV_REV = '7f175843008e83a54b2216b2fab47d734dd05656'
ELV_DIR = 'docs/research/autoresearch-view-face-elv'
DIL = 2            # 5x5 square = +-2 px = 0.2 m
MIN_WIN_PX = 20
MIN_SCORE, MARGIN = 0.30, 0.10
NOMINAL = (10, 20, 25, 50, 75, 100, 150, 200, 250, 300, 400, 500)
PT_PER_M_1 = 72 / 0.0254   # 2834.645669 pt per m at 1:1
BUDGET_PAIR_S, BUDGET_TOTAL_S = 120.0, 420.0


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def git_show(rev, path):
    return subprocess.run(['git', 'show', f'{rev}:{path}'], check=True, capture_output=True).stdout


def dilate(mask, r=DIL):
    """Square dilation clipped to the array (dil(Q) stays inside Q's window)."""
    h, w = mask.shape
    p = np.pad(mask, r)
    out = np.zeros_like(mask)
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            out |= p[dy:dy + h, dx:dx + w]
    return out


def conv_full(a, b):
    shape = (a.shape[0] + b.shape[0] - 1, a.shape[1] + b.shape[1] - 1)
    fa = np.fft.rfft2(a.astype(np.float64), shape)
    fb = np.fft.rfft2(b.astype(np.float64), shape)
    return np.rint(np.fft.irfft2(fa * fb, shape)).astype(np.int64)


def pair_score(q, v):
    """Max over integer translations of the harmonic mean of forward/reverse 0.2 m hit fractions."""
    nq = int(q.sum())
    if nq == 0 or not v.any():
        return 0.0, None
    qf = q[::-1, ::-1]
    c1 = conv_full(dilate(v), qf)                       # Q pixels on dil(V)
    c2 = conv_full(v, dilate(q)[::-1, ::-1])            # V pixels inside dil(Q)
    n = conv_full(v, np.ones_like(q))                   # V pixels inside Q's window
    f = c1 / nq
    r = np.where(n >= MIN_WIN_PX, c2 / np.maximum(n, 1), 0.0)
    s = np.where((f > 0) & (r > 0), 2 * f * r / np.maximum(f + r, 1e-12), 0.0)
    k = int(np.argmax(s))
    iy, ix = divmod(k, s.shape[1])
    # translation of Q's top-left in V pixels
    return float(round(s.flat[k], 6)), (int(iy - (q.shape[0] - 1)), int(ix - (q.shape[1] - 1)))


def decide(side):
    """side: {az: score}; #140 rule (score >= 0.30, margin >= 0.10 over best other side)."""
    if not side:
        return None, None
    ranked = sorted(side.items(), key=lambda kv: (-kv[1], kv[0]))
    best_az, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = round(best - second, 6)
    if best >= MIN_SCORE and margin >= MARGIN:
        return best_az, margin
    return None, margin


def side_scores(per_ref, refs, drop_az=None):
    side = {}
    for title, (score, _) in per_ref.items():
        az = refs[title]['gt_az']
        if az == drop_az:
            continue
        side[az] = max(side.get(az, 0.0), score)
    return side


def outcome(pick, gt):
    return 'abstain' if pick is None else 'correct' if pick == gt else 'wrong'


def tall_cut(elv, img, res, tall_m):
    occupied_rows = np.where(img.any(0), img.argmax(0), img.shape[0])
    span = np.flatnonzero((img.shape[0] - occupied_rows) * res >= tall_m)
    x0 = int(span[0]) if len(span) else 0
    x1 = int(span[-1]) + 1 if len(span) else img.shape[1]
    return x0, x1


def rows_for(query, gt, refs, ref_imgs, exclude=None):
    per_ref = {t: pair_score(query, im) for t, im in ref_imgs.items() if t != exclude}
    side = side_scores(per_ref, refs)
    pick, margin = decide(side)
    side_abs = side_scores(per_ref, refs, drop_az=gt)
    pick_abs, margin_abs = decide(side_abs)
    best_ref = max(per_ref.items(), key=lambda kv: (kv[1][0], kv[0]))
    return dict(per_ref={t: [s, off] for t, (s, off) in per_ref.items()},
                side={str(k): v for k, v in sorted(side.items())}, pick=pick, margin=margin,
                outcome=outcome(pick, gt), best_ref=best_ref[0], best_offset_px=best_ref[1][1],
                absent_side={str(k): v for k, v in sorted(side_abs.items())}, absent_pick=pick_abs,
                absent_margin=margin_abs, absent_outcome='abstain' if pick_abs is None else 'wrong')


def measure(pdf_path, elv, fx):
    res, dec = fx['res_m'], fx['decision']
    doc = pymupdf.open(pdf_path)
    full = {t: v for t, v in fx['views'].items() if v['kind'] == 'full'}
    raw, ref_imgs, parity = {}, {}, {}
    for title, v in fx['views'].items():
        page = doc[v['page'] - 1]
        s = elv['scale_pt_per_m'](page, v)
        seg = elv['segments'](page, v['box_pt'], s)
        img = elv['raster_view'](seg, res)
        x0, x1 = tall_cut(elv, img, res, dec['tall_m'])
        raw[title] = (img, x0, x1)
        parity[title] = dict(pt_per_m=round(s, 4), width_m=round((x1 - x0) * res, 1), segments=len(seg))
        if title in full:
            ref_imgs[title] = img[:, x0:x1]
    rows = []
    for title, v in fx['views'].items():
        img, x0, x1 = raw[title]
        width = x1 - x0
        for kind, offset, length in elv['cases'](v['kind'], width, fx['partials']):
            if kind in ('full', 'mirror'):
                continue              # full views are references; their mirrors are not queries here
            q = img[:, x0 + offset:x0 + offset + length]
            row = dict(variant='A', view=title, gt_az=v['gt_az'], case=kind,
                       group='synthetic_crop' if kind.startswith('partial') else v['kind'],
                       width_m=round(length * res, 1), changed_pixels=None)
            row.update(rows_for(q, v['gt_az'], full, ref_imgs, exclude=title if v['kind'] == 'full' else None))
            rows.append(row)
        if v['kind'] != 'full':
            q = img[:, x0:x1]
            m = q[:, ::-1]
            row = dict(variant='A', view=title, gt_az=v['gt_az'], case='mirror', group='mirror',
                       width_m=round(width * res, 1), changed_pixels=int(np.count_nonzero(q != m)))
            row.update(rows_for(m, v['gt_az'], full, ref_imgs))
            rows.append(row)
            # Variant B: label-free nominal scale search on the query
            page = doc[v['page'] - 1]
            best = {}
            for n in NOMINAL:
                sn = PT_PER_M_1 / n
                segn = elv['segments'](page, v['box_pt'], sn)
                if len(segn) == 0:
                    continue
                imgn = elv['raster_view'](segn, res)
                a, b = tall_cut(elv, imgn, res, dec['tall_m'])
                qn = imgn[:, a:b]
                for t, im in ref_imgs.items():
                    sc = pair_score(qn, im)
                    az = full[t]['gt_az']
                    key = (sc[0], -n)
                    if az not in best or key > best[az][0]:
                        best[az] = (key, n, t, sc[1])
            side = {az: val[0][0] for az, val in best.items()}
            pick, margin = decide(side)
            side_abs = {az: s for az, s in side.items() if az != v['gt_az']}
            pick_abs, margin_abs = decide(side_abs)
            rows.append(dict(variant='B', view=title, gt_az=v['gt_az'], case=v['kind'], group=v['kind'],
                             side={str(az): side[az] for az in sorted(side)},
                             side_scale_ref={str(az): [best[az][1], best[az][2], best[az][3]] for az in sorted(best)},
                             pick=pick, margin=margin, outcome=outcome(pick, v['gt_az']),
                             absent_side={str(az): side_abs[az] for az in sorted(side_abs)}, absent_pick=pick_abs,
                             absent_margin=margin_abs, absent_outcome='abstain' if pick_abs is None else 'wrong'))
    return rows, parity


def summarize(rows):
    out = {}
    for variant in ('A', 'B'):
        for g in ('fragment', 'fragment_top_cut', 'synthetic_crop', 'mirror'):
            sel = [r for r in rows if r['variant'] == variant and r['group'] == g]
            if not sel:
                continue
            c = Counter()
            a = Counter()
            for r in sel:
                if g == 'mirror' and not r['changed_pixels']:
                    c['not_exercised'] += 1
                    continue
                c[r['outcome']] += 1
                a[r['absent_outcome']] += 1
            ans = c['correct'] + c['wrong']
            out[f'{variant}:{g}'] = dict(correct=c['correct'], wrong=c['wrong'], abstain=c['abstain'],
                                         not_exercised=c['not_exercised'],
                                         precision=round(c['correct'] / ans, 4) if ans else None,
                                         absent_truth=dict(wrong=a['wrong'], abstain=a['abstain']))
    return out


def verdict(rows, summary):
    a = [r for r in rows if r['variant'] == 'A' and r['group'] != 'mirror']
    p23 = next(r for r in a if r['view'] == 'p23 frag D-G')
    crops = summary['A:synthetic_crop']
    checks = dict(p23_correct=p23['outcome'] == 'correct',
                  clean_wrong_zero=sum(r['outcome'] == 'wrong' for r in a) == 0,
                  absent_wrong_zero=sum(r['absent_outcome'] == 'wrong' for r in a) == 0,
                  crops_correct_ge_16=crops['correct'] >= 16)
    b = [r for r in rows if r['variant'] == 'B']
    b23 = next(r for r in b if r['view'] == 'p23 frag D-G')
    checks_b = dict(p23_correct=b23['outcome'] == 'correct',
                    clean_wrong_zero=sum(r['outcome'] == 'wrong' for r in b) == 0,
                    absent_wrong_zero=sum(r['absent_outcome'] == 'wrong' for r in b) == 0)
    return dict(A=dict(checks=checks, H193='confirmed' if all(checks.values()) else 'refuted'),
                B=dict(checks=checks_b, result='confirmed' if all(checks_b.values()) else 'refuted'))


def main():
    out = Path(sys.argv[1]).resolve()
    pairs = int(sys.argv[sys.argv.index('--pairs') + 1]) if '--pairs' in sys.argv else 3
    if out.exists():
        raise SystemExit(f'output exists: {out}')
    out.mkdir(parents=True)
    t0 = monotonic()
    blobs = {name: git_show(ELV_REV, f'{ELV_DIR}/{name}') for name in ('run.py', 'fixture.json')}
    hist = json.loads(git_show(BASE_REV, f'{ELV_DIR}/receipt.json'))
    (out / 'elv_run.py').write_bytes(blobs['run.py'])
    elv = runpy.run_path(str(out / 'elv_run.py'))
    fx = json.loads(blobs['fixture.json'])
    pdf = Path(sys.argv[sys.argv.index('--pdf') + 1]) if '--pdf' in sys.argv else Path(fx['inputs']['pdf']['path'])
    pdf_sha = sha_bytes(pdf.read_bytes())
    if pdf_sha != fx['inputs']['pdf']['sha256']:
        raise ValueError('PDF SHA-256 mismatch')
    runs, walls, parities, status = [], [], [], 'finished'
    for pair in range(1, pairs + 1):
        t = monotonic()
        rows, parity = measure(pdf, elv, fx)
        walls.append(round(monotonic() - t, 3))
        runs.append(rows)
        parities.append(parity)
        (out / f'pair-{pair}.json').write_text(json.dumps(rows, ensure_ascii=False, sort_keys=True), encoding='utf-8')
        print(f'pair {pair}: {walls[-1]} s', flush=True)
        elapsed = monotonic() - t0
        if walls[-1] > BUDGET_PAIR_S:
            status = 'inconclusive_pair_timeout'
            break
        if pair < pairs and elapsed + 2 * 1.5 * walls[-1] > BUDGET_TOTAL_S:
            status = 'inconclusive_forecast'
            break
    keyed = [json.dumps(r, sort_keys=True, ensure_ascii=False) for r in runs]
    identical = len(keyed) == pairs and all(k == keyed[0] for k in keyed)
    ref = {}
    for r in hist['rows']:
        ref.setdefault(r['view'], dict(pt_per_m=r['pt_per_m'], width_m=r['width_m'], segments=r['segments']))
    parity_ok = all(p == ref for p in parities)
    if sha_bytes(pdf.read_bytes()) != pdf_sha:
        raise ValueError('PDF changed during run')
    summary = summarize(runs[0])
    receipt = dict(card='t_bd7320e2 (#193)', run_py_sha256=sha_bytes(Path(__file__).read_bytes()),
                   elv_rev=ELV_REV, elv_blob_sha256={k: sha_bytes(v) for k, v in blobs.items()},
                   hist_receipt_rev=BASE_REV, pdf_sha256=pdf_sha, uv_lock_sha256=sha_bytes(Path('uv.lock').read_bytes()),
                   params=dict(dil_px=DIL, min_win_px=MIN_WIN_PX, min_score=MIN_SCORE, margin=MARGIN, nominal=NOMINAL),
                   pairs=len(runs), pair_wall_s=walls, total_wall_s=round(monotonic() - t0, 3), status=status,
                   pairs_identical=identical, pair_content_sha256=[sha_bytes(k.encode()) for k in keyed],
                   parity_ok=parity_ok, parity=parities[0], summary=summary,
                   verdict=verdict(runs[0], summary) if status == 'finished' and identical and parity_ok else None,
                   rows=runs[0])
    (out / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(dict(status=status, identical=identical, parity_ok=parity_ok, walls=walls, summary=summary,
                          verdict=receipt['verdict']), ensure_ascii=False))


if __name__ == '__main__':
    main()
