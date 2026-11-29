"""Distinct drawing points, not repeated model support, select a shift."""

import subprocess
import types

from vote import unique_vote


def test_duplicate_support_loses_to_four_drawing_points():
    raw = subprocess.check_output([
        "git", "show", "226d08fce6895cf3c2f5adf5879704e3339de572:"
        "docs/research/autoresearch-view-face-pointreg/run.py",
    ])
    predecessor = types.ModuleType("pointreg")
    exec(compile(raw, "pointreg.py", "exec"), predecessor.__dict__)
    drawn = [(i * 1000, 0, 100 + i * 400, 100) for i in range(4)]
    clean = [(x + 20, y + 30, w, h) for x, y, w, h in drawn]
    crowded = clean + [(10000, 0, 100, 100)] * 5
    config = {"legacy": predecessor.vote, "bin_mm": 200, "size_tol": 150}
    assert predecessor.vote(drawn, crowded, 150, True) == ((10000, 0), {0})
    assert unique_vote(drawn, crowded, 150, True, **config) == ((20, 30), {0, 1, 2, 3})
    assert unique_vote(drawn, list(reversed(crowded)), 150, True, **config) == ((20, 30), {0, 1, 2, 3})
    assert unique_vote(drawn, clean, 150, True, **config) == predecessor.vote(drawn, clean, 150, True)
    assert unique_vote(drawn, crowded, 600, False, **config) == predecessor.vote(drawn, crowded, 600, False)
    assert unique_vote([], clean, 150, True, **config) == (None, set())
