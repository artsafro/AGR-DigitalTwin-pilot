"""Copy-only merged CLI transfer. See the sibling R236 protocol."""
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from zipfile import ZipFile

from dt_ai.geometry.package_triangulate import _Node, _owners, _read_nodes

HEAD = 'd12a952b89b5fc9dbdc6af705a0b2492f0ea8e50'
R235 = '57050861f8cefce250f1e48acb2b6198787dadf6'
DRIVE = Path('G:/Мой диск/AGR-evidence')
FIXTURES = (
    ('moskovsky', 'npm', '1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip',
     'ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d', 0),
    ('known_bad', 'vpm', '218-truba-v003-mixed-triangulation/positive/before/SM_Nku_1.zip',
     '2fe983791566477e297aeefa09f04a1b7d176312c3fce1a8c9f1cf26138013bb', 1),
    ('accepted_active', 'vpm', 'tec26-oks/AC04/build-v003/packages/SM_Los_1.zip',
     '805b51a6a5986f500307b90aea27133db72ef3ff73f0ae48ce1c68b38635af6e', 17),
)
CLI = ['uv', 'run', '--offline', '--locked', 'agr']


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def parity(before, after, changed):
    result = {}
    expected = {(item['member'], item['object']) for item in changed}
    actual = set()
    with ZipFile(before) as lhs, ZipFile(after) as rhs:
        assert sorted(lhs.namelist()) == sorted(rhs.namelist())
        for member in lhs.namelist():
            x, y = lhs.read(member), rhs.read(member)
            result[member] = [hashlib.sha256(blob).hexdigest() for blob in (x, y)]
            if x == y:
                continue
            assert member.endswith('.fbx'), member
            left, right = (_Node('FBX', [], _read_nodes(blob, 27, len(blob))[0]) for blob in (x, y))
            a, b = ({name: geom for name, geom, _ in _owners(root)} for root in (left, right))
            assert a.keys() == b.keys()
            for name in a:
                assert a[name].one('Vertices').payload() == b[name].one('Vertices').payload(), name
                if a[name] != b[name]:
                    actual.add((member, name))
                    assert name.startswith('UCX_'), name
                    # Erase just these candidate nodes after independent vertex/protected-object checks.
                    right.one('Objects').children[right.one('Objects').children.index(b[name])] = a[name]
            assert left == right, member
    assert expected == actual, (expected, actual)
    return result


def main(out, prior=None, spent_s=0):
    start = time.monotonic()
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() == HEAD
    git_blob = subprocess.check_output(['git', 'show', f'{R235}:docs/research/autoresearch-delivery-package-r235/run.py'])
    r235: dict = {'__name__': 'r235'}
    exec(compile(git_blob, f'{R235}:run.py', 'exec'), r235)
    out.mkdir(parents=True)

    def call(args, log):
        begin = time.monotonic()
        with log.open('xb') as stdout, log.with_suffix('.err').open('xb') as stderr:
            run = subprocess.run(CLI + args, stdout=stdout, stderr=stderr,
                                 timeout=max(0.01, 720 - spent_s - (begin - start)), check=False)
        return run.returncode, round(time.monotonic() - begin, 3)

    receipts = {}
    for rnd in range(1, 4):
        for label, profile, rel, pinned, changed_count in FIXTURES:
            case = out / str(rnd) / label
            historical = prior / str(rnd) / label if prior and rnd == 1 else None
            reused = historical is not None and (historical / 'O.json').is_file()
            if reused:
                shutil.copytree(historical, case)
            source = DRIVE / rel
            before, after = (case / arm / source.name for arm in ('O', 'T'))
            if not reused:
                for p in (before, after):
                    p.parent.mkdir(parents=True)
                shutil.copyfile(source, before)
            assert sha(before) == pinned
            prep_s = None
            if not reused:
                exit_code, prep_s = call(['package', 'triangulate', '--in', str(before), '--out', str(after)], case / 'tri.json')
                assert exit_code == 0, (exit_code, case / 'tri.err')
            tri = json.loads((case / 'tri.json').read_bytes())
            changed = tri['changed_objects']
            assert len(changed) == changed_count, changed
            assert tri['max_vertex_move_m'] == 0
            output_hash = sha(after)
            assert tri['input_sha256'] == pinned and tri['output_sha256'] == output_hash
            row = {'prepare_s': prep_s, 'members': parity(before, after, changed), 'changed_objects': changed,
                   'max_vertex_move_m': 0, 'arms': {}}
            for arm, p, digest in (('O', before, pinned), ('T', after, output_hash)):
                assert list(p.parent.iterdir()) == [p]
                log = case / f'{arm}.json'
                from_prior = reused and log.is_file()
                status, wall = (None, None) if from_prior else call(
                    ['validate', str(p), '--scene', '--profile', profile, '--json'], log)
                report = json.loads(log.read_bytes())
                score = r235['summarise'](report)
                assert score['target_sha256'] == digest == sha(p) and score['code_commit'] == HEAD
                absent = {'V007', 'V008', 'V009', 'V010'} if profile == 'npm' else {'V006'}
                assert {k for k, v in score['vector'].items() if v == 'absent'} == absent
                assert from_prior or status == (0 if score['passed'] else 1)
                findings = {s['id']: s['findings'] for s in report['stages']}
                details = [f for sid in ('V003', 'V004') for f in findings[sid] if f['name'] in
                           ('triangulated', 'topology defects', 'inter-piece intersections', 'ground skirt depth')
                           or 'inter-piece' in f['name']]
                row['arms'][arm] = score | {'exit': status, 'wall_s': wall, 'report_sha256': sha(log), 'details': details,
                                              'historical_path': str(historical / log.name) if from_prior else None}
                assert list(p.parent.iterdir()) == [p]
            assert sha(source) == pinned
            o, t = (row['arms'][arm] for arm in ('O', 'T'))
            row['delta'] = t['non_pass_count'] - o['non_pass_count']
            receipts.setdefault(label, []).append(row)
            print(rnd, label, o['non_pass_count'], t['non_pass_count'], row['delta'], flush=True)
    summary = {k: {'median': {a: statistics.median(r['arms'][a]['non_pass_count'] for r in runs) for a in ('O', 'T')},
                   'deltas': [r['delta'] for r in runs]} for k, runs in receipts.items()}
    (out / 'receipt.json').write_text(json.dumps({'head': HEAD, 'summary': summary, 'runs': receipts,
                                                 'prior_budget_s': spent_s, 'walls_s': time.monotonic() - start},
                                                indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary), flush=True)


if __name__ == '__main__':
    args = sys.argv[1:]
    main(Path(args[0]).resolve(), Path(args[1]).resolve() if len(args) > 1 else None,
         int(args[2]) if len(args) > 2 else 0)
