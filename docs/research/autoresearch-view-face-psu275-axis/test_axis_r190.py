"""#190 new-case: axis rectangles, real proxy qualification seam and no ink at crop boundaries."""

import numpy as np
from pathlib import Path
import runpy


def module():
    return runpy.run_path(str(Path(__file__).with_name('run.py')))


def test_axis_span_uses_outer_centres_and_refuses_coincident_or_single_markers():
    span = module()['axis_span']
    assert span([(12, -339), (18, -341), (29, -339), (25, -332)], 10, 30) == (10, 30)
    assert span([(12, -339), (12, -341)], 10, 30) is None
    assert span([(12, -339), (29, -344)], 10, 30) is None


def test_clip_keeps_real_crossing_strokes_without_a_cut_edge():
    clip = module()['clip_vectors']
    vectors = np.array([[-1., -300, 5, -294], [7, -300, 6, -301],
                        [1, -300, 1, -302], [2, -350, 3, -300], [5, -294, -1, -300]])
    assert np.allclose(clip(vectors, (0, -345, 4, -258)),
                       [[0., -299, 4, -295], [1, -300, 1, -302], [4, -295, 0, -299]])
