"""#175 OBSERVE: frozen #140 2D line matcher on UNTITLED raster elevations of a multi-tower sheet (Shelkovskaya).

Half the views show towers that are NOT in the model: the honest answer for them is "abstain".
Usage: uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-absent/run.py <fresh_out_dir> [--runs 3]
Research only; reads pinned inputs, writes only into <fresh_out_dir>. No production code, no deliveries.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys
from time import monotonic

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BUDGET_S = 2400


def digest_file(path):
    h = sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check(path, expected):
    got = digest_file(path)
    if got != expected:
        raise ValueError(f'SHA-256 mismatch {path}: {got}')


def stage(out, fx):
    """Stage upstream modules from git, byte-identical (hash-checked); no patch this round."""
    staged = {}
    for name, u in fx['upstream'].items():
        blob = subprocess.run(['git', 'show', f"{u['rev']}:{u['path']}"], cwd=REPO, capture_output=True, check=True).stdout
        if sha256(blob).hexdigest() != u['sha256']:
            raise ValueError(f'upstream hash mismatch {name}')
        (out / name).write_bytes(blob)
        staged[name] = sha256(blob).hexdigest()
    return staged


def face_key(tower, az):
    return f'{tower}{int(round(az)) % 360:03d}'


# ---------------- view front end (raster, untitled, no scale) ----------------

def load_views(fx):
    import pymupdf
    views = {}
    for name, digest in fx['pdfs_sha256'].items():
        path = Path(fx['pdf_dir']) / f'{name}.pdf'
        check(path, digest)
        doc = pymupdf.open(path)
        xref = doc[0].get_images()[0][0]
        pix = pymupdf.Pixmap(doc, xref)
        if pix.alpha or pix.n - pix.alpha != 3:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3].astype(float)
        luma = np.round(0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.uint8)
        ys, xs = np.nonzero(luma / 255.0 < fx['white_luma'])
        box = (int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max()))
        views[name] = dict(luma=luma[box[2]:box[3] + 1, box[0]:box[1] + 1], box=box,
                           samples_sha256=sha256(pix.samples).hexdigest())
    return views


def view_raster(luma, height_m, res):
    """Untitled view: scale from the candidate's model height (box height == model height)."""
    from PIL import Image
    h_px, w_px = luma.shape
    s = h_px / height_m
    w = max(1, round(w_px / s / res))
    h = max(1, round(height_m / res))
    return np.asarray(Image.fromarray(luma).resize((w, h), Image.Resampling.BOX), float) / 255.0


def sobel_edges(luma, pct=85.0):
    p = np.pad(luma, 1, mode='edge')
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:] - p[:-2, :-2] - 2 * p[1:-1, :-2] - p[2:, :-2]) / 8.0
    gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:] - p[:-2, :-2] - 2 * p[:-2, 1:-1] - p[:-2, 2:]) / 8.0
    mag = np.hypot(gx, gy)
    return mag > np.percentile(mag, pct)


def cases(width, f):
    yield 'full', 0, width
    yield 'mirror', 0, width
    for fraction in f['fractions']:
        length = max(5, round(fraction * width))
        for position in f['positions']:
            yield f'partial{int(fraction * 100)}@{position}', round(position * (width - length)), length


# ---------------- model side ----------------

def model_maps(out, fx, tag, sc):
    maps, meta = {}, {}
    for tower, m in fx['models'].items():
        npz = out / f'rays-{tag}-{tower}.npz'
        log = out / f'rays-{tag}-{tower}.log'
        cmd = [fx['blender']['path'], '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
               '-P', str(out / 'rays.py'), '--', m['path'], str(npz), str(fx['res_m']), ','.join(map(str, m['faces_az']))]
        with log.open('xb') as fh:
            subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, check=True, timeout=1500)
        text = log.read_text(encoding='utf-8', errors='replace')
        n_obj = int([l for l in text.splitlines() if l.startswith('RAYS objects')][0].split()[2])
        if n_obj != m['expected_objects']:
            raise ValueError(f'{tower}: object count {n_obj} != frozen {m["expected_objects"]}')
        with np.load(npz) as r:
            for az in m['faces_az']:
                k = f'az{int(round(az)) % 360:03d}'
                depth = r[k + '_depth']
                occ = np.isfinite(depth)
                cols = np.flatnonzero(occ.any(axis=0))
                rows = np.flatnonzero(occ.any(axis=1))
                span = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))
                edges = sc['mesh_edges'](depth, r[k + '_normal'])
                maps[face_key(tower, az)] = dict(edges=edges[span], occ=occ[span],
                                                 width_m=round(len(range(cols[0], cols[-1] + 1)) * fx['res_m'], 2),
                                                 height_m=round(len(range(rows[0], rows[-1] + 1)) * fx['res_m'], 2))
        meta[tower] = dict(objects=n_obj, rays_npz_sha256=sha256(npz.read_bytes()).hexdigest())
    return maps, meta


def measure(out, fx, tag, sc, views):
    maps, meta = model_maps(out, fx, tag, sc)
    slack = round(fx['slack_m'] / fx['res_m'])
    rows = []
    for name, v in views.items():
        per_face = {}
        for face, m in maps.items():
            edges = sobel_edges(view_raster(v['luma'], m['height_m'], fx['res_m']))
            per_face[face] = edges
        kinds = [c[0] for c in cases(10, fx['partials'])]
        for ci, kind in enumerate(kinds):
            scores, changed = {}, {}
            for face, edges in per_face.items():
                _, off, w = list(cases(edges.shape[1], fx['partials']))[ci]
                crop = edges[:, off:off + w]
                if kind == 'mirror':
                    changed[face] = int(np.count_nonzero(crop != crop[:, ::-1]))
                    crop = crop[:, ::-1]
                scores[face] = float(sc['face_score'](crop, maps[face]['edges'], maps[face]['occ'], slack))
            row: dict = dict(view=name, case=kind, view_aspect=round(v['luma'].shape[1] / v['luma'].shape[0], 4))
            row['scores'] = {k: round(s, 6) for k, s in sorted(scores.items())}
            if changed:
                row['changed_pixels'] = changed
            row['answer'] = sc['decide'](scores)  # #140 decide, 0.30 / 0.10 hard-coded there (== fixture)
            rows.append(row)
    meta['faces'] = {k: dict(width_m=m['width_m'], height_m=m['height_m']) for k, m in sorted(maps.items())}
    return rows, meta


# ---------------- scoring against the frozen GT ----------------

def classify(row, gt):
    a = row['answer']
    g = gt[row['view']]
    if not g['in_model']:
        return 'abstain' if a is None else 'wrong'
    if a is None:
        return 'abstain'
    if g['exact'] is not None:
        return 'correct' if a == g['exact'] else 'wrong'
    return 'pair_correct' if a in g['pair'] else 'wrong'


def summarize(rows, gt):
    out = {}
    for row in rows:
        side = 'in_model' if gt[row['view']]['in_model'] else 'absent'
        cls = 'full' if row['case'] == 'full' else 'mirror' if row['case'] == 'mirror' else 'crop'
        c = out.setdefault(f'{side}_{cls}', dict(correct=0, pair_correct=0, wrong=0, abstain=0))
        c[classify(row, gt)] += 1
    return dict(sorted(out.items()))


def verdict(rows, s):
    absent_wrong = sum(s[k]['wrong'] for k in s if k.startswith('absent_'))
    witness = [r for r in rows if r['view'] == 'A' and r['case'] == 'full'][0]
    full = s['in_model_full']
    checks = {
        'absent_full_wrong_0': s['absent_full']['wrong'] == 0,
        'absent_all_wrong_le_1_of_40': absent_wrong <= 1,
        'in_model_full_wrong_0': full['wrong'] == 0,
        'in_model_full_correct_or_pair_ge_4': full['correct'] + full['pair_correct'] >= 4,
        'witness_A_full_is_L270': witness['answer'] == 'L270',
        'mirrors_exercised_16_of_16': all(min(r['changed_pixels'].values()) > 0 for r in rows if r['case'] == 'mirror'),
    }
    return checks, ('confirmed' if all(checks.values()) else 'refuted')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('--runs', type=int, default=3)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    fx = json.loads((HERE / 'fixture.json').read_text(encoding='utf-8'))
    for m in fx['models'].values():
        check(m['path'], m['sha256'])
    check(fx['blender']['path'], fx['blender']['sha256'])
    staged = stage(out, fx)
    sys.path.insert(0, str(out))
    sc = runpy.run_path(str(out / 'score.py'))
    views = load_views(fx)
    gt = fx['gt']['views']
    t0 = monotonic()
    runs, walls, status = [], [], 'finished'
    for i in range(a.runs):
        if i and (monotonic() - t0) + 1.15 * walls[0] * (a.runs - i) > BUDGET_S:
            status = 'inconclusive_budget'
            break
        ts = monotonic()
        rows, meta = measure(out, fx, f'run{i + 1}', sc, views)
        walls.append(round(monotonic() - ts, 3))
        blob = json.dumps(rows, ensure_ascii=False, sort_keys=True).encode('utf-8')
        (out / f'run{i + 1}.json').write_bytes(blob)
        runs.append(dict(rows_sha256=sha256(blob).hexdigest(), meta=meta, wall_s=walls[-1]))
        print(f'run{i + 1} {walls[-1]} s {runs[-1]["rows_sha256"]}', flush=True)
    if status == 'finished' and len({r['rows_sha256'] for r in runs}) != 1:
        status = 'parity_failed'
    rows = json.loads((out / 'run1.json').read_text(encoding='utf-8'))
    for row in rows:
        row['class'] = classify(row, gt)
    summary = summarize(rows, gt)
    checks, hyp = verdict(rows, summary)
    receipt = dict(card='t_0a823f24', status=status, hypothesis=hyp if status == 'finished' else 'inconclusive',
                   checks=checks, summary=summary, runs=runs, wall_median_s=median(walls),
                   wall_spread_s=round(max(walls) - min(walls), 3),
                   view_boxes={k: v['box'] for k, v in views.items()},
                   view_samples_sha256={k: v['samples_sha256'] for k, v in views.items()},
                   runner_sha256=digest_file(Path(__file__)), fixture_sha256=digest_file(HERE / 'fixture.json'),
                   staged_sha256=staged, uv_lock_sha256=digest_file(REPO / 'uv.lock'), rows=rows)
    (out / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(dict(status=status, hypothesis=receipt['hypothesis'], checks=checks, summary=summary, walls=walls,
                          meta=runs[0]['meta']), ensure_ascii=False))


if __name__ == '__main__':
    main()
