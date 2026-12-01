"""R232: read-only Ground-relative height screen and separate official receipts."""
import argparse
from hashlib import sha256
import io
import json
from math import ceil
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from zipfile import ZipFile, ZipInfo

import numpy as np
import shapely

ROOT = Path(__file__).resolve().parents[3]
SOURCE = Path('G:/Мой диск/AGR-evidence/1371-kpp1-delivered/v001')
STEM = '0607_77_05_0009005_117'
ACCEPTED = {
    f'{STEM}_01.fbx': 'f4d34ff999bb662451cd0fd1a42ce5577beb346a500f21935080878dbb7dcd86',
    f'{STEM}_02.fbx': '5a5ba8447ee101cbc3f8d92bda1f5a7f6f6bc95a051a1b091069f07309b5f15c',
    f'{STEM}_Ground.fbx': 'd8770f4796c8d68847af7b08f6b156d0d0fdd11809de3a1b44479747cab1aebd',
}
NATURAL = SOURCE / 'package-v007-diagnostic/0000_Kpp_1.zip'
NATURAL_HASH = '3f4bfedde844a27fce7d9d298ad89a67ac304080666b7608bf708ac36a83b6d6'
STAGES = {f'V00{i}' for i in range(1, 8)}


def sha(data):
    return sha256(data).hexdigest()


def save(path, data):
    with path.open('x', encoding='utf8', newline='\n') as stream:
        json.dump(data, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write('\n')


def archive(members):
    buf = io.BytesIO()
    with ZipFile(buf, 'w') as zf:
        for name, data in members.items():
            zf.writestr(ZipInfo(name), data)
    return buf.getvalue()


def sources():
    members = {n: (SOURCE / 'copies' / STEM / n).read_bytes() for n in ACCEPTED}
    n = NATURAL.read_bytes()
    if {k: sha(v) for k, v in members.items()} != ACCEPTED or sha(n) != NATURAL_HASH:
        raise ValueError('source hash mismatch')
    return {'C': (f'{STEM}.zip', archive(members)), 'N': (NATURAL.name, n)}


def prepare(out):
    inputs = sources()
    out.mkdir(parents=True)
    for name, data in inputs.values():
        (out / name).write_bytes(data)
    save(out / 'manifest.json', {arm: {'name': n, 'sha256': sha(d)} for arm, (n, d) in inputs.items()})


def preflight(out):
    inputs = sources()
    manifest = json.loads((out / 'manifest.json').read_bytes())
    result = {}
    for arm, (n, d) in inputs.items():
        path = out / n
        if manifest[arm] != {'name': n, 'sha256': sha(d)} or path.read_bytes() != d:
            raise ValueError(f'{arm}: fixture drift')
        result[arm] = path
    return result


def geometry(rb):
    return [m['face_geometry'] for m in rb['meshes'] if not m['name'].upper().startswith('UCX_')]


def ground_index(rb):
    blocks = []
    for mesh in geometry(rb):
        faces = mesh['polygons']
        if any(len(f) != 3 for f in faces):
            raise ValueError('Ground requires triangles')
        if faces:
            blocks.append(np.asarray(mesh['vertices'])[np.asarray(faces)])
    if not blocks:
        raise ValueError('no projected Ground triangles')
    tri = np.concatenate(blocks)
    origin = tri[:, 0, :2]
    a, b = tri[:, 1, :2] - origin, tri[:, 2, :2] - origin
    keep = (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) != 0
    tri = tri[keep]
    if not len(tri) or not np.isfinite(tri).all():
        raise ValueError('invalid projected Ground triangles')
    return tri, shapely.STRtree(shapely.polygons(tri[:, :, :2]))


def compare(ground, base, points):
    tri, tree = ground
    ids, rows = tree.query(shapely.points(points[:, :2]), predicate='intersects')
    vertices = tri[rows]
    shift = points[ids, :2] - vertices[:, 0, :2]
    a, b = vertices[:, 1, :2] - vertices[:, 0, :2], vertices[:, 2, :2] - vertices[:, 0, :2]
    denom = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    u = (shift[:, 0] * b[:, 1] - shift[:, 1] * b[:, 0]) / denom
    v = (a[:, 0] * shift[:, 1] - a[:, 1] * shift[:, 0]) / denom
    z = vertices[:, :, 2]
    highest = np.full(len(points), -np.inf)
    np.maximum.at(highest, ids, z[:, 0] + u * (z[:, 1] - z[:, 0]) + v * (z[:, 2] - z[:, 0]))
    hit = np.isfinite(highest)
    signed = points[hit, 2] - highest[hit]
    p95 = float(np.sort(abs(signed))[ceil(.95 * len(signed)) - 1]) if len(signed) else None
    return {'sampled': len(points), 'matched': len(signed), 'coverage': len(signed) / len(points),
            'p95_abs_m': p95, 'signed_range_m': [float(signed.min()), float(signed.max())] if len(signed) else None,
            'alarm': bool(len(signed) / len(points) < .95 or (p95 is not None and p95 > .5)),
            'changed': int(np.count_nonzero(np.any(base != points, axis=1))),
            'max_move_m': float(np.linalg.norm(base - points, axis=1).max()),
            'samples': [[int(i), float(gap)] for i, gap in zip(np.flatnonzero(hit), signed)]}


def observe(path, work, arm):
    from twinqa.scene import readback
    work.mkdir()
    with ZipFile(path) as zf:
        names = zf.namelist()
        ground, = [n for n in names if n == f'{path.stem}_Ground.fbx']
        pieces = [n for n in names if re.fullmatch(re.escape(path.stem) + r'_\d\d.fbx', n)]
        if len(pieces) != (2 if arm == 'C' else 1) or set(names) != {*pieces, ground}:
            raise ValueError('unexpected inventory')

        def read(name):
            member = work / name
            member.write_bytes(zf.read(name))
            return readback(member)

        index = ground_index(read(ground))
        result = {}
        for name in pieces:
            pts = np.unique(np.concatenate([m['vertices'] for m in geometry(read(name))]), axis=0)
            if not len(pts) or not np.isfinite(pts).all():
                raise ValueError('empty or nonfinite OKS vertices')
            base = pts[pts[:, 2] <= pts[:, 2].min() + .30]
            rows = {'base': compare(index, base, base)}
            if arm == 'C':
                for label, query in {'Z1': base + (0, 0, 1), 'T05': base + (.5, 0, 0),
                                     'K2': base * 1.02}.items():
                    rows[label] = compare(index, base, query)
                before, after = rows['base']['samples'], rows['Z1']['samples']
                if len(before) != len(after) or not all(i == j and abs(y - x - 1) <= 1e-6
                                                      for (i, x), (j, y) in zip(before, after)):
                    raise ValueError('vertical control changed XY or interpolation')
            result[name] = rows
        return result


def official(path, dest, timeout):
    env = dict(os.environ, PYTHONUNBUFFERED='1')
    with dest.open('xb') as out, dest.with_suffix('.stderr').open('xb') as err:
        p = subprocess.run([sys.executable, str(ROOT / 'tools/qa/validate_package.py'), str(path),
                            '--scene', '--profile', 'npm', '--json'], cwd=ROOT, stdout=out, stderr=err,
                           env=env, timeout=timeout, check=False)
    return official_counts(json.loads(dest.read_bytes()), p.returncode)


def official_counts(report, rc):
    rows = [s for s in report['stages'] if s['id'] in STAGES]
    stages = {s['id']: s['status'] for s in rows}
    if (rc not in (0, 1, 2) or report['exit_code'] != rc or report['profile'] != 'npm'
            or len(rows) != 6 or set(stages) != STAGES - {'V007'}):
        raise ValueError('missing official NPM report coverage')
    stages['V007'] = 'not_applicable'
    return {'rc': rc, 'stages': stages, 'failed': list(stages.values()).count('fail')}


def series(out, mode):
    run = out / mode
    run.mkdir()
    start = time.monotonic()
    os.environ['TWINQA_LOG_DIR'] = str(run / 'blender-logs')
    budget = 900 if mode == 'diagnose' else 2400
    trials = range(4) if mode == 'diagnose' else range(1, 4)
    for rnd in trials:
        pair_start = time.monotonic()
        paths = preflight(out)
        for arm in ('NC' if rnd % 2 == 0 else 'CN'):
            if time.monotonic() - start >= budget:
                print('budget stop before', rnd, arm, flush=True)
                return
            prefix = run / f'r{rnd}-{arm}'
            tick = time.monotonic()
            if mode == 'diagnose':
                data = observe(paths[arm], prefix, arm)
            else:
                data = official(paths[arm], prefix.with_suffix('.raw.json'), max(1, budget + start - tick))
            save(prefix.with_suffix('.json'), {'wall_s': time.monotonic() - tick, 'data': data})
            print(mode, rnd, arm, round(time.monotonic() - tick, 2), flush=True)
        preflight(out)
        if rnd == trials.start and len(trials) * (time.monotonic() - pair_start) > budget:
            print('budget stop after first pair', flush=True)
            return
    save(run / 'complete.json', {'wall_s': time.monotonic() - start, 'rounds': list(trials)})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['prepare', 'diagnose', 'official'])
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    if args.mode == 'prepare':
        prepare(args.out.resolve())
    else:
        series(args.out.resolve(), args.mode)
