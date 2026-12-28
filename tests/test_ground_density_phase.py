"""Pattern: new-case. Synthetic shared-edge UV controls from the AGR Zoom audit."""

import json

import numpy as np
import pytest

from dt_ai.geometry import ground_cake as gc


V = np.array([[0.0, 0, 0], [0.8, 0, 0], [0.8, 0.8, 0], [0, 0.8, 0]])
F = np.array([[0, 1, 2], [0, 2, 3]])
UV = V[F, :2] + 0.1


def diagnostic(*args, **kwargs):
    from dt_ai.geometry.uv_phase import phase_report

    return phase_report(*args, **kwargs)


def test_density_keeps_diagonal_continuous():
    q = UV.copy()
    after, changed = gc.fix_density(V, F, q, 2048, 512, 1706, 1638.4)
    assert np.array_equal(q, UV) and list(changed) == [0, 1]
    assert np.allclose(gc.texel_density(V, F, after, 2048), 1638.4)
    assert np.array_equal(after[0, [0, 2]], after[1, [0, 1]])
    assert diagnostic(F, after, 2048)["max_gap_px"] == 0


def test_partial_island_and_impossible_tile_cannot_be_silently_fixed():
    vertices = V.copy()
    vertices[3, 1] *= 4
    with pytest.raises(ValueError, match="partial"):
        gc.fix_density(vertices, F, UV, 2048, 512, 1706, 1638.4)
    with pytest.raises(ValueError, match="tile"):
        gc.fix_density(V, F, UV, 1024, 1200, 1706, 1600)


def test_near_border_growth_translates_as_one_chart():
    q = UV * 0.4 + [0.63, 0]
    after, changed = gc.fix_density(V, F, q, 1024, 512, 1706, 1024)
    assert len(changed) == 2
    assert np.allclose(gc.texel_density(V, F, after, 1024), 1024)
    assert gc.uv_tile_report(after)["straddling"] == 0
    assert gc.uv_tile_report(after)["tiles"] == [1001]
    assert diagnostic(F, after, 1024)["max_gap_px"] == 0


def test_shift_and_exemptions():
    q = UV.copy()
    q[1, :, 0] += 0.02
    report = diagnostic(F, q, 4096)
    assert report["checked_edges"] == 1 and report["boundary_edges"] == 4
    assert report["status"] == "review"
    assert report["max_gap_px"] == pytest.approx(81.92)
    assert report["defects"][0]["edge"] == [0, 2]
    assert report["defects"][0]["faces"] == [0, 1]
    json.dumps(report, allow_nan=False)
    for options, key in [
        ({"seams": [[2, 0]]}, "seam_edges"),
        ({"materials": ["concrete", "pavers"]}, "material_edges"),
    ]:
        skipped = diagnostic(F, q, 4096, **options)
        assert skipped["status"] == "not_run" and skipped[key] == 1
        assert skipped["checked_edges"] == 0 and skipped["defects"] == []


def test_period_must_hold_along_the_entire_edge():
    q = UV.copy()
    q[1] += [-9, 1]
    assert diagnostic(F, q, 2048, period=[1, 1])["status"] == "pass"
    assert diagnostic(F, q, 2048)["status"] == "review"
    q[1, 1, 0] += 0.25
    assert diagnostic(F, q, 2048, period=[0.25, 1])["max_gap_px"] == pytest.approx(256)


def test_quad_against_reversed_edge_and_nonmanifold():
    faces = [[0, 1, 2, 3], [2, 1, 4, 5]]
    q = [[[0, 0], [0.5, 0], [0.5, 0.5], [0, 0.5]], [[0.5, 0.5], [0.5, 0], [1, 0], [1, 0.5]]]
    assert diagnostic(faces, q, 2048)["status"] == "pass"
    report = diagnostic(faces + [[2, 1, 6]], q + [q[1][:3]], 2048)
    assert report["nonmanifold_edges"] == 1 and report["status"] == "review"


@pytest.mark.parametrize(
    "bad",
    [
        {"tex_px": False},
        {"tex_px": 0},
        {"materials": [1]},
        {"materials": [False, 0]},
        {"seams": [[5, 7]]},
        {"period": [0, 1]},
        {"period": [1, float("nan")]},
        {"tolerance_px": -1},
        {"faces": [[0, 0, 1], [2, 3, 4]]},
        {"faces": [[0, 1, 2]]},
        {"uv": UV[:, :2]},
        {"uv": [[[0, float("inf")], [1, 0], [1, 1]], UV[1]]},
    ],
)
def test_incomplete_phase_input_refused(bad):
    with pytest.raises(ValueError):
        diagnostic(**{"faces": F, "uv": UV, "tex_px": 2048, **bad})


def test_density_preserves_periodic_diagonal_across_1010_and_1011():
    q = UV.copy()
    q[0] += [9, 0]
    q[1] += [0, 1]
    changed, ids = gc.fix_density(V, F, q, 2048, 512, 1706, 1638.4, period=(1, 1))
    assert len(ids) == 2
    assert gc.uv_tile_report(changed)["tiles"] == [1010, 1011]
    assert diagnostic(F, changed, 2048, period=[1, 1])["max_gap_px"] < 1e-9
    assert np.allclose(changed[0, [0, 2]] - changed[1, [0, 1]], [9, -1])


def test_preexisting_cut_does_not_connect_an_in_band_neighbour():
    q = UV.copy()
    q[1] *= 0.5
    changed, ids = gc.fix_density(V, F, q, 2048, 512, 1706, 1638.4)
    assert list(ids) == [0]
    assert np.array_equal(changed[1], q[1])
    assert gc.texel_density(V, F, changed, 2048) == pytest.approx([1638.4, 1024])


def test_no_compatible_scale_or_degenerate_uv_rejected():
    vertices = V.copy()
    vertices[3, 1] *= 25
    with pytest.raises(ValueError, match="common scale"):
        gc.fix_density(vertices, F, UV, 2048, 512, 1706, 1638.4)
    with pytest.raises(ValueError, match="degenerate"):
        gc.fix_density(V, F, UV * 0, 2048, 512, 1706, 1638.4)


def test_single_scale_for_unequal_densities_centres_median():
    vertices = V.copy()
    vertices[3, 1] *= 0.81
    changed, ids = gc.fix_density(vertices, F, UV, 2048, 512, 1706, 1600)
    assert len(ids) == 2
    densities = gc.texel_density(vertices, F, changed, 2048)
    assert np.median(densities) == pytest.approx(1600)
    assert densities.max() <= 1706
    assert diagnostic(F, changed, 4096)["max_gap_px"] == 0


def test_repair_cannot_amplify_roundoff_into_a_visible_gap():
    uv = UV * 1e-5 + 0.1
    uv[1, :, 0] += 5e-9
    assert diagnostic(F, uv, 2048)["status"] == "pass"
    with pytest.raises(ValueError, match="roundoff"):
        gc.fix_density(V, F, uv, 2048, 512, 1706, 1600)


def test_density_preserves_float32_periodic_diagonal():
    q = UV.astype(np.float32)
    q[0] += [9, 0]
    q[1] += [0, 1]
    changed, _ = gc.fix_density(V, F, q, 2048, 512, 1706, 1638.4, period=(1, 1))
    assert diagnostic(F, changed, 2048, period=[1, 1])["max_gap_px"] < 0.01


@pytest.mark.parametrize("delta", [1e-6, 2e-6, 1e-5, 1e-4])
def test_almost_coincident_traces_remain_subpixel(delta):
    original = UV.copy()
    original[1, :, 0] += delta
    before = diagnostic(F, original, 2048)
    assert before["status"] == "pass"
    after, _ = gc.fix_density(V, F, original, 2048, 512, 1706, 1638.4)
    assert diagnostic(F, after, 2048)["max_gap_px"] <= before["max_gap_px"] + 1e-9


def test_diagnostic_json_duplicate_names_and_unused_nonfinite_fields():
    from dt_ai.core.io import read_diagnostic_json

    assert np.isnan(read_diagnostic_json(b'{"unused": NaN}', "probe.json")["unused"])
    with pytest.raises(ValueError, match="duplicate JSON key in probe.json"):
        read_diagnostic_json(b'{"a":{"b": 1, "b": 2}}', "probe.json")
