"""Unit checks for #193 scorer on synthetic masks (no PDF needed)."""
import runpy
from pathlib import Path

import numpy as np

M = runpy.run_path(str(Path(__file__).with_name('run.py')))


def _grid(h, w, step_x, step_y):
    img = np.zeros((h, w), bool)
    img[::step_y, :] = True
    img[:, ::step_x] = True
    return img


def test_crop_finds_itself_at_its_offset():
    rng = np.random.default_rng(0)
    v = rng.random((60, 200)) > 0.9
    q = v[10:40, 120:170]
    s, off = M['pair_score'](q, v)
    assert s == 1.0 and abs(off[0] - 10) <= 2 and abs(off[1] - 120) <= 2   # 0.2 m dilation ties


def test_dilation_stays_inside_window():
    q = np.zeros((5, 5), bool)
    q[0, 0] = True
    d = M['dilate'](q)
    assert d.shape == q.shape and d[:3, :3].all() and not d[3:, :].any()


def test_decide_rule_and_absent_truth():
    assert M['decide']({0: 0.8, 90: 0.6}) == (0, 0.2)
    assert M['decide']({0: 0.8, 90: 0.75})[0] is None          # margin < 0.10
    assert M['decide']({0: 0.25})[0] is None                    # score < 0.30
    refs = {'a': {'gt_az': 0}, 'b': {'gt_az': 90}}
    per_ref = {'a': (0.9, (0, 0)), 'b': (0.4, (0, 0))}
    assert M['side_scores'](per_ref, refs, drop_az=0) == {90: 0.4}


def test_different_rhythm_scores_lower():
    v_same = _grid(40, 300, 10, 8)
    v_other = _grid(40, 300, 17, 8)
    q = v_same[:, 50:120]
    assert M['pair_score'](q, v_same)[0] > M['pair_score'](q, v_other)[0]
