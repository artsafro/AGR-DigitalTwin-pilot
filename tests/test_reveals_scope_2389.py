"""new-case: offline scope preflight and frozen four-tower alignment witness (#2389)."""

import hashlib
import importlib.util
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from test_reveals_metric_2230 import build

ROOT = Path(__file__).resolve().parents[1]
METRIC = 'docs/research/reveals-training-2230/reveals_metric.py'
FROZEN = '86947d6c6afffd01afaeaa3a520c4be11e084803'
SCRIPT = ROOT / METRIC.replace('reveals_metric.py', 'reveals_scope.py')


def fingerprint(*towers):
    faces, objects = [], []
    for tower, (dx, dy, dz), extra_y in towers:
        name = f'{tower}_Main'
        member = build()['faces']
        objects.append({'name': name, 'faces': len(member)})
        for face in member:
            face['o'] = len(objects) - 1
            face['v'] = [[x + dx, y + dy + (extra_y if y == 8 else 0), z + dz]
                         for x, y, z in face['v']]
        faces.extend(member)
    return {'objects': objects, 'faces': faces}


TOWERS = (('A', (0, 0, 0), 0), ('B', (80, 0, 4), 1),
          ('C', (0, 80, 2), 2), ('D', (35, 35, 50), 3))
CAND = ('A', (-20, -20, -20), 0)


def save(path, data):
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


def cli(ref, cand, *extra):
    return subprocess.run([sys.executable, str(SCRIPT), str(ref), str(cand), *map(str, extra)],
                          capture_output=True, encoding='utf-8', check=False)


def read_result(result, code):
    assert result.returncode == code, (result.stdout, result.stderr)
    return json.loads(result.stdout)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def binding(ref, cand):
    return {'reference': {'tower': 'A_Main', 'sha256': sha(ref)},
            'candidate': {'tower': 'A_Main', 'sha256': sha(cand)},
            'evidence': 'Synthetic fixture: same authored tower A, translated by (-20,-20,-20) m'}


def test_frozen_auto_aligns_to_unoccupied_package_corner(tmp_path):
    source = subprocess.check_output(['git', 'show', f'{FROZEN}:{METRIC}'], cwd=ROOT)
    assert hashlib.sha256(source).hexdigest() == '55e5298f9cb8d185225888b997fa183a23f543363f1d23b1fe35901118f6f0ee'
    metric = tmp_path / 'frozen.py'
    metric.write_bytes(source)
    cand = save(tmp_path / 'cand.json', fingerprint(CAND))
    for name, towers, shift, openings, passed in (
        ('package', TOWERS, [100, 102, 70], 48, 0),
        ('paired-control', TOWERS[:1], [20, 20, 20], 12, 12),
    ):
        ref = save(tmp_path / f'{name}.json', fingerprint(*towers))
        out = tmp_path / f'{name}-score.json'
        subprocess.run([sys.executable, str(metric), 'score', str(ref), str(cand), str(out),
                        '--align', 'auto'], check=True, capture_output=True)
        score = json.loads(out.read_bytes())
        assert score['shift'] == shift
        assert score['parts']['openings'] == openings
        assert score['parts']['passed'] == passed
        assert score['parts']['through'] == openings - passed


def test_no_scope_substitution(tmp_path):
    ref = save(tmp_path / 'ref.json', fingerprint(*TOWERS))
    cand = save(tmp_path / 'cand.json', fingerprint(CAND))
    result = read_result(cli(ref, cand), 1)
    assert result['status'] == 'incomparable'
    assert result['message'] == 'сравнение некорректно'
    assert result['exact_xy_lookalikes'] == ['A_Main']
    assert result['pair'] is None
    assert result['aggregate_max_delta_m'] == [100, 102, 70]
    assert result['reference']['max_owners'] == [['B_Main'], ['C_Main'], ['D_Main']]
    explicit = save(tmp_path / 'pair.json', binding(ref, cand))
    assert read_result(cli(ref, cand, '--binding', explicit), 1)['pair'] is None


def test_lookalikes_are_ambiguous_in_either_order(tmp_path):
    cand = save(tmp_path / 'cand.json', fingerprint(CAND))
    lookalikes = (*TOWERS[:3], ('D', (35, 35, 50), 0))
    for towers in itertools.permutations(lookalikes):
        ref = save(tmp_path / 'ref.json', fingerprint(*towers))
        result = read_result(cli(ref, cand), 1)
        assert result['status'] == 'ambiguous'
        assert result['exact_xy_lookalikes'] == ['A_Main', 'D_Main']
        assert result['pair'] is None
    ref = save(tmp_path / 'ref.json', fingerprint(TOWERS[0]))
    pair = save(tmp_path / 'pair.json', binding(ref, cand))
    assert read_result(cli(ref, cand, '--binding', pair), 0)['status'] == 'confirmed_pair'


def test_confirmation_is_bound_to_exact_inputs(tmp_path):
    ref = save(tmp_path / 'ref.json', fingerprint(TOWERS[0]))
    data = fingerprint(CAND)
    glass = dict(data['faces'][0], o=1, label='GLASS')
    data['objects'].append({'name': 'A_MainGlass', 'faces': 1})
    data['faces'].append(glass)
    cand = save(tmp_path / 'cand.json', data)
    assert read_result(cli(ref, cand), 1)['pair'] is None
    data = binding(ref, cand)
    pair = save(tmp_path / 'pair.json', data)
    confirmed = read_result(cli(ref, cand, '--binding', pair), 0)
    assert confirmed['pair'] == data
    assert confirmed['candidate']['towers']['A_Main']['members'] == ['A_Main', 'A_MainGlass']
    cand.write_bytes(cand.read_bytes() + b' ')
    assert 'candidate' in cli(ref, cand, '--binding', pair).stderr
    assert cli(ref, cand, '--binding', pair).returncode == 2
    data = binding(ref, cand)
    data['reference']['tower'] = 'MISSING_Main'
    result = cli(ref, cand, '--binding', save(pair, data))
    assert result.returncode == 2
    assert 'MISSING_Main' in result.stderr


@pytest.mark.parametrize(('kind', 'witness'), [
    ('empty', 'objects'), ('partial', 'A_Main'), ('unsupported', 'extra'),
    ('unknown', '99'), ('duplicate', 'A_Main'), ('truncated', 'JSON'),
    ('nan', 'NaN'), ('inf', 'Infinity'), ('overflow', 'finite'),
    ('boundary', 'A_Main'), ('alternate', 'face'), ('named-index', 'A_Main'),
    ('orphan-glass', 'A_MainGlass'), ('boolean-index', 'True'),
    ('overflow-metadata', 'finite'), ('duplicate-key', 'duplicate JSON key'),
])
def test_invalid_fingerprint_fails_closed(tmp_path, kind, witness):
    ref = save(tmp_path / 'ref.json', fingerprint(TOWERS[0]))
    data = fingerprint(CAND)
    if kind == 'empty':
        data = {}
    elif kind == 'partial':
        data['faces'].pop()
    elif kind == 'unsupported':
        data['objects'].append({'name': 'extra', 'faces': 1})
    elif kind == 'unknown':
        data['faces'][-1]['o'] = 99
    elif kind == 'named-index':
        data['faces'][-1]['o'] = 'A_Main'
    elif kind == 'boolean-index':
        data['faces'][-1]['o'] = True
    elif kind == 'orphan-glass':
        data['objects'][0]['name'] = 'A_MainGlass'
    elif kind == 'duplicate':
        data['objects'].append(data['objects'][0])
    elif kind in ('nan', 'inf', 'overflow'):
        data['faces'][-1]['v'][0][0] = float('nan' if kind == 'nan' else 'inf')
    elif kind == 'boundary':
        for face in data['faces']:
            for p in face['v']:
                p[2] = 0
    elif kind == 'alternate':
        data['faces'][-1]['v'] = {'x': 0, 'y': 0, 'z': 0}
    cand = save(tmp_path / 'cand.json', data)
    if kind == 'truncated':
        cand.write_bytes(cand.read_bytes()[:-1])
    if kind == 'overflow':
        cand.write_bytes(cand.read_bytes().replace(b'Infinity', b'1e999'))
    if kind == 'overflow-metadata':
        cand.write_bytes(b'{"ignored":1e999,' + cand.read_bytes()[1:])
    if kind == 'duplicate-key':
        cand.write_bytes(cand.read_bytes().replace(b'"o": 0', b'"o": 0, "o": 0', 1))
    result = cli(ref, cand)
    assert result.returncode == 2
    assert witness in result.stderr
    assert result.stdout == ''


def test_aliases_and_output_never_write(tmp_path):
    ref = save(tmp_path / 'ref.json', fingerprint(TOWERS[0]))
    cand = save(tmp_path / 'cand.json', fingerprint(CAND))
    alias = tmp_path / 'stale.partial'
    os.link(ref, alias)
    copy = tmp_path / 'same-bytes.json'
    copy.write_bytes(ref.read_bytes())
    snapshot = {p: sha(p) for p in (ref, cand, alias, copy)}
    assert cli(ref, alias).returncode == 2
    assert 'identical' in cli(ref, copy).stderr
    assert cli(ref, cand, '--output', alias).returncode == 2
    assert read_result(cli(ref, cand), 1)['pair'] is None
    assert {p: sha(p) for p in tmp_path.iterdir()} == snapshot


def test_changed_input_is_rejected(tmp_path, monkeypatch, capsys):
    ref = save(tmp_path / 'ref.json', fingerprint(TOWERS[0]))
    cand = save(tmp_path / 'cand.json', fingerprint(CAND))
    pair = save(tmp_path / 'pair.json', binding(ref, cand))
    spec = importlib.util.spec_from_file_location('reveals_scope', SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    read = Path.read_bytes

    def mutate_on_read(path):
        data = read(path)
        if path == pair:
            cand.write_bytes(read(cand) + b' ')
        return data

    monkeypatch.setattr(Path, 'read_bytes', mutate_on_read)
    assert module.main([str(ref), str(cand), '--binding', str(pair)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ''
    assert 'changed' in captured.err and 'cand.json' in captured.err
