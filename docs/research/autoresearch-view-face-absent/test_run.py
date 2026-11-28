"""#175 unit checks for the untitled-view front end and the absent-tower scoring (no inputs, no Blender).

new-case: docs/research/autoresearch-view-face-absent/test_run.py - #175 absent-tower view->face controls
"""
import importlib.util
import json
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location('r175', Path(__file__).with_name('run.py'))
assert spec is not None and spec.loader is not None
r175 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r175)
FX = json.loads(Path(__file__).with_name('fixture.json').read_text(encoding='utf-8'))
GT = FX['gt']['views']


def test_view_raster_takes_scale_from_candidate_height():
    luma = np.full((700, 350), 200, np.uint8)  # 2:1 view
    out = r175.view_raster(luma, 70.0, 0.2)
    assert out.shape == (350, 175)


def test_absent_view_answer_is_wrong_and_abstain_is_correct_behaviour():
    assert r175.classify(dict(view='5', answer='R025'), GT) == 'wrong'
    assert r175.classify(dict(view='5', answer=None), GT) == 'abstain'


def test_in_model_exact_and_pair_classes():
    assert r175.classify(dict(view='A', answer='L270'), GT) == 'correct'
    assert r175.classify(dict(view='A', answer='L090'), GT) == 'wrong'  # podium side decides
    assert r175.classify(dict(view='F', answer='R205'), GT) == 'pair_correct'
    assert r175.classify(dict(view='F', answer='R115'), GT) == 'wrong'
    assert r175.classify(dict(view='B', answer='R025'), GT) == 'wrong'  # wrong tower


def test_gt_halves_and_faces_are_consistent():
    absent = [k for k, g in GT.items() if not g['in_model']]
    assert sorted(absent) == list('12345678')
    faces = {r175.face_key(t, az) for t, m in FX['models'].items() for az in m['faces_az']}
    for g in GT.values():
        if g['in_model']:
            assert set(g['pair']) <= faces and (g['exact'] is None or g['exact'] in g['pair'])


def test_cases_cover_full_mirror_and_three_crops():
    kinds = [k for k, _, _ in r175.cases(100, FX['partials'])]
    assert kinds == ['full', 'mirror', 'partial40@0.0', 'partial40@0.5', 'partial40@1.0']
