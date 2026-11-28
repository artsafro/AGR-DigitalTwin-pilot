"""#173 unit checks for the raster view front end (no inputs, no Blender).

new-case: docs/research/autoresearch-view-face-raster/test_run.py - #173 raster edge/silhouette front end controls
"""
import importlib.util
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location('r173', Path(__file__).with_name('run.py'))
assert spec is not None and spec.loader is not None
r173 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r173)


def test_sobel_marks_a_step_and_nothing_on_flat():
    img = np.zeros((20, 20))
    img[:, 10:] = 1.0
    edges = r173.sobel_edges(img)
    assert edges[:, 9:11].all()
    assert not edges[:, :8].any() and not edges[:, 12:].any()


def test_boundary_is_the_mask_rim_only():
    m = np.zeros((7, 7), bool)
    m[1:6, 1:6] = True
    b = r173.boundary(m)
    assert b[1, 1:6].all() and b[1:6, 1].all()
    assert not b[2:5, 2:5].any()


def test_cases_cover_full_mirror_and_nine_crops():
    got = list(r173.cases(100, {'fractions': [0.25, 0.4, 0.6], 'positions': [0.0, 0.5, 1.0]}))
    assert len(got) == 11
    assert got[0] == ('full', 0, 100) and got[1] == ('mirror', 0, 100)
    assert ('partial60@1.0', 40, 60) in got
