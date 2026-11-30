"""Replay round 210 on isolated VPM ZIP copies; see the frozen contract."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import statistics
import subprocess
import sys
import time
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
EVIDENCE = Path('G:/Мой диск/AGR-evidence')
BASE = '1adcb647776aed0a4f7cd9e5468eff6d08f072a2'
SOURCES = {
    'rejected': ('1278-kpp1-package/sintez-v002/SM_Kpp_1.zip', '3f4876addc766993fee18b8050518df4d7fb1241a9724bbe7986020c3193129b'),
    'historical': ('1278-kpp1-package/sintez-v003/SM_Kpp_1.zip', 'ce2465a70698e0b8ec01517f571e53451323b1fc3ca709fd07dd1ca90d0a8ea3'),
    'accepted': ('1609-kpp1-package-v004/draft-b25-r1/vpm/SM_Kpp_1.zip', 'd84d1df0adc2b80e35bc5c5eaecc47ea9fb5ec95553ac3756635848b12ce1bf9'),
    'rejected_oracle': ('1278-kpp1-package/sintez-v002/agr_check.json', '83038546c75116525df0eee6dfc12eb96bec2763a39dc8477303bb0a555ef20f'),
    'historical_oracle': ('1278-kpp1-package/sintez-v003/agr_check.json', '16d849ab6d4fc3704effefe5b799aeaf2cec1f765cc53cd2b7a6e01f844435c6'),
}
STAGES = ('V001', 'V002', 'V003', 'V004', 'V005', 'V007')  # V006 inapplicable to VPM
ORDER = ('rejected', 'corrected', 'historical', 'accepted', 'expanded', 'restored', 'nonflat')
DIFFUSE = re.compile(r'T_Kpp_1_Diffuse_1\.10\d\d\.png')
WITNESSES = [f'T_Kpp_1_Diffuse_1.{i}.png' for i in range(1004, 1008)]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def preflight():
    for name, (rel, expected) in SOURCES.items():
        if digest((EVIDENCE / rel).read_bytes()) != expected:
            raise ValueError(f'input hash mismatch: {name}')
    for name, expected in [('rejected', 'failed'), ('historical', 'verified')]:
        rel, _ = SOURCES[f'{name}_oracle']
        rows = json.loads((EVIDENCE / rel).read_bytes())['hp']
        if [r['state'] for r in rows if r['req_num'] == '2.5.3.1'] != [expected]:
            raise ValueError(f'wrong stored SINTEZ label: {name}')


def unpack(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        if not names or len(names) != len(set(names)) or any(Path(n).name != n for n in names):
            raise ValueError('expected flat ZIP with unique members')
        return {name: z.read(name) for name in names}


def repack(members):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for name, body in members.items():
            z.writestr(zipfile.ZipInfo(name), body, compress_type=zipfile.ZIP_DEFLATED)
    return b.getvalue()


def image(data):
    with Image.open(io.BytesIO(data)) as im:
        if im.format != 'PNG':
            raise ValueError('expected PNG')
        im.load()
        return im.copy()


def require_plain_rgb(data, im):
    # Do not discard colour metadata, palettes, alpha or animation on rewrites.
    if im.mode != 'RGB' or data[24:26] != b'\x08\x02':
        raise ValueError('expected 8-bit truecolour RGB')
    pos, end = 8, []
    while pos + 12 <= len(data):
        size = int.from_bytes(data[pos:pos+4], 'big')
        chunk = data[pos+4:pos+8]
        if chunk not in {b'IHDR', b'IDAT', b'IEND'}:
            raise ValueError(f'unsupported PNG chunk: {chunk!r}')
        pos += size + 12
        end.append(chunk)
        if chunk == b'IEND':
            break
    if pos != len(data) or end[:1] != [b'IHDR'] or end[-1:] != [b'IEND'] or not end[1:-1] or set(end[1:-1]) != {b'IDAT'}:
        raise ValueError('unexpected PNG layout')
    with Image.open(io.BytesIO(data)) as source:
        source.verify()


def encode(im):
    b = io.BytesIO()
    im.save(b, format='PNG')
    return b.getvalue()


def resize(members):
    changed = {}
    for name, data in members.items():
        if not DIFFUSE.fullmatch(name):
            continue
        im = image(data)
        if im.size != (2048, 2048) or im.mode != 'RGB' or im.getcolors(1) is None:
            continue
        require_plain_rgb(data, im)
        changed[name] = encode(Image.new('RGB', (256, 256), im.getpixel((0, 0))))
    return {**members, **changed}, sorted(changed)


def parity(before, after, expected, one_pixel=False):
    if list(before) != list(after) or not any(n.endswith('.fbx') for n in before):
        raise ValueError('missing FBX or changed member inventory')
    changed = sorted(n for n in before if digest(before[n]) != digest(after[n]))
    if changed != expected:
        raise ValueError(f'unexpected changed members: {changed} != {expected}')
    rows = {}
    for n in changed:
        a, b = image(before[n]), image(after[n])
        require_plain_rgb(before[n], a)
        require_plain_rgb(after[n], b)
        if one_pixel:
            if a.size != b.size or sum(x != y for x, y in zip(a.getdata(), b.getdata())) != 1:
                raise ValueError('one-pixel control did not change exactly one pixel')
        elif not (a.getcolors(1) and b.getcolors(1) and a.getpixel((0, 0)) == b.getpixel((0, 0))):
            raise ValueError('solid colour was not preserved')
        rows[n] = {'sides': [a.width, b.width], 'rgb': [a.getpixel((0, 0)), b.getpixel((0, 0))],
                   'member_sha256': [digest(before[n]), digest(after[n])]}
    return {'changed_count': len(changed), 'changed_png': rows, 'max_vertex_movement_m_from_fbx_byte_identity': 0}


def variants():
    contents = {k: (EVIDENCE / SOURCES[k][0]).read_bytes() for k in ('rejected', 'historical', 'accepted')}
    r, h, a = (unpack(contents[k]) for k in ('rejected', 'historical', 'accepted'))
    c, rc = resize(r)
    if rc != WITNESSES or resize(h)[1] or resize(a)[1]:
        raise ValueError('clean/rejected trigger census mismatch')
    v003 = {n: image(c[n]).tobytes() == image(h[n]).tobytes() for n in rc}
    selected = next(n for n in sorted(a) if DIFFUSE.fullmatch(n) and (im := image(a[n])).size == (256, 256)
                    and im.mode == 'RGB' and im.getcolors(1))
    original = image(a[selected])
    require_plain_rgb(a[selected], original)
    colour = original.getpixel((0, 0))
    e = {**a, selected: encode(Image.new('RGB', (2048, 2048), colour))}
    restored, ec = resize(e)
    if ec != [selected] or image(restored[selected]).tobytes() != original.tobytes():
        raise ValueError('inverse perturbation did not restore accepted decoded RGB')
    original.putpixel((0, 0), (colour[0] + (1 if colour[0] < 255 else -1), *colour[1:]))
    n = {**a, selected: encode(original)}
    if resize(n)[1]:
        raise ValueError('nonflat input unexpectedly rewritten')
    deltas = {}
    for name, before, after, expected in (('corrected', r, c, WITNESSES), ('expanded', a, e, [selected]),
                                            ('restored', e, restored, [selected]), ('nonflat', a, n, [selected])):
        contents[name] = repack(after)
        deltas[name] = parity(before, unpack(contents[name]), expected, name == 'nonflat')
    return contents, {'changes': deltas, 'selected': selected, 'v003_tile_exact_decoded_match': v003,
                      'trigger_counts': {'rejected': len(rc), 'historical': 0, 'accepted': 0, 'expanded': len(ec), 'nonflat': 0},
                      'not_exercised': ['historical', 'accepted', 'nonflat']}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def check_zip(path, expected):
    if sorted(p.name for p in path.parent.iterdir()) != [path.name] or digest(path.read_bytes()) != expected:
        raise ValueError(f'isolated package or sidecar drift: {path}')


def official(path, expected, out, revision):
    check_zip(path, expected)
    t = time.perf_counter()
    # The uv-managed executable is on PATH for this driver; use the real CLI alias.
    command = ['agr', 'validate', str(path), '--profile', 'vpm', '--scene', '--json']
    result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=110,
                            env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    out.write_bytes(result.stdout)
    out.with_suffix('.stderr.txt').write_bytes(result.stderr)
    elapsed = round(time.perf_counter() - t, 3)
    check_zip(path, expected)
    report = json.loads(result.stdout)
    rows = {s['id']: s for s in report['stages']}
    if (result.returncode not in (0, 1, 2) or not set(STAGES) <= rows.keys()
            or report['code_commit'] != revision or rows['V002']['status'] != 'pass'):
        raise ValueError(f'readback or revision not substantiated: {out}')
    statuses = {s: rows[s]['status'] for s in STAGES}
    findings = {s: [{k: f.get(k) for k in ('name', 'status', 'evidence', 'observed')}
                    for f in rows[s]['findings'] if f['status'] != 'pass'] for s in STAGES}
    return {'elapsed_s': elapsed, 'exit': result.returncode, 'status': statuses, 'findings': findings,
            'fail_count': sum(x == 'fail' for x in statuses.values()), 'report_sha256': digest(result.stdout)}


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    revision = git('rev-parse', 'HEAD')
    if git('diff', BASE, '--', 'src/', 'tools/', 'standards/', 'adapters/', 'uv.lock', 'pyproject.toml'):
        raise ValueError('production inputs differ from frozen base')
    preflight()
    bodies, facts = variants()
    paths, hashes = {}, {}
    for state in ORDER:
        p = out / 'in' / state / 'SM_Kpp_1.zip'
        p.parent.mkdir(parents=True)
        p.write_bytes(bodies[state])
        paths[state], hashes[state] = p, digest(bodies[state])
    runs = {s: [] for s in ORDER}
    receipt = {'revision': revision, 'base': BASE, 'inputs': SOURCES, 'candidate_zip_sha256': hashes,
               'variant_facts': facts, 'runs': runs, 'status': 'started', 'V006': 'inapplicable',
               'acceptance_sheet_pixel_diff_pct': None}
    def save():
        (out / 'receipt.json').write_bytes((json.dumps(receipt, indent=2) + '\n').encode())
    save()
    start = time.perf_counter()
    try:
        for i in range(1, 4):
            for state in ORDER:
                row = official(paths[state], hashes[state], out / f'{state}-{i}.json', revision)
                runs[state].append(row)
                print(i, state, row['status'], row['fail_count'], row['elapsed_s'], flush=True)
                save()
                if i == 1 and state == 'corrected':
                    pair_s = time.perf_counter() - start
                    receipt['first_pair_s'] = round(pair_s, 3)
                    receipt['projected_series_s'] = round(pair_s * 10.5, 3)
                    if pair_s * 10.5 > 600:
                        receipt['status'] = 'budget_stop'
                        return
                if time.perf_counter() - start > 600:
                    receipt['status'] = 'budget_stop'
                    return
            injected = runs['nonflat'][-1]
            if not any(f['name'] == 'flat placeholder' and f['status'] == 'fail' and f['evidence'] == facts['selected']
                       for f in injected['findings']['V007']):
                raise ValueError('stock V007 missed injected one-pixel placeholder defect')
        for state in ORDER:
            statuses = {(tuple(row['status'].items()), json.dumps(row['findings'], sort_keys=True)) for row in runs[state]}
            if len(statuses) != 1:
                raise ValueError(f'unstable official stage/finding verdict: {state}')
        receipt['median_fail'] = {s: statistics.median(r['fail_count'] for r in v) for s, v in runs.items()}
        receipt['corrected_minus_rejected_paired'] = [c['fail_count'] - r['fail_count']
                                                       for c, r in zip(runs['corrected'], runs['rejected'])]
        receipt['status'] = 'series_complete'
    except Exception as exc:
        receipt['status'], receipt['error'] = 'error', str(exc)
        raise
    finally:
        receipt['elapsed_s'] = round(time.perf_counter() - start, 3)
        save()
        preflight()
        for state in ORDER:
            check_zip(paths[state], hashes[state])


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
