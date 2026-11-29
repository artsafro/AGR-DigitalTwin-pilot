"""Replay #139 V1 and #140 2D line matching on the sealed PSU275 fixture."""

import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import runpy
import shutil
from statistics import median
import subprocess
import sys
from time import monotonic

import numpy as np

UPSTREAM = '38f7d95ee54a677ac744c0148fb1fce33b06d9d3'
SCORER = 'a5ad84a4f5a6301a6893cbbec0d75a50a35aa572'
BLENDER = Path('C:/Program Files/Blender Foundation/Blender 4.4/blender.exe')
BLENDER_SHA = 'fd21f4b9f9e7ae317d5bb7f27eada83aab3952cb27e245d0e3f8ab810eb277b5'
SOURCE = Path('G:/Мой диск/AGR-evidence/187-view-face-psu275')
MANIFEST_SHA = 'dd473b1fdc2ad249c99ae72a050e62b9e4f541571c36b2dfa573b5f6a2442fa3'
INPUTS = ('fasady_noobj.dxf', 'psu275.fbx')
EXCLUDE = ('РАЗМЕР|ОСИ|^Ось$|СИМВОЛ|НЕПЕЧ|ТАБЛИЦ|ПОМЕЩ|text|текст|POZ|площадь|so_dim|'
           '^25CENTER$|^A-FLOR-LEVL$|^_Изм|^_отработка')
VIEWS = (("1'-9", 270, 2255, 2390), ('Г-А', 180, 2390, 2520),
         ('А-Г', 0, 2520, 2660), ("9-1'", 90, 2660, 2800))
AZ = (0, 90, 180, 270)
RES = .1
SLACK = 6


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def require(path, expected):
    if digest(path) != expected:
        raise ValueError(f'Hash mismatch: {path}')


def git(*args):
    return subprocess.check_output(['git', *args])


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n',
                    encoding='utf-8', newline='\n')


def select_vectors(seg, box):
    x0, y0, x1, y1 = box
    x, y = seg[:, ::2], seg[:, 1::2]
    return seg[((x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)).all(1)]


def cases(ink, vertical):
    yield 'clean', ink, vertical, None
    for name, axis in (('mirror', 1), ('flip', 0)):
        changed = np.flip(ink, axis=axis)
        yield name, changed, np.flip(vertical, axis=axis), int(np.count_nonzero(ink != changed))


def summarize(rows, arm):
    clean, injected = Counter(), Counter()
    for row in rows:
        answer = row[arm]
        if row['kind'] == 'clean':
            clean['abstain' if answer is None else 'correct' if answer == row['truth'] else 'wrong'] += 1
        else:
            injected['not_exercised' if not row['changed'] else 'refused' if answer is None else 'answered'] += 1
    answered = clean['correct'] + clean['wrong']
    total = answered + clean['abstain']
    return dict(clean=dict(correct=clean['correct'], wrong=clean['wrong'], abstain=clean['abstain'],
                           accuracy=clean['correct'] / answered if answered else None,
                           abstain_rate=clean['abstain'] / total if total else None),
                injected={k: injected[k] for k in ('refused', 'answered', 'not_exercised')})


def measure(out, pair):
    api = runpy.run_path(str(out / 'view_face.py'))
    line = runpy.run_path(str(out / 'score.py'))
    ray_path = out / f'rays-{pair}.npz'
    with (out / f'blender-{pair}.log').open('xb') as log:
        subprocess.run([str(BLENDER), '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
                        '-P', str(out / 'rays.py'), '--', str(out / INPUTS[1]), str(ray_path), str(RES),
                        ','.join(map(str, AZ))], check=True, stdout=log, stderr=subprocess.STDOUT, timeout=110)
    meshes, roof_features, readback = {}, {}, {}
    with np.load(ray_path) as rays:
        for az in AZ:
            key = f'az{az:03d}'
            depth, normal = rays[key + '_depth'], rays[key + '_normal']
            occupied = np.isfinite(depth)
            cols = np.flatnonzero(occupied.any(axis=0))
            span = slice(cols[0], cols[-1] + 1)
            edge = line['mesh_edges'](depth, normal)[:, span]
            meshes[az] = edge, occupied[:, span]
            roof_features[az] = api['model_signals'](rays, az, RES)
            readback[az] = dict(shape=depth.shape, width_px=len(edge[0]), hits=int(occupied.sum()),
                                edges=int(edge.sum()), depth=sha256(depth.tobytes()).hexdigest(),
                                normal=sha256(normal.tobytes()).hexdigest())
    seg = api['segments'](api['load_dxf'](out / INPUTS[0]), 'Model', EXCLUDE, .001)
    rows = []
    for title, truth, x0, x1 in VIEWS:
        vectors = select_vectors(seg, (x0, -345, x1, -258))
        ink, vertical = (api['raster_view'](vectors, RES)[:2] if len(vectors)
                         else (np.zeros((1, 1), bool), np.zeros((1, 1), bool)))
        height = ink.shape[0] - np.where(ink.any(0), ink.argmax(0), ink.shape[0])
        cols = np.flatnonzero(height * RES >= 2.)
        if len(cols):
            ink = ink[:, cols[0]:cols[-1]+1]
            vertical = vertical[:, cols[0]:cols[-1]+1]
        for kind, view, vmask, changed in cases(ink, vertical):
            roof, rhythm = api['signals_from_masks'](view, vmask, RES, tall_m=0)
            a = {az: api['slide'](roof, rhythm, *roof_features[az], SLACK)['V1'] if view.any() else -1.
                 for az in AZ}
            b = {az: line['face_score'](view, *meshes[az], SLACK) for az in AZ}
            rows.append(dict(title=title, truth=truth, kind=kind, changed=changed, segments=len(vectors),
                             shape=view.shape, ink=int(view.sum()), ink_sha256=sha256(view.tobytes()).hexdigest(),
                             A=api['decide'](a, truth, .10, .30)['answer'], B=line['decide'](b), scores_A=a, scores_B=b))
        print(f'{title}: {len(vectors)} segments, raster {ink.shape}', flush=True)
    write_json(out / f'pair-{pair}.json', dict(rows=rows, native=readback, total_segments=len(seg)))


def series(out):
    began = monotonic()
    require(BLENDER, BLENDER_SHA)
    manifest = SOURCE / 'SHA256SUMS.txt'
    require(manifest, MANIFEST_SHA)
    hashes = dict((name, checksum) for checksum, name in
                  (row.split(' *./') for row in manifest.read_text(encoding='utf-8').splitlines()))
    out.mkdir(parents=True, exist_ok=False)
    for name in INPUTS:
        require(SOURCE / name, hashes[name])
        shutil.copyfile(SOURCE / name, out / name)
        require(out / name, hashes[name])
    artifacts = {'rays.py': (UPSTREAM, 'autoresearch-view-face-harness'),
                 'view_face.py': (UPSTREAM, 'autoresearch-view-face-harness'),
                 'score.py': (SCORER, 'autoresearch-view-face-2d')}
    for name, (rev, directory) in artifacts.items():
        (out / name).write_bytes(git('show', f'{rev}:docs/research/{directory}/{name}'))
    timings, digests, pairs = [], [], []
    status, error = 'finished', None
    for pair in (1, 2, 3):
        start = monotonic()
        remaining = 600 - (start - began)
        if remaining <= 0:
            status = 'budget_stop'
            break
        try:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), str(out), '--pair', str(pair)],
                           check=True, timeout=min(150, remaining))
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
        if pair == 1 and monotonic() - began + 3 * elapsed > 600:
            status = 'budget_stop'
            break
    for name in INPUTS:
        require(SOURCE / name, hashes[name])
        require(out / name, hashes[name])
    require(manifest, MANIFEST_SHA)
    require(BLENDER, BLENDER_SHA)
    if status == 'finished' and len(set(digests)) != 1:
        status = 'nonidentical_repeats'
    summary = [{arm: summarize(pair['rows'], arm) for arm in ('A', 'B')} for pair in pairs]
    result = 'inconclusive'
    if status == 'finished':
        primary = pairs[0]['rows'][0]
        if primary['ink'] and primary['scores_B']['270'] >= 0:
            b = summary[0]['B']
            correct_a = sum(row['A'] == row['truth'] for row in pairs[0]['rows'] if row['kind'] == 'clean')
            correct_b = sum(row['B'] == row['truth'] for row in pairs[0]['rows'] if row['kind'] == 'clean')
            result = ('confirmed' if correct_b >= 2 and correct_b > correct_a
                      and b['clean']['wrong'] == 0 and not b['injected']['answered'] else 'refuted')
        else:
            status = 'primary_not_exercised'
    receipt = dict(status=status, error=error, hypothesis=result, durations_s=timings, summaries=summary,
                   median_s=median(timings) if timings else None, spread_s=round(max(timings)-min(timings), 3)
                   if len(timings) == 3 else None, total_s=round(monotonic() - began, 3), pair_sha256=digests,
                   pair=pairs[0] if pairs else None, revisions=dict(upstream=UPSTREAM, scorer=SCORER,
                   measured=git('rev-parse', 'HEAD').decode().strip()), source_manifest_sha256=MANIFEST_SHA,
                   source=str(SOURCE), input_sha256={name: hashes[name] for name in INPUTS},
                   engineering_sha256={name: digest(out / name) for name in artifacts}, blender_sha256=BLENDER_SHA,
                   runner_sha256=digest(Path(__file__)), lock_sha256=digest(Path('uv.lock')))
    write_json(out / 'receipt.json', receipt)
    print(result, status, out / 'receipt.json', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--pair', type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    (series(args.out.resolve()) if args.pair is None else measure(args.out.resolve(), args.pair))
