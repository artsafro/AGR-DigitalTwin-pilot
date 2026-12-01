"""R237 driver (OBSERVE): build arms P/C/K from the archived assembled.blend, pack copy ZIPs, run the official
validator 3 rounds x 4 arms interleaved, summarise. See ../autoresearch-delivery-package-r237.md.

    uv run --offline --locked python docs/research/autoresearch-delivery-package-r237/run.py NEW_OUT
"""
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from dt_ai.core.blender_runner import blender_executable

HEAD_VALIDATOR = 'd12a952b89b5fc9dbdc6af705a0b2492f0ea8e50'
SRC = Path('G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001')
ZIP_SHA = 'ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d'
BLEND_SHA = 'e8b9219579565a0dd1fb9157d0bb743bbc5899bb1deb89afbd54147d6064c816'
NAME = '0000_MoskovskySosh1200'
ARMS = ('O', 'P', 'C', 'K')
ROOT = Path(__file__).resolve().parents[3]
CLI = ['uv', 'run', '--offline', '--locked', 'agr']


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def stage_rows(report):
    rows = {}
    for s in report['stages']:
        sid = s.get('id')
        if sid and sid[:1] == 'V' and sid[1:].isdigit() and 1 <= int(sid[1:]) <= 10:
            rows[sid] = {'status': s.get('status'),
                         'findings': [(f.get('name'), f.get('status'), f.get('observed')) for f in s.get('findings', [])]}
    return rows


def non_pass(rows):
    return sum(1 for r in rows.values() if r['status'] != 'pass')


def main(out):
    out = Path(out)
    assert not out.exists(), 'NEW_OUT must be new'
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True, cwd=ROOT).strip()
    assert subprocess.run(['git', 'merge-base', '--is-ancestor', HEAD_VALIDATOR, head], cwd=ROOT).returncode == 0
    changed = subprocess.check_output(['git', 'diff', '--name-only', HEAD_VALIDATOR, head, '--', 'src', 'tools',
                                       'standards'], text=True, cwd=ROOT).split()
    assert not changed, f'validator/tools drift vs {HEAD_VALIDATOR}: {changed}'
    zip_in, blend = SRC / f'{NAME}.zip', SRC / 'assembled.blend'
    assert sha(zip_in) == ZIP_SHA and sha(blend) == BLEND_SHA
    receipt = {'head': head, 'validator_head': HEAD_VALIDATOR, 'zip_sha256': ZIP_SHA, 'blend_sha256': BLEND_SHA,
               'arms': {}, 'runs': []}
    zips = {}
    (out / 'O').mkdir(parents=True)
    zips['O'] = out / 'O' / f'{NAME}.zip'
    shutil.copyfile(zip_in, zips['O'])
    with ZipFile(zip_in) as z:
        info = z.infolist()
        assert [i.filename for i in info] == [f'{NAME}_Ground.fbx']
    for arm in ('P', 'C', 'K'):
        d = out / arm
        t = time.time()
        subprocess.run([blender_executable(), '-b', '--factory-startup', str(blend), '--python-exit-code', '1',
                        '--python', str(Path(__file__).with_name('arm.py')), '--', arm, str(d), str(ROOT)],
                       check=True, stdout=open(out / f'blender_{arm}.log', 'w', encoding='utf-8', errors='replace'),
                       stderr=subprocess.STDOUT)
        facts = json.loads((d / 'facts.json').read_text(encoding='utf-8'))
        facts['build_s'] = round(time.time() - t, 1)
        zips[arm] = d / f'{NAME}.zip'
        with ZipFile(zips[arm], 'w', ZIP_DEFLATED) as z:
            z.write(d / f'{NAME}_Ground.fbx', f'{NAME}_Ground.fbx')
        (d / f'{NAME}_Ground.fbx').unlink()
        receipt['arms'][arm] = facts
    assert sha(blend) == BLEND_SHA, 'assembled.blend changed'
    for arm, z in zips.items():
        receipt['arms'].setdefault(arm, {})['zip_sha256'] = sha(z)
    for rnd in (1, 2, 3):
        for arm in ARMS:
            t = time.time()
            path = out / f'r{rnd}_{arm}.json'
            run = subprocess.run(CLI + ['validate', str(zips[arm]), '--scene', '--profile', 'npm', '--json'],
                                 stdout=open(path, 'w', encoding='utf-8'), stderr=subprocess.PIPE, cwd=ROOT)
            report = json.loads(path.read_text(encoding='utf-8'))
            rows = stage_rows(report)
            receipt['runs'].append({'round': rnd, 'arm': arm, 'exit': run.returncode, 'wall_s': round(time.time() - t, 1),
                                    'passed': report.get('passed'), 'non_pass': non_pass(rows),
                                    'stages': {k: v['status'] for k, v in rows.items()},
                                    'v004': rows.get('V004', {}).get('findings')})
            print(rnd, arm, receipt['runs'][-1]['non_pass'], receipt['runs'][-1]['wall_s'], flush=True)
    med = {a: statistics.median(r['non_pass'] for r in receipt['runs'] if r['arm'] == a) for a in ARMS}
    receipt['median_non_pass'] = med
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=1, ensure_ascii=False), encoding='utf-8')
    print('MEDIAN', med)


if __name__ == '__main__':
    main(sys.argv[1])
