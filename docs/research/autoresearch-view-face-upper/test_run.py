from pathlib import Path
import runpy

import numpy as np
import pytest


RUNNER = runpy.run_path(str(Path(__file__).with_name('run.py')))
corroborated = RUNNER['corroborated']
upper_band = RUNNER['upper_band']


@pytest.mark.parametrize(('baseline', 'upper', 'expected'), [
    ('L090', 'L090', 'L090'), ('L090', None, None),
    ('L090', 'L270', None), (None, 'L270', None),
])
def test_vote_can_only_retain_or_abstain(baseline, upper, expected):
    assert corroborated(baseline, upper) == expected


def test_band_keeps_width_and_edges_without_using_the_bottom_ink():
    edges = np.zeros((7, 9), dtype=bool)
    edges[1, 3] = edges[3, 0] = edges[6, 8] = True
    band, removed = upper_band(edges)
    assert band.shape == (4, 9)
    np.testing.assert_array_equal(band, edges[:4, :])
    assert removed == 1
    assert edges.sum() == 3


def test_no_op_and_empty_upper_support_are_distinct():
    edges = np.zeros((6, 7), dtype=bool)
    edges[5, 4] = True
    band, removed = upper_band(edges)
    assert not band.any() and removed == 1
    edges[5, 4] = False
    edges[0, 4] = True
    band, removed = upper_band(edges)
    assert band.any() and removed == 0
