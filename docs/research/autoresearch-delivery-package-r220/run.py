"""Replay R220's basename-only variants through the unchanged R219 validator harness."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
BASE = '088660c913fbf5d24bbaf6d3cec950a81a90c739'
R219 = '1709464bb938dc51fa17a3533fae1347c149814a'
HARNESS = f'{R219}:docs/research/autoresearch-delivery-package-r219/run.py'
HARNESS_BLOB = '21781b979c79518bddd3654abbbe70f82067fcc6'
ARMS = (
    ('ac06_baseline', 'AC06_PRG1/VPM/SM_Prg_1-VPM.zip', 'SM_Prg_1-VPM.zip'),
    ('ac06_candidate', 'AC06_PRG1/VPM/SM_Prg_1-VPM.zip', 'SM_Prg_1.zip'),
    ('ac07_clean', 'AC07_PRG2/VPM/SM_Prg_2.zip', 'SM_Prg_2.zip'),
    ('ac07_injected', 'AC07_PRG2/VPM/SM_Prg_2.zip', 'SM_Prg_2-VPM.zip'),
    ('ac07_restored', 'AC07_PRG2/VPM/SM_Prg_2.zip', 'SM_Prg_2.zip'),
)
NAMES = {'main FBX', 'FBX set', 'texture address'}
BUDGET_S = 480


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def sidecars(target):
    paths = (target.with_suffix('.build.json'), Path(str(target) + '.delivery.json'),
             target.parent / 'package_report.json')
    return {p.name: 'absent' if not os.path.lexists(p) else 'present' for p in paths}


def main(out):
    immutable = ['src', 'tools', 'standards', 'adapters', 'uv.lock', 'pyproject.toml']
    if (git('diff', '--name-only', BASE, '--', *immutable)
            or git('ls-files', '--others', '--exclude-standard', '--', *immutable)):
        raise RuntimeError('production checkout differs from pinned validator base')
    head = git('rev-parse', 'HEAD').decode().strip()
    if git('rev-parse', HARNESS).decode().strip() != HARNESS_BLOB:
        raise RuntimeError('R219 harness blob drift')
    raw = git('show', HARNESS)
    parent: dict[str, Any] = {
        '__file__': str(ROOT / 'docs/research/autoresearch-delivery-package-r219/run.py'),
        '__name__': 'frozen_r219',
    }
    exec(compile(raw, HARNESS, 'exec'), parent)
    sha_expected = {rel: parent['INPUTS'][rel] for _, rel, _ in ARMS}
    originals = {rel: parent['FINAL'] / rel for rel in sha_expected}
    if {rel: sha(path) for rel, path in originals.items()} != sha_expected:
        raise RuntimeError('original ZIP hash drift')
    out.resolve().relative_to((ROOT / 'tmp').resolve())
    out.mkdir(parents=True, exist_ok=False)
    rows = {name: [] for name, _, _ in ARMS}
    reports = {name: [] for name in rows}
    receipt = {'production_base': BASE, 'run_head': head, 'r219_harness_blob': HARNESS_BLOB,
               'driver_sha256': sha(Path(__file__)), 'inputs': sha_expected, 'runs': rows,
               'wall_seconds': None, 'status': 'running'}
    start = time.monotonic()
    deadline = start + BUDGET_S
    argv = ['uv', 'run', '--offline', '--locked', 'agr', 'validate']
    flags = ['--scene', '--profile', 'vpm', '--json']
    try:
        for round_no in range(1, 4):
            for name, rel, basename in ARMS:
                folder = out / f'{round_no}-{name}'
                folder.mkdir()
                target = folder / basename
                source = out / f'{round_no}-ac07_injected/SM_Prg_2-VPM.zip' if name == 'ac07_restored' else originals[rel]
                shutil.copyfile(source, target)
                before = sha(target)
                adjacent = sidecars(target)
                if before != sha_expected[rel] or set(adjacent.values()) != {'absent'}:
                    raise RuntimeError(f'unpinned variant/operand: {target}')
                code, secs = parent['call']([*argv, str(target.resolve()), *flags], folder / 'official', deadline)
                after = sha(target)
                if before != after or sidecars(target) != adjacent:
                    raise RuntimeError(f'variant or sidecar changed: {target}')
                report = json.loads((folder / 'official.out').read_bytes())
                if code not in (0, 1, 2) or not any('scene readback:' in note for note in report['notes']):
                    raise RuntimeError(f'official process/readback incomplete: {target} ({code})')
                summary = parent['summarise'](report)
                if set(summary['states']) != {'V001', 'V002', 'V003', 'V004', 'V005', 'V007'}:
                    raise RuntimeError(f'unexpected VPM inventory: {target}')
                rows[name].append(summary | {'exit': code, 'seconds': secs, 'basename': basename,
                    'changed_basename_vs_input': int(basename != originals[rel].name),
                    'changed_basename_vs_parent': int(basename != source.name),
                    'zip_before': before, 'zip_after': after, 'sidecars': adjacent,
                    'max_stored_vertex_move_m': 0.0})
                reports[name].append(report['stages'])
                print(name, round_no, summary['failed'], secs, flush=True)
                if round_no == 1 and name == 'ac06_candidate':
                    estimate = (time.monotonic() - start) * 15 / 2
                    receipt['projected_seconds'] = round(estimate, 3)
                    if estimate > BUDGET_S:
                        raise TimeoutError('frozen 15-call budget projection exceeded')
        receipt['status'] = 'complete'
    except (TimeoutError, subprocess.TimeoutExpired) as exc:
        receipt['status'] = 'budget_stop'
        receipt['diagnostic'] = str(exc)
    finally:
        receipt['wall_seconds'] = round(time.monotonic() - start, 3)
        receipt['originals_unchanged'] = {rel: sha(path) for rel, path in originals.items()} == sha_expected
        receipt['production_unchanged'] = (not git('diff', '--name-only', BASE, '--', *immutable)
                                            and git('rev-parse', 'HEAD').decode().strip() == head)
        if receipt['status'] == 'complete':
            receipt['medians'] = {n: statistics.median(r['failed'] for r in rs) for n, rs in rows.items()}
            receipt['deltas'] = {f'{b}-{a}': [y['failed'] - x['failed'] for x, y in zip(rows[a], rows[b], strict=True)]
                for a, b in [('ac06_baseline', 'ac06_candidate'), ('ac07_clean', 'ac07_injected'),
                             ('ac07_clean', 'ac07_restored')]}
            receipt['address_alarm_counts'] = {n: [sum(f[1] in NAMES for f in x['failing_findings'])
                                                  for x in rs] for n, rs in rows.items()}
            receipt['ac07_restore_full_stage_parity'] = [a == b for a, b in zip(
                reports['ac07_clean'], reports['ac07_restored'], strict=True)]
        (out / 'receipt.json').write_bytes((json.dumps(receipt, indent=2, ensure_ascii=False) + '\n').encode())
    if not receipt['originals_unchanged'] or not receipt['production_unchanged']:
        raise RuntimeError('input/validator drift after run')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
