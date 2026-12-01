"""Replay R226 on isolated ZIP copies; no model authoring or validator changes."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import statistics
import struct
import subprocess
import sys
import time
import zipfile

import numpy as np
from PIL import Image

BASE = '088660c913fbf5d24bbaf6d3cec950a81a90c739'
ROOT = Path(__file__).resolve().parents[3]
DRIVE = Path('G:/Мой диск/AGR-evidence')
MAP = 'T_Kpp_1_Diffuse_1.1001.png'
SOURCES = {
    'accepted': ('1609-kpp1-package-v004/draft-b25-r1/vpm/SM_Kpp_1.zip',
                 'd84d1df0adc2b80e35bc5c5eaecc47ea9fb5ec95553ac3756635848b12ce1bf9', 4096),
    'rejected': ('1278-kpp1-package/sintez-v002/SM_Kpp_1.zip',
                 '3f4876addc766993fee18b8050518df4d7fb1241a9724bbe7986020c3193129b', 2048),
    'historic': ('1261-checker-mutation/run-v001/corpus/kpp1_package/oversized_texture/SM_Kpp_1.zip',
                 'b903cda046ac744366dbc84e113ba7424a728b8b22d4ab237f00ebbf925bd6da', 2048),
}
LABEL = ('1278-kpp1-package/sintez-v002/agr_check.json',
         '83038546c75116525df0eee6dfc12eb96bec2763a39dc8477303bb0a555ef20f')
LINEAGES = ('accepted', 'rejected')
PAIR_STATES = ('clean', 'expanded', 'restore')
NATIVE = tuple(f'{lineage}-{state}' for lineage in LINEAGES for state in PAIR_STATES)
ARCHIVE = NATIVE + ('accepted-one-pixel', 'historic')


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def pinned(rel, expected):
    blob = (DRIVE / rel).read_bytes()
    if digest(blob) != expected:
        raise ValueError(f'input drift: {rel}')
    return blob


def members(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            raise ValueError('duplicate archive name')
        return {n: z.read(n) for n in names}


def png_rgb(blob, side):
    if blob[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not PNG')
    if struct.unpack('>IIBB', blob[16:26]) != (side, side, 8, 2):
        raise ValueError('unexpected dimensions or mode')
    cursor = 8
    chunk = b''
    while cursor < len(blob):
        length, chunk = struct.unpack_from('>I4s', blob, cursor)
        cursor += length + 12
        if chunk not in {b'IHDR', b'IDAT', b'IEND'}:
            raise ValueError(f'unsupported PNG chunk {chunk!r}')
        if chunk == b'IEND':
            break
    if cursor != len(blob) or chunk != b'IEND':
        raise ValueError('unexpected PNG end')
    with Image.open(io.BytesIO(blob)) as image:
        image.verify()
    with Image.open(io.BytesIO(blob)) as image:
        if image.mode != 'RGB' or image.size != (side, side):
            raise ValueError('decoder disagrees with PNG header')
        return np.array(image)


def encode(pixels):
    stream = io.BytesIO()
    Image.fromarray(pixels).save(stream, format='PNG', compress_level=1)
    return stream.getvalue()


def authorize(blob, side, expected_samples):
    try:
        pixels = png_rgb(blob, 8192)
    except (ValueError, OSError, struct.error) as exc:
        return {'authorized': False, 'reason': str(exc)}
    step = 8192 // side
    samples = pixels[::step, ::step]
    bad = sum(int(np.count_nonzero(np.any(pixels[y::step, x::step] != samples, axis=2)))
              for y in range(step) for x in range(step) if (y, x) != (0, 0))
    sample_hash = digest(samples.tobytes())
    return {'authorized': bad == 0 and sample_hash == expected_samples,
            'unequal_block_samples': bad, 'decoded_candidate_sha256': sample_hash}


def signature(mapping):
    return {n: digest(b) for n, b in mapping.items()}


def construct(out, originals):
    variants, guards = {}, {}

    def stage(name, lineage, mapping, clean, raw=None):
        path = out / 'packages' / name / 'SM_Kpp_1.zip'
        path.parent.mkdir(parents=True)
        if raw is not None:
            path.write_bytes(raw)
        else:
            with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
                for n, blob in sorted(mapping.items()):
                    z.writestr(zipfile.ZipInfo(n), blob, compress_type=zipfile.ZIP_DEFLATED, compresslevel=1)
        actual = path.read_bytes()
        hashes = signature(members(actual))
        if hashes != signature(mapping) or hashes.keys() != clean.keys():
            raise ValueError(f'archive parity {name}')
        changes = [n for n in sorted(hashes) if hashes[n] != clean[n]]
        if changes != ([MAP] if name.endswith(('expanded', 'one-pixel')) else []):
            raise ValueError(f'variant scope {name}: {changes}')
        variants[name] = {'zip_sha256': digest(actual), 'members': hashes,
                          'changed_members': changes, 'source': lineage,
                          'max_stored_vertex_move_m': 0.0}

    for lineage in LINEAGES:
        clean = members(originals[lineage])
        clean_hashes = signature(clean)
        side = SOURCES[lineage][2]
        source = png_rgb(clean[MAP], side)
        expected = digest(source.tobytes())
        scale = 8192 // side
        full = np.repeat(np.repeat(source, scale, axis=0), scale, axis=1)
        expanded = encode(full)
        guard = guards[lineage] = authorize(expanded, side, expected)
        guard['source_decoded_sha256'] = expected
        stage(f'{lineage}-clean', lineage, clean, clean_hashes, originals[lineage])
        stage(f'{lineage}-expanded', lineage, {**clean, MAP: expanded}, clean_hashes)
        if guard['authorized']:
            stage(f'{lineage}-restore', lineage, clean, clean_hashes)
        if lineage == 'accepted':
            full[1, 0, 0] ^= 1
            rogue = encode(full)
            if np.count_nonzero(np.any(png_rgb(rogue, 8192) != png_rgb(expanded, 8192), axis=2)) != 1:
                raise ValueError('one-pixel mutation not isolated')
            guards['one-pixel'] = authorize(rogue, side, expected)
            stage('accepted-one-pixel', lineage, {**clean, MAP: rogue}, clean_hashes)
        del full
    historic = members(originals['historic'])
    guards['historic'] = authorize(historic[MAP], SOURCES['historic'][2], guards['rejected']['source_decoded_sha256'])
    stage('historic', 'historic', historic, signature(historic), originals['historic'])
    variants['historic']['changed_members_vs_control'] = 'not measured; independent historical archive'
    variants['historic']['max_stored_vertex_move_m'] = None
    return variants, guards


def validate(out, name, arm, lap, expected, revision, remaining):
    path = out / 'packages' / name / 'SM_Kpp_1.zip'

    def check():
        if list(path.parent.iterdir()) != [path] or digest(path.read_bytes()) != expected:
            raise ValueError(f'input/sidecar drift: {path}')

    check()
    cmd = [str(Path(sys.executable).with_name('agr.exe')), 'validate', str(path), '--profile', 'vpm', '--json']
    if arm == 'native':
        cmd.append('--scene')
    start = time.monotonic()
    completed = subprocess.run(cmd, capture_output=True, cwd=ROOT, timeout=min(100, remaining),
                               env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    wall = time.monotonic() - start
    prefix = out / arm / f'{lap}-{name}'
    prefix.with_suffix('.json').write_bytes(completed.stdout)
    prefix.with_suffix('.stderr.txt').write_bytes(completed.stderr)
    check()
    report = json.loads(completed.stdout)
    rows = {r['id']: r for r in report['stages']}
    if (completed.returncode not in (0, 1, 2) or report['code_commit'] != revision
            or arm == 'native' and rows['V002']['status'] != 'pass'):
        raise ValueError(f'unsubstantiated result: {prefix}')
    statuses = {s: r['status'] for s, r in rows.items()}
    for r in rows.values():
        r['findings'] = [f for f in r['findings'] if f['name'] != 'archive size']
    result = {'count': sum(s in ('V001', 'V002', 'V003', 'V004', 'V005', 'V006', 'V007') and v == 'fail'
                           for s, v in statuses.items()),
              'statuses': statuses, 'size_fail': any(f['name'] == 'map size' and f['status'] == 'fail'
                                                    for f in rows['V007']['findings']),
              'stage_signature': digest(json.dumps(rows, sort_keys=True).encode()),
              'report_sha256': digest(completed.stdout), 'wall_s': round(wall, 3), 'exit': completed.returncode}
    print(arm, lap, name, result['count'], statuses['V007'], result['wall_s'], flush=True)
    return result


def summarize(rows, guards):
    stable = all(len({r['stage_signature'] for r in samples}) == 1 for samples in rows.values())
    summary = {n: {'count': [r['count'] for r in rs], 'median': statistics.median(r['count'] for r in rs)}
               for n, rs in rows.items()}
    ok = stable
    for lineage in LINEAGES:
        clean, expanded, restore = (rows[f'{lineage}-{k}'] for k in PAIR_STATES)
        down = [c['count'] - b['count'] for b, c in zip(expanded, restore, strict=True)]
        up = [b['count'] - a['count'] for a, b in zip(clean, expanded, strict=True)]
        parity = [a['stage_signature'] == c['stage_signature'] for a, c in zip(clean, restore, strict=True)]
        summary[lineage] = {'expanded_minus_clean': up, 'restore_minus_expanded': down, 'clean_restore_parity': parity}
        ok &= up == [1]*3 and down == [-1]*3 and all(parity) and guards[lineage]['authorized']
        ok &= all(a['statuses']['V007'] != 'fail' and b['size_fail']
                  and all(a['statuses'][s] == b['statuses'][s] for s in ('V001', 'V002', 'V003', 'V004', 'V005'))
                  for a, b in zip(clean, expanded, strict=True))
    if 'historic' in rows:
        ok &= not guards['historic']['authorized'] and all(r['size_fail'] for r in rows['historic'])
        ok &= not guards['one-pixel']['authorized'] and guards['one-pixel']['unequal_block_samples'] == 1
        ok &= all(a['count'] == b['count'] and b['size_fail']
                  for a, b in zip(rows['accepted-expanded'], rows['accepted-one-pixel'], strict=True))
    return summary, ('confirmed' if ok else 'refuted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    git = lambda *args: subprocess.check_output(['git', *args], cwd=ROOT).decode().strip()
    revision = git('rev-parse', 'HEAD')
    if git('diff', BASE, '--', 'src/', 'tools/', 'standards/', 'adapters/', 'uv.lock', 'pyproject.toml'):
        raise ValueError('production tree drift')
    if git('show', f'HEAD:{Path(__file__).resolve().relative_to(ROOT).as_posix()}') != Path(__file__).read_text().strip():
        raise ValueError('runner differs from pinned source')
    out = args.output.resolve()
    out.mkdir(parents=True)
    start = time.monotonic()
    receipt = {'head': revision, 'runner_sha256': digest(Path(__file__).read_bytes()),
               'sources': SOURCES, 'rejected_label': LABEL, 'wall_s': None,
               'result': 'inconclusive', 'run_status': 'running', 'modes': {}}
    try:
        originals = {k: pinned(*v[:2]) for k, v in SOURCES.items()}
        pinned(*LABEL)
        variants, guards = construct(out, originals)
        receipt.update(variants=variants, guards=guards)
        for arm, names in [('archive', ARCHIVE), ('native', NATIVE)]:
            (out / arm).mkdir()
            rows = {n: [] for n in names}
            mode = receipt['modes'][arm] = {'run_status': 'running', 'samples': rows}
            mode_start = time.monotonic()
            for lap in range(1, 4):
                for name in names:
                    remaining = 600 - (time.monotonic() - start)
                    if remaining <= 0:
                        raise TimeoutError('frozen 600 s budget elapsed')
                    if name not in variants:
                        raise ValueError(f'frozen control refused: {name}')
                    sample = validate(out, name, arm, lap, variants[name]['zip_sha256'], revision, remaining)
                    rows[name].append(sample)
                    if lap == 1 and name == 'accepted-expanded':
                        pair_s = sum(rows[n][0]['wall_s'] for n in names[:2])
                        mode['first_pair_s'] = pair_s
                        if arm == 'native' and pair_s / 2 * (3 * len(names) - 2) > 600 - (time.monotonic()-start):
                            raise TimeoutError('remaining native series exceeds frozen budget')
            mode['summary'], mode['result'] = summarize(rows, guards)
            mode.update(run_status='complete', wall_s=round(time.monotonic() - mode_start, 3))
        receipt.update(run_status='complete', result=('confirmed' if all(
            m['result'] == 'confirmed' for m in receipt['modes'].values()) else 'refuted'))
    except (TimeoutError, subprocess.TimeoutExpired) as exc:
        receipt.update(run_status='budget_stop', error=str(exc))
    except Exception as exc:
        receipt.update(run_status='error', error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        try:
            for row in SOURCES.values():
                pinned(*row[:2])
            pinned(*LABEL)
        finally:
            receipt['wall_s'] = round(time.monotonic() - start, 3)
            (out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(receipt['run_status'], receipt['result'], receipt['wall_s'], flush=True)


if __name__ == '__main__':
    main()
