"""Check the experimental tolerance against the real #193 correlation seam."""
import runpy
from pathlib import Path

import numpy as np

M = runpy.run_path(str(Path(__file__).with_name('run.py')))


def test_tighter_radius_changes_irregular_two_pixel_witness_but_not_exact_match():
    rng = np.random.default_rng(194)
    query = np.zeros((50, 60), dtype=bool)
    query[6:-6:5, 6:-6:5] = rng.random((8, 10)) > 0.2
    shifted = np.roll(query, 2, axis=0)
    shifted[:, :30] = np.roll(query[:, :30], -2, axis=0)
    baseline = M['scorer'](2)['pair_score']
    candidate = M['scorer'](1)['pair_score']
    assert baseline(query, shifted)[0] == 1
    assert candidate(query, shifted)[0] < 1
    assert candidate(query, query)[0] == baseline(query, query)[0] == 1


def test_historical_baseline_is_not_mutated_by_candidate():
    baseline = M['scorer'](2)
    candidate = M['scorer'](1)
    mask = np.zeros((7, 7), dtype=bool)
    mask[0, 0] = True
    assert candidate['measure'].__globals__['dilate'](mask).sum() == 4
    assert baseline['measure'].__globals__['dilate'](mask).sum() == 9
