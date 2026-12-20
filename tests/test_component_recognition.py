"""new-case: anonymous geometry, measured voids and advisory library matches."""
import copy
import json
import os
from pathlib import Path

import numpy as np
import pytest

from dt_ai.geometry import components, recognition
from dt_ai.intake import component_recognition as reader
from test_component_review import inputs
from test_measured_elevation import rotated


@pytest.fixture
def scene(rotated):
    spec, standard = inputs(rotated)
    plan = components.classify(rotated, spec, standard)
    meshes = []
    for i, m in enumerate(components._place(plan, representatives=False)):
        faces = np.array(m["vertices"])[m["triangles"]].astype("float32")
        meshes.append(dict(source=f"object-{(i*7)%53}", triangles_m=faces[::-1].tolist(),
                           materials=m["material_ids"][::-1]))
    library = dict(schema="agr-component-library/1", entries=plan["samples"])
    return [dict(units="m", meshes=meshes[::-1]), rotated, spec["side"], standard, library]


def test_no_type_tags_or_names_required(scene):
    result = recognition.recognize(*scene)
    assert set(result["matches"]) == set(scene[-1]["entries"])
    assert {obs["status"] for obs in result["matches"].values()} == {"exact"}
    assert len(result["target_types"]) == 16 and len(result["sources"]) == 16
    assert sum(map(len, result["sources"])) == 46
    assert not result["skipped"] and not result["missing_materials"]
    assert sorted(len(g) for g in result["sources"])[-3:] == [11]*3
    assert result == recognition.recognize(*scene)


def test_without_material_codes_is_advisory(scene):
    for item in scene[0]["meshes"]:
        item["materials"] = [None] * len(item["materials"])
    result = recognition.recognize(*scene)
    assert len(result["missing_materials"]) == 46
    assert len(result["matches"]) == 7
    assert all(item["status"] == "review" for item in result["matches"].values())
    assert all(item["material"] is None for item in result["spec"]["attachments"])


@pytest.mark.parametrize("fault", ["unknown_units", "duplicate", "overlap", "missing", "incomplete",
                                   "changed_material", "missing_glass", "bad_face",
                                   "empty", "nonfinite", "wrong_side", "unmatched"])
def test_refuse_incomplete_or_unexplained_geometry(scene, fault):
    meshes = scene[0]["meshes"]
    window = meshes[-1]
    if fault == "unknown_units":
        scene[0]["units"] = "mm"
    elif fault == "duplicate":
        meshes.append(window)
    elif fault == "overlap":
        meshes.append(dict(window, source="extra"))
    elif fault == "missing":
        meshes.pop()
    elif fault == "incomplete":
        meshes.pop(6)
    elif fault == "changed_material":
        window["materials"][0] = 35
    elif fault == "missing_glass":
        index = window["materials"].index(10)
        window["triangles_m"].pop(index)
        window["materials"].pop(index)
    elif fault == "bad_face":
        meshes[0]["triangles_m"][0][0][2] += .03
    elif fault == "empty":
        meshes.clear()
    elif fault == "nonfinite":
        window["triangles_m"][0][0][0] = float("inf")
    elif fault == "wrong_side":
        scene[2] = -1
    else:
        scene[1]["unmatched_windows"].append("orphan")
    with pytest.raises(ValueError):
        recognition.recognize(*scene)


def test_near_is_not_reuse_and_size_is_never_snapped(scene):
    spec, standard = inputs(scene[1])
    spec["attachments"][0]["depth_m"] = .49
    new = components.classify(scene[1], spec, standard)
    for mesh in components._place(new, representatives=False):
        if mesh["target"] != 8:
            continue
        n = new["samples"][mesh["type_id"]]["parts"]
        part = int(mesh["name"].split("_")[-1])
        assert len(n) == 11
        scene[0]["meshes"][-9-part]["triangles_m"] = np.array(mesh["vertices"])[mesh["triangles"]].tolist()
    original = copy.deepcopy(scene)
    result = recognition.recognize(*scene)
    changed, = [v for v in result["matches"].values() if v["status"] != "exact"]
    assert changed["status"] == "review" and changed["recipe"]["depth_m"] == .49
    assert changed["candidates"][0]["delta_mm"]["depth_m"] == -10
    assert len(result["matches"]) == 8
    assert scene == original


def test_tie_and_missing_properties_never_select_a_winner():
    recipe = dict(kind="window", width_m=1.5, height_m=2., columns=2)
    inv = {str(i): dict(recipe=dict(recipe, width_m=w)) for i, w in enumerate([1.51, 1.49])}
    assert recognition.rank(recipe, inv)["status"] == "ambiguous"
    assert recognition.rank(dict(recipe, columns=3), inv)["status"] == "incompatible"
    assert recognition.rank(dict(recipe, width_m=.5), inv)["status"] == "distant"
    assert recognition.rank(dict(recipe, kind="door"), inv)["status"] == "no_candidate"
    assert recognition.rank(dict(recipe, width_m=1.51), inv)["status"] == "review"


def test_public_rvt_and_paired_ifc_have_equal_si_sizes(tmp_path):
    root = os.environ.get("AGR_RVT_SAMPLE_DIR")
    if not root or not os.environ.get("AGR_RVT_IFC"):
        pytest.skip("paired public RVT and IFC fixtures required")
    pytest.importorskip("ifcopenshell")
    source = Path(root) / "12_Rooms_Door_Windows.rvt"
    library = tmp_path / "empty.json"
    library.write_text(json.dumps(dict(schema="agr-component-library/1", entries={})))
    a, b = [reader.survey(path, library) for path in (source, source.with_suffix(".ifc"))]
    assert a["unit_m"] == 1 and b["unit_m"] == .001
    for result in (a, b):
        assert result["counts"] == {"no_candidate": 4} and result["status"] == "survey_only"
        assert not result["delivery_passed"]
    def records(result):
        return {row["source"]: (row["host"], row["recipe"]) for row in result["observations"]}
    assert records(a) == records(b)
    assert "wall skin disagrees" in next(iter(b["host_warnings"].values()))
    windows = [r["recipe"] for r in a["observations"] if r["kind"] == "window"]
    assert windows == [dict(kind="window", width_m=.6096, height_m=.9144)] * 3

@pytest.mark.parametrize("shift_mm, limit, status", [
    (.01, 0, "exact"), (1, 10, "review"), (5, 10, "review"), (10, 10, "review"),
    (10.01, 10, "outside_tolerance"), (5, 2, "outside_tolerance"),
])
def test_slat_drift_stays_local_and_cannot_reuse_a_prototype(scene, shift_mm, limit, status):
    slats = [m for m in scene[0]["meshes"] if np.allclose(
        np.ptp(np.asarray(m["triangles_m"]), axis=(0, 1)), [.035, .75, .035], atol=1e-5)]
    mesh = slats[3]
    mesh["triangles_m"] = (np.asarray(mesh["triangles_m"]) + [0, 0, shift_mm/1000]).tolist()
    result = recognition.recognize(*scene, tolerance_mm=limit)
    observed = [result["matches"][key]["status"] for key in result["target_types"]]
    if status == "exact":
        assert not result["deviations"] and observed == ["exact"]*16
        return
    drift, = result["deviations"]
    assert mesh["source"] in drift["sources"]
    assert drift["max_surface_error_mm"] == pytest.approx(shift_mm)
    assert drift["within_tolerance"] == (shift_mm <= limit)
    assert observed[drift["target"]] == status and observed.count("exact") == 15


def test_absolute_per_dimension_limit():
    inventory = {"a": dict(recipe=dict(kind="window", width_m=1.50, height_m=2.))}
    for width, expected in [(1.509, "review"), (1.51, "review"), (1.51001, "distant")]:
        recipe = dict(kind="window", width_m=width, height_m=1.99)
        result = recognition.rank(recipe, inventory, tolerance_mm=10)
        assert result["status"] == expected
    for invalid in (float("inf"), float("nan"), -1, True):
        with pytest.raises(ValueError):
            recognition.rank(recipe, inventory, tolerance_mm=invalid)
