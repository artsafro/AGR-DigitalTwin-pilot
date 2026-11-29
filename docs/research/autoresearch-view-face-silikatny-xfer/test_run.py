"""Unit checks for the #195 runner (no PDF needed)."""
import runpy
from pathlib import Path

import numpy as np

M = runpy.run_path(str(Path(__file__).with_name('run.py')))


def _bars(n, w=40, h=30, step=6, seed=0):
    img = np.zeros((h, w), bool)
    rng = np.random.default_rng(seed)
    for x in range(2, w - 2, step):
        img[2:h - 2, x] = True
    img[rng.integers(2, h - 2, n), :] = True
    return img


def test_no_partner_answer_counts_as_wrong():
    sc = M['scorer'](1)
    a = _bars(3, seed=1)
    refs = {'X': a, 'Y': np.zeros_like(a)}
    row = M['query_rows'](sc, {'X': a, 'Y': a}, None, refs, None)
    assert row['pick'] == 'X' and row['outcome'] == 'wrong'


def test_absent_truth_drops_the_parent_and_abstains():
    sc = M['scorer'](1)
    a = _bars(3, seed=2)
    refs = {'P': a, 'Q': np.zeros_like(a)}
    row = M['query_rows'](sc, {'P': a, 'Q': a}, 'P', refs, None)
    assert row['outcome'] == 'correct'
    assert row['absent_pick'] is None and row['absent_outcome'] == 'abstain'


def test_radius_binding_matches_arms():
    mask = np.zeros((7, 7), bool)
    mask[3, 3] = True
    assert M['scorer'](M['ARMS']['r1_194'])['measure'].__globals__['dilate'](mask).sum() == 9
    assert M['scorer'](M['ARMS']['r2_193'])['measure'].__globals__['dilate'](mask).sum() == 25


def test_verdict_requires_zero_wrong_everywhere():
    good = {'H:real_fragment': dict(correct=1, wrong=0, absent_truth={'abstain': 2}),
            'H:no_partner_crop': dict(wrong=0), 'T:no_partner_crop': dict(wrong=0)}
    assert M['verdict'](good)['H195'] == 'confirmed'
    bad = dict(good, **{'T:no_partner_crop': dict(wrong=1)})
    assert M['verdict'](bad)['H195'] == 'refuted'
