"""new-case: smoothing-group rule fixtures (arch, cylinder, chamfered box) and FBX round-trip (#2252)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from dt_ai.geometry import smoothing_rule as sr

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- fixtures (quad meshes, optional triangulation)
def _strip(verts, faces, ring_a, ring_b):
    """Quads between two closed or open rings of equal length."""
    for i in range(len(ring_a) - 1):
        faces.append((ring_a[i], ring_a[i + 1], ring_b[i + 1], ring_b[i]))


def extrude_profile(profile, depth=1.0, triangulate=False):
    """Closed CCW 2D profile (x, z) extruded along +y, with n-gon caps."""
    verts = [(x, 0.0, z) for x, z in profile] + [(x, depth, z) for x, z in profile]
    n = len(profile)
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    faces.append(tuple(reversed(range(n))))
    faces.append(tuple(range(n, 2 * n)))
    return (verts, _tri(faces)) if triangulate else (verts, faces)


def _tri(faces):
    out = []
    for f in faces:
        out.extend((f[0], f[k], f[k + 1]) for k in range(1, len(f) - 1))
    return out


def arch(segments=5, radius=1.0, thick=0.1, depth=0.1, triangulate=False):
    """Rectangular-section arch over 180 deg with straight tangent legs; returns mesh + curve edge keys."""
    centre = [((1.0, 0.0), (1.0, 0.0)), ((1.0, 1.0), (1.0, 0.0))]
    for k in range(1, segments):
        t = math.pi * k / segments
        centre.append(((radius * math.cos(t), 1.0 + radius * math.sin(t)), (math.cos(t), math.sin(t))))
    centre += [((-1.0, 1.0), (-1.0, 0.0)), ((-1.0, 0.0), (-1.0, 0.0))]
    verts, rings = [], {}
    for name, off, y in (("o0", thick / 2, 0.0), ("i0", -thick / 2, 0.0), ("o1", thick / 2, depth),
                         ("i1", -thick / 2, depth)):
        rings[name] = []
        for (x, z), (nx, nz) in centre:
            rings[name].append(len(verts))
            verts.append((x + nx * off, y, z + nz * off))
    faces = []
    _strip(verts, faces, rings["o1"], rings["o0"])   # outer
    _strip(verts, faces, rings["i0"], rings["i1"])   # inner
    _strip(verts, faces, rings["o0"], rings["i0"])   # front
    _strip(verts, faces, rings["i1"], rings["o1"])   # back
    for end in (0, -1):
        q = (rings["o0"][end], rings["i0"][end], rings["i1"][end], rings["o1"][end])
        faces.append(q if end == 0 else tuple(reversed(q)))
    curve = set()
    for name in ("o0", "o1", "i0", "i1"):
        r = rings[name]
        curve |= {sr.edge_key(r[i], r[i + 1]) for i in range(len(r) - 1)}  # along the arch
    curve_inside = set()
    for a, b in (("o0", "o1"), ("i0", "i1")):
        curve_inside |= {sr.edge_key(rings[a][i], rings[b][i]) for i in range(1, len(rings[a]) - 1)}
    return verts, (_tri(faces) if triangulate else faces), curve_inside


def cylinder(segments=8, radius=0.05, height=1.0, triangulate=False):
    prof = [(radius * math.cos(2 * math.pi * k / segments), radius * math.sin(2 * math.pi * k / segments))
            for k in range(segments)]
    return extrude_profile(prof, height, triangulate)


CHAMFER_BOX = [(0.0, 0.0), (1.0, 0.0), (1.0, 0.8), (0.8, 1.0), (0.0, 1.0)]


def hard_of(verts, faces, mode: str | float = "rule", **kw):
    w_verts, w_faces, _ = sr.weld(verts, faces)
    if mode == "rule":
        hard, info = sr.classify_rule(w_verts, w_faces, sr.RuleParams(**kw))
    else:
        hard, info = sr.classify_angle(w_verts, w_faces, float(mode))
    manifold, dropped, normals = sr.topology(w_verts, w_faces)
    return hard, manifold, normals, info


# ---------------------------------------------------------------- RED fixtures
@pytest.mark.parametrize("tri", [False, True])
def test_arch_fully_smooth_inside_curve(tri):
    verts, faces, inside = arch(segments=5, triangulate=tri)
    hard, manifold, normals, _ = hard_of(verts, faces)
    assert inside <= set(manifold)
    assert not (hard & inside), "arch has hard edges inside the curve"
    # baseline witness: 36 deg steps defeat auto smooth 30
    base, *_ = hard_of(verts, faces, mode=30.0)
    assert base & inside


@pytest.mark.parametrize("tri", [False, True])
def test_cylinder_sides_smooth_caps_hard(tri):
    verts, faces = cylinder(8, triangulate=tri)
    hard, manifold, normals, _ = hard_of(verts, faces)
    for e in manifold:
        a = sr.dihedral(normals, manifold[e])
        if 40 < a < 50:
            assert e not in hard, "8-segment cylinder side must be smooth"
        if a > 80:
            assert e in hard, "cap edge must be hard"


@pytest.mark.parametrize("tri", [False, True])
def test_box_with_chamfer_keeps_hard_edges(tri):
    verts, faces = extrude_profile(CHAMFER_BOX, 1.0, triangulate=tri)
    hard, manifold, normals, _ = hard_of(verts, faces)
    want = {e for e, pr in manifold.items() if sr.dihedral(normals, pr) > 1.0}
    assert len(want) == 15  # 5 side creases (two of them 45 deg chamfer) + 10 cap edges
    assert hard == want
    base60, *_ = hard_of(verts, faces, mode=60.0)
    assert base60 != want  # auto smooth 60 smooths the chamfer


def test_chamfered_box_all_edges_stays_hard():
    """Box with every long edge chamfered: chamfers narrow, faces wide -> no curve chain."""
    c = 0.1
    prof = [(c, 0.0), (1 - c, 0.0), (1.0, c), (1.0, 1 - c), (1 - c, 1.0), (c, 1.0), (0.0, 1 - c), (0.0, c)]
    verts, faces = extrude_profile(prof, 1.0)
    hard, manifold, normals, _ = hard_of(verts, faces)
    assert hard == {e for e, pr in manifold.items() if sr.dihedral(normals, pr) > 1.0}


def test_octagon_regular_is_curve_scale_free():
    verts, faces = cylinder(8, radius=1.0)
    hard, manifold, normals, _ = hard_of(verts, faces)
    assert hard and all(sr.dihedral(normals, manifold[e]) > 80 for e in hard)


# ---------------------------------------------------------------- groups and metric
def test_groups_reproduce_hard_edges():
    for verts, faces in (arch(5)[:2], cylinder(8), extrude_profile(CHAMFER_BOX)):
        w_verts, w_faces, _ = sr.weld(verts, faces)
        hard, _ = sr.classify_rule(w_verts, w_faces)
        manifold, _, _ = sr.topology(w_verts, w_faces)
        groups, unrep = sr.smoothing_groups(w_faces, hard, manifold)
        assert not unrep
        assert sr.hard_edges_from_groups(groups, manifold) == hard


def test_random_hard_sets_roundtrip_through_groups():
    """Probe: any hard set whose regions are closed round-trips exactly through group bitmasks."""
    import random

    rng = random.Random(2252)
    verts, faces = cylinder(12, triangulate=True)
    w_verts, w_faces, _ = sr.weld(verts, faces)
    manifold, _, _ = sr.topology(w_verts, w_faces)
    edges = sorted(manifold)
    ok = 0
    for _ in range(200):
        hard = {e for e in edges if rng.random() < 0.3}
        groups, unrep = sr.smoothing_groups(w_faces, hard, manifold)
        back = sr.hard_edges_from_groups(groups, manifold)
        assert back - hard == set()  # groups never invent a hard edge
        assert hard - back == set(unrep)  # only reported open edges are lost
        ok += 1
    assert ok == 200


def test_metric_counts():
    m = sr.edge_metric({(0, 1), (1, 2)}, {(1, 2), (2, 3)}, {(0, 1), (1, 2), (2, 3), (3, 4)})
    assert (m["tp"], m["fp"], m["fn"]) == (1, 1, 1)
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["agreement"] == 0.5


# ---------------------------------------------------------------- fail-closed
@pytest.mark.parametrize("verts,faces", [
    ([], []),
    ([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 5)]),
    ([(0, 0, 0), (1, 0, float("nan")), (0, 1, 0)], [(0, 1, 2)]),
    ([(0, 0, 0), (1, 0, float("inf")), (0, 1, 0)], [(0, 1, 2)]),
    ([(0, 0, 0), (1, 0, 0)], [(0, 1)]),
])
def test_bad_mesh_is_an_error(verts, faces):
    with pytest.raises(ValueError):
        sr.classify_rule(verts, faces)
    with pytest.raises(ValueError):
        sr.classify_angle(verts, faces, 30.0)


@pytest.mark.parametrize("kw", [dict(smooth_below_deg=float("nan")), dict(hard_above_deg=180.0),
                                dict(smooth_below_deg=60.0, hard_above_deg=50.0), dict(min_segments=0),
                                dict(width_ratio=0.5), dict(weld=float("inf"))])
def test_bad_params_are_an_error(kw):
    verts, faces = cylinder(8)
    with pytest.raises(ValueError):
        sr.classify_rule(verts, faces, sr.RuleParams(**kw))


@pytest.mark.parametrize("angle", [0.0, 180.0, float("nan"), -5.0])
def test_bad_angle_is_an_error(angle):
    verts, faces = cylinder(8)
    with pytest.raises(ValueError):
        sr.classify_angle(verts, faces, angle)


def test_exactly_at_threshold():
    verts, faces = cylinder(8)  # 45 deg sides
    hard45, manifold, normals, _ = hard_of(verts, faces, mode=45.0)
    side = {e for e, pr in manifold.items() if abs(sr.dihedral(normals, pr) - 45.0) < 1e-6}
    assert side and not (hard45 & side)  # == threshold stays smooth (Blender semantics)
    hard_band, *_ = hard_of(verts, faces, hard_above_deg=45.0 - 1e-9, smooth_below_deg=20.0)
    assert side <= hard_band  # just above hard_above -> hard


def test_boundary_edges_are_dropped_with_reason():
    verts = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0.5)]
    hard, info = sr.classify_rule(verts, [(0, 1, 2), (1, 3, 2)])
    assert set(info["dropped"].values()) == {"boundary"} and len(info["dropped"]) == 4
    assert info["classified"] == 1


def test_metric_empty_or_stray_is_error():
    with pytest.raises(ValueError):
        sr.edge_metric(set(), set(), set())
    with pytest.raises(ValueError):
        sr.edge_metric({(7, 8)}, set(), {(0, 1)})


# ---------------------------------------------------------------- Blender tool + FBX round-trip
@pytest.mark.blender
def test_blender_tool_fbx_roundtrip(tmp_path):
    from dt_ai.core.blender_runner import run_blender

    report = tmp_path / "report.json"
    out_fbx = tmp_path / "fixtures_smoothed.fbx"
    run_blender(ROOT / "tools" / "blender" / "assign_smoothing.py",
                ["--fixtures", "--output", out_fbx, "--report", report], output_json=report,
                outputs=[out_fbx], timeout=600, log_path=tmp_path / "blender.log")
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["status"] == "pass", data
    objs = {o["name"]: o for o in data["objects"]}
    assert objs["fx_arch5"]["hard_inside_curve"] == 0
    assert objs["fx_cyl8"]["hard"] == 16
    assert objs["fx_chamfer_box"]["hard"] == 15
    for o in data["objects"]:
        assert o["roundtrip"]["equal"], o["name"]
