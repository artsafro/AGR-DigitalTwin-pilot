"""new-case: synthetic tests for read-only facade-mask material proposals."""

import runpy
from pathlib import Path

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


def test_class_metrics_preserve_unmeasured_and_false_positive_classes():
    def raster(*bits):
        return np.array([bits], dtype=bool)

    predicted = {'window': raster(1, 1, 0, 1), 'curtain_wall': raster(0, 1, 0, 0),
                 'plinth': raster(0, 0, 0, 0)}
    reference = {'window': raster(1, 0, 1, 0), 'curtain_wall': raster(0, 0, 0, 0),
                 'plinth': raster(0, 0, 0, 0)}
    assert painter.facade_mask_metrics(predicted, reference, raster(1, 1, 1, 0)) == {
        'window': dict(tp=1, fp=1, fn=1, precision=0.5, recall=0.5, iou=1 / 3),
        'curtain_wall': dict(tp=0, fp=1, fn=0, precision=0, recall=None, iou=0),
        'plinth': dict(tp=0, fp=0, fn=0, precision=None, recall=None, iou=None),
    }


@pytest.mark.parametrize('variant', ['empty_roi', 'no_classes', 'truncated_reference'])
def test_metrics_reject_partial_measurement(variant):
    roi = np.ones((2, 3), dtype=bool)
    predicted = {'glass': roi.copy(), 'blue': roi.copy()}
    reference = predicted.copy()
    if variant == 'empty_roi':
        roi[:] = False
    elif variant == 'no_classes':
        predicted = reference = {}
    else:
        reference['blue'] = roi[:, :-1]
    with pytest.raises(ValueError):
        painter.facade_mask_metrics(predicted, reference, roi)


def adapter():
    return runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/experiments/facade_masks_ac09.py'))


def test_depth_selects_nearest_face_in_either_input_order():
    raster = adapter()['rasterize']
    far = np.array([[0, 0, 1], [3, 0, 1], [0, 3, 1]], dtype=float)
    near = np.array([[0, 0, 2], [3, 0, 2], [0, 3, 2]], dtype=float)
    expected = [[1, 1, 1], [1, 1, -1], [1, -1, -1]]
    assert raster([(0, far), (1, near)], (3, 3)).tolist() == expected
    assert raster([(1, near), (0, far)], (3, 3)).tolist() == expected


def test_evidence_output_refuses_existing_and_alias(tmp_path):
    reserve = adapter()['reserve_output']
    run = reserve(tmp_path, 'run-v001')
    witness = run / 'kept.txt'
    witness.write_bytes(b'input')
    for name in ('run-v001', '.', 'run-v002/../run-v001', 'inputs'):
        with pytest.raises((ValueError, FileExistsError)):
            reserve(tmp_path, name)
    assert witness.read_bytes() == b'input'
    assert list(tmp_path.iterdir()) == [run]


def test_verified_input_cannot_change_before_publication(tmp_path):
    snapshot = adapter()['snapshot']
    a = tmp_path / 'a'
    a.write_bytes(b'source')
    before = snapshot([a])
    a.write_bytes(b'differs')
    with pytest.raises(ValueError, match='changed.*a'):
        snapshot([a], expected=before)
    with pytest.raises(ValueError, match='duplicate'):
        snapshot([a, a])
    alias = tmp_path / 'alias'
    alias.hardlink_to(a)
    with pytest.raises(ValueError, match='duplicate'):
        snapshot([a, alias])


def test_mask_sheet_contains_no_original_slide_pixels():
    from PIL import Image

    panels = adapter()['mask_panel']
    crops = [Image.new('RGB', (24, 12), color) for color in ('#ff0000', '#00ff00')]
    mask = np.indices((12, 24))[1] < 10
    views = [panels(crop.size, {'window': mask}, {'window': '#123456'}) for crop in crops]
    assert views[0].tobytes() == views[1].tobytes()
    assert views[0].getpixel((0, 0)) == (18, 52, 86)


def test_conflicting_views_never_yield_a_combined_candidate():
    merge = adapter()['merge_proposals']

    def face(key, mid, visible=10):
        return dict(face=key, source_material_id=1, material_id=mid, visible_pixels=visible)

    views = {'a': [face('A', 2), face('B', None), face('C', None, 0)],
             'b': [face('A', 3), face('B', 4), face('C', None, 0)]}
    assert [(r['face'], r['material_id'], r['reason']) for r in merge(views)] == [
        ('A', None, 'conflicting_views'), ('B', 4, None), ('C', None, 'not_visible')]
    views['b'].pop()
    with pytest.raises(ValueError, match='inventory'):
        merge(views)
