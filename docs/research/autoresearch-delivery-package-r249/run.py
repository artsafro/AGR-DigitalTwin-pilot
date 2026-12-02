"""R249 driver (OBSERVE): V006 `embedded texture size` on the Moskovsky site NPM v001 package, on copies.

Pattern: new-case: docs/research/autoresearch-delivery-package-r249 - R249 OBSERVE harness (one-off research).

Builds candidate PNGs for the packed maps over the NPM limit (NPM_STANDARD.yaml textures.max_file_bytes), builds
arms P/L/A/K from the archived assembled.blend (arm.py, read-only), packs copy ZIPs, runs the official validator
3 rounds x 4 arms interleaved and summarises. See ../autoresearch-delivery-package-r249.md.

    uv run --offline --locked python docs/research/autoresearch-delivery-package-r249/run.py NEW_OUT

Arms: P null round trip; L = exact-palette re-encode (lossless, only maps with <= 256 colours); A = L + the
existing `tools/materials/inbox_maps.py` npm_auto rule (largest square 2048/1024/512 whose PNG fits 3 MiB) for the
maps L cannot fix (lossy); K = A with one fixed map replaced by a 2048 px noise PNG over the limit (known-bad).
"""
import hashlib
import importlib.util
import io
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import yaml
from PIL import Image

from dt_ai.core.blender_runner import blender_executable

SRC = Path('G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001')
ZIP_SHA = 'ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d'
BLEND_SHA = 'e8b9219579565a0dd1fb9157d0bb743bbc5899bb1deb89afbd54147d6064c816'
NAME = '0000_MoskovskySosh1200'
ARMS = ('P', 'L', 'A', 'K')
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CLI = ['uv', 'run', '--offline', '--locked', 'agr']
LIMIT = yaml.safe_load((ROOT / 'standards/NPM_STANDARD.yaml').read_text(encoding='utf-8'))['textures']['max_file_bytes']


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def png_bytes(im):
    buf = io.BytesIO()
    im.save(buf, 'PNG', optimize=True)
    return buf.getvalue()


def exact_palette(a):
    """Lossless: indexed PNG with the image's own colours, None when it has more than 256."""
    u, inv = np.unique(a.reshape(-1, 3), axis=0, return_inverse=True)
    if len(u) > 256:
        return None
    im = Image.fromarray(inv.reshape(a.shape[:2]).astype(np.uint8), 'P')
    im.putpalette(u.flatten().tolist())
    return im


def candidates(out):
    spec = importlib.util.spec_from_file_location('inbox_maps', ROOT / 'tools/materials/inbox_maps.py')
    assert spec is not None and spec.loader is not None
    inbox = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inbox)
    rows, swaps = {}, {'P': {}, 'L': {}, 'A': {}, 'K': {}}
    cand = out / 'png'
    for arm in ('L', 'A', 'K'):   # per-arm folders keep the delivered basename (the FBX texture name)
        (cand / arm).mkdir(parents=True)
    for p in sorted((SRC / '_tex').glob('*.png')):
        n = p.stat().st_size
        if n <= LIMIT:
            continue
        a = np.asarray(Image.open(p).convert('RGB'))
        row = {'bytes': n, 'sha256': sha(p), 'colours': int(len(np.unique(a.reshape(-1, 3), axis=0)))}
        pal = exact_palette(a)
        if pal is not None:
            data = png_bytes(pal)
            back = np.asarray(Image.open(io.BytesIO(data)).convert('RGB'))
            row['L'] = {'bytes': len(data), 'pixel_identical': bool((back == a).all()), 'fits': len(data) <= LIMIT}
            if row['L']['pixel_identical'] and row['L']['fits']:
                for arm in ('L', 'A', 'K'):
                    (cand / arm / p.name).write_bytes(data)
                    swaps[arm][p.name] = str(cand / arm / p.name)
                rows[p.name] = row
                continue
        data, img = inbox.produce(Image.open(p), {'op': 'rgb', 'size': 'npm_auto', 'path': p.name})
        for arm in ('A', 'K'):
            (cand / arm / p.name).write_bytes(data)
            swaps[arm][p.name] = str(cand / arm / p.name)
        row['A'] = {'bytes': len(data), 'side': img.size[0], 'fits': len(data) <= LIMIT, 'lossy': True}
        rows[p.name] = row
    first = sorted(swaps['L'])[0]
    noise = np.random.default_rng(249).integers(0, 256, (2048, 2048, 3), dtype=np.uint8)
    f = cand / 'K' / first
    f.write_bytes(png_bytes(Image.fromarray(noise, 'RGB')))
    rows['K_injected'] = {'image': first, 'bytes': f.stat().st_size}
    for arm, m in swaps.items():
        (out / f'swap_{arm}.json').write_text(json.dumps(m, indent=1), encoding='utf-8')
    return rows


def stage_rows(report):
    return {s.get('id') or s.get('stage'): s for s in report['stages']}


def non_pass(stages):
    return sorted(k for k, s in stages.items() if k in {f'V{n:03d}' for n in range(1, 11)} and s['status'] != 'pass')


def look_diff(base, other):
    out = []
    for p, q in zip(base, other):
        a = np.asarray(Image.open(p).convert('RGB'), np.int16)
        b = np.asarray(Image.open(q).convert('RGB'), np.int16)
        out.append(round(float((np.abs(a - b).max(axis=2) > 8).mean() * 100), 4))
    return out


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    head = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    zip_in, blend = SRC / f'{NAME}.zip', SRC / 'assembled.blend'
    assert sha(zip_in) == ZIP_SHA and sha(blend) == BLEND_SHA
    receipt = {'head': head, 'zip_sha256': ZIP_SHA, 'blend_sha256': BLEND_SHA, 'limit_bytes': LIMIT,
               'candidates': candidates(out), 'arms': {}, 'runs': []}
    zips = {}
    for arm in ARMS:
        d = out / arm
        t = time.time()
        subprocess.run([blender_executable(), '-b', '--factory-startup', str(blend), '--python-exit-code', '1',
                        '--python', str(HERE / 'arm.py'), '--', arm, str(d), str(out / f'swap_{arm}.json')],
                       check=True, stdout=open(out / f'blender_{arm}.log', 'w', encoding='utf-8', errors='replace'),
                       stderr=subprocess.STDOUT)
        facts = json.loads((d / 'facts.json').read_text(encoding='utf-8'))
        facts['build_s'] = round(time.time() - t, 1)
        zips[arm] = d / f'{NAME}.zip'
        with ZipFile(zips[arm], 'w', ZIP_DEFLATED) as z:
            z.write(d / f'{NAME}_Ground.fbx', f'{NAME}_Ground.fbx')
        (d / f'{NAME}_Ground.fbx').unlink()
        facts['zip_sha256'] = sha(zips[arm])
        receipt['arms'][arm] = facts
    for arm in ARMS[1:]:
        receipt['arms'][arm]['look_diff_pct_vs_P'] = look_diff(receipt['arms']['P']['look'], receipt['arms'][arm]['look'])
    for rnd in range(3):
        for arm in ARMS:
            t = time.time()
            run = subprocess.run(CLI + ['validate', str(zips[arm]), '--scene', '--profile', 'npm', '--json'],
                                 capture_output=True, cwd=ROOT)
            path = out / f'{arm}{rnd + 1}.json'
            path.write_bytes(run.stdout)
            report = json.loads(run.stdout.decode('utf-8'))
            stages = stage_rows(report)
            sizes = [f for f in stages['V006'].get('findings', []) if f.get('name') == 'embedded texture size']
            receipt['runs'].append({'arm': arm, 'round': rnd + 1, 'wall_s': round(time.time() - t, 1),
                                    'target_sha256': report.get('target_sha256'), 'code_commit': report.get('code_commit'),
                                    'passed': report.get('passed'), 'non_pass': non_pass(stages),
                                    'status': {k: s['status'] for k, s in stages.items()},
                                    'v006_size_fail': sum(f['status'] != 'pass' for f in sizes),
                                    'v006_size_n': len(sizes), 'report_sha256': sha(path)})
    summary = {}
    for arm in ARMS:
        rows = [r for r in receipt['runs'] if r['arm'] == arm]
        counts = [len(r['non_pass']) for r in rows]
        summary[arm] = {'counts': counts, 'median': statistics.median(counts),
                        'v006_size_fail': [r['v006_size_fail'] for r in rows],
                        'stage_vectors_identical': len({json.dumps(r['status'], sort_keys=True) for r in rows}) == 1}
    receipt['summary'] = summary
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summary))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
