"""Re-run round 196 on three hash-pinned archives and one seeded Ground loss."""

import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time
from zipfile import ZipFile, ZipInfo

from twinqa.report import ValidationReport

DRIVE = Path('G:/Мой диск/AGR-evidence')
KPP = '1609-kpp1-package-v004/draft-b25-r1/'
INPUTS = {
    'kpp_npm': (KPP + 'npm/0000_Kpp_1.zip', 'npm',
                '0ee309e7a6c5e51b297a38a1b9be255e4e73e986ca353b2b39a1bb6d7e228bfe'),
    'kpp_vpm': (KPP + 'vpm/SM_Kpp_1.zip', 'vpm',
                'd84d1df0adc2b80e35bc5c5eaecc47ea9fb5ec95553ac3756635848b12ce1bf9'),
    'moskovsky_npm': ('1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip', 'npm',
                      'ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d'),
}
BASE = 'afaac543576dd4eb0ac078a6a7b3e5d6cef069ff'
GROUND = '0000_Kpp_1_Ground.fbx'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def restore(partial, verified_original, missing):
    if missing not in verified_original or missing in partial:
        raise ValueError('expected exactly one missing pinned member')
    if partial != {k: v for k, v in verified_original.items() if k != missing}:
        raise ValueError('surviving member names or bytes drifted')
    return {**partial, missing: verified_original[missing]}


def members(path):
    with ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError('ambiguous member names')
        return {name: archive.read(name) for name in names}


def measure(path, profile, deadline):
    command = ['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(path),
               '--profile', profile, '--json']
    proc = subprocess.run(command, capture_output=True, check=False,
                          timeout=max(0, deadline - time.monotonic()))
    raw = json.loads(proc.stdout)
    if proc.returncode != raw['exit_code'] or raw['target_sha256'] != sha(path.read_bytes()):
        raise RuntimeError(f'report does not bind to execution: {path}')
    report = ValidationReport.from_dict(raw)
    scoped = {stage.id: stage for stage in report.stages if 'V001' <= stage.id <= 'V007'}
    expected = {'V001', 'V002', 'V003', 'V004', 'V005', 'V006' if profile == 'npm' else 'V007'}
    if scoped.keys() != expected:
        raise RuntimeError(f'wrong scope: {scoped.keys()}')
    states = {stage.id: stage.status for stage in scoped.values()}
    return {'n_fail': sum(s == 'fail' for s in states.values()), 'states': states,
            'findings': {stage.id: sorted([f.name, f.status] for f in stage.findings)
                         for stage in scoped.values()}, 'target_sha256': raw['target_sha256']}


def run(root):
    dirty = subprocess.check_output(['git', 'diff', '--name-only', BASE, '--',
                                     'src', 'tools', 'standards', 'pyproject.toml', 'uv.lock'], text=True)
    if dirty or subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', '--',
                                         'src', 'tools', 'standards'], text=True):
        raise RuntimeError('validator/standards/dependency source differs from frozen baseline')
    root.mkdir(parents=True, exist_ok=False)
    originals = {}
    for key, (rel, profile, digest) in INPUTS.items():
        path = DRIVE / rel
        data = path.read_bytes()
        if sha(data) != digest:
            raise ValueError(f'input drift: {path}')
        originals[key] = path.name, profile, data
    round_start = time.monotonic()
    timings, pairs = [], []
    for i in range(3):
        started = time.monotonic()
        deadline = min(started + 60, round_start + 240)
        rows = {}
        for label, (name, profile, data) in originals.items():
            path = root / str(i + 1) / label / name
            path.parent.mkdir(parents=True)
            path.write_bytes(data)
            rows[label] = measure(path, profile, deadline)
        clean = root / str(i + 1) / 'kpp_npm' / originals['kpp_npm'][0]
        original_contents = members(clean)
        injected = {name: data for name, data in original_contents.items() if name != GROUND}
        paths = {}
        for label, contents in [('loss', injected), ('recovery', restore(injected, original_contents, GROUND))]:
            path = root / str(i + 1) / label / clean.name
            path.parent.mkdir()
            with ZipFile(path, 'x') as archive:
                for name, data in sorted(contents.items()):
                    archive.writestr(ZipInfo(name), data)
            if members(path) != contents:
                raise RuntimeError(f'readback drift: {path}')
            paths[label] = path
            rows[label] = measure(path, 'npm', deadline)
        if members(paths['recovery']) != original_contents:
            raise RuntimeError('restoration not exact')
        result = {'rows': rows, 'member_delta': {'loss': 1, 'recovery_vs_loss': 1, 'recovery_vs_clean': 0,
                                               'kpp_npm': 0, 'kpp_vpm': 0, 'moskovsky_npm': 0},
                  'restored_ground_sha256': sha(original_contents[GROUND])}
        (root / str(i + 1) / 'pair.json').write_bytes(json.dumps(result, indent=2).encode() + b'\n')
        clean_row, loss, recovery = (rows[k] for k in ('kpp_npm', 'loss', 'recovery'))
        if (clean_row['states']['V001'] == 'fail' or loss['states']['V001'] != 'fail'
                or ['Ground FBX', 'fail'] not in loss['findings']['V001']
                or loss['n_fail'] != clean_row['n_fail'] + 1
                or any(recovery[k] != clean_row[k] for k in ('states', 'findings'))
                or (pairs and result != pairs[0])):
            raise RuntimeError(f'pair {i + 1} misses frozen bounds; see pair.json')
        pairs.append(result)
        timings.append(time.monotonic() - started)
    for rel, _, digest in INPUTS.values():
        if sha((DRIVE / rel).read_bytes()) != digest:
            raise RuntimeError(f'original changed: {rel}')
    receipt = {'pairs': len(pairs), 'result': pairs[0], 'pair_seconds': timings,
               'median_seconds': statistics.median(timings), 'pair_spread_seconds': max(timings) - min(timings)}
    (root / 'receipt.json').write_bytes(json.dumps(receipt, indent=2).encode() + b'\n')
    print({label: row['n_fail'] for label, row in pairs[0]['rows'].items()}, timings)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
