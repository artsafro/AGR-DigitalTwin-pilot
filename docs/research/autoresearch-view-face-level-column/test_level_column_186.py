import pytest

from level_column import additional_drops


def row(x, y, w=800, h=400):
    return dict(x=x, y=y, w=w, h=h)


MARKS = [row(0, y) for y in (0, 1900, 3900, 6000)]
WALL = [row(1500 + i * 2500, 3300, 1900) for i in range(5)]


@pytest.mark.parametrize('sign', [1, -1])
def test_outboard_level_stack_drops_only_marks(sign):
    rows = [dict(r, x=r['x'] * sign) for r in MARKS + WALL]
    assert additional_drops(rows, min_extent=150) == {0, 1, 2, 3}


def test_shifted_column_inside_wall_does_not_fire():
    shifted = [dict(r, x=3600) for r in MARKS]
    assert additional_drops(shifted + WALL, min_extent=150) == set()


@pytest.mark.parametrize('marks', [MARKS[:3], MARKS[:3] + [row(80, 6000)],
                                   MARKS[:3] + [row(0, 4800)], MARKS[:3] + [row(0, 6000, 821)],
                                   [row(0, y, 100, 400) for y in (0, 1900, 3900, 6000)]])
def test_sparse_drifted_short_or_subminimum_stack_not_removed(marks):
    assert additional_drops(marks + WALL, min_extent=150) == set()


def test_removal_union_cannot_erase_all_eligible_support():
    other_stack = [dict(r, x=9000) for r in MARKS]
    assert additional_drops(MARKS + other_stack, min_extent=150) == set()
