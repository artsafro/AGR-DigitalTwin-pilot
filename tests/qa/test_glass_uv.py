"""Pattern: new-case. VPM glass island ownership and advisory anisotropy on synthetic readbacks."""

import json

import pytest

from test_scene import PROFILES, mesh, rb
from twinqa.scene import scene_findings
from twinqa.uv import EPS


def pane(stem="Main", tiles=(1001,)):
    part = mesh(f"SM_Test_K_1_{stem}Glass", tris=2, tiles=tiles)
    corners = [[0.0, 0.0], [0.5, 0.0], [0.5, 1.0], [0.0, 1.0]]
    part["face_geometry"] = {
        "vertices": [[0, 0, 0], [0, 1, 0], [0, 1, 2], [0, 0, 2]],
        "polygons": [[0, 1, 2], [0, 2, 3]],
        "uv": corners,
        "polygon_uv": [[corners[i].copy() for i in indices] for indices in [[0, 1, 2], [0, 2, 3]]],
    }
    return part


def tile(*parts, kind="vpm"):
    role = "ground" if parts[0]["name"].endswith("GroundGlass") else "oks"
    findings = scene_findings(rb(*parts), kind, role, PROFILES.profile(kind))
    return next((f for f in findings["V008"] if f.name == "glass tile"), None)


@pytest.mark.parametrize("stem", ["Main", "Ground"])
@pytest.mark.parametrize("tiles,status", [((1001,), "pass"), ((1002,), "fail"), ((1001, 1002), "fail")])
def test_vpm_glass_checks_tile_summary_and_corner_ownership(stem, tiles, status):
    assert tile(pane(stem, tiles)).status == status


@pytest.mark.parametrize("stem", ["Main", "Ground"])
@pytest.mark.parametrize("coordinate", [-2 * EPS, 1 + 2 * EPS])
def test_second_polygon_second_use_of_shared_vertex_can_leave_tile(stem, coordinate):
    part = pane(stem)
    part["face_geometry"]["polygon_uv"][1][1][0] = coordinate
    finding = tile(part)
    assert finding.status == "fail"
    assert finding.data["outside"][0] == dict(mesh=part["name"], polygon=1, corner=1)


def test_tile_uses_existing_tolerance_and_checks_explicit_outside_flag():
    part = pane()
    part["face_geometry"]["polygon_uv"][0][0][0] = -EPS
    assert tile(part).status == "pass"
    part["uv_outside_udim_grid"] = True
    assert tile(part).status == "fail"


def test_missing_loops_cannot_clear_glass_or_hide_a_known_failure():
    part = pane()
    del part["face_geometry"]["polygon_uv"]
    assert tile(part).status == "not_run"
    assert tile(part, pane("Ground", (1002,))).status == "fail"
    assert tile(pane("Ground", (1002,)), kind="npm") is None


def test_stretch_diagnostic_is_rotation_invariant_and_not_a_gate():
    part = pane()
    for chart in part["face_geometry"]["polygon_uv"]:
        for pair in chart:
            pair[:] = [1 - pair[1], pair[0]]
    found = tile(part)
    assert found.status == "pass"
    assert found.data["stretch"]["max_ratio"] == pytest.approx(1)
    for chart in part["face_geometry"]["polygon_uv"]:
        for pair in chart:
            pair[1] *= 2
    found = tile(part)
    assert found.status == "pass"
    assert found.data["stretch"]["max_ratio"] == pytest.approx(2)
    assert found.data["stretch"]["measured"] == 2
    assert found.data["stretch"]["mesh"] == part["name"]


def test_degenerate_uv_has_no_fictitious_stretch():
    part = pane()
    for chart in part["face_geometry"]["polygon_uv"]:
        for pair in chart:
            pair[1] = 0
    found = tile(part)
    assert found.data["stretch"]["skipped"] == 2
    assert found.data["stretch"]["max_ratio"] is None
    json.dumps(found.data, allow_nan=False)


@pytest.mark.parametrize("bad", [None, [0.0, float("nan")], [True, 0.0], [0.5], []])
def test_malformed_corner_cannot_suppress_known_violation(bad):
    from twinqa.glass_uv import glass_tile_finding

    part = pane()
    chart = part["face_geometry"]["polygon_uv"][0]
    chart[0] = bad
    assert glass_tile_finding([part], "test").status == "not_run"
    chart[1][0] = 1.1
    assert glass_tile_finding([part], "test").status == "fail"


def test_glass_separate_triangles_match_singular_values():
    import numpy as np

    rng = np.random.default_rng(408)
    part = pane()
    shape = part["face_geometry"]
    shape["vertices"] = rng.normal(size=(4, 3)).tolist()
    shape["polygon_uv"] = rng.random((2, 3, 2)).tolist()
    ratios = []
    for face, chart in zip(shape["polygons"], shape["polygon_uv"], strict=True):
        vertices = np.array(shape["vertices"])[face]
        uv = np.array(chart)
        differential = np.linalg.solve(uv[1:] - uv[0], vertices[1:] - vertices[0])
        ratios.append(np.linalg.cond(differential))
    found = tile(part)
    assert found.data["stretch"]["max_ratio"] == pytest.approx(max(ratios))
    assert found.data["stretch"]["polygon"] == ratios.index(max(ratios))
