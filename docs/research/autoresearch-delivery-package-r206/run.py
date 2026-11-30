"""OBSERVE only: exact RGB PNG recompression, no archive or scene writes."""
import hashlib
import io
import json
import struct
import subprocess
import sys
import time
import zipfile
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, __version__ as pillow_version
from twinqa.png import npm_texture_findings
from twinqa.profiles import load_profiles

ROOT = Path(__file__).resolve().parents[3]
REV = '1ad9835e556693ba18ce89167b2a6c0a9a703080'
PNG = b'\x89PNG\r\n\x1a\n'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def prior():
    path = 'docs/research/autoresearch-delivery-package-r205/run.py'
    src = git('show', f'{REV}:{path}')
    scope = {'__file__': str(ROOT / path), '__name__': 'ar205_frozen'}
    exec(compile(src, f'{REV}:{path}', 'exec'), scope)
    return scope


def sha(data):
    return hashlib.sha256(data).hexdigest()


def chunks(data):
    if data[:8] != PNG:
        raise ValueError('not PNG')
    records = []
    i = len(PNG)
    while i < len(data):
        size, kind = struct.unpack_from('>I4s', data, i)
        end = i + 12 + size
        if end > len(data):
            raise ValueError('truncated PNG')
        records.append((kind, data[i:end]))
        i = end
    return records


def idat(payload):
    body = b'IDAT' + payload
    return struct.pack('>I', len(payload)) + body + struct.pack('>I', zlib.crc32(body))


def idat_bounds(records):
    inds = [i for i, (kind, _) in enumerate(records) if kind == b'IDAT']
    if not inds or inds != list(range(inds[0], inds[-1] + 1)):
        raise ValueError('expected contiguous IDAT')
    return inds[0], inds[-1] + 1


def replace_idat(data, payload):
    records = chunks(data)
    first, stop = idat_bounds(records)
    return PNG + b''.join(raw for _, raw in records[:first]) + idat(payload) + b''.join(raw for _, raw in records[stop:])


def eligible(data):
    return data[:8] == PNG and data[12:16] == b'IHDR' and data[24:29] == b'\x08\x02\x00\x00\x00'


def compare(before, after):
    if [raw for kind, raw in chunks(before) if kind != b'IDAT'] != [raw for kind, raw in chunks(after) if kind != b'IDAT']:
        raise ValueError('non-IDAT bytes changed')
    with Image.open(io.BytesIO(before)) as a, Image.open(io.BytesIO(after)) as b:
        if a.mode != 'RGB' or b.mode != 'RGB' or a.size != b.size or a.tobytes() != b.tobytes():
            raise ValueError('RGB samples changed')


def recompress(data):
    if not eligible(data):
        return data, {}
    with Image.open(io.BytesIO(data)) as im:
        pixels = np.asarray(im, dtype=np.int16)
    left = np.zeros_like(pixels)
    left[:, 1:, :] = pixels[:, :-1, :]
    up = np.zeros_like(pixels)
    up[1:, :, :] = pixels[:-1, :, :]
    diag = np.zeros_like(pixels)
    diag[1:, 1:, :] = pixels[:-1, :-1, :]
    guess = left + up - diag
    a, b, c = abs(guess - left), abs(guess - up), abs(guess - diag)
    paeth = np.where((a <= b) & (a <= c), left, np.where(b <= c, up, diag))
    best = data
    sizes = {}
    height = pixels.shape[0]
    adaptive = np.empty((height, pixels.shape[1] * 3 + 1), dtype=np.uint8)
    best_cost = np.full(height, np.iinfo(np.int64).max)
    for method, predictor in enumerate((0, left, up, (left + up) // 2, paeth)):
        rows = np.empty_like(adaptive)
        rows[:, 0] = method
        rows[:, 1:] = (pixels - predictor).astype(np.uint8).reshape(height, -1)
        cost = np.abs(rows[:, 1:].view(np.int8).astype(np.int16)).sum(axis=1)
        take = cost < best_cost
        adaptive[take] = rows[take]
        best_cost[take] = cost[take]
        candidate = replace_idat(data, zlib.compress(rows.tobytes(), level=9))
        compare(data, candidate)
        sizes[str(method)] = len(candidate)
        if len(candidate) < len(best):
            best = candidate
    candidate = replace_idat(data, zlib.compress(adaptive.tobytes(), level=9))
    compare(data, candidate)
    sizes['adaptive'] = len(candidate)
    if len(candidate) < len(best):
        best = candidate
    return best, sizes


def inventory(archive, extract):
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        return [(name, data) for name in bundle.namelist() if name.lower().endswith('.fbx')
                for data in extract(bundle.read(name))]


def byte_failures(name, data, profile):
    return sorted(f.name for f in npm_texture_findings({name: data}, profile) if f.status == 'fail')


def run(destination):
    begin = time.monotonic()
    old = prior()
    profile = load_profiles().profile('npm')
    fixtures = {key: old['FIXTURES'][key] for key in ('W', 'A1', 'A3')}
    tex_dir = old['W_TEX']

    def reference():
        return {sha(path.read_bytes()): path.name for path in sorted(tex_dir.glob('*.png'))}

    tex_names = reference()
    report = {'head': git('rev-parse', 'HEAD').decode().strip(), 'reader_rev': REV,
              'versions': [sys.version, np.__version__, pillow_version, zlib.ZLIB_RUNTIME_VERSION], 'fixtures': {}}
    for key, (path, digest) in fixtures.items():
        raw = Path(path).read_bytes()
        if sha(raw) != digest:
            raise ValueError(f'archive digest changed: {path}')
        images = inventory(raw, old['embedded_pngs'])
        if len(images) != {'W': 13, 'A1': 2, 'A3': 27}[key]:
            raise ValueError(f'unexpected atlas count: {key}')
        if key == 'W' and (set(sha(png) for _, png in images) != set(tex_names) or len(tex_names) != 13):
            raise ValueError('embedded-to-assembler inventory mismatch')
        eligible_ids = [i for i, (_, png) in enumerate(images) if eligible(png)]
        selected = set(sorted(eligible_ids, key=lambda i: (len(images[i][1]), i))[:2] if key == 'A3' else eligible_ids)
        rows = []
        for i, (member, png) in enumerate(images):
            image_hash = sha(png)
            name = tex_names[image_hash] if key == 'W' else f'{i:02d}.png'
            before = byte_failures(name, png, profile)
            result, tried = recompress(png) if i in selected else (png, {})
            after = byte_failures(name, result, profile)
            if set(after) - set(before):
                raise ValueError(f'new failure on {key}/{name}: {after}')
            rows.append({'name': name, 'fbx': member, 'sha_before': image_hash, 'sha_after': sha(result),
                         'bytes_before': len(png), 'bytes_after': len(result), 'tried': tried,
                         'status': ('changed' if result != png else 'not_exercised'),
                         'fail_before': before, 'fail_after': after})
        if key == 'W':
            expected = {f'T_MoskovskySosh1200_Ground_d_{i}.png' for i in range(3, 10)}
            if {r['name'] for r in rows if 'atlas file size' in r['fail_before']} != expected:
                raise ValueError('baseline mismatch for the positive witness')
        elif any(r['fail_before'] for r in rows):
            raise ValueError(f'clean baseline mismatch: {key}')
        report['fixtures'][key] = {'path': path, 'sha256': digest, 'images': rows}
        print(key, sum('atlas file size' in r['fail_before'] for r in rows),
              sum('atlas file size' in r['fail_after'] for r in rows),
              'changed', sum(r['status'] == 'changed' for r in rows), flush=True)
    if reference() != tex_names or any(sha(Path(p).read_bytes()) != digest for p, digest in fixtures.values()):
        raise ValueError('input bytes changed during replay')
    report['seconds'] = time.monotonic() - begin
    with destination.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write('\n')


if __name__ == '__main__':
    run(Path(sys.argv[1]))
