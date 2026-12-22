"""Pattern: new-case. Geometry-only Ground repair with copy, recheck and rollback (#2431)."""
from copy import deepcopy
import json

import numpy as np
import pytest

from dt_ai.geometry.ground_repair import repair_ground


def patch(x=5.0, y=0.0, *, origin=(447123.25, 382458.75, 120.0), density=20):
    # AB is a bad diagonal. C lies between the two ends of the marking or
    # forms a 10 m by 1.8 cm wedge. D is a support vertex on the other side.
    local = np.array([[0., 0, 0], [10., 0, 0], [x, y, 0], [.3, -.5, 0]])
    faces = [[0, 1, 2], [1, 0, 3]]
    return dict(verts=(local + origin).tolist(), faces=faces, level=[0, 0],
                mat=[0, 0], slots=["Paint", "Paving"],
                uv=(.25 + local[faces, :2] * density / 2048).tolist())


@pytest.mark.parametrize("x,y,finding", [(5, 0, "slivers"), (5, .001, "slivers"), (0, .018, "needles")])
def test_repair_preserves_georeferenced_boundary_and_mapping(x, y, finding):
    mesh = patch(x, y)
    source = deepcopy(mesh)
    result = repair_ground(mesh, tex_px=2048)
    assert mesh == source
    assert result["status"] == "repaired" and result["before"][finding] == [0]
    assert not result["after"][finding] and result["after"]["ok"]
    if y == 0:
        assert result["before"]["texel"] == [0]
    assert result["operations"] == [dict(faces=[0, 1], removed=[0, 1], added=[2, 3])]
    out = result["mesh"]
    assert out["verts"] == source["verts"]
    assert out["mat"] == source["mat"] and out["level"] == source["level"]
    assert out["slots"] == source["slots"]
    mapping = {v: uv for f, corners in zip(source["faces"], source["uv"]) for v, uv in zip(f, corners)}
    assert out["uv"] == [[mapping[v] for v in f] for f in out["faces"]]
    p = np.array(out["verts"])[out["faces"]]
    twice_area = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])[:, 2]
    assert (twice_area > 0).all() and twice_area.sum() == pytest.approx(10 * (y + .5))
    clean = repair_ground(json.loads(json.dumps(out, allow_nan=False)), tex_px=2048)
    assert clean["status"] == "clean" and clean["mesh"] == out and not clean["operations"]
    out["verts"][0][0] += 1.
    assert mesh == source


@pytest.mark.parametrize("risk", ["crease", "seam", "material", "level", "phase", "winding", "concave"])
def test_no_crossing_protected_edges(risk):
    mesh = patch(-1 if risk == "concave" else 5, .001)
    if risk == "crease":
        mesh["verts"][3][2] += 0.02
    elif risk == "seam":
        mesh["uv"][1][0][0] += .00001
    elif risk == "material":
        mesh["mat"][1] = 1
    elif risk == "level":
        mesh["level"][1] = 1
    elif risk == "phase":
        mesh["uv"][0][2][0] += .01
    elif risk == "winding":
        mesh["faces"][1].reverse()
        mesh["uv"][1].reverse()
    source = deepcopy(mesh)
    result = repair_ground(mesh, tex_px=2048)
    assert result["status"] == "review" and result["mesh"] is None
    assert not result["operations"] and mesh == source


def test_whole_proposal_rolled_back_on_remaining_defect():
    mesh = patch()
    mesh["verts"] += [[0, 0, 0], [10, 0, 0], [0, .01, 0]]
    mesh["faces"].append([4, 5, 6])
    mesh["uv"].append([[0, 0], [.1, 0], [0, .0001]])
    mesh["mat"].append(0)
    mesh["level"].append(0)
    source = deepcopy(mesh)
    result = repair_ground(mesh, tex_px=2048)
    assert result["status"] == "review" and result["mesh"] is None
    assert result["operations"] and result["after"]["needles"] == [2]
    assert result["rolled_back"] and mesh == source


@pytest.mark.parametrize("density", [5, 40, 80])
def test_no_blind_rescale_of_packed_atlas(density):
    result = repair_ground(patch(5, .5, density=density), tex_px=2048)
    assert result["status"] == "review" and result["mesh"] is None
    assert result["before"]["texel"] == [0, 1]


@pytest.mark.parametrize("key,bad", [
    ("faces", [[0, True, 2], [1, 0, 3]]), ("faces", [[0, 1, 2], [1, 0, -1]]),
    ("mat", [0, 2]), ("mat", [0]), ("slots", ["Paint", "Paint"]), ("level", [0]),
    ("uv", [[[0, 1]]]), ("uv", [[[0, float("nan")]] * 3] * 2),
    ("verts", [[0., 1., True]] * 4), ("normals", [[0, 0, 1]] * 2)
])
def test_reject_ambiguous_or_invalid_data(key, bad):
    mesh = patch()
    mesh[key] = bad
    with pytest.raises(ValueError):
        repair_ground(mesh, tex_px=2048)


def test_reversed_duplicate_and_nonmanifold_are_not_clean():
    mesh = patch(5, .5)
    for face in ([2, 1, 0], [1, 0, 3]):
        bad = deepcopy(mesh)
        if face[2] == 0:
            bad["faces"][1] = face
        else:
            bad["faces"].append(face)
            bad["mat"].append(0)
            bad["level"].append(0)
            bad["uv"].append(mesh["uv"][1])
        result = repair_ground(bad, tex_px=2048)
        assert result["status"] == "review" and result["before"]["invalid_edges"]


def test_recheck_catches_accidental_uv_shift_and_withholds_copy(monkeypatch):
    from dt_ai.geometry import ground_repair

    flip = ground_repair._flip

    def misplaced(*args):
        faces, uv = flip(*args)
        return faces, uv + .01

    monkeypatch.setattr(ground_repair, "_flip", misplaced)
    result = repair_ground(patch(), tex_px=2048)
    assert result["after"]["texel_recheck"] and not result["after"]["boundary_recheck"]
    assert result["status"] == "review" and result["rolled_back"] and result["mesh"] is None


@pytest.mark.parametrize("levels", [[-1, -1], [0, -1]])
def test_ground_repairs_exclude_skirts(levels):
    from dt_ai.geometry.ground_texel import repair_unpacked_uv

    mesh = patch(origin=(0., 0., 0.))
    mesh["level"] = levels
    mesh["verts"] = [[x, z, y] for x, y, z in mesh["verts"]]
    original = deepcopy(mesh)
    with pytest.raises(ValueError, match="relief"):
        repair_ground(mesh, tex_px=2048)
    with pytest.raises(ValueError, match="relief"):
        repair_unpacked_uv(mesh, 2048)
    assert mesh == original
