"""#2231 round 1: inset-glass-trim supports both per-project window modes [D456].

plane mode (glass_recess_m = 0): unchanged flat ring + pane at the source plane.
geometry mode (glass_recess_m > 0): frame face ring at the source plane, glass set back by the recess,
4 inner frame returns closing the gap (the reveal sides the #2230 metric probes).
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from tests.methods.test_methods_catalog import TOOLS, _load

wv = _load("methods_windows_recess", TOOLS / "windows" / "windows_variants.py")
bvb = _load("methods_windows_build_recess", TOOLS / "windows" / "build_variant_blender.py")


def _opening(w=2.0, h=1.5, az=0.0, centre=(0.0, 0.0, 1.0)):
    n = np.array([math.cos(az), math.sin(az), 0.0])
    u = np.array([-n[1], n[0], 0.0])
    return {"centre": np.array(centre, float), "u": u, "v": np.cross(n, u), "n": n, "width": w, "height": h}


def _check_geometry(o, r, recess):
    fv, ff, fuv = r["frame"]
    gv, gf, _ = r["glass"]
    face_plane = float(o["centre"] @ o["n"])
    assert len(gf) == 1 and len(ff) == 8 and len(fuv) == 8
    assert np.allclose(gv @ o["n"], face_plane - recess)  # glass set back by exactly the recess
    assert np.allclose(fv[[i for f in ff[:4] for i in f]] @ o["n"], face_plane)  # ring = frame face
    pane = {tuple(np.round(p, 9)) for p in gv[gf[0]]}
    inner = {tuple(np.round(fv[i], 9)) for f in ff[:4] for i in f[2:]}
    for f in ff[4:]:
        quad = fv[f]
        corners = {tuple(np.round(p, 9)) for p in quad}
        assert corners <= pane | inner and len(corners & pane) == 2 and len(corners & inner) == 2  # welded
        area_vec = wv._newell(quad)
        assert math.isclose(float(np.linalg.norm(area_vec)) / recess,
                            float(np.linalg.norm(quad[1] - quad[0])), rel_tol=1e-9)
        to_axis = o["centre"] - quad.mean(axis=0)
        to_axis -= (to_axis @ o["n"]) * o["n"]
        assert area_vec @ to_axis > 0  # the return faces the opening axis (seen from outside)
        assert abs(area_vec @ o["n"]) < 1e-12


def test_red_recess_sets_glass_back_and_adds_four_inner_returns():
    o = _opening()
    _check_geometry(o, wv.inset_glass_trim([o], tile=1002, glass_recess_m=0.035), 0.035)


def test_recess_zero_is_plane_mode_unchanged():
    o = _opening()
    a, b = wv.inset_glass_trim([o], tile=1002), wv.inset_glass_trim([o], tile=1002, glass_recess_m=0.0)
    for k in ("frame", "glass"):
        assert np.array_equal(a[k][0], b[k][0]) and a[k][1] == b[k][1] and a[k][2] == b[k][2]
    assert len(a["frame"][1]) == 4


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -0.001, wv.GLASS_RECESS_MAX_M + 1e-6, "0.03", None])
def test_red_bad_recess_refused_naming_it(bad):
    with pytest.raises(ValueError, match="glass_recess"):
        wv.inset_glass_trim([_opening()], tile=1002, glass_recess_m=bad)


def test_recess_exactly_at_max_is_accepted():
    o = _opening()
    _check_geometry(o, wv.inset_glass_trim([o], tile=1002, glass_recess_m=wv.GLASS_RECESS_MAX_M),
                    wv.GLASS_RECESS_MAX_M)


def test_probe_random_openings_and_recesses():
    """Brute-force probe: 200 seeded openings (any azimuth, size, recess) keep every geometry invariant."""
    rng = np.random.default_rng(2231)
    for _ in range(200):
        o = _opening(float(rng.uniform(0.3, 4.0)), float(rng.uniform(0.3, 3.0)), float(rng.uniform(0, 2 * math.pi)),
                     tuple(rng.uniform(-200, 200, 3)))
        rec = float(rng.uniform(0.001, wv.GLASS_RECESS_MAX_M))
        _check_geometry(o, wv.inset_glass_trim([o], tile=1003, glass_recess_m=rec), rec)


def test_red_driver_parses_glass_recess_for_inset_glass_trim_only():
    opts, err = bvb._parse(["a.fbx", "b.fbx", "inset-glass-trim", "tile=1002", "glass_recess=0.035"])
    assert err is None and opts["glass_recess"] == 0.035
    opts, err = bvb._parse(["a.fbx", "b.fbx", "inset-glass-trim", "tile=1002"])
    assert err is None and opts["glass_recess"] == 0.0


@pytest.mark.parametrize("argv", [
    ["a.fbx", "b.fbx", "inset-glass-trim", "tile=1002", "glass_recess=abc"],
    ["a.fbx", "b.fbx", "inset-glass-trim", "tile=1002", "glass_recess=nan"],
    ["a.fbx", "b.fbx", "inset-glass-trim", "tile=1002", "glass_recess=-0.01"],
    ["a.fbx", "b.fbx", "inset-glass-trim", "tile=1002", "glass_recess=0.5"],
    ["a.fbx", "b.fbx", "inset-glass-trim", "tile=1002", "glass_recess=0.03", "glass_recess=0.04"],
    ["a.fbx", "b.fbx", "atlas-planes", "tile=1002", "glass_recess=0.03"],
    ["a.fbx", "b.fbx", "modelled-frames", "tile=1002", "glass_recess=0.03"],
])
def test_red_driver_refuses_bad_glass_recess(argv):
    opts, err = bvb._parse(argv)
    assert opts is None and "glass_recess" in err


def test_red_build_passes_recess_and_reports_it():
    o = _opening()
    built = bvb.build("inset-glass-trim", [o], 1002, glass_recess=0.04)
    assert len(built["frame"][1]) == 8 and built["info"]["glass_recess_m"] == 0.04
    assert bvb.build("inset-glass-trim", [o], 1002)["info"]["glass_recess_m"] == 0.0
