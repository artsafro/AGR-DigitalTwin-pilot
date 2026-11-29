"""Replay the frozen AC08 archive confirmation; no mutation of source packages."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[3]
DRIVE = Path('G:/Мой диск/AGR-evidence')
HULL = 'UCX_SM_Nku_1_Main_001'
FIXTURES = {
    'baseline': ('vpm', '559-tec26-oks-ac08-pilot-v010/SM_Nku_1.zip',
                 '2fe983791566477e297aeefa09f04a1b7d176312c3fce1a8c9f1cf26138013bb'),
    'candidate': ('vpm', '1016-ac08-ucx/package-vpm/SM_Nku_1.zip',
                  'f550a44f2da8a7a6d6bf3f3929e88d986b483ecb1db12dfedc483183ecf6a717'),
    'control': ('npm', '559-tec26-oks-ac08-pilot-v010/0000_Nku_1.zip',
                '8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3'),
}


def stage_states(report):
    selected = {f'V{i:03}' for i in range(1, 8)}
    return {s['id']: s['status'] for s in report['stages'] if s['id'] in selected}


def stage(report, key):
    row, = [s for s in report['stages'] if s['id'] == key]
    return row


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def call(argv, log, end):
    remaining = end - monotonic()
    require(remaining > 0, 'time budget exhausted')
    start = monotonic()
    with log.with_suffix('.stdout').open('xb') as out, log.with_suffix('.stderr').open('xb') as err:
        proc = subprocess.run(argv, cwd=ROOT, stdout=out, stderr=err, timeout=remaining,
                              env={**os.environ, 'TWINQA_LOG_DIR': str(log.parent / 'blender')})
    return (proc.returncode, json.loads(log.with_suffix('.stdout').read_bytes()),
            round(monotonic() - start, 6))


def replay(out, finding_only=False):
    out = out.resolve()
    require(out.is_relative_to(ROOT / 'tmp'), 'choose a fresh directory under worktree tmp')
    out.mkdir(parents=True, exist_ok=False)
    end = monotonic() + 240
    inputs = {}
    for label, (profile, rel, sha) in FIXTURES.items():
        source = DRIVE / rel
        require(digest(source) == sha, f'{label}: source hash mismatch')
        target = out / label / source.name
        target.parent.mkdir()
        shutil.copyfile(source, target)
        require(digest(target) == sha, f'{label}: staged hash mismatch')
        inputs[label] = target

    rounds = []
    for i in range(1, 4):
        start = monotonic()
        deadline = min(end, start + 75)
        folder = out / f'round-{i}'
        folder.mkdir()
        cases = {}
        for label, target in inputs.items():
            profile, _, sha = FIXTURES[label]
            code, report, secs = call(['uv', 'run', '--offline', '--locked', 'agr', 'validate',
                                       str(target), '--scene', '--profile', profile, '--json'],
                                      folder / label, deadline)
            require(code == report['exit_code'] and report['target_sha256'] == sha,
                    f'{label}: invalid validator receipt')
            states = stage_states(report)
            require(set(states) == {f'V{n:03}' for n in (1, 2, 3, 4, 5, 6 if profile == 'npm' else 7)},
                    f'{label}: unexpected stage inventory {states}')
            tri = [f for f in stage(report, 'V003')['findings'] if f['name'] == 'triangulated']
            require(len(tri) == 1, f'{label}: triangulation finding missing or ambiguous')
            cases[label] = {'states': states, 'failed': list(states.values()).count('fail'),
                            'triangulated': tri[0],
                            'V003_other': [f for f in stage(report, 'V003')['findings'] if f not in tri],
                            'V004': stage(report, 'V004')['findings'],
                            'V010': [s['findings'] for s in report['stages'] if s['id'] == 'V010'],
                            'units': [f for f in stage(report, 'V002')['findings'] if 'unit' in f['name'].lower()],
                            'validator_seconds': secs, 'archive_sha256': sha,
                            'stdout_sha256': digest(folder / f'{label}.stdout')}
        code, diff, sec = call([sys.executable, 'tools/qa/archive_diff.py', str(inputs['baseline']),
                                str(inputs['candidate']), '--expect-changed', f'{HULL}:geometry'],
                               folder / 'archive-diff', deadline)
        row = {'cases': cases, 'archive_diff_status': code, 'archive_diff': diff,
               'archive_diff_seconds': sec, 'seconds': round(monotonic() - start, 6)}
        with (folder / 'pair.json').open('x', encoding='utf8', newline='\n') as stream:
            json.dump(row, stream, ensure_ascii=False, indent=2)
        print(f'pair {i}: {[(k, v["failed"], v["states"]["V003"]) for k, v in cases.items()]}; '
              f'archive diff exit {code}; {row["seconds"]}s', flush=True)
        a, b, c = (cases[k] for k in ('baseline', 'candidate', 'control'))
        target_status = 'not_run' if finding_only else 'pass'
        require((a['failed'], b['failed']) == (2, 1) and a['states'] | {'V003': target_status} == b['states']
                and a['states']['V003'] == 'fail' and a['states']['V001'] == 'fail', 'unexpected V001–V007 delta')
        require(a['triangulated']['status'] == 'fail' and HULL in a['triangulated']['observed']
                and b['triangulated']['status'] == c['triangulated']['status'] == 'pass'
                and c['states']['V003'] == target_status,
                'named trigger/control not reproduced')
        if finding_only:
            require(a['V003_other'] == b['V003_other'], 'untargeted V003 finding drift')
            for case in (a, b, c):
                missing = [(f['name'], f['observed']) for f in case['V003_other'] if f['status'] == 'not_run']
                require(missing == [('master quads', 'quad work FBX not given (--master)')],
                        f'V003 missing evidence changed: {missing}')
        expected = [(a['V004'], b['V004']), (a['V010'], b['V010'])]
        require(all(x and x == y for x, y in expected), 'V004 or V010 finding drift')
        objects = diff.get('objects', {})
        require(code == 0 and objects.get(HULL, {}).get('changes') == ['geometry']
                and all(r['max_displacement'] == 0 for r in objects.values()),
                f'raw parity gate failed: {diff.get("errors")}')
        if rounds:
            def stable(pair):
                return {k: {f: v for f, v in x.items() if f not in {'validator_seconds', 'stdout_sha256'}}
                        for k, x in pair['cases'].items()}, pair['archive_diff']
            require(stable(row) == stable(rounds[0]), 'round-to-round readback drift')
        rounds.append(row)
    for label, (_, rel, sha) in FIXTURES.items():
        require(digest(DRIVE / rel) == digest(inputs[label]) == sha, f'{label}: postflight hash mismatch')
    walls = [r['seconds'] for r in rounds]
    return {'first_pair': rounds[0], 'pair_seconds': walls, 'median_seconds': median(walls),
            'spread_seconds': max(walls) - min(walls), 'fresh_pairs_with_exact_finding_and_diff_parity': len(rounds),
            'report_sha256_by_pair': [{k: v['stdout_sha256'] for k, v in r['cases'].items()} for r in rounds],
            'mode': 'finding-only' if finding_only else 'strict-stage',
            'originals_and_copies_unchanged': True, 'npm_operation': 'not_exercised',
            'visual_and_independent_coverage': 'not_measured'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--finding-only', action='store_true')
    args = parser.parse_args()
    destination = args.destination
    receipt = replay(destination, args.finding_only)
    with (destination / 'receipt.json').open('x', encoding='utf8', newline='\n') as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
