"""Read-only NPM transfer of #209's oracle mapping. See sibling contract."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
STAR = Path('C:/x/staropetrovskiy-maf-claude')
ZIP = '0205_ProezdStaropetrovskyi_ZU_7_A.zip'
BASE = '40b7125cc793d0f53610079c39f1c0f9b1487d2e'
PRIOR = '98aec6319c925cf40f66e5400d0d7619d7eb322a:docs/research/autoresearch-delivery-package-r209/run.py'
SCOPE = tuple(f'V00{i}' for i in range(1, 8))
FIXTURES = {
    'v013': ('pkg', 'result_lp', 'e87cab28e86c317a1df20cda2e970182679104d339c39f4b54ece74b99e6f649', '4d3a84bebc212181e500dcada457256093779beb8f848be577fc9ad2c1703348'),
    'v014': ('pkg_v014', 'result_lp_v014', 'eba779e7aa8039e846c7efad86ccac292d750d3887e5fc3cba868dc8cdd43948', 'f4168717de7d8bf12afd0f28ebdd123a9c7ab9e09956158ee20a38019b67eafd'),
    'v015': ('pkg_v015', 'result_lp_v015', '5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f', '6f003aaa72814f1a648481ebe9c3ce20c9efd989231fdc8f12f5710be34ec69c'),
}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT).decode('utf-8').strip()


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(manifest):
    for path, expected in manifest.items():
        if sha(path) != expected:
            raise ValueError(f'Hash mismatch: {path}')


def classify(ours, states):
    if not any(s in {'verified', 'failed'} for s in states.values()):
        return 'not_measured'
    if 'failed' in states.values():
        return 'agree_fail' if ours == 'fail' else 'miss'
    return 'ours_only' if ours == 'fail' else 'neither_fails'


def main(out):
    start = time.monotonic()
    head = git('rev-parse', 'HEAD')
    changed = git('diff', '--name-only', BASE).splitlines()
    if any(not p.startswith('docs/research/autoresearch-delivery-package-r212') for p in changed):
        raise ValueError('Production tree differs from pinned base')
    prior = ast.parse(git('show', PRIOR))
    mapping = next(ast.literal_eval(n.value)['lp'] for n in prior.body
                   if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'MAP' for t in n.targets))
    out.mkdir(parents=True, exist_ok=False)
    bundle = STAR / 'site4/sintez_check'
    manifest = {STAR / 'final_2026-11-20/NPM' / ZIP: FIXTURES['v015'][2]}
    fixtures = {}
    for fid, (folder, name, zip_hash, oracle_hash) in FIXTURES.items():
        archive = bundle / folder / ZIP
        oracle = bundle / f'{name}.json'
        manifest.update({archive: zip_hash, oracle: oracle_hash, STAR / f'site4/package_{fid}' / ZIP: zip_hash})
        fixtures[fid] = (archive, oracle)
    verify(manifest)
    states, rows = {}, {fid: [] for fid in fixtures}
    for fid, (archive, oracle) in fixtures.items():
        data = json.loads(oracle.read_text(encoding='utf-8-sig'))
        if Path(data['folder']) != archive.parent or data['error'] is not None or not data['has_lp']:
            raise ValueError(f'{fid}: oracle folder/side/error mismatch')
        states[fid] = {r['req_num']: {k: r[k] for k in ('state', 'errors_count', 'errors', 'name')}
                       | {'recommendations': r['recommendations']} for r in data['lp'] if r['auto']}
        copy = out / 'in' / fid / ZIP
        copy.parent.mkdir(parents=True)
        shutil.copyfile(archive, copy)
        manifest[copy] = manifest[archive]
    verify(manifest)

    def save(status):
        verify(manifest)
        if git('rev-parse', 'HEAD') != head:
            raise ValueError('HEAD drifted during measurement')
        if any(set(p.parent.iterdir()) != {p} for p in manifest if p.is_relative_to(out / 'in')):
            raise ValueError('Unexpected staging sidecar')
        stable = {fid: len(rr) == 3 and all(r['parity'] == rr[0]['parity'] for r in rr) for fid, rr in rows.items()}
        med = {fid: statistics.median(r['count'] for r in rr) if stable[fid] else None for fid, rr in rows.items()}
        paired = [b['count'] - a['count'] for a, b in zip(rows['v013'], rows['v015'])]
        hypothesis = 'inconclusive'
        if all(stable.values()) and med['v015'] is not None and med['v013'] is not None:
            hypothesis = 'confirmed' if med['v015'] < med['v013'] else 'refuted'
        result = dict(base=BASE, head=head, prior_mapping=PRIOR, status=status, hypothesis=hypothesis,
                      stable=stable, medians=med, paired_delta=paired, wall_s=round(time.monotonic()-start, 3),
                      manifest={str(p): h for p, h in manifest.items()}, rows=rows, oracle=states)
        (out / 'receipt.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8', newline='\n')

    save('prepared')
    round_one = None
    for repeat in range(1, 4):
        elapsed = time.monotonic() - start
        if round_one is not None and elapsed + round_one * (4-repeat) > 690:
            save('projected_budget_stop')
            return
        round_start = time.monotonic()
        for fid in fixtures:
            tag = f'{fid}-{repeat}'
            argv = ['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(out / 'in' / fid / ZIP),
                    '--scene', '--profile', 'npm', '--json']
            t = time.monotonic()
            with (out / f'{tag}.json').open('wb') as stdout, (out / f'{tag}.err').open('wb') as stderr:
                try:
                    proc = subprocess.run(argv, cwd=ROOT, stdout=stdout, stderr=stderr,
                                          timeout=max(0.001, 690 - (t-start)), check=False)
                except subprocess.TimeoutExpired:
                    save('timeout')
                    return
            report_path = out / f'{tag}.json'
            d = json.loads(report_path.read_text(encoding='utf-8'))
            by_id = {s['id']: s for s in d['stages']}
            st = {k: by_id[k]['status'] if k in by_id else 'absent' for k in SCOPE}
            findings = {k: by_id[k]['findings'] for k in SCOPE if k in by_id}
            native = [f for k in ('V003', 'V004') for f in findings.get(k, [])]
            if (proc.returncode not in (0, 1, 2) or d.get('code_commit') != head
                    or not any(f['name'] == 'triangulated' and f['status'] in {'pass', 'fail'} for f in native)):
                raise ValueError(f'{tag}: missing native findings, unexpected exit or revision')
            groups = {k: {r: states[fid][r]['state'] for r in mapping if mapping[r] == k and r in states[fid]} for k in SCOPE}
            cells = {k: classify(st[k], groups[k]) for k in SCOPE}
            rows[fid].append(dict(repeat=repeat, elapsed_s=round(time.monotonic()-t, 3), exit=proc.returncode,
                                  report_sha256=sha(report_path), cells=cells, count=sum(v == 'fail' for v in st.values()),
                                  parity=dict(status=st, findings=findings)))
            print(fid, repeat, rows[fid][-1]['elapsed_s'], st, cells, flush=True)
            save('running')
        if repeat == 1:
            round_one = time.monotonic() - round_start
    save('completed')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
