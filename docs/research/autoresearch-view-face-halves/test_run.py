"""Contracts for the split-view research diagnostic."""

from pathlib import Path
from runpy import run_path

import numpy as np

subject = run_path(str(Path(__file__).with_name('run.py')))


def test_split_keeps_native_pixel_grid_and_counts_each_loss():
    edges = np.array([[0, 1, 0, 1, 1], [0, 0, 1, 0, 0]], dtype=bool)
    left, right, removed = subject['split'](edges)
    assert np.array_equal(np.concatenate([left, right], axis=1), edges)
    assert left.shape == (2, 2)
    assert removed == [3, 1]
    assert subject['split'](np.zeros((2, 4), bool))[2] == [0, 0]


def test_corroboration_pools_faces_by_building_and_never_invents_an_answer():
    pool = subject['pool']
    keep = subject['retain']
    assert pool({'L090': 0.8, 'L270': 0.79, 'R025': 0.6}) == {'L': 0.8, 'R': 0.6}
    assert keep('L090', ['L', 'L']) == 'L090'
    assert keep('L090', ['L', 'R']) is None
    assert keep('L090', ['L', None]) is None
    assert keep(None, ['L', 'L']) is None
