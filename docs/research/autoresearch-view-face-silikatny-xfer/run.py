"""#195 OBSERVE: transfer of the #194 cross-view scorer to a second album (Silikatny UVK).

Research only; no product code, no delivery edits, no model. Replay from the repository root (pilot host):
    git fetch origin research/autoresearch-standing-193
    uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-silikatny-xfer/run.py <new_out_dir>
Contract: docs/research/autoresearch-view-face-silikatny-xfer.md (frozen before scoring).
"""
import hashlib
import json
import subprocess
import sys
from collections import Counter
from functools import partial
from pathlib import Path
from time import monotonic
from typing import Any

import numpy as np
import pymupdf

PREV = '6eb056443925b5ef064575faf558143303530be2'      # #193 head: pair_score / decide / tall_cut
PREV_PATH = 'docs/research/autoresearch-view-face-crossview/run.py'
PREV_SHA = '047e48bf9e1dbc35ed8da088aee52620244ce9b5a033aa45e73dec1a11c40dbc'
ELV = '7f175843008e83a54b2216b2fab47d734dd05656'       # #145: word_center / segments / raster_view / cases
ELV_PATH = 'docs/research/autoresearch-view-face-elv/run.py'
HERE = Path(__file__).resolve().parent
ARMS = {'r2_193': 2, 'r1_194': 1}                      # dilation radius px at 0.1 m
BUDGET_PAIR_S, BUDGET_TOTAL_S = 120.0, 420.0


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(rev, path):
    return subprocess.run(['git', 'show', f'{rev}:{path}'], check=True, capture_output=True).stdout


def load(rev, path, name):
    ns: dict[str, Any] = {'__name__': name, '__file__': path}
    exec(compile(git_blob(rev, path), path, 'exec'), ns)
    return ns


def scorer(radius):
    ns = load(PREV, PREV_PATH, 'crossview193')
    ns['NOMINAL'] = ()
    ns['dilate'] = partial(ns['dilate'], r=radius)
    return ns


def level_scale(elv, page, levels):
    a, b, metres, xband, yband = levels
    ya = elv['word_center'](page, a, yband, *xband)[1]
    yb = elv['word_center'](page, b, yband, *xband)[1]
    return abs(ya - yb) / metres


def extent_y(seg):
    return float(seg[:, [1, 3]].max() - seg[:, [1, 3]].min())


def view_image(elv, sc, page, box, s, res, tall_m):
    img = elv['raster_view'](elv['segments'](page, box, s), res)
    x0, x1 = sc['tall_cut'](elv, img, res, tall_m)
    return img[:, x0:x1]


def decide_rows(sc, per_ref, truth, excluded=()):
    side = {t: s for t, (s, _) in per_ref.items() if t not in excluded}
    pick, margin = sc['decide'](side)
    out = 'abstain' if pick is None else 'correct' if truth is not None and pick == truth else 'wrong'
    return pick, margin, out


def query_rows(sc, q_by_ref, truth, refs, exclude):
    """q_by_ref: {ref: query image at the scale used against that ref}."""
    per_ref = {t: sc['pair_score'](q_by_ref[t], refs[t]) for t in sorted(refs) if t != exclude}
    pick, margin, out = decide_rows(sc, per_ref, truth)
    row = dict(per_ref={t: [s, off] for t, (s, off) in per_ref.items()}, pick=pick, margin=margin, outcome=out)
    if truth is not None:
        a_pick, a_margin, _ = decide_rows(sc, per_ref, None, excluded=(truth,))
        row.update(absent_pick=a_pick, absent_margin=a_margin,
                   absent_outcome='abstain' if a_pick is None else 'wrong', absent_dropped_refs=1)
    return row


def measure(pdf, elv, sc, fx):
    res, tall = fx['res_m'], fx['decision']['tall_m']
    doc = pymupdf.open(pdf)
    full = {t: v for t, v in fx['views'].items() if v['kind'] == 'full'}
    frags = {t: v for t, v in fx['views'].items() if v['kind'] != 'full'}
    refs, parity, scale, height_m, height_pt = {}, {}, {}, {}, {}
    for t, v in fx['views'].items():
        page = doc[v['page'] - 1]
        seg_pt = elv['segments'](page, v['box_pt'], 1.0)
        height_pt[t] = extent_y(seg_pt)
        if v['levels'] is None:
            parity[t] = dict(pt_per_m=None, height_pt=round(height_pt[t], 3), segments_pt=len(seg_pt))
            continue
        s = level_scale(elv, page, v['levels'])
        scale[t] = s
        seg = elv['segments'](page, v['box_pt'], s)
        height_m[t] = extent_y(seg)
        refs[t] = view_image(elv, sc, page, v['box_pt'], s, res, tall)
        parity[t] = dict(pt_per_m=round(s, 4), height_m=round(height_m[t], 2), width_m=round(refs[t].shape[1] * res, 1),
                         segments=len(seg), height_pt=round(height_pt[t], 3), segments_pt=len(seg_pt))
    rows = []
    # Protocol T (unchanged #193/#194 A): text scale; synthetic crops of each full view vs the OTHER full views.
    # Protocol H (new candidate): query re-extracted at s = query height (pt) / reference height (m), per reference.
    for t, v in full.items():
        page = doc[v['page'] - 1]
        width = refs[t].shape[1]
        h_imgs = {}
        for r in refs:
            if r != t:
                h_imgs[r] = view_image(elv, sc, page, v['box_pt'], height_pt[t] / height_m[r], res, tall)
        for kind, offset, length in elv['cases']('full', width, fx['partials']):
            if not kind.startswith('partial'):
                continue
            frac = length / width
            pos = offset / max(width - length, 1)
            q_t = refs[t][:, offset:offset + length]
            row = dict(protocol='T', view=t, case=kind, group='no_partner_crop', truth=None)
            row.update(query_rows(sc, {r: q_t for r in refs}, None, refs, t))
            rows.append(row)
            q_h = {}
            for r, im in h_imgs.items():
                ln = max(5, round(frac * im.shape[1]))
                off = round(pos * (im.shape[1] - ln))
                q_h[r] = im[:, off:off + ln]
            q_h[t] = q_t
            row = dict(protocol='H', view=t, case=kind, group='no_partner_crop', truth=None)
            row.update(query_rows(sc, q_h, None, refs, t))
            rows.append(row)
    for t, v in frags.items():
        page = doc[v['page'] - 1]
        rows.append(dict(protocol='T', view=t, case='fragment', group='real_fragment', truth=v['parent'],
                         outcome='not_measured', reason='no text scale on the fragment sheet'))
        q_h = {r: view_image(elv, sc, page, v['box_pt'], height_pt[t] / height_m[r], res, tall) for r in refs}
        row = dict(protocol='H', view=t, case='fragment', group='real_fragment', truth=v['parent'],
                   width_m_at_parent=round(q_h[v['parent']].shape[1] * res, 1))
        row.update(query_rows(sc, q_h, v['parent'], refs, None))
        rows.append(row)
        mirror = {r: q[:, ::-1] for r, q in q_h.items()}
        row = dict(protocol='H', view=t, case='mirror', group='mirror_injected', truth=v['parent'],
                   changed_pixels={r: int(np.count_nonzero(q_h[r] != mirror[r])) for r in sorted(q_h)})
        row.update(query_rows(sc, mirror, v['parent'], refs, None))
        rows.append(row)
    return rows, parity


def summarize(rows):
    out = {}
    for p in ('T', 'H'):
        for g in ('real_fragment', 'no_partner_crop', 'mirror_injected'):
            sel = [r for r in rows if r['protocol'] == p and r['group'] == g]
            if not sel:
                continue
            c = Counter(r['outcome'] for r in sel)
            a = Counter(r['absent_outcome'] for r in sel if 'absent_outcome' in r)
            ans = c['correct'] + c['wrong']
            out[f'{p}:{g}'] = dict(n=len(sel), correct=c['correct'], wrong=c['wrong'], abstain=c['abstain'],
                                   not_measured=c['not_measured'],
                                   precision=round(c['correct'] / ans, 4) if ans else None,
                                   absent_truth=dict(a) if a else None)
    return out


def verdict(summary):
    hf, hc, tc = summary['H:real_fragment'], summary['H:no_partner_crop'], summary['T:no_partner_crop']
    checks = dict(real_correct_ge_1=hf['correct'] >= 1, real_wrong_zero=hf['wrong'] == 0,
                  real_absent_wrong_zero=(hf['absent_truth'] or {}).get('wrong', 0) == 0,
                  h_crops_wrong_zero=hc['wrong'] == 0, t_crops_wrong_zero=tc['wrong'] == 0)
    return dict(checks=checks, H195='confirmed' if all(checks.values()) else 'refuted')


def main():
    out = Path(sys.argv[1]).resolve()
    pairs = int(sys.argv[sys.argv.index('--pairs') + 1]) if '--pairs' in sys.argv else 3
    if out.exists():
        raise SystemExit(f'output exists: {out}')
    prev_blob = git_blob(PREV, PREV_PATH)
    if sha(prev_blob) != PREV_SHA:
        raise ValueError('#193 scorer blob drift')
    fx_bytes = (HERE / 'fixture.json').read_bytes()
    fx = json.loads(fx_bytes)
    pdf = Path(fx['inputs']['pdf']['path'])
    pdf_sha = sha(pdf.read_bytes())
    if pdf_sha != fx['inputs']['pdf']['sha256']:
        raise ValueError('PDF SHA-256 mismatch')
    out.mkdir(parents=True)
    elv = load(ELV, ELV_PATH, 'elv145')
    t0 = monotonic()
    runs, walls, parities, status = [], [], [], 'finished'
    for pair in range(1, pairs + 1):
        t = monotonic()
        payload = {}
        for arm, radius in ARMS.items():
            rows, parity = measure(pdf, elv, scorer(radius), fx)
            payload[arm] = dict(rows=rows, parity=parity)
        walls.append(round(monotonic() - t, 3))
        runs.append(payload)
        parities.append([payload[a]['parity'] for a in ARMS])
        (out / f'pair-{pair}.json').write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding='utf-8')
        print(f'pair {pair}: {walls[-1]} s', flush=True)
        if walls[-1] > BUDGET_PAIR_S:
            status = 'inconclusive_pair_timeout'
            break
        if pair < pairs and (monotonic() - t0) + 2 * 1.5 * walls[-1] > BUDGET_TOTAL_S:
            status = 'inconclusive_forecast'
            break
    keyed = [json.dumps(r, sort_keys=True, ensure_ascii=False) for r in runs]
    identical = len(keyed) == pairs and all(k == keyed[0] for k in keyed)
    parity_ok = all(p[0] == p[1] == parities[0][0] for p in parities)
    if sha(pdf.read_bytes()) != pdf_sha:
        raise ValueError('PDF changed during run')
    first = runs[0]
    summary = {arm: summarize(first[arm]['rows']) for arm in ARMS}
    changed = []
    for a, b in zip(first['r2_193']['rows'], first['r1_194']['rows'], strict=True):
        if 'per_ref' in a:
            n = sum(a['per_ref'][k][0] != b['per_ref'][k][0] for k in a['per_ref'])
            changed.append(dict(protocol=a['protocol'], view=a['view'], case=a['case'], changed_scores=n,
                                effect='exercised' if n else 'not_exercised'))
    ok = status == 'finished' and identical and parity_ok
    receipt = dict(card='t_c99e7f50 (#195)', run_py_sha256=sha(Path(__file__).read_bytes()),
                   fixture_sha256=sha(fx_bytes), prev_rev=PREV, prev_blob_sha256=PREV_SHA, elv_rev=ELV,
                   elv_blob_sha256=sha(git_blob(ELV, ELV_PATH)), pdf_sha256=pdf_sha,
                   uv_lock_sha256=sha(Path('uv.lock').read_bytes()), arms=ARMS,
                   pairs=len(runs), pair_wall_s=walls, total_wall_s=round(monotonic() - t0, 3), status=status,
                   pairs_identical=identical, pair_content_sha256=[sha(k.encode()) for k in keyed],
                   parity_ok=parity_ok, parity=first['r1_194']['parity'], summary=summary,
                   arm_score_changes=changed,
                   verdict={arm: verdict(summary[arm]) for arm in ARMS} if ok else None)
    (out / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(dict(status=status, identical=identical, parity_ok=parity_ok, walls=walls, summary=summary,
                          verdict=receipt['verdict']), ensure_ascii=False))


if __name__ == '__main__':
    main()
