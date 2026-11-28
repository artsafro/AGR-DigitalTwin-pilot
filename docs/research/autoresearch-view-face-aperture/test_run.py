"""Synthetic visibility witnesses independent of the KPP1 fixture."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("aperture182", Path(__file__).with_name("run.py"))
assert spec and spec.loader
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)


def test_published_predecessor_blob_matches_pin():
    assert R.load_baseline().VARIANT == "PV"


FRONT = ("openings", (0, 200, 200, 100, 900, 1000))
BACK = ("openings", (-1000, 200, 200, -900, 900, 1000))
WALL = ("walls_ext", (300, 0, 0, 500, 2000, 3000))
POINT = (550, 600, 700, 800)


def test_only_adjacent_opening_restored():
    points, trace = R.aperture_points([FRONT, BACK, WALL], 0)
    assert points.count(POINT) == 1
    assert trace["restored"] == [0]
    assert trace["still_blocked_openings"] == [1]


def test_second_blocker_vetoes_local_relief():
    points, trace = R.aperture_points([FRONT, WALL, ("generic", WALL[1])], 0)
    assert POINT not in points
    assert trace["restored"] == []


def test_non_opening_and_edge_on_and_incomplete_containment_remain_hidden():
    for target in [
        ("generic", FRONT[1]),
        ("openings", (-250, 500, 200, 100, 600, 1000)),
        ("openings", (0, -100, 200, 100, 900, 1000)),
    ]:
        _, trace = R.aperture_points([target, WALL], 0)
        assert trace["restored"] == []


def test_inclusive_near_bound_and_untouched_at_baseline_bound():
    for wall_depth, changed in [(200, []), (450, [0]), (451, [])]:
        _, trace = R.aperture_points([FRONT, ("walls_ext", (wall_depth, 0, 0, 700, 2000, 3000))], 0)
        assert trace["restored"] == changed
