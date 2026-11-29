from pathlib import Path
import runpy

import numpy as np

api = runpy.run_path(str(Path(__file__).with_name('run.py')))
cases, select_vectors, summarize = (api[name] for name in ('cases', 'select_vectors', 'summarize'))


def test_windows_keep_native_segments_without_painting_crop_edge():
    seg = np.array([[0, 0, 1, 1], [-1, 1, 1, 1], [1, 1, 2, 2], [2, 2, 3, 3]])
    np.testing.assert_array_equal(select_vectors(seg, (0, 0, 2, 2)), seg[[0, 2]])


def test_perturbations_count_actual_pixel_changes_and_leave_clean_unchanged():
    image = np.array([[1, 0, 0], [1, 0, 1]], dtype=bool)
    states = dict((kind, (ink, count)) for kind, ink, _, count in cases(image, image))
    assert states['clean'][1] is None
    assert states['mirror'][1] == 2
    assert states['flip'][1] == 2
    np.testing.assert_array_equal(states['clean'][0], image)
    assert dict((kind, count) for kind, _, _, count in cases(np.eye(1), np.eye(1)))['flip'] == 0


def test_keep_denominator_and_distinguish_unexercised_from_accepted_injection():
    rows = [dict(kind='clean', truth=90, B=None, changed=None),
            dict(kind='clean', truth=90, B=90, changed=None),
            dict(kind='mirror', truth=90, B=90, changed=2),
            dict(kind='flip', truth=90, B=None, changed=0)]
    result = summarize(rows, 'B')
    assert result['clean'] == dict(correct=1, wrong=0, abstain=1, accuracy=1, abstain_rate=.5)
    assert result['injected'] == dict(refused=0, answered=1, not_exercised=1)
