"""#2115: section-boxes is the default Main UCX method [D440]; wall-plane seating within R12 / R13 [D441];
the [D012] ratio is reported, no ceiling [D442].

Pattern: n/a | new-case: regression and probe tests of the #2115 wall-plane seating and the Main method switch.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from dt_ai.geometry import ucx_build as ub
from dt_ai.geometry import ucx_command as uc
from dt_ai.geometry import ucx_seat as us

ROOT = Path(__file__).resolve().parents[1]


def _drv():
    spec = importlib.util.spec_from_file_location("ucx_build_driver_2115", ROOT / "tools/blender/ucx_build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _box_mesh(lo, hi):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    v = np.array([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                  (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], float)
    return v, ub._BOX_TRIS.copy()


def _mesh(*boxes):
    vs, ts, off = [], [], 0
    for lo, hi in boxes:
        v, t = _box_mesh(lo, hi)
        vs.append(v)
        ts.append(t + off)
        off += len(v)
    return np.concatenate(vs), np.concatenate(ts)


def _pts(*boxes, spacing=0.05):
    v, t = _mesh(*boxes)
    return np.vstack([ub.sample_surface(v, t, spacing), v])


def _wall(depth, z0=0.0, z1=12.0):
    """A 10 x 0.3 x 12 m wall (front y = 0) with five pilasters `depth` m out of it (front y = -depth) over z0..z1."""
    boxes = [((0, 0, 0), (10, 0.3, 12))]
    boxes += [((x, -depth, z0), (x + 0.3, 0, z1)) for x in (1, 3, 5, 7, 9)]
    return boxes


def _outer(boxes):
    a = np.array([b[0] for b in boxes], float).min(0)
    b = np.array([b[1] for b in boxes], float).max(0)
    return a[None], b[None]


def _m2u(p, lo, hi):
    return np.min([us.box_distance(p, lo[i], hi[i]) for i in range(len(lo))], axis=0)


def test_pilasters_within_r12_seat_the_face_on_the_wall_plane():
    boxes = _wall(0.2)
    lo, hi = _outer(boxes)
    p = _pts(*boxes)
    nlo, nhi, rep = us.seat_boxes(lo, hi, p, ground_z=0.0)
    assert nlo[0, 1] == pytest.approx(0.0, abs=1e-9)  # the -y face moved 0.2 m onto the wall plane
    assert rep["moved"] >= 1 and rep["max_move_m"] == pytest.approx(0.2, abs=1e-6)
    assert _m2u(p, nlo, nhi).max() <= us.PED_TOL_M - us.MARGIN_M + 1e-9  # pilasters stand out <= R12


def test_r12_refuses_a_deep_protrusion_low_and_r13_allows_it_high():
    low = _wall(0.35, 0, 12)  # 0.35 m pilasters reach into the pedestrian zone (< 6 m): stay covered
    lo, hi = _outer(low)
    nlo, _, _ = us.seat_boxes(lo, hi, _pts(*low), ground_z=0.0)
    assert nlo[0, 1] == pytest.approx(-0.35)
    # same pilasters only above 7 m, the wall itself starts at 0: R13 1 m applies there
    high = [((0, 0, 0), (10, 0.3, 12))] + [((x, -0.35, 7), (x + 0.3, 0, 12)) for x in (1, 3, 5, 7, 9)]
    lo, hi = _outer(high)
    p = _pts(*high)
    nlo, nhi, _ = us.seat_boxes(lo, hi, p, ground_z=0.0)
    assert nlo[0, 1] == pytest.approx(0.0, abs=1e-9)
    d = _m2u(p, nlo, nhi)
    assert d[p[:, 2] < 6].max() <= us.PED_TOL_M and d.max() <= us.TOL_M


def test_dominant_protrusion_plane_keeps_the_face():
    """Main plane = most columns: a wall that is mostly protrusion keeps the face on the protrusion fronts."""
    boxes = [((0, 0, 0), (10, 0.3, 12)), ((0.5, -0.2, 0), (9.5, 0, 12))]
    lo, hi = _outer(boxes)
    nlo, nhi, rep = us.seat_boxes(lo, hi, _pts(*boxes), ground_z=0.0)
    assert nlo[0, 1] == pytest.approx(-0.2) and rep["moved"] == 0


def test_roof_top_seats_under_a_parapet_within_tolerance():
    """K12: the top face goes to the roof plane, the 0.25 m parapet stands out of the collision (< R12 0.3 m)."""
    roof = ((0, 0, 0), (10, 10, 3))
    par = [((0, 0, 3), (10, 0.2, 3.25)), ((0, 9.8, 3), (10, 10, 3.25)), ((0, 0.2, 3), (0.2, 9.8, 3.25)),
           ((9.8, 0.2, 3), (10, 9.8, 3.25))]
    lo, hi = _outer([roof, *par])
    nlo, nhi, _ = us.seat_boxes(lo, hi, _pts(roof, *par), ground_z=0.0)
    assert nhi[0, 2] == pytest.approx(3.0)


def test_contact_faces_and_bottoms_never_move():
    boxes = _wall(0.2)
    lo, hi = _outer(boxes)
    nb_lo, nb_hi = lo.copy(), hi.copy()
    nb_lo[0, 1], nb_hi[0, 1] = lo[0, 1] - 1.0, lo[0, 1]  # a neighbour touching the -y face
    nb_lo[0, 2] = lo[0, 2]
    a, b = np.vstack([lo, nb_lo]), np.vstack([hi, nb_hi])
    nlo, nhi, rep = us.seat_boxes(a, b, _pts(*boxes), ground_z=0.0)
    assert nlo[0, 1] == pytest.approx(lo[0, 1]) and rep["contact"] >= 2
    assert np.allclose(nlo[:, 2], a[:, 2])  # bottoms stay


def _random_scene(rng):
    boxes = [((0, 0, 0), (float(rng.uniform(4, 12)), float(rng.uniform(4, 12)), float(rng.uniform(3, 15))))]
    w, d, h = boxes[0][1]
    for _ in range(int(rng.integers(1, 9))):
        side = int(rng.integers(0, 4))
        dep = float(rng.uniform(0.05, 1.6))
        z0 = float(rng.uniform(0, h - 0.5))
        z1 = float(rng.uniform(z0 + 0.3, h))
        if side < 2:
            x0 = float(rng.uniform(0, w - 0.4))
            y = (-dep, 0) if side == 0 else (d, d + dep)
            boxes.append(((x0, y[0], z0), (x0 + float(rng.uniform(0.2, 2)), y[1], z1)))
        else:
            y0 = float(rng.uniform(0, d - 0.4))
            x = (-dep, 0) if side == 2 else (w, w + dep)
            boxes.append(((x[0], y0, z0), (x[1], y0 + float(rng.uniform(0.2, 2)), z1)))
    return boxes


def test_probe_seating_only_shrinks_and_keeps_r12_r13_brute_force():
    """Probe: 200 random facades (seed 2115): boxes only shrink, keep min_side, and every point's model -> UCX
    distance after seating <= max(its R12 / R13 limit, its distance before)."""
    rng = np.random.default_rng(2115)
    for _ in range(200):
        boxes = _random_scene(rng)
        lo, hi = _outer(boxes)
        # split the outer box into two touching boxes at random to exercise neighbours and contact faces
        cut = float(rng.uniform(lo[0, 0] + 0.5, hi[0, 0] - 0.5))
        a = np.vstack([lo, [cut, lo[0, 1], lo[0, 2]]])
        b = np.vstack([[cut, hi[0, 1], hi[0, 2]], hi])
        p = _pts(*boxes, spacing=0.1)
        before = _m2u(p, a, b)
        nlo, nhi, _ = us.seat_boxes(a, b, p, ground_z=0.0)
        assert (nlo >= a - 1e-12).all() and (nhi <= b + 1e-12).all()
        assert ((nhi - nlo) >= 0.05 - 1e-9).all()
        after = _m2u(p, nlo, nhi)
        lim = us.limit_m(p[:, 2], 0.0)
        assert (after <= np.maximum(lim, before) + 1e-9).all()


def test_point_a_hair_outside_the_box_does_not_break_the_depth_map():
    """Case 04 regression: a point up to 1e-6 outside a thin box counted as inside gave column -1
    (`IndexError: index -3 is out of bounds`) or silently wrapped to another column."""
    lo, hi = np.array([[0.0, 0.0, 0.0]]), np.array([[0.08, 0.08, 1.0]])
    p = np.vstack([_pts(((0, 0, 0), (0.08, 0.08, 1.0)), spacing=0.02), [[-5e-7, -5e-7, 0.5]]])
    nlo, nhi, _ = us.seat_boxes(lo, hi, p, ground_z=0.0)
    assert (nlo >= lo - 1e-12).all() and (nhi <= hi + 1e-12).all()


def test_seating_never_writes_its_inputs():
    boxes = _wall(0.2)
    lo, hi = _outer(boxes)
    p = _pts(*boxes)
    lo0, hi0, p0 = lo.copy(), hi.copy(), p.copy()
    nlo, _, rep = us.seat_boxes(lo, hi, p, ground_z=0.0)
    assert rep["moved"] >= 1 and not np.array_equal(nlo, lo0)
    assert np.array_equal(lo, lo0) and np.array_equal(hi, hi0) and np.array_equal(p, p0)


def test_probe_grid_lookup_equals_brute_force():
    """Probe: the bucket lookup returns exactly the points inside the query box (seed 2115, 300 queries)."""
    rng = np.random.default_rng(2115)
    pts = rng.uniform(-3, 7, (20000, 3))
    g = us._Grid(pts, us.GRID_M)
    for _ in range(300):
        a = rng.uniform(-5, 8, 3)
        b = a + rng.uniform(0, 4, 3)
        got = np.sort(g.pts[g.near(a, b)], axis=0)
        want = np.sort(pts[np.all((pts >= a) & (pts <= b), axis=1)], axis=0)
        assert np.array_equal(got, want)


@pytest.mark.parametrize("bad", ["empty", "nan_pt", "nan_box", "flat_box", "shape", "ground_inf"])
def test_seat_fails_closed(bad):
    lo, hi = np.array([[0.0, 0, 0]]), np.array([[1.0, 1, 1]])
    p = np.array([[0.5, 0.5, 0.5]])
    kw = {"ground_z": 0.0}
    if bad == "empty":
        p = np.zeros((0, 3))
    elif bad == "nan_pt":
        p = np.array([[np.nan, 0, 0]])
    elif bad == "nan_box":
        lo = np.array([[np.inf, 0, 0]])
    elif bad == "flat_box":
        hi = np.array([[0.0, 1, 1]])
    elif bad == "shape":
        lo = np.zeros((1, 2))
    else:
        kw["ground_z"] = float("inf")
    with pytest.raises(ValueError):
        us.seat_boxes(lo, hi, p, **kw)


def test_limit_exactly_at_threshold():
    assert us.limit_m([5.999999, 6.0, 6.000001], 0.0).tolist() == [0.3, 1.0, 1.0]
    rep = ub.main_tolerance_report(np.array([[0, 0, 0.0], [0, 0, 10.0]]), np.array([0.3, 1.0]),
                                   facade_ground_z_m=0.0)
    assert rep["within"] is True and rep["over"] == 0
    rep = ub.main_tolerance_report(np.array([[0, 0, 0.0], [0, 0, 10.0]]), np.array([0.3 + 1e-6, 1.0]),
                                   facade_ground_z_m=0.0)
    assert rep["within"] is False and rep["over"] == 1
    assert ub.main_tolerance_report(np.array([[0, 0, 0.0]]), np.array([np.nan]))["within"] is None
    assert ub.main_tolerance_report(np.zeros((0, 3)), np.zeros(0))["within"] is None


def test_section_boxes_is_the_default_main_method_and_kernel_stays():
    v, t = _mesh(*_wall(0.2))
    res = ub.build("Main", v, t)
    assert res.method == "section-boxes" and ub.DEFAULT_MAIN_METHOD == "section-boxes"
    assert res.seat_report is not None and res.seat_report["moved"] >= 1
    raw = ub.build("Main", v, t, seat="none")
    assert raw.seat_report is None
    # seating moved the pilaster face onto the wall plane: the seated box is thinner than the raw one
    thick = lambda r: float((r.boxes_frame[:, 1] - r.boxes_frame[:, 0]).prod(axis=1).sum())  # noqa: E731
    assert thick(res) < thick(raw)
    pts = ub.sample_surface(v, t, 0.05)
    assert ub.main_tolerance_report(pts, ub.main_deviation(pts, res), facade_ground_z_m=0.0)["within"] is True
    k = ub.build("Main", v, t, method="kernel-boxes")
    assert k.method == "kernel-boxes" and k.seat_report is None


def test_d134_excludes_underground():
    pts = [[0, 0, -4], [0, 0, 2], [0, 0, 3]]
    out = ub.main_tolerance_report(pts, [9, 0.1, 0.2], facade_ground_z_m=2, ucx_bottom_z_m=2.5)
    assert (out["within"], out["points"], out["excluded_below_grade"], out["pedestrian_max_m"]) == (True, 2, 1, 0.2)
    fallback = ub.main_tolerance_report(pts, [9, 0.1, 0.2], ucx_bottom_z_m=2)
    assert (fallback["within"], fallback["points"], fallback["excluded_below_grade"]) == (None, 2, 1)
    assert "facade ground" in fallback["line"]
    assert ub.main_tolerance_report(pts, [9, 0.1, 1.2], ucx_bottom_z_m=2)["within"] is False


@pytest.mark.parametrize("offset", [-100, -11, 0, 8, 170])
@pytest.mark.parametrize("order", [[0, 1], [1, 0]])
def test_d134_follows_local_facade_grade(offset, order):
    pts = np.array([[0, 0, 8 + offset], [1, 0, 8 + offset]])[order]
    grade = np.array([2 + offset, 7 + offset])[order]
    out = ub.main_tolerance_report(pts, [0.5, 0.5], facade_ground_z_m=grade)
    assert out["within"] is False and out["over"] == 1
    assert out["pedestrian_max_m"] == out["other_max_m"] == 0.5


@pytest.mark.parametrize("points, distances, grade", [
    ([], [], 0), ([[0, 0, 0], [0, 0, 1]], [0], 0), ([[0, 0, 0]], [0], [0, 1]),
    ([[0, 0, 0], [0, 0, 1]], [0, 0], None), ([[0, 0, 0]], [0], 1),
    ([[0, 0, 0], [0, 0, 1]], [0, 0], [0, np.nan]), ([[0, 0, np.inf]], [0], 0),
    ([[0, 0, 0], [0, 0, 1]], [0, np.nan], 0), ([[0, 0, 0]], [np.inf], 0),
    ([[0, 0, 0]], [-1], 0), ([[0, 0, 0]], [[0]], 0), ([[0, 0, 0]], [0], "unknown"),
])
def test_d134_invalid_or_uncovered_evidence(points, distances, grade):
    assert ub.main_tolerance_report(points, distances, facade_ground_z_m=grade)["within"] is None


@pytest.mark.parametrize("z, limit", [(5.999, 0.3), (6, 1.0)])
@pytest.mark.parametrize("delta, within", [(0.0, True), (0.000001, False)])
def test_d134_tolerance_boundaries(z, limit, delta, within):
    assert ub.main_tolerance_report([[0, 0, z]], [limit + delta], facade_ground_z_m=0)["within"] is within


@pytest.mark.parametrize("call,msg", [
    (lambda v, t: ub.build("Main", v, t, method="voxel"), "method must be one of"),
    (lambda v, t: ub.build("Ground", v, t, method="kernel-boxes"), "Main target only"),
    (lambda v, t: ub.build("Main", v, t, budget_mode="fit"), "kernel-boxes"),
    (lambda v, t: ub.build("Main", v, t, seat="plane"), "seat must be one of"),
])
def test_build_refuses_unknown_method_and_budget_fit_on_sections(call, msg):
    v, t = _mesh(((0, 0, 0), (4, 4, 4)))
    with pytest.raises(ub.UcxBuildError, match=msg):
        call(v, t)


def test_driver_parse_method_and_seat():
    drv = _drv()
    opts, err = drv._parse(["a.fbx", "b.fbx", "Main"])
    assert err is None and opts == {"method": "section-boxes"}
    opts, err = drv._parse(["a.fbx", "b.fbx", "Main", "method=kernel-boxes", "budget=fit"])
    assert err is None and opts == {"method": "kernel-boxes", "budget_mode": "fit"}
    for bad in (["method=voxel"], ["budget=fit"], ["method=kernel-boxes", "seat=wall"], ["seat=x"],
                ["method=kernel-boxes", "method=section-boxes"]):
        opts, err = drv._parse(["a.fbx", "b.fbx", "Main", *bad])
        assert opts is None and err, bad
    opts, err = drv._parse(["a.fbx", "b.fbx", "Ground", "method=section-boxes"])
    assert opts is None and "Main" in err
    opts, err = drv._parse(["a.fbx", "b.fbx", "Ground"])
    assert err is None and "method" not in opts


def test_budget_ratio_is_reported_never_a_ceiling():
    rep = uc.budget_d012(70678, 10_000)  # TOW02: limit 3 534
    assert rep["within_D012"] is False and rep["ratio_to_D012"] == round(10_000 / rep["limit_D012"], 3)
    assert rep["ratio_to_D012"] > 2.5  # far over budget: still a report line, no refusal [D442]
    assert uc.budget_d012(None, 5)["within_D012"] is None


def test_decision_rows_are_recorded_and_cited():
    rows = (ROOT / "docs/decisions.md").read_text(encoding="utf-8")
    for d in ("D440", "D441", "D442"):
        assert f"| {d} | 2026-11-28 |" in rows
    src = (ROOT / "src/dt_ai/geometry/ucx_command.py").read_text(encoding="utf-8")
    assert all(f"[{d}]" in src for d in ("D440", "D441", "D442"))
    assert "[D441]" in (ROOT / "src/dt_ai/geometry/ucx_seat.py").read_text(encoding="utf-8")
