"""#173 OBSERVE: #140 2D line matcher on raster-rendered elevation views (Skolkovo album p15-16).

Usage: uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-raster/run.py <fresh_out_dir> [--runs 3]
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
    """Stage upstream modules from git (hash-checked) and apply the one declared rays.py patch."""
    staged = {}
    for name, u in fx['upstream'].items():
        blob = subprocess.run(['git', 'show', f"{u['rev']}:{u['path']}"], cwd=REPO, capture_output=True, check=True).stdout
        if sha256(blob).hexdigest() != u['sha256']:
            raise ValueError(f'upstream hash mismatch {name}')
        if name == 'rays.py':
            text = blob.decode('utf-8')
            if text.count(fx['rays_patch']['old']) != 1:
                raise ValueError('rays patch anchor not unique')
            blob = text.replace(fx['rays_patch']['old'], fx['rays_patch']['new']).encode('utf-8')
        (out / name).write_bytes(blob)
        staged[name] = sha256(blob).hexdigest()
    return staged


# ---------------- view front end (raster) ----------------

def view_luma(fx, v, images):
    from PIL import Image
    arr = images[v['xref']]
    s = v['px_per_m']
    top = int(round(v['ground_y'] - fx['view_height_m'] * s))
    box = arr[top:v['ground_y'], v['x0']:v['x1'] + 1]
    im = Image.fromarray(box)
    res = fx['res_m']
    w = max(1, round((v['x1'] + 1 - v['x0']) / s / res))
    h = max(1, round(fx['view_height_m'] / res))
    return np.asarray(im.resize((w, h), Image.Resampling.BOX), float) / 255.0


def sobel_edges(luma, pct=85.0):
    p = np.pad(luma, 1, mode='edge')
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:] - p[:-2, :-2] - 2 * p[1:-1, :-2] - p[2:, :-2]) / 8.0
    gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:] - p[:-2, :-2] - 2 * p[:-2, 1:-1] - p[:-2, 2:]) / 8.0
    mag = np.hypot(gx, gy)
    return mag > np.percentile(mag, pct)


def boundary(mask):
    out = np.zeros_like(mask)
    inner = mask[1:-1, 1:-1]
    nb_out = ~mask[:-2, 1:-1] | ~mask[2:, 1:-1] | ~mask[1:-1, :-2] | ~mask[1:-1, 2:]
    out[1:-1, 1:-1] = inner & nb_out
    return out


def cases(width, f):
    yield 'full', 0, width
    yield 'mirror', 0, width
    for fraction in f['fractions']:
        length = max(5, round(fraction * width))
        for position in f['positions']:
            yield f'partial{int(fraction * 100)}@{position}', round(position * (width - length)), length


def load_images(fx):
    import pymupdf
    doc = pymupdf.open(fx['pdf']['path'])
    images = {}
    for v in fx['views']:
        if v['xref'] in images:
            continue
        pix = pymupdf.Pixmap(doc, v['xref'])
        if sha256(pix.samples).hexdigest() != v['samples_sha256']:
            raise ValueError(f"image samples hash mismatch xref {v['xref']}")
        rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3].astype(float)
        images[v['xref']] = np.round(0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.uint8)
    return images


def model_maps(out, fx, tag, sc):
    npz = out / f'rays-{tag}.npz'
    log = out / f'rays-{tag}.log'
    cmd = [fx['blender']['path'], '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
           '-P', str(out / 'rays.py'), '--', fx['fbx']['path'], str(npz), str(fx['res_m']),
           ','.join(map(str, fx['faces_az']))]
    with log.open('xb') as fh:
        subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, check=True, timeout=1500)
    text = log.read_text(encoding='utf-8', errors='replace')
    line = [l for l in text.splitlines() if l.startswith('RAYS objects')][0]
    n_obj = int(line.split()[2])
    if n_obj != fx['rays_patch']['expected_objects']:
        raise ValueError(f'object count {n_obj} != frozen {fx["rays_patch"]["expected_objects"]}')
    maps = {}
    with np.load(npz) as r:
        for az in fx['faces_az']:
            k = f'az{az:03d}'
            depth = r[k + '_depth']
            occ = np.isfinite(depth)
            cols = np.flatnonzero(occ.any(axis=0))
            span = slice(cols[0], cols[-1] + 1)
            maps[az] = dict(B=(sc['mesh_edges'](depth, r[k + '_normal'])[:, span], occ[:, span]),
                            S=(boundary(occ)[:, span], occ[:, span]), width_m=round(len(range(cols[0], cols[-1] + 1)) * fx['res_m'], 2))
    return maps, n_obj, sha256(npz.read_bytes()).hexdigest()


def measure(out, fx, tag, sc, images):
    maps, n_obj, npz_hash = model_maps(out, fx, tag, sc)
    slack = round(fx['slack_m'] / fx['res_m'])
    dec = fx['decision']

    def decide(scores):
        r = sorted(scores, key=scores.__getitem__, reverse=True)
        best, second = r[0], r[1]
        ok = scores[best] >= dec['min_score'] and scores[best] - scores[second] >= dec['margin']
        return best if ok else None

    rows = []
    for v in fx['views']:
        luma = view_luma(fx, v, images)
        views = dict(B=sobel_edges(luma), S=boundary(luma < 0.93))
        width = luma.shape[1]
        for kind, off, w in cases(width, fx['partials']):
            row: dict = dict(title=v['title'], gt_az=v['gt_az'], case=kind, view_width_m=round(w * fx['res_m'], 2))
            for arm, img in views.items():
                crop = img[:, off:off + w]
                if kind == 'mirror':
                    row['changed_pixels_' + arm] = int(np.count_nonzero(crop != crop[:, ::-1]))
                    crop = crop[:, ::-1]
                scores = {az: float(sc['face_score'](crop, *maps[az][arm], slack)) for az in fx['faces_az']}
                row['scores_' + arm] = {str(k): round(s, 6) for k, s in scores.items()}
                row[arm] = decide(scores)
            rows.append(row)
    meta = dict(objects=n_obj, rays_npz_sha256=npz_hash, face_width_m={str(a): maps[a]['width_m'] for a in fx['faces_az']})
    return rows, meta


def summarize(rows, arm):
    out = {}
    for row in rows:
        cls = 'full' if row['case'] == 'full' else 'mirror' if row['case'] == 'mirror' else 'crop'
        c = out.setdefault(cls, dict(correct=0, wrong=0, abstain=0))
        pick = row[arm]
        c['abstain' if pick is None else 'correct' if pick == row['gt_az'] else 'wrong'] += 1
    return out


def verdict(rows, summary):
    s = summary
    witness = [r for r in rows if r['title'] == 'Фасад в осях 7-1' and r['case'] == 'full'][0]
    checks = {
        'full_wrong_0': s['full']['wrong'] == 0,
        'full_correct_ge_3': s['full']['correct'] >= 3,
        'crop_wrong_le_1': s['crop']['wrong'] <= 1,
        'crop_correct_ge_15': s['crop']['correct'] >= 15,
        'mirror_wrong_le_1': s['mirror']['wrong'] <= 1,
        'witness_7-1_full_correct': witness['B'] == witness['gt_az'],
        'mirror_exercised_4_of_4': all(r['changed_pixels_B'] > 0 for r in rows if r['case'] == 'mirror'),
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
    check(fx['pdf']['path'], fx['pdf']['sha256'])
    check(fx['fbx']['path'], fx['fbx']['sha256'])
    check(fx['blender']['path'], fx['blender']['sha256'])
    staged = stage(out, fx)
    sys.path.insert(0, str(out))
    sc = runpy.run_path(str(out / 'score.py'))
    images = load_images(fx)
    t0 = monotonic()
    runs, walls, status = [], [], 'finished'
    for i in range(a.runs):
        if i and (monotonic() - t0) + 1.15 * walls[0] * (a.runs - i) > 1800:
            status = 'inconclusive_budget'
            break
        ts = monotonic()
        rows, meta = measure(out, fx, f'run{i + 1}', sc, images)
        walls.append(round(monotonic() - ts, 3))
        blob = json.dumps(rows, ensure_ascii=False, sort_keys=True).encode('utf-8')
        (out / f'run{i + 1}.json').write_bytes(blob)
        runs.append(dict(rows_sha256=sha256(blob).hexdigest(), meta=meta, wall_s=walls[-1]))
    identical = len({r['rows_sha256'] for r in runs}) == 1
    if not identical:
        status = 'parity_failed'
    rows = json.loads((out / 'run1.json').read_text(encoding='utf-8'))
    summary = {arm: summarize(rows, arm) for arm in ('B', 'S')}
    checks, hyp = verdict(rows, summary['B'])
    receipt = dict(card='t_a85cba8b', status=status, hypothesis=hyp if status == 'finished' else 'inconclusive',
                   checks=checks, summary=summary, runs=runs, wall_median_s=median(walls), wall_spread_s=round(max(walls) - min(walls), 3),
                   runner_sha256=digest_file(Path(__file__)), fixture_sha256=digest_file(HERE / 'fixture.json'),
                   staged_sha256=staged, uv_lock_sha256=digest_file(REPO / 'uv.lock'), rows=rows)
    (out / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(dict(status=status, hypothesis=receipt['hypothesis'], checks=checks, summary=summary, walls=walls,
                          rows_sha256=[r['rows_sha256'] for r in runs], meta=runs[0]['meta']), ensure_ascii=False))


if __name__ == '__main__':
    main()
