"""Replay a same-package VPM GeoJSON removal and restoration; never write to deliveries."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import time
from typing import Any
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
BASE = '088660c913fbf5d24bbaf6d3cec950a81a90c739'
R219 = '1709464bb938dc51fa17a3533fae1347c149814a:docs/research/autoresearch-delivery-package-r219/run.py'
DRIVE = Path('G:/Мой диск')
ELV = DRIVE / 'AGR-evidence/1104-elv-delivered/SM_Elevatornaya_1.zip'
AC06 = DRIVE / 'AGR-evidence/tec26-oks/FINAL-2026-10-22/AC06_PRG1/VPM/SM_Prg_1-VPM.zip'
INPUTS = {ELV: '23aac6a5f42579e8d30ce64dcaab275f2cfabf16b51aa5141d7f6a75113b2dc9',
          AC06: 'd562abe0d9f59e35f04913fc806af82e1332b3e1cffd84a1cd2833a6db3b7871'}
GEO = 'SM_Elevatornaya_1.geojson'
ARMS = ('clean', 'removed', 'restored', 'ac06')
BUDGET = 420


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def hashes(files):
    return {str(path): sha(path) for path in files}


def member_digest(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1 << 20), b''):
        digest.update(block)
    return digest.hexdigest()


def write(path, data):
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


def inventory(path):
    with ZipFile(path) as archive:
        result = {}
        for item in archive.infolist():
            if item.filename in result:
                raise ValueError(f'duplicate ZIP member: {item.filename}')
            with archive.open(item) as stream:
                result[item.filename] = member_digest(stream)
        return result


def repack(target, template, survivor, restore):
    """Use survivor for every payload except GEO, which comes only from the pinned template."""
    with ZipFile(template) as layout, ZipFile(survivor) as present, ZipFile(target, 'x') as output:
        output.comment = layout.comment
        for info in layout.infolist():
            if info.filename == GEO and not restore:
                continue
            source = layout if info.filename == GEO else present
            with source.open(info.filename) as stream, output.open(info, 'w') as member:
                shutil.copyfileobj(stream, member)


def audit():
    roots = [DRIVE / 'AGR-assets/tec26', DRIVE / 'AGR-evidence/tec26-oks']
    scope = re.compile(r'ac06|prg[_ -]?1|final|customer|source|inbox', re.I)
    zips, loose, errors = {}, {}, {}
    for root in roots:
        if not root.is_dir():
            raise FileNotFoundError(root)
        for folder, dirs, files in os.walk(root, onerror=lambda exc: errors.update({str(exc.filename): str(exc)})):
            dirs[:] = sorted(d for d in dirs if 'sokol' not in d.casefold())
            for name in sorted(files):
                path = Path(folder, name)
                rel = path.relative_to(DRIVE).as_posix()
                if 'sokol' in rel.casefold():
                    continue
                if path.suffix.casefold() == '.geojson':
                    loose[rel] = sha(path)
                if path.suffix.casefold() != '.zip' or not scope.search(str(path.relative_to(root))):
                    continue
                try:
                    with ZipFile(path) as archive:
                        members = []
                        for item in archive.infolist():
                            if item.filename.casefold().endswith('.geojson'):
                                with archive.open(item) as stream:
                                    members.append([item.filename, member_digest(stream)])
                    zips[rel] = {'sha256': sha(path), 'members': members}
                except (OSError, ValueError) as exc:
                    errors[rel] = repr(exc)
    return {'roots': [str(r) for r in roots], 'loose': dict(sorted(loose.items())),
            'zips': dict(sorted(zips.items())), 'errors': dict(sorted(errors.items()))}


def sidecars_absent(path):
    return not any(os.path.lexists(p) for p in (path.with_suffix('.build.json'),
        path.with_name(path.name + '.delivery.json'), path.parent / 'package_report.json'))


def signature(report):
    return [(stage['id'], stage['status'], [(f['name'], f['status']) for f in stage['findings']])
            for stage in report['stages']]


def run(out, archive_control=False):
    immutable = ['src', 'tools', 'standards', 'adapters', 'uv.lock', 'pyproject.toml']
    if (git('diff', '--name-only', BASE, '--', *immutable)
            or git('ls-files', '--others', '--exclude-standard', '--', *immutable)):
        raise RuntimeError('production checkout differs from pinned validator base')
    head = git('rev-parse', 'HEAD').decode().strip()
    if git('rev-parse', R219).strip() != b'21781b979c79518bddd3654abbbe70f82067fcc6':
        raise RuntimeError('R219 harness blob drift')
    parent: dict[str, Any] = {'__file__': str(ROOT / 'docs/research/autoresearch-delivery-package-r219/run.py'),
              '__name__': 'frozen_r219'}
    exec(compile(git('show', R219), R219, 'exec'), parent)
    expected = {str(path): digest for path, digest in INPUTS.items()}
    if hashes(INPUTS) != expected:
        raise RuntimeError('original ZIP hash drift')
    out.resolve().relative_to((ROOT / 'tmp').resolve())
    out.mkdir(parents=True, exist_ok=False)
    write(out / 'source-audit.json', audit())
    elv = inventory(ELV)
    ac06 = inventory(AC06)
    if [n for n in elv if n.casefold().endswith('.geojson')] != [GEO]:
        raise RuntimeError('ELV clean operand changed')
    write(out / 'input-members.json', {'elv': elv, 'ac06': ac06})
    reports = {arm: [] for arm in ARMS}
    rows = {arm: [] for arm in ARMS}
    receipt = {'inputs': expected, 'base': BASE, 'head': head, 'driver_sha256': sha(Path(__file__)),
               'status': 'running', 'scope': 'archive-control' if archive_control else 'scene', 'runs': rows}
    argv = ['uv', 'run', '--offline', '--locked', 'agr', 'validate']
    flags = ([] if archive_control else ['--scene']) + ['--profile', 'vpm', '--json']
    start = time.monotonic()
    try:
        for lap in range(1, 4):
            for arm in ARMS:
                folder = out / f'{lap}-{arm}'
                folder.mkdir()
                target = folder / ('SM_Prg_1.zip' if arm == 'ac06' else ELV.name)
                if arm == 'removed':
                    repack(target, ELV, out / f'{lap}-clean' / ELV.name, False)
                elif arm == 'restored':
                    repack(target, ELV, out / f'{lap}-removed' / ELV.name, True)
                else:
                    shutil.copyfile(AC06 if arm == 'ac06' else ELV, target)
                expected_members = ac06 if arm == 'ac06' else (elv if arm != 'removed' else
                                    {name: digest for name, digest in elv.items() if name != GEO})
                before = sha(target)
                if (not sidecars_absent(target) or inventory(target) != expected_members
                        or (arm == 'clean' and before != INPUTS[ELV]) or (arm == 'ac06' and before != INPUTS[AC06])):
                    raise RuntimeError(f'unpinned variant/operand: {target}')
                code, seconds = parent['call']([*argv, str(target.resolve()), *flags], folder / 'official', start + BUDGET)
                report = json.loads((folder / 'official.out').read_bytes())
                actual_fbx = sorted(note.split(' in Blender ', 1)[0].removeprefix('scene readback: ')
                                    for note in report['notes'] if note.startswith('scene readback: '))
                expected_fbx = sorted(n for n in expected_members if n.casefold().endswith('.fbx'))
                expected_readbacks = [] if archive_control else expected_fbx
                if code not in (0, 1, 2) or not expected_fbx or actual_fbx != expected_readbacks:
                    raise RuntimeError(f'official readback incomplete: {target} ({code}): {actual_fbx} != {expected_fbx}')
                if sha(target) != before or not sidecars_absent(target):
                    raise RuntimeError(f'variant or sidecar changed: {target}')
                report_summary = parent['summarise'](report)
                rows[arm].append(report_summary | {'zip_sha256': before, 'zip_bytes': target.stat().st_size,
                    'sidecars': 'absent before/after', 'exit': code, 'seconds': seconds, 'fbx': actual_fbx,
                    'changed_members': int(arm in {'removed', 'restored'}), 'max_stored_vertex_move_m': 0.0})
                reports[arm].append(report)
                print(arm, lap, report_summary['failed'], seconds, flush=True)
                if lap == 1 and arm == 'removed':
                    projection = (time.monotonic() - start) * 6
                    receipt['projected_seconds'] = round(projection, 3)
                    if projection > BUDGET:
                        raise TimeoutError('frozen twelve-call budget projection exceeded')
        receipt['status'] = 'complete'
        receipt['medians'] = {a: statistics.median(r['failed'] for r in rs) for a, rs in rows.items()}
        receipt['deltas'] = {f'{b}-{a}': [y['failed'] - x['failed'] for x, y in zip(rows[a], rows[b], strict=True)]
                             for a, b in [('clean', 'removed'), ('removed', 'restored')]}
        receipt['restored_finding_status_parity'] = [signature(a) == signature(b) for a, b in
                                                     zip(reports['clean'], reports['restored'], strict=True)]
        receipt['restored_full_stage_parity'] = [a['stages'] == b['stages'] for a, b in
                                                 zip(reports['clean'], reports['restored'], strict=True)]
    except (TimeoutError, subprocess.TimeoutExpired) as exc:
        receipt.update(status='budget_stop', diagnostic=str(exc))
    except Exception as exc:
        receipt.update(status='error', diagnostic=repr(exc))
        raise
    finally:
        receipt['wall_seconds'] = round(time.monotonic() - start, 3)
        receipt['originals_unchanged'] = hashes(INPUTS) == expected
        receipt['head_unchanged'] = git('rev-parse', 'HEAD').decode().strip() == head
        receipt['production_unchanged'] = not (git('diff', '--name-only', BASE, '--', *immutable)
            or git('ls-files', '--others', '--exclude-standard', '--', *immutable))
        write(out / 'receipt.json', receipt)
    return int(receipt['status'] != 'complete' or not all(receipt[k] for k in
        ('originals_unchanged', 'head_unchanged', 'production_unchanged')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--archive-control', action='store_true')
    args = parser.parse_args()
    raise SystemExit(run((ROOT / args.output).resolve(), args.archive_control))
