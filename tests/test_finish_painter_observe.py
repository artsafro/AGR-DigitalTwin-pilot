"""new-case: synthetic tests for read-only facade-mask material proposals."""

import numpy as np
import pytest

from tools.derive import finish_painter as painter


def test_observe_facade_reports_every_source_face_without_mutation():
    owner = np.array([[0, 0, 1, 1, -1], [0, 0, 1, 1, -1]])
    window = np.array([[1, 1, 1, 0, 0], [1, 0, 1, 0, 1]], dtype=bool)
    blue = np.array([[0, 0, 0, 1, 0], [0, 0, 0, 1, 0]], dtype=bool)
    faces = ('main:0', 'main:1', 'main:2')
    original = owner.copy(), window.copy(), blue.copy()
    result = painter.observe_facade_materials(owner, faces, {'window': window, 'blue': blue},
                                              {'window': 3, 'blue': 2}, min_fraction=0.5)
    assert result == [
        {'face': 'main:0', 'visible_pixels': 4, 'class': 'window', 'material_id': 3,
         'coverage': 0.75, 'reason': None},
        {'face': 'main:1', 'visible_pixels': 4, 'class': None, 'material_id': None,
         'coverage': 0.5, 'reason': 'insufficient_exclusive_support'},
        {'face': 'main:2', 'visible_pixels': 0, 'class': None, 'material_id': None,
         'coverage': 0.0, 'reason': 'not_visible'},
    ]
    assert all(np.array_equal(a, b) for a, b in zip(original, (owner, window, blue), strict=True))


@pytest.mark.parametrize('problem', ['empty', 'partial', 'extra', 'unknown_face', 'duplicate_face',
                                     'nan', 'inf', 'unsupported', 'udim'])
def test_invalid_evidence_is_an_error(problem):
    owner = np.array([[0, 0]])
    faces = ('Main:0',)
    masks = {'blue': np.ones((1, 2), dtype=bool)}
    materials = {'blue': 2}
    if problem == 'empty':
        masks = {}
    elif problem == 'partial':
        materials['window'] = 3
    elif problem == 'extra':
        masks['window'] = masks['blue']
    elif problem == 'unknown_face':
        owner[0, 1] = 1
    elif problem == 'duplicate_face':
        faces *= 2
    elif problem in ('nan', 'inf'):
        owner = np.array([[0, float(problem)]])
    elif problem == 'unsupported':
        masks['blue'] = masks['blue'].astype(int)
    else:
        materials['blue'] = 1001
    with pytest.raises(ValueError):
        painter.observe_facade_materials(owner, faces, masks, materials, min_fraction=0.5)


def test_overlap_is_not_evidence_for_either_material():
    owner = np.zeros((1, 4), dtype=int)
    masks = {'blue': np.ones((1, 4), dtype=bool), 'glass': np.ones((1, 4), dtype=bool)}
    row, = painter.observe_facade_materials(owner, ('M:0',), masks, {'blue': 2, 'glass': 6},
                                            min_fraction=0.5)
    assert row['material_id'] is None
    assert row['coverage'] == 0


@pytest.mark.parametrize('support', range(9))
def test_strict_majority_boundary(support):
    owner = np.zeros((1, 8), dtype=int)
    row, = painter.observe_facade_materials(owner, ('M:0',), {'blue': np.arange(8)[None] < support},
                                            {'blue': 2}, min_fraction=0.5)
    assert row['material_id'] == (2 if support > 4 else None)
