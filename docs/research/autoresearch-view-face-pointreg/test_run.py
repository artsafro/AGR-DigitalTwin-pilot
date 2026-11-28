"""Synthetic checks for the #181 point-registration harness (no customer inputs)."""
import importlib.util
import math
from pathlib import Path

spec = importlib.util.spec_from_file_location("pointreg181", Path(__file__).with_name("run.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)

# L-shaped toy building (mm): irregular window grid on the south face (y = 0), different on the others
BOXES = []
for i, x in enumerate((1000, 2600, 5200, 6100, 9000, 12500)):
    z = 900 + (i % 3) * 1100
    BOXES.append((x, -100, z, x + 1200 + 100 * i, 100, z + 1400 + 50 * i))
for i, y in enumerate((800, 3500, 4100)):
    BOXES.append((14000, y, 500, 14200, y + 900 + 300 * i, 2600))
BOXES.append((0, 0, 0, 14200, 6000, 300))  # floor slab
BOXES.append((0, 5900, 0, 14200, 6100, 10500))  # north wall (occludes the south windows seen from the north)


def drawn_rows(az, dx=50000.0, dy=-7000.0):
    rows = []
    for u, z, w, h in R.face_points(BOXES, az):
        rows.append({"x": u + dx, "y": z + dy, "w": w, "h": h, "hidden_view": "v"})
    return rows


def faces(visible=True):
    return {az: R.face_points(BOXES, az, visible=visible) for az in R.FACES}


def test_full_view_recovers_face_under_translation():
    pick, info = R.decide(drawn_rows(270), faces())
    assert pick == 270, info
    assert info["share"] == 1.0


def drawn_front(az):
    return [r for r in drawn_rows(az) if (r["w"], r["h"]) != (14200, 10500)]  # front elements only


def test_xray_projection_reads_a_mirror_as_the_opposite_face():
    """Variant P (no visibility): a mirrored view of face 270 IS the x-ray view from 90 - structural, not a bug."""
    pick, _ = R.decide(drawn_front(270), faces(visible=False), mirror=True)
    assert pick == 90


def test_visibility_filter_refuses_mirror_and_flip():
    for kw in ({"mirror": True}, {"flip": True}):
        pick, info = R.decide(drawn_front(270), faces(), **kw)
        assert pick is None, (kw, info)


def test_occluded_back_windows_dropped():
    north = R.face_points(BOXES, 90, visible=True)
    assert len(north) < len(R.face_points(BOXES, 90, visible=False))


def test_tiny_symbols_dropped_and_few_points_abstain():
    rows = [{"x": 0.0, "y": 0.0, "w": 10.0, "h": 10.0, "hidden_view": "v"}] * 10
    pick, info = R.decide(rows, faces())
    assert pick is None and info["why"] == "few_points"


def test_face_points_projection_axes():
    (u, z, w, h), = R.face_points([(0, 0, 0, 2000, 1000, 3000)], 0)  # az 0: right = (0, 1)
    assert math.isclose(u, 500) and math.isclose(w, 1000) and math.isclose(z, 1500) and math.isclose(h, 3000)
    (u, _, w, _), = R.face_points([(0, 0, 0, 2000, 1000, 3000)], 270)  # az 270: right = (1, 0)
    assert math.isclose(u, 1000) and math.isclose(w, 2000)


def test_frame_check_prefers_identity():
    plan = [{"x": (b[0] + b[3]) / 2 + 3000, "y": (b[1] + b[4]) / 2 - 2000} for b in BOXES[:-1]]
    ok, scores = R.frame_check(plan, BOXES[:-1])
    assert ok, scores
