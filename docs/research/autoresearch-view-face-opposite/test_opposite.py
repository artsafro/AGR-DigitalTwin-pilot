"""New-case: opposite-face refusal distinguishes cutoff, tie, and abstain."""

from pathlib import Path
import runpy

import pytest

refuse = runpy.run_path(str(Path(__file__).with_name('run.py')))['refuse']


@pytest.mark.parametrize(('pick', 'scores', 'want'), [
    (270, {'90': 0.65, '270': 0.8, '0': 0.6}, None),
    (270, {'0': 0.6, '270': 0.8, '90': 0.65}, None),
    (270, {'90': 0.649999, '270': 0.8, '0': 0.6}, 270),
    (270, {'90': 0.65, '270': 0.8, '0': 0.65}, 270),
    (270, {'0': 0.7, '270': 0.8, '90': 0.68}, 270),
    (None, {'0': 0.8, '180': 0.75}, None),
])
def test_only_unique_close_opposite_refuses(pick, scores, want):
    assert refuse(pick, scores) == want
