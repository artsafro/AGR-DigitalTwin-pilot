"""Replay the frozen #218 V003 mixed-archive OBSERVE experiment."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import statistics
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DRIVE = Path('G:/Мой диск/AGR-evidence')
PRIOR = '9c7309d84cbbed68997ae906453c787cca187f21'
MODULE = 'docs/research/autoresearch-delivery-package-r217/fbx_tri.py'
INPUTS = {
    'positive': ('559-tec26-oks-ac08-pilot-v010/SM_Nku_1.zip',
                 '2fe983791566477e297aeefa09f04a1b7d176312c3fce1a8c9f1cf26138013bb', 1),
    'mixed': ('560-tec26-oks3-truba/v003/VPM/SM_Truba_1.zip',
              '63920a3258e28f1fb7ed051497497645d3df2d48cc49d58682acaaeedd07ec75', 54),
}
SCOPE = {f'V00{i}' for i in range(1, 8)}
CAP = 420


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode())


def load_fan(out):
    raw = subprocess.check_output(['git', 'show', f'{PRIOR}:{MODULE}'], cwd=ROOT)
    file = out / 'prior_fbx_tri.py'
    file.write_bytes(raw)
    spec = importlib.util.spec_from_file_location('r217_fan', file)
    fan = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = fan
    spec.loader.exec_module(fan)
    return fan, digest(raw)


def ucx(name):
    return name.startswith('UCX_')


def geometry_parity(fan, before, after, edited):
    b, a = fan.parse(before), fan.parse(after)
    bg, ag = [list(fan.geometries(doc)) for doc in (b, a)]
    names = [fan.geometry_name(g) for g in bg]
    assert names == [fan.geometry_name(g) for g in ag] and len(set(names)) == len(names)
    observed = {n for n, x, y in zip(names, bg, ag) if x != y}
    assert observed == edited and all(ucx(n) for n in observed)
    for x, y in zip(bg, ag):
        assert fan.child(x, b'Vertices') == fan.child(y, b'Vertices')
        if x != y:
            assert (x.name, x.has_null, x.props) == (y.name, y.has_null, y.props)
            x.children = y.children
    assert b['version'] == a['version'] and b['nodes'] == a['nodes']
    return {'objects': len(bg), 'edited': sorted(edited), 'protected': len(bg) - len(edited),
            'render_objects': sum(not ucx(n) for n in names), 'max_vertex_move_file_units': 0}


def prepare(fan, root, name, data, expected):
    before, after = (root / label / name for label in ('before', 'after'))
    for path in (before, after):
        path.parent.mkdir(parents=True)
    before.write_bytes(data)
    member = before.with_suffix('.fbx').name
    with zipfile.ZipFile(before) as src:
        original = src.read(member)
        updated, actions = fan.triangulate(original, only=ucx)
        edited = {a['geometry'] for a in actions if a['action'] == 'triangulated'}
        assert len(edited) == expected
        diag = [fan.triangulate_geometry(copy.deepcopy(g))
                for g in fan.geometries(fan.parse(original)) if not ucx(fan.geometry_name(g))]
        with zipfile.ZipFile(after, 'x') as dst:
            for info in src.infolist():
                dst.writestr(copy.copy(info), updated if info.filename == member else src.read(info))
    with zipfile.ZipFile(before) as src, zipfile.ZipFile(after) as dst:
        assert src.namelist() == dst.namelist() and dst.read(member) == updated
        unchanged = [n for n in src.namelist() if n != member]
        assert all(src.read(n) == dst.read(n) for n in unchanged)
    return (before, after), {
        'archives': [digest(path.read_bytes()) for path in (before, after)],
        'fbx': [digest(original), digest(updated)], 'immutable_other_members': len(unchanged),
        'geometry': geometry_parity(fan, original, updated, edited),
        'before_edited': 0, 'after_edited': len(edited), 'render_eligibility': diag, 'actions': actions,
    }


def run_arm(path, report, expected, deadline):
    assert list(path.parent.iterdir()) == [path], 'unexpected package sidecar'
    assert digest(path.read_bytes()) == expected
    argv = ['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(path), '--scene',
            '--profile', 'vpm', '--json']
    start = time.monotonic()
    with report.open('xb') as stdout, report.with_suffix('.err').open('xb') as stderr:
        process = subprocess.run(argv, cwd=ROOT, stdout=stdout, stderr=stderr,
                                 timeout=max(0.01, deadline - start), check=False)
    result = json.loads(report.read_text(encoding='utf-8'))
    assert result['target_sha256'] == expected
    assert process.returncode in (0, 1, 2)
    stages = {s['id']: s for s in result['stages']}
    failed = sorted(s for s in stages if s in SCOPE and stages[s]['status'] == 'fail')
    assert 'V003' in stages and any(n.startswith('scene readback:') for n in result['notes'])
    return {'command': argv, 'exit': process.returncode, 'seconds': round(time.monotonic() - start, 3),
            'sha256': digest(report.read_bytes()), 'failed': failed,
            'stages': {k: v['status'] for k, v in stages.items()},
            'triangulated': [f for f in stages['V003']['findings'] if f['name'] == 'triangulated'],
            'failed_findings': {k: [f for f in v['findings'] if f['status'] == 'fail'] for k, v in stages.items()},
            'watch': {k: stages[k]['findings'] for k in ('V002', 'V004', 'V010')}}


def paired(row):
    before, after = row
    return len(after['failed']) - len(before['failed'])


def tri_fails(arm):
    return sum(f['status'] == 'fail' for f in arm['triangulated'])


def main(out):
    start = time.monotonic()
    out.mkdir(parents=True, exist_ok=False)
    initial_head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()
    fan, fan_hash = load_fan(out)
    manifest = {'head': initial_head, 'prior': PRIOR, 'fan_sha256': fan_hash,
                'driver_sha256': digest(Path(__file__).read_bytes()), 'input_pins': INPUTS, 'cap_s': CAP}
    paths, prepared = {}, {}
    for key, (rel, pin, expected) in INPUTS.items():
        src = DRIVE / rel
        data = src.read_bytes()
        assert digest(data) == pin, f'input digest mismatch: {src}'
        paths[key], prepared[key] = prepare(fan, out / key, src.name, data, expected)
    manifest['prepared'] = prepared
    save(out / 'manifest.json', manifest)
    rounds, round_times, stop = [], [], 'complete'
    for i in range(1, 4):
        tick = time.monotonic()
        current = {}
        try:
            for key, files in paths.items():
                row = [run_arm(path, out / key / f'{i}-{label}.json', expected, start + CAP)
                       for label, path, expected in zip(('before', 'after'), files, prepared[key]['archives'])]
                current[key] = row
                if key == 'positive' and not (paired(row) == -1 and tri_fails(row[0]) == 1 and
                                               tri_fails(row[1]) == 0 and row[1]['triangulated']):
                    stop = 'positive_control_miss'
                    break
        except subprocess.TimeoutExpired:
            stop = 'budget_stop'
        rounds.append(current)
        round_times.append(round(time.monotonic() - tick, 3))
        print(i, {key: [arm['failed'] for arm in row] for key, row in current.items()}, round_times[-1], flush=True)
        if stop != 'complete':
            break
        if i == 1 and start + CAP - time.monotonic() < 2 * round_times[0]:
            stop = 'budget_stop'
            break
    for key, (rel, pin, _) in INPUTS.items():
        assert digest((DRIVE / rel).read_bytes()) == pin
        assert [digest(p.read_bytes()) for p in paths[key]] == prepared[key]['archives']
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip() == initial_head
    medians, deltas = {}, {}
    for key in paths:
        pairs = [row[key] for row in rounds if key in row]
        deltas[key] = [paired(row) for row in pairs]
        medians[key] = [statistics.median(len(pair[j]['failed']) for pair in pairs)
                        if len(pairs) == 3 else None for j in (0, 1)]
    refuted = stop == 'complete' and deltas['mixed'] == [0, 0, 0] and all(
        tri_fails(row['mixed'][0]) and tri_fails(row['mixed'][1]) for row in rounds)
    save(out / 'receipt.json', {'head': initial_head, 'manifest_sha256': digest((out / 'manifest.json').read_bytes()),
                                'stop': stop, 'hypothesis': 'refuted' if refuted else 'inconclusive',
                                'adopt': False, 'median': medians, 'paired_delta': deltas, 'rounds': rounds,
                                'round_seconds': round_times, 'wall_seconds': round(time.monotonic() - start, 3),
                                'not_measured': ['acceptance-sheet pixels', 'fresh accepted transfer', 'NPM',
                                                 'Max/SINTEZ/xView', 'manual gates', 'Sokolniki']})


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
