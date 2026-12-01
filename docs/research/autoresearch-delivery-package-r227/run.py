"""R227 replay: python run.py OUT  (see ../autoresearch-delivery-package-r227.md)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DRIVE = Path('G:/Мой диск/AGR-evidence')
SCOPE = [f'V00{i}' for i in range(1, 8)]
CAP = 12600.0
CALL_TIMEOUT = 1500
EXERCISED = ('ucx_only_fixable', 'mixed')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def preflight(out):
    spec = importlib.util.spec_from_file_location('r227_preflight', HERE / 'preflight.py')
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main(out)
    return json.loads((out / 'predictions.json').read_text(encoding='utf-8'))


def validate(path, profile, report, deadline):
    argv = ['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(path), '--scene', '--profile', profile, '--json']
    start = time.monotonic()
    timeout = min(CALL_TIMEOUT, max(0.01, deadline - start))
    with report.open('xb') as stdout, report.with_suffix('.err').open('xb') as stderr:
        proc = subprocess.run(argv, cwd=ROOT, stdout=stdout, stderr=stderr, timeout=timeout, check=False)
    row = {'exit': proc.returncode, 'seconds': round(time.monotonic() - start, 3), 'report_sha256': digest(report.read_bytes())}
    try:
        result = json.loads(report.read_text(encoding='utf-8'))
    except ValueError:
        return row | {'status': 'no_json', 'failed': None}
    stages = {s['id']: s for s in result['stages']}
    row |= {'status': 'ok', 'target_sha256': result.get('target_sha256'),
            'stages': {k: stages[k]['status'] for k in SCOPE if k in stages},
            'failed': sorted(k for k in SCOPE if k in stages and stages[k]['status'] == 'fail'),
            'fail_findings': sorted({f"{k}|{f['name']}" for k in SCOPE if k in stages
                                     for f in stages[k]['findings'] if f['status'] == 'fail'}),
            'tri': [f['status'] for f in stages.get('V003', {'findings': []})['findings'] if f['name'] == 'triangulated']}
    return row


def main(out):
    start = time.monotonic()
    deadline = start + CAP
    out.mkdir(parents=True, exist_ok=False)
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()
    frozen = json.loads((HERE / 'frozen.json').read_text(encoding='utf-8'))
    pre = preflight(out / 'pre')
    fz = {r['sha256']: r for r in frozen['rows']}
    fixtures = []
    for r in pre['rows']:
        f = fz[r['sha256']]
        assert (r['class'], r.get('arms', {}).get('after', [None, None])[1]) == (f['class'], f['after_sha256']), r['rel']
        item = {'sha256': r['sha256'], 'rel': r['rel'], 'profile': r['profile'], 'stratum': r['stratum'], 'class': r['class']}
        if r['class'] in EXERCISED:
            item['before'] = out / 'pre' / r['arms']['before'][0]
            item['after'] = out / 'pre' / r['arms']['after'][0]
            item['after_sha256'] = r['arms']['after'][1]
        else:
            iso = out / 'iso' / r['sha256'][:12] / Path(r['rel']).name
            iso.parent.mkdir(parents=True)
            shutil.copyfile(DRIVE / r['rel'], iso)
            item['before'] = iso
        assert digest(item['before'].read_bytes()) == r['sha256']
        fixtures.append(item)
    parity = digest(next(i for i in fixtures if i['sha256'].startswith('63920a3258e2'))['after'].read_bytes())
    assert parity.startswith('b9a55d2f95f0'), parity
    manifest = {'head': head, 'frozen_sha256': digest((HERE / 'frozen.json').read_bytes()),
                'driver_sha256': digest(Path(__file__).read_bytes()), 'cap_s': CAP, 'r218_parity_after': parity,
                'fixtures': [{k: str(v) if isinstance(v, Path) else v for k, v in i.items()} for i in fixtures]}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    runs = out / 'runs.jsonl'
    stop, round_s = 'complete', []
    for rnd in range(1, 4):
        tick = time.monotonic()
        try:
            for n, item in enumerate(fixtures):
                for arm in ('before', 'after'):
                    if arm not in item:
                        continue
                    rep = out / 'reports' / f'{rnd}' / f"{item['sha256'][:12]}-{arm}.json"
                    rep.parent.mkdir(parents=True, exist_ok=True)
                    row = validate(item[arm], item['profile'], rep, deadline)
                    row |= {'round': rnd, 'arm': arm, 'sha256': item['sha256']}
                    with runs.open('a', encoding='utf-8') as fh:
                        fh.write(json.dumps(row, ensure_ascii=False) + '\n')
                print(rnd, n, item['class'], item['rel'], flush=True)
        except subprocess.TimeoutExpired:
            stop = 'budget_stop'
        round_s.append(round(time.monotonic() - tick, 3))
        if stop != 'complete':
            break
        if rnd == 1 and deadline - time.monotonic() < 2 * round_s[0]:
            stop = 'budget_stop'
            break
    for item in fixtures:  # inputs untouched
        assert digest((DRIVE / item['rel']).read_bytes()) == item['sha256']
        assert digest(item['before'].read_bytes()) == item['sha256']
        if 'after' in item:
            assert digest(item['after'].read_bytes()) == item['after_sha256']
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip() == head
    receipt = summarise(fixtures, [json.loads(x) for x in runs.read_text(encoding='utf-8').splitlines()], stop)
    receipt |= {'head': head, 'manifest_sha256': digest((out / 'manifest.json').read_bytes()),
                'runs_sha256': digest(runs.read_bytes()), 'round_seconds': round_s,
                'wall_seconds': round(time.monotonic() - start, 3)}
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({k: receipt[k] for k in ('stop', 'hypothesis', 'M1', 'misses', 'wall_seconds')}, ensure_ascii=False))


def summarise(fixtures, rows, stop):
    by = {}
    for r in rows:
        by.setdefault((r['sha256'], r['arm']), []).append(r)
    complete = stop == 'complete'
    per, misses, unstable = [], [], []
    m1_before = m1_after = 0
    census = Counter()
    census_obj = {}
    sole = Counter()
    for item in fixtures:
        b = by.get((item['sha256'], 'before'), [])
        ok = [r for r in b if r['failed'] is not None]
        rec = {'rel': item['rel'], 'class': item['class'], 'stratum': item['stratum'], 'profile': item['profile']}
        if len(ok) != 3:
            rec['before'] = 'not_measured'
            per.append(rec)
            continue
        if len({tuple(r['fail_findings']) for r in ok}) != 1:
            unstable.append(item['rel'])
        nb = statistics.median(len(r['failed']) for r in ok)
        rec['before_failed_median'] = nb
        rec['before_failed'] = ok[0]['failed']
        m1_before += nb
        # census on findings failing in >= 2 of 3 rounds
        cnt = Counter(f for r in ok for f in r['fail_findings'])
        stable = sorted(f for f, c in cnt.items() if c >= 2)
        rec['fail_findings'] = stable
        stem = Path(item['rel']).stem.split('-')[0] + '|' + item['profile']
        for f in stable:
            census[(item['stratum'], f)] += 1
            census_obj.setdefault((item['stratum'], f), set()).add(stem)
        if len({f.split('|')[0] for f in stable}) == 1 and stable:
            for f in stable:
                sole[(item['stratum'], f)] += 1
        if 'after' in item:
            a = [r for r in by.get((item['sha256'], 'after'), []) if r['failed'] is not None]
            if len(a) != 3:
                rec['after'] = 'not_measured'
                m1_after += nb
            else:
                arounds = {r['round']: r for r in a}
                paired = [len(arounds[r['round']]['failed']) - len(r['failed']) for r in ok]
                na = statistics.median(len(r['failed']) for r in a)
                rec |= {'after_failed_median': na, 'after_failed': a[0]['failed'], 'paired': paired,
                        'tri_before': [r['tri'] for r in ok], 'tri_after': [r['tri'] for r in a]}
                m1_after += na
                tri_fail_after = max(x.count('fail') for x in rec['tri_after'])
                if item['class'] == 'ucx_only_fixable':
                    good = tri_fail_after == 0 and all(p in (-1, 0) for p in paired)
                else:
                    good = tri_fail_after >= 1 and paired == [0, 0, 0]
                if not good:
                    misses.append(item['rel'])
        else:
            rec['after'] = 'not_exercised'
            m1_after += nb
        per.append(rec)
    measured = all('before_failed_median' in p for p in per) and all(
        p.get('after') != 'not_measured' for p in per)
    hyp = 'inconclusive' if not (complete and measured) else ('refuted' if misses else 'confirmed')
    passing = [p['rel'] for p in per if p.get('before_failed_median') == 0]
    return {'stop': stop, 'hypothesis': hyp, 'adopt': False, 'misses': misses, 'unstable_findings': unstable,
            'M1': {'before': m1_before, 'after_with_not_exercised_carried': m1_after},
            'passing_v001_v007_before': passing,
            'census': [{'stratum': s, 'finding': f, 'fixtures': n, 'objects': sorted(census_obj[(s, f)]),
                        'sole_stage_fixtures': sole.get((s, f), 0)}
                       for (s, f), n in census.most_common()],
            'fixtures': per,
            'not_measured': ['acceptance-sheet pixels', 'NPM/VPM Max/SINTEZ/xView', 'Sokolniki', 'manual gates']}


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
