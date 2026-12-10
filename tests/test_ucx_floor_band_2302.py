from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from tools.methods.ucx.floor_band import partition_band


def test_convex_band_does_not_split():
    footprint = box(0, 0, 4, 6)
    pieces = partition_band(footprint, tolerance=0.3)
    assert len(pieces) == 1
    assert pieces[0].equals(footprint)


def test_deep_setback_splits_with_a_gap_and_without_bridging_the_recess():
    footprint = Polygon([(0, 0), (6, 0), (6, 2), (2, 2), (2, 6), (0, 6)])
    pieces = partition_band(footprint, tolerance=0.3, gap=0.004)
    assert len(pieces) == 2
    assert all(p.equals(p.convex_hull) for p in pieces)
    assert footprint.buffer(0.3).covers(unary_union(pieces))
    assert 0.00399 <= pieces[0].distance(pieces[1]) <= 0.00401
    assert footprint.difference(unary_union(pieces)).area < 0.03
