"""Regression controls for the frozen weighted envelope, not package evidence."""

import runpy
from pathlib import Path


def spans(faces):
    return runpy.run_path(str(Path(__file__).with_name('run.py')))['area_spans'](faces)


def test_fragmented_plane_outweighs_small_extreme_faces():
    faces = [((1, 0, 0), a, (x, 0, 0)) for x, a in [(-9, 1), (0, 15), (0, 34), (10, 49), (99, 1)]]
    assert spans(faces) == [10, None, None]


def test_closed_tail_boundary_and_reverse_normal():
    faces = [((-1.0, 0.0, 0), a, (x, 0, 0)) for x, a in [(0, 5), (1, 90), (9, 5)]]
    faces.append(((0.989, 0.14, 0), 1000, (100, 100, 100)))
    assert spans(faces) == [9, None, None]
