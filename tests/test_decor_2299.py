"""DEC-06 is a sampled dimension, never an automatic bake operation."""
import importlib
import math
import subprocess
import sysconfig
from pathlib import Path

import numpy as np
import pytest


def rectangle(x0, x1, y0, y1, z0=0, z1=2):
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    faces = []
    for a, b in zip(corners, corners[1:] + corners[:1]):
        p, q, r, s = (*a, z0), (*b, z0), (*b, z1), (*a, z1)
        faces.extend(((p, q, r), (p, r, s)))
    return np.array(faces, dtype=float)


@pytest.mark.parametrize(('front', 'back', 'reason', 'sized'), [
    (0.050, 0.027, 'detached', True),
    (0.050, 0.0, 'threshold_review', True),
    (0.040, 0.0, 'attached_review', True),
    (-0.02, -0.05, 'behind_plane', False),
])
def test_section_depth_is_not_clearance_or_automatic_baking(front, back, reason, sized):
    core = importlib.import_module('tools.methods.body.decor_sections')
    result = core.measure({'strip': rectangle(-.025, .025, back, front)},
                          {'cladding': rectangle(-2, 2, -.2, 0)}, {},
                          [[-2, -2], [2, -2], [2, 0], [-2, 0]])[0]
    assert result['reason'] == reason
    section, = result['sections']
    if sized:
        assert section['projection_mm'] == pytest.approx(1000 * front)
        assert section['air_gap_mm'] == pytest.approx(1000 * back)
        assert section['support']['object_ids'] == ['cladding']
        assert section['support']['normal_xy'] == pytest.approx([0, 1])
    else:
        assert section['projection_mm'] is None
        assert section['air_gap_mm'] is None


def test_far_reference_and_side_do_not_supply_dimensions():
    core = importlib.import_module('tools.methods.body.decor_sections')
    strip = rectangle(-.025, .025, .7634, .8134)
    walls = {'far': rectangle(-2, 2, -.2, 0),
             'return': rectangle(.5237, .6537, .5, 1.0)}
    row, = core.measure({'strip': strip}, walls, {}, [[-2, -2], [2, -2], [2, 0], [-2, 0]])
    assert row['reason'] == 'competing_reference'
    section, = row['sections']
    assert section['projection_mm'] is None
    assert section['air_gap_mm'] is None
    assert section['diagnostic']['candidate_projection_mm'] == pytest.approx(813.4)
    assert section['diagnostic']['nearest_distance_mm'] == pytest.approx(498.7)
    assert section['diagnostic']['nearest_object_id'] == 'return'


def test_each_active_height_is_sectioned_and_a_step_is_not_a_support():
    core = importlib.import_module('tools.methods.body.decor_sections')
    walls = {'lower': rectangle(-2, 2, -.2, 0, 0, 1),
             'upper_left': rectangle(-2, 0, -.2, 0, 1, 2),
             'upper_right': rectangle(0, 2, -.2, .01, 1, 2)}
    row, = core.measure({'strip': rectangle(-.025, .025, .02, .07)}, walls, {},
                         [[-2, -2], [2, -2], [2, 0], [-2, 0]])
    assert row['reason'] == 'stepped_support'
    assert [s['z_m'] for s in row['sections']] == [.5, 1.5]
    assert row['sections'][0]['support']['object_ids'] == ['lower']
    assert row['sections'][1]['support'] is None
    assert row['sections'][1]['reason'] == 'stepped_support'


def test_signed_support_orientation_refuses_side_return():
    core = importlib.import_module('tools.methods.body.decor_sections')
    steep = rectangle(-.2, .2, -.12, 0)
    a = math.radians(57)
    steep[:, :, :2] = steep[:, :, :2] @ [[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]
    row, = core.measure({'strip': rectangle(-.025, .025, .03, .08)}, {'return': steep}, {},
                         [[-2, -2], [2, -2], [2, 0], [-2, 0]])
    assert row['reason'] == 'side_face'
    section, = row['sections']
    assert section['support'] is None
    assert section['projection_mm'] is None


def test_clean_sections_on_different_planes_do_not_authorize_one_strip():
    core = importlib.import_module('tools.methods.body.decor_sections')
    walls = {'lower': rectangle(-2, 2, -.2, 0, 0, 1),
             'upper': rectangle(-2, 2, -.2, .01, 1, 2)}
    row, = core.measure({'strip': rectangle(-.025, .025, .02, .07)}, walls, {},
                         [[-2, -2], [2, -2], [2, 0], [-2, 0]])
    assert [s['air_gap_mm'] for s in row['sections']] == pytest.approx([20., 10.])
    assert row['reason'] == 'vertical_support_change'


def test_installed_agr_exposes_both_decor_steps(tmp_path):
    scripts = Path(sysconfig.get_path('scripts'))
    agr = scripts / ('agr.exe' if (scripts / 'agr.exe').exists() else 'agr')
    for step in ('measure', 'apply'):
        result = subprocess.run([str(agr), 'decor', step, '--help'], cwd=tmp_path,
                                capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr
        assert f'agr decor {step}' in result.stdout


@pytest.mark.parametrize('change', ['report', 'body', 'swap', 'overlap', 'omitted'])
def test_partial_decision_refuses_stale_or_wrong_subsets(change):
    command = importlib.import_module('tools.methods.body.decor_command')
    report = {'strips': [{'id': 'approved', 'reason': 'detached'},
                         {'id': 'deferred', 'reason': 'side_face'}]}
    decision = {'reference': 'fixture:review', 'report_sha256': 'a' * 64, 'body_sha256': 'b' * 64,
                'approved_ids': ['approved'], 'deferred_ids': ['deferred']}
    assert command.approved_rows(decision, report, 'a' * 64, 'b' * 64) == report['strips'][:1]
    if change in ('report', 'body'):
        decision[change + '_sha256'] = 'c' * 64
    if change == 'swap':
        decision['approved_ids'], decision['deferred_ids'] = decision['deferred_ids'], decision['approved_ids']
    if change == 'overlap':
        decision['deferred_ids'].append('approved')
    if change == 'omitted':
        decision['deferred_ids'] = []
    with pytest.raises(ValueError):
        command.approved_rows(decision, report, 'a' * 64, 'b' * 64)
