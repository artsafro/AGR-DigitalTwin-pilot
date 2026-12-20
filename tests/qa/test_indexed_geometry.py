"""Differential checks for the optional VPM spatial index and mirror diagnostics."""
import pytest

from test_scene_clearance import _noisy_plane_faces, _random_faces
from twinqa.clearance import co_directional_pairs
from twinqa.sintez_uv import uv_findings


@pytest.mark.parametrize("window", [None, 0.01])
@pytest.mark.parametrize("seed", range(6))
def test_indexed_equal_to_serial(window, seed):
    faces = _noisy_plane_faces(seed) + _random_faces(seed)
    faces.append({"object": "flat", "index": -1, "points": [[0, 0, 0]] * 3})
    assert co_directional_pairs(faces, window, indexed=True) == co_directional_pairs(faces, window)


def test_mirror_split_keeps_unresolved_and_preserves_policy():
    mesh = {"name": "Ground", "face_geometry": {
        "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]], "polygons": [[0, 1, 2]] * 4,
        "polygon_uv": [[[.1, .1], [.1, .8], [.8, .1]]] * 3 + [[[.1, .1], [.1, .8], [1.1, .1]]],
        "polygon_material": ["glass", "stone", "unknown", "glass"]}}
    def alpha(tile, mat):
        assert tile == 1001
        return {"glass": True, "stone": False}.get(mat)
    old = uv_findings([mesh], "vpm", "test")
    result = uv_findings([mesh], "vpm", "test", alpha_of=alpha)
    finding = result["V008"][0]
    assert finding.status == "fail" and finding.measured == 4
    split = finding.data.pop("diffuse_alpha")
    assert {k: v["counts"]["Ground"] for k, v in split.items()} == {
        "with_alpha": 1, "without_alpha": 1, "unknown": 2}
    assert split["unknown"]["faces"]["Ground"] == [2, 3]
    assert old == result


@pytest.mark.parametrize("count", [2, 16, 17, 43])
def test_sparse_dense_boundary_and_neighbour_order(count, monkeypatch):
    from twinqa import clearance

    # Two adjacent normal cells, higher cell first. Exercise several buffer flushes.
    monkeypatch.setattr(clearance, "_CANDIDATE_CHUNK", 5)
    faces = []
    for i in range(count):
        z = 0.005 * i
        slope = .0011 if i % 2 else .0009
        faces.append({"object": "a", "index": i,
                      "points": [[0, 0, z], [1, 0, z + slope], [0, 1, z]]})
    for limit in [None, .02]:
        ref = co_directional_pairs(faces, limit)
        assert ref and co_directional_pairs(faces, limit, indexed=True) == ref


def test_no_indexed_without_scene(tmp_path):
    from test_validator import PROFILES, vp

    with pytest.raises(ValueError, match="requires --scene"):
        vp.validate(tmp_path / "test.zip", "vpm", PROFILES, strategy="indexed")


def test_local_mirror_diagnostic_does_not_change_world_geometry():
    # A small triangle collapses to a line after applying a large translation in float32.
    mesh = {"name": "Ground", "face_geometry": {
        "vertices": [[1e8, 0, 0], [1e8, 0, 0], [1e8, 1, 0]],
        "local_vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
        "polygons": [[0, 1, 2]], "polygon_uv": [[[.1, .1], [.1, .8], [.8, .1]]],
        "polygon_material": ["stone"]}}
    ref = uv_findings([mesh], "vpm", "test")
    result = uv_findings([mesh], "vpm", "test", alpha_of=lambda tile, mat: False)
    finding = result["V008"][0]
    local = finding.data.pop("local_mirrors")
    assert local["without_alpha"]["counts"] == {"Ground": 1}
    assert local["local_only"]["faces"] == {"Ground": [0]}
    assert not local["world_only"]["counts"]
    assert not finding.data.pop("diffuse_alpha")["without_alpha"]["counts"]
    assert result == ref


@pytest.mark.parametrize("bad", [[1, 0], [1, float("nan"), 0], None])
def test_invalid_local_observation_does_not_replace_world_verdict(bad):
    mesh = {"name": "Ground", "face_geometry": {
        "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
        "local_vertices": [[0, 0, 0], bad, [0, 1, 0]],
        "polygons": [[0, 1, 2]], "polygon_uv": [[[.1, .1], [.8, .1], [.1, .8]]],
        "polygon_material": ["stone"]}}
    ref = uv_findings([mesh], "vpm", "test", side_of=lambda *_: 1024)
    result = uv_findings([mesh], "vpm", "test", side_of=lambda *_: 1024, alpha_of=lambda *_: False)
    data = result["V008"][0].data
    assert "polygon 0" in data.pop("local_mirrors_error")
    data.pop("diffuse_alpha")
    assert result == ref
