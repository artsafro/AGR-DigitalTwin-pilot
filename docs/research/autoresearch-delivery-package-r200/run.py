"""Round 196 exact-member recovery protocol, applied to a VPM GeoJSON."""

import argparse
from hashlib import file_digest, sha256
import json
from os.path import lexists
from pathlib import Path
from shutil import copyfileobj
from statistics import median
import subprocess
from time import monotonic
from zipfile import ZipFile, ZipInfo

BASE = 'b3e5d21840673b0f5926774756e7cd17a3be05c3'
STEM = 'SM_ProezdStaropetrovskyi_ZU_7_A_Ground'
MEMBER = STEM + '.geojson'


def sha(data):
    return sha256(data).hexdigest()


def file_sha(path):
    with path.open('rb') as opened:
        return file_digest(opened, 'sha256').hexdigest()


def inventory(path):
    with ZipFile(path) as archive:
        rows = {}
        for info in archive.infolist():
            if info.filename in rows:
                raise ValueError('duplicate member in inventory')
            with archive.open(info) as member:
                rows[info.filename] = file_digest(member, 'sha256').hexdigest()
        return rows


def repack(source, out, *, omit=None, extra=None):
    with ZipFile(source) as before, ZipFile(out, 'x') as after:
        for name in before.namelist():
            if name != omit:
                with before.open(name) as data, after.open(name, 'w') as writer:
                    copyfileobj(data, writer, 1024 * 1024)
        if extra:
            after.writestr(ZipInfo(extra[0]), extra[1])


def restore(loss, original, missing, donor, out):
    survivors = {name: digest for name, digest in original.items() if name != missing}
    if inventory(loss) != survivors:
        raise ValueError('survivor inventory mismatch')
    if original.get(missing) != sha(donor):
        raise ValueError('donor digest mismatch')
    repack(loss, out, extra=(missing, donor))
    if inventory(out) != original:
        raise ValueError('restored inventory mismatch')


def dump(path, data):
    with path.open('x', encoding='utf-8', newline='\n') as out:
        json.dump(data, out, indent=2, sort_keys=True)
        out.write('\n')


def measure(path, profile, full, deadline):
    command = ['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(path),
               '--profile', profile, '--json']
    proc = subprocess.run(command, capture_output=True, timeout=max(0.01, deadline - monotonic()))
    full.with_suffix('.stderr').write_bytes(proc.stderr)
    report = json.loads(proc.stdout)
    dump(full, report)
    if report['exit_code'] != proc.returncode or report['target_sha256'] != file_sha(path):
        raise ValueError('validator exit or target digest drift')
    stages = {s['id']: s for s in report['stages'] if 'V001' <= s['id'] <= 'V007'}
    expected = {'V001', 'V002', 'V003', 'V004', 'V005', 'V006' if profile == 'npm' else 'V007'}
    if set(stages) != expected:
        raise ValueError(f'wrong stage inventory: {set(stages)}')
    return {'stage_states': {key: s['status'] for key, s in stages.items()},
            'failed': sum(s['status'] == 'fail' for s in stages.values()),
            'findings': {key: sorted((f for f in s['findings'] if f['name'] != 'archive size'),
                                     key=lambda f: json.dumps(f, sort_keys=True))
                         for key, s in stages.items()},
            'size_status': [f['status'] for f in stages['V001']['findings'] if f['name'] == 'archive size']}


def check_sidecars(target, delivery=None):
    receipt = target.with_suffix('.zip.delivery.json')
    expected_absent = [target.with_suffix('.build.json'), target.parent / 'package_report.json']
    if delivery is None:
        expected_absent.append(receipt)
    elif file_sha(receipt) != delivery:
        raise ValueError('delivery sidecar digest mismatch')
    if any(lexists(p) for p in expected_absent):
        raise ValueError('unpinned adjacent validator input')


def check(rows):
    clean, loss, recovered = (rows[key] for key in ('clean', 'loss', 'restored'))
    loss_v1 = loss['findings']['V001']
    witness = [f for f in loss_v1 if f['name'] == 'GeoJSON' and f['status'] == 'fail']
    if (recovered != clean or clean['stage_states']['V001'] == 'fail'
            or loss['stage_states']['V001'] != 'fail' or loss['failed'] != clean['failed'] + 1
            or len(witness) != 1 or clean['size_status'] != loss['size_status']
            or [f for f in loss_v1 if f not in witness] != clean['findings']['V001']
            or any(loss['findings'][key] != clean['findings'][key]
                   for key in clean['findings'] if key != 'V001')
            or any(loss['stage_states'][key] != clean['stage_states'][key]
                   for key in clean['stage_states'] if key != 'V001')
            or any(rows[key]['stage_states']['V001'] != 'fail' for key in ('star_npm', 'moskovsky'))):
        raise ValueError('valid observations contradict frozen parity/bounds; see pair.json')


def run(root, star, evidence):
    start = monotonic()
    runtime = ['src', 'tools', 'adapters', 'standards', 'pyproject.toml', 'uv.lock']
    if (subprocess.check_output(['git', 'diff', '--name-only', BASE, '--', *runtime])
            or subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', '--', *runtime])):
        raise ValueError('validator/standards/dependencies drifted')
    pairs, times = [], []
    inputs = {
        'clean': (star / 'final_2026-11-20/VPM' / (STEM + '.zip'),
                  '32e415f872c58caaa8ab1b941ef96103027222664e27291ac6ab9225ff338bf0'),
        'donor': (star / 'vpm_in/zu7a_2026-11-20' / MEMBER,
                  '6c7b819d11aa2718b9f88369e09467835113d0241aadea3572ab06b69cdba500'),
        'star_npm': (star / 'final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip',
                     '5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f'),
        'moskovsky': (evidence / '1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip',
                      'ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d'),
    }
    for path, expected in inputs.values():
        if file_sha(path) != expected:
            raise ValueError(f'pinned input drift: {path}')
    delivery = '70afa8dce133310e9dccc1683f8b0350e8e3b5927d4e7ce430369bb5dfc819d9'
    original = inputs['clean'][0]
    original_inventory = inventory(original)
    donor = inputs['donor'][0].read_bytes()
    if original_inventory.get(MEMBER) != sha(donor):
        raise ValueError('customer donor and versioned archive do not match')
    root.mkdir(parents=True, exist_ok=False)
    dump(root / 'inventory.json', original_inventory)
    series = monotonic()
    for i in range(1, 4):
        tick = monotonic()
        deadline = min(tick + 150, series + 480, start + 600)
        pair = root / str(i)
        lost, recovered = (pair / sub / original.name for sub in ('loss', 'restored'))
        for path in (lost, recovered):
            path.parent.mkdir(parents=True)
        repack(original, lost, omit=MEMBER)
        restore(lost, original_inventory, MEMBER, donor, recovered)
        targets = {'clean': original, 'loss': lost, 'restored': recovered,
                   **{k: inputs[k][0] for k in ('star_npm', 'moskovsky')}}
        for key, target in targets.items():
            check_sidecars(target, delivery if key == 'moskovsky' else None)
        rows = {k: measure(p, 'npm' if k in ('star_npm', 'moskovsky') else 'vpm',
                           pair / (k + '.json'), deadline) for k, p in targets.items()}
        for key, target in targets.items():
            check_sidecars(target, delivery if key == 'moskovsky' else None)
        report_hashes = {k: file_sha(pair / (k + '.json')) for k in targets}
        result = {'rows': rows, 'archive_hashes': {k: file_sha(p) for k, p in targets.items()},
                  'member_delta_from_clean': {'loss': 1, 'restored': 0}, 'restored_insertions': 1}
        dump(pair / 'pair.json', {**result, 'report_hashes': report_hashes})
        times.append(monotonic() - tick)
        print(i, {k: (v['failed'], v['stage_states']['V001']) for k, v in rows.items()}, times[-1], flush=True)
        if monotonic() > deadline:
            raise TimeoutError('pair exceeded frozen budget')
        check(rows)
        if pairs and result != pairs[0]:
            raise ValueError('paired observations drifted')
        pairs.append(result)
        lost.unlink()
        recovered.unlink()
        if i == 1 and monotonic() + 2 * times[0] > min(series + 480, start + 600):
            raise TimeoutError('first-pair budget stop')
    for path, expected in inputs.values():
        if file_sha(path) != expected:
            raise ValueError(f'post-run input drift: {path}')
    dump(root / 'receipt.json', {**pairs[0], 'pair_seconds': times, 'pair_count': len(pairs),
                                 'median_pair_seconds': median(times), 'spread_seconds': max(times) - min(times),
                                 'input_hashes': {k: v[1] for k, v in inputs.items()},
                                 'moskovsky_delivery_sha256': delivery,
                                 'inventory_sha256': file_sha(root / 'inventory.json'),
                                 'measured_git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
                                 'driver_sha256': file_sha(Path(__file__))})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--star', required=True, type=Path)
    parser.add_argument('--evidence', required=True, type=Path)
    args = parser.parse_args()
    run(args.output.resolve(), args.star.resolve(), args.evidence.resolve())
