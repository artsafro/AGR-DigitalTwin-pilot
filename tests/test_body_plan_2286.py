"""Wall-derived BodyPlan regressions (#2286)."""
from importlib import import_module

import numpy as np
import pytest


def _box(x0, x1, y0, y1, z0, z1):
    v = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    return np.array([[v[a], v[b], v[c]] for i, j, k, l in faces for a, b, c in ((i, j, k), (i, k, l))])


def _fixture():
    lo, hi = 11.1, 14.25
    # Wall blocks omit two actual voids in the south facade, independently of the reference meshes.
    south = [_box(a, b, 0, .3, lo, hi) for a, b in ((0, 2), (3.5, 6), (8, 10))]
    for a, b, sill, head in ((2, 3.5, 12, 13.4), (6, 8, 12.2, 13.6)):
        south.extend((_box(a, b, 0, .3, lo, sill), _box(a, b, 0, .3, head, hi)))
    walls = {
        "source_south": np.concatenate(south), "source_north": _box(0, 10, 7.7, 8, lo, hi),
        "source_west": _box(0, .3, .3, 7.7, lo, hi), "source_east": _box(9.7, 10, .3, 7.7, lo, hi),
    }
    refs = {name: _box(x - .1, x + .1, .15, .17, 12.5, 12.8)
            for name, x in (("W1", 2.7), ("W2", 7.1), ("orphan", 4.5))}
    return walls, refs, lo, hi


def _measure(*args):
    core = import_module("tools.methods.body.body_plan_measure")
    return core.measure(*args)


def test_measured_openings_are_not_window_boxes():
    plan, report = _measure(*_fixture())
    assert len(plan["windows"]) == 2
    assert report["matched"] == 2 and report["window_count"] == 3
    assert report["unmatched_windows"] == [{"window": "orphan", "reason": "no_measured_wall_opening"}]
    rows = sorted(report["openings"], key=lambda row: row["window"])
    assert [row["window"] for row in rows] == ["W1", "W2"]
    assert all(row["wall_faces_from"] == ["source_south"] for row in rows)
    for field, expected in (("width_m", (1.5, 2)), ("height_m", (1.4, 1.4)), ("sill_m", (.9, 1.1))):
        assert [row[field] for row in rows] == pytest.approx(expected)


@pytest.mark.parametrize("fault", ["empty", "partial", "nan", "inf", "zero_band"])
def test_invalid_floor_is_refused(fault):
    walls, refs, lo, hi = _fixture()
    if fault == "empty":
        walls.clear()
    elif fault == "partial":
        del walls["source_east"]
    elif fault == "zero_band":
        hi = lo
    else:
        walls["source_west"][0, 0, 0] = float(fault)
    with pytest.raises(ValueError):
        _measure(walls, refs, lo, hi)
