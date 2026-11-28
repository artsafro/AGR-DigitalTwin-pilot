import hashlib
import importlib.util
from pathlib import Path
import types

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location('support_replay', Path(__file__).with_name('run.py'))
assert spec is not None and spec.loader is not None
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def test_support_uses_the_scorer_being_checked():
    view = np.array([[1, 1, 2]])
    model = np.array([[7, 7, 8]])
    original = types.ModuleType('original')
    candidate = types.ModuleType('candidate')
    source = '''
def uncertainty(v, m):
    return 1.0 if len(v) == 2 else 0.8

def face_score(v, m, slack):
    return max(uncertainty(v[0, :2], m[0, :2]), uncertainty(v[0], m[0]))
'''
    exec(source, original.__dict__)
    exec(source.replace('return 1.0', 'return -1.0'), candidate.__dict__)
    assert replay.supports(original, view, model, 0) == (1.0, 1)
    assert replay.supports(candidate, view, model, 0) == (0.8, 2)
    assert candidate.face_score(view, model, 0) == 0.8


def test_trace_mismatch_fails_closed():
    module = types.ModuleType('bad')
    exec('def uncertainty(v, m): return 0.5\ndef face_score(v, m, slack): return 0.8', module.__dict__)
    original = module.uncertainty
    with pytest.raises(ValueError, match='trace'):
        replay.supports(module, np.ones((1, 2)), np.ones((1, 2)), 0)
    assert module.uncertainty is original


def test_mirror_witness_requires_changed_input_and_wrong_to_abstain():
    wrong = dict(f='W12', f_outcome='wrong', changed={'glass': 0, 'finish': 3})
    refused = dict(f=None, f_outcome='abstain')
    assert replay.mirror_witness(wrong, refused)
    assert not replay.mirror_witness({**wrong, 'changed': {'finish': 0}}, refused)
    assert not replay.mirror_witness({**wrong, **refused}, refused)
    assert not replay.mirror_witness(wrong, wrong)


def test_manifest_refuses_drift_or_missing_row(tmp_path):
    member = tmp_path / 'native.json'
    member.write_bytes(b'first')
    digest = hashlib.sha256(b'first').hexdigest()
    assert replay.member(tmp_path, {'native.json': digest}, 'native.json') == member
    with pytest.raises(ValueError, match='native.json'):
        replay.member(tmp_path, {}, 'native.json')
    member.write_bytes(b'other')
    with pytest.raises(ValueError, match='native.json'):
        replay.member(tmp_path, {'native.json': digest}, 'native.json')
