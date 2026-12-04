"""new-case: first-piece window synthesis and source section admission (#2288)."""

import importlib
import subprocess
import sys

import pytest


def samples():
    return importlib.import_module('tools.windows.samples')


def row(name, width=1.0, panes=((.06, .06, .94, .94),)):
    return dict(source_name=name, width_m=width, height_m=1.0, panes_m=panes,
                sash_outer_m=[None]*len(panes), frame_profile_m={
                    'face_m': .06, 'depth_m': .1, 'impost_m': .12})


def test_grouping_is_form_and_size_and_picks_one():
    rows = [row('a'), row('b'), row('c', 1.04, ((.06, .06, .98, .94),)),
            row('d', panes=((.06, .06, .44, .94), (.56, .06, .94, .94)))]
    groups = samples().group_types(rows)
    assert [len(g['instances']) for g in groups] == [2, 1, 1]
    assert [g['source_name'] for g in groups] == ['a', 'c', 'd']


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), 0., -1.])
def test_bad_record_not_dropped(bad):
    with pytest.raises(ValueError, match='width'):
        samples().group_types([row('valid'), row('bad', bad)])


def test_catalogue_match_requires_a_real_passing_asset():
    source = row('a')
    good = {'id': 'WT-A', **row('irrelevant')}
    wrong = {'id': 'WT-B', **row('irrelevant', 1.02)}
    result = samples().choose(source, [wrong, good], lambda _: True)
    assert result['route'] == 'library' and result['asset'] == 'WT-A'
    assert result['candidates'][1]['reasons'] == ['size']
    rejected = samples().choose(source, [wrong, good], lambda _: False)
    assert rejected['route'] == 'windowgen'
    assert rejected['candidates'][0]['reasons'] == ['physical D322 readback']


def test_fresh_process_repeat_refuses_without_decision():
    result = subprocess.run([sys.executable, '-m', 'dt_ai.cli.agr', 'window-samples', 'repeat', 'job'],
                            capture_output=True, text=True)
    assert result.returncode != 0
    assert 'decision required' in result.stderr


def box(y0,z0,y1,z1):
    return [(y0,z0),(y1,z0),(y1,z1),(y0,z1),(y0,z0)]


def test_lower_section_extracts_unique_profile_and_gap():
    result = samples().lower_profile([box(-.3,-.2, .3,-.03), box(-.2,-.03,.08,0),
                                      box(0, .003, .1,.063)], [box(0,.004,.1,.064)])
    assert result['profile_m'] == box(-.2,-.03,.08,0)
    assert result['gap_mm'] == pytest.approx(4)


def test_ambiguous_section_requests_exact_drawing_without_geometry():
    result = samples().lower_profile([box(-.2,-.03,.08,0), box(-.2,-.06,.08,-.03),
                                     box(0,.003,.1,.063)], [])
    assert result['status'] == 'drawing_required'
    assert 'узел' in result['request'] and 'profile_m' not in result
