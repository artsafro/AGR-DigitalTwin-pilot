import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from orphan import SizeOrphanFilter  # noqa: E402


def row(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


FACES = {0: [(0.0, 0.0, 1000.0, 2000.0), (5.0, 0.0, 200.0, 3000.0)], 90: [(1.0, 1.0, 1500.0, 1500.0)],
         180: [], 270: []}


def test_annotation_like_rows_are_dropped_and_real_rows_kept_in_order():
    f = SizeOrphanFilter(FACES, min_extent=50.0, size_tol=150.0)
    rows = [row(0, 0, 1100, 1900), row(1, 0, 2500, 400), row(2, 0, 10, 10), row(3, 0, 1600, 1400),
            row(4, 0, 2500, 400)]
    kept, dropped = f.split(rows)
    assert [r["x"] for r in kept] == [0, 2, 3]
    assert [r["x"] for r in dropped] == [1, 4]


def test_tolerance_is_inclusive_and_both_axes_required():
    f = SizeOrphanFilter(FACES, min_extent=50.0, size_tol=150.0)
    assert f.explained(1150.0, 2150.0)
    assert not f.explained(1151.0, 2000.0)
    assert not f.explained(1000.0, 3000.0)  # width of one box, height of another


def test_trigger_witness_raises_true_share_above_gate():
    # 4 real elements + 6 level-mark-like symbols: share 4/10 = 0.4 (< 0.6) before, 4/4 after.
    f = SizeOrphanFilter(FACES, min_extent=50.0, size_tol=150.0)
    rows = [row(i, 0, 1000, 2000) for i in range(4)] + [row(10 + i, 0, 2400, 450) for i in range(6)]
    kept, dropped = f.split(rows)
    assert len(kept) == 4 and len(dropped) == 6


def test_matched_control_without_orphans_is_identity():
    f = SizeOrphanFilter(FACES, min_extent=50.0, size_tol=150.0)
    rows = [row(i, 0, 1000, 2000) for i in range(5)]
    kept, dropped = f.split(rows)
    assert kept == rows and dropped == []


def test_empty_model_drops_every_measurable_row():
    f = SizeOrphanFilter({0: []}, min_extent=50.0, size_tol=150.0)
    kept, dropped = f.split([row(0, 0, 1000, 2000), row(1, 0, 20, 20)])
    assert [r["x"] for r in kept] == [1] and len(dropped) == 1
