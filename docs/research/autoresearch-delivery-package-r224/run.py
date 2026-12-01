"""Replay the frozen R224 missing-map experiment on disposable KPP1 ZIP copies."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import statistics
import subprocess
import time
import zipfile

BASE = '088660c913fbf5d24bbaf6d3cec950a81a90c739'
DRIVE = Path('G:/Мой диск/AGR-evidence')
SOURCES = {
    'accepted': ('1609-kpp1-package-v004/draft-b25-r1/vpm/SM_Kpp_1.zip', 'd84d1df0adc2b80e35bc5c5eaecc47ea9fb5ec95553ac3756635848b12ce1bf9'),
    'rejected': ('1278-kpp1-package/sintez-v002/SM_Kpp_1.zip', '3f4876addc766993fee18b8050518df4d7fb1241a9724bbe7986020c3193129b'),
    'decoy': ('1278-kpp1-package/sintez-v003/SM_Kpp_1.zip', 'ce2465a70698e0b8ec01517f571e53451323b1fc3ca709fd07dd1ca90d0a8ea3'),
}
LABEL = ('1278-kpp1-package/sintez-v002/agr_check.json', '83038546c75116525df0eee6dfc12eb96bec2763a39dc8477303bb0a555ef20f')
MAP = 'T_Kpp_1_Diffuse_1.1004.png'
STAGES = ('V001', 'V002', 'V003', 'V004', 'V005', 'V007')
ORDER = ('accepted-clean', 'accepted-omit', 'accepted-restore', 'accepted-decoy',
         'rejected-clean', 'rejected-omit', 'rejected-restore')
ROOT = Path(__file__).resolve().parents[3]


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def read_pinned(path, sha):
    blob = (DRIVE / path).read_bytes()
    if digest(blob) != sha:
        raise ValueError(f'source drift: {path}')
    return blob


def inventory(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            raise ValueError('duplicate member')
        return {name: z.read(name) for name in names}


def hashes(members):
    return {name: digest(body) for name, body in members.items()}


def authorize(clean_hashes, survivors, proposed):
    return (MAP in clean_hashes and MAP not in survivors
            and hashes(survivors) == {n: h for n, h in clean_hashes.items() if n != MAP}
            and digest(proposed) == clean_hashes[MAP])


def repack(path, members):
    # Same real byte mutation boundary as #1261; no validator facts are constructed.
    with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for name, body in sorted(members.items()):
            z.writestr(name, body)


def construct(out, originals):
    paths, facts = {}, {}
    foreign = inventory(originals['decoy'])[MAP]
    for lineage in ('accepted', 'rejected'):
        clean = inventory(originals[lineage])
        expected = hashes(clean)
        original = clean[MAP]
        omitted = {n: b for n, b in clean.items() if n != MAP}
        extra = {**omitted, 'unexpected.txt': b'not in original'}
        first = next(iter(omitted))
        lost = {n: b for n, b in omitted.items() if n != first}
        controls = {'exact': authorize(expected, omitted, original),
                    'extra': authorize(expected, extra, original),
                    'lost': authorize(expected, lost, original)}
        if lineage == 'accepted':
            if foreign == original:
                raise ValueError('decoy is not exercised')
            controls['same_name_decoy'] = authorize(expected, omitted, foreign)
        if not controls['exact'] or any(v for k, v in controls.items() if k != 'exact'):
            raise ValueError(f'provenance control failed: {controls}')
        membership = {'clean': clean, 'omit': omitted, 'restore': {**omitted, MAP: original}}
        if lineage == 'accepted':
            membership['decoy'] = {**omitted, MAP: foreign}
        for state, members in membership.items():
            name = f'{lineage}-{state}'
            path = out / name / 'SM_Kpp_1.zip'
            path.parent.mkdir()
            if state == 'clean':
                path.write_bytes(originals[lineage])
            else:
                repack(path, members)
            raw = path.read_bytes()
            observed = hashes(inventory(raw))
            if observed != hashes(members):
                raise ValueError('written ZIP inventory mismatch')
            changed = sorted(n for n in expected.keys() | observed.keys() if expected.get(n) != observed.get(n))
            if changed != ([MAP] if state in {'omit', 'decoy'} else []):
                raise ValueError('unexpected collateral change')
            paths[name] = path
            facts[name] = {'zip_sha256': digest(raw), 'members': observed, 'changed_vs_clean': changed}
        facts[lineage] = {'provenance_controls': controls, 'max_stored_vertex_move_m': 0.0}
    return paths, facts


def validate(out, path, expected, revision, name, scene, lap):
    def check_isolation():
        if list(path.parent.iterdir()) != [path] or digest(path.read_bytes()) != expected:
            raise ValueError(f'package or sidecar drift: {path}')

    check_isolation()
    start = time.perf_counter()
    command = ['agr', 'validate', str(path), '--profile', 'vpm', '--json']
    if scene:
        command.append('--scene')
    result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=105,
                            env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    elapsed = time.perf_counter() - start
    prefix = out / f'{lap}-{name}'
    prefix.with_suffix('.json').write_bytes(result.stdout)
    prefix.with_suffix('.stderr.txt').write_bytes(result.stderr)
    check_isolation()
    report = json.loads(result.stdout)
    rows = {s['id']: s for s in report['stages']}
    if (result.returncode not in (0, 1, 2) or not set(STAGES) <= rows.keys()
            or report['code_commit'] != revision or (scene and rows['V002']['status'] != 'pass')):
        raise ValueError(f'unsubstantiated report: {prefix}')
    statuses = {s: rows[s]['status'] for s in STAGES}
    failures = {s: [f['name'] for f in rows[s]['findings'] if f['status'] == 'fail'] for s in STAGES}
    for stage in rows.values():
        stage['findings'] = [f for f in stage['findings'] if f['name'] != 'archive size']
    semantic = digest(json.dumps(rows, sort_keys=True).encode())
    row = {'wall_s': round(elapsed, 4), 'cli_exit': result.returncode, 'status': statuses,
           'failures': failures, 'fail_count': sum(s == 'fail' for s in statuses.values()),
           'stage_signature_except_archive_size': semantic, 'report_sha256': digest(result.stdout)}
    print(lap, name, row['fail_count'], statuses['V007'], row['wall_s'], flush=True)
    return row


def summarize(rows):
    summary = {}
    for name, samples in rows.items():
        counts = [r['fail_count'] for r in samples]
        summary[name] = {'counts': counts, 'median': statistics.median(counts),
                         'range': [min(counts), max(counts)],
                         'stable': len({s['stage_signature_except_archive_size'] for s in samples}) == 1}
    confirmed = all(s['stable'] for s in summary.values())
    for lineage in ('accepted', 'rejected'):
        clean, omit, restore = (rows[f'{lineage}-{s}'] for s in ('clean', 'omit', 'restore'))
        deltas, parity = [], []
        for a, b, c in zip(clean, omit, restore, strict=True):
            deltas.append(c['fail_count'] - b['fail_count'])
            parity.append(a['stage_signature_except_archive_size'] == c['stage_signature_except_archive_size'])
            confirmed &= (a['status']['V007'], b['status']['V007'], c['status']['V007']) == ('pass', 'fail', 'pass')
            confirmed &= 'map set' in b['failures']['V007']
            confirmed &= all(a['status'][s] == b['status'][s] == c['status'][s] for s in STAGES if s != 'V007')
        summary[lineage] = {'paired_restore_minus_omit': deltas, 'clean_restore_stage_parity': parity}
        confirmed &= deltas == [-1] * 3 and all(parity)
    return summary, 'confirmed' if confirmed else 'refuted'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--scene', action='store_true')
    args = parser.parse_args()
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if subprocess.check_output(['git', 'diff', BASE, '--', 'src/', 'tools/', 'standards/', 'adapters/',
                                'uv.lock', 'pyproject.toml'], cwd=ROOT):
        raise ValueError('production inputs differ from the frozen base')
    originals = {k: read_pinned(*v) for k, v in SOURCES.items()}
    read_pinned(*LABEL)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    paths, facts = construct(out, originals)
    rows = {name: [] for name in ORDER}
    receipt = {'code_revision': revision, 'runner_sha256': digest(Path(__file__).read_bytes()),
               'sources': SOURCES, 'historical_label': LABEL, 'scene': args.scene, 'variants': facts,
               'samples': rows, 'result': 'inconclusive', 'run_status': 'running'}
    began = time.perf_counter()
    try:
        stopped = False
        for lap in range(1, 4):
            for name in ORDER:
                if args.scene and time.perf_counter() - began >= 600:
                    stopped = True
                    break
                rows[name].append(validate(out, paths[name], facts[name]['zip_sha256'], revision, name, args.scene, lap))
                if args.scene and lap == 1 and name == 'accepted-omit':
                    estimate = sum(rows[n][0]['wall_s'] for n in ORDER[:2]) * 21 / 2
                    receipt['projected_native_s'] = estimate
                    if estimate > 600:
                        stopped = True
                        break
            if stopped:
                break
        receipt['run_status'] = 'budget_stop' if stopped else 'complete'
        if not stopped:
            receipt['summary'], receipt['result'] = summarize(rows)
    except Exception:
        receipt['run_status'] = 'error'
        raise
    finally:
        for source in [*SOURCES.values(), LABEL]:
            read_pinned(*source)
        receipt['wall_s'] = round(time.perf_counter() - began, 4)
        (out / 'receipt.json').write_bytes((json.dumps(receipt, indent=2) + '\n').encode())
    print(receipt['run_status'], receipt['result'], receipt['wall_s'], flush=True)


if __name__ == '__main__':
    main()
