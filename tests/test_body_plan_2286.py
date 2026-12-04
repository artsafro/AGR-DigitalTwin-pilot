"""new-case: wall-derived BodyPlan regressions (#2286)."""
import json
import os
import subprocess
import sys
from importlib import import_module
from pathlib import Path

import jsonschema
import numpy as np
import pytest


def _box(x0, x1, y0, y1, z0, z1):
    v = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    return np.array([[v[a], v[b], v[c]] for i, j, k, l in faces for a, b, c in ((i, j, k), (i, k, l))])


def _fixture():
    lo, hi = 11.1, 14.25
    # Three physical voids; the third has no reference and the orphan reference is in solid wall.
    south = [_box(a, b, 0, .3, lo, hi) for a, b in ((0, 2), (3.5, 4.9), (5.9, 6), (8, 10))]
    for a, b, sill, head in ((2, 3.5, 12, 13.4), (4.9, 5.9, 12, 13.4), (6, 8, 12.2, 13.6)):
        south.extend((_box(a, b, 0, .3, lo, sill), _box(a, b, 0, .3, head, hi)))
    walls = {
        "source_south": np.concatenate(south), "source_north": _box(0, 10, 7.7, 8, lo, hi),
        "source_west": _box(0, .3, .3, 7.7, lo, hi), "source_east": _box(9.7, 10, .3, 7.7, lo, hi),
    }
    refs = {name: _box(x - .1, x + .1, .15, .17, 12.5, 12.8)
            for name, x in (("W1", 2.7), ("W2", 7.1), ("orphan", 4.5))}
    return walls, refs, lo, hi


def _measure(*args, **kwargs):
    core = import_module("tools.methods.body.body_plan_measure")
    return core.measure(*args, **kwargs)


def test_measured_openings_are_not_window_boxes():
    plan, report = _measure(*_fixture())
    assert len(plan["windows"]) == 2
    assert report["matched"] == 2 and report["window_count"] == 3
    assert report["unmatched_windows"] == [{"window": "orphan", "reason": "no_measured_wall_opening"}]
    unlinked, = report["unmatched_wall_openings"]
    assert unlinked["reason"] == "no_reference" and unlinked["width_m"] == pytest.approx(1)
    assert {tuple(np.round(p, 4)) for p in unlinked["jambs_world_xy_m"]} == {(4.9, 0), (5.9, 0)}
    rows = sorted(report["openings"], key=lambda row: row["window"])
    assert [row["window"] for row in rows] == ["W1", "W2"]
    assert all(row["wall_faces_from"] == ["source_south"] for row in rows)
    assert [row["reveal_m"] for row in rows] == pytest.approx([.3, .3])
    for field, expected in (("width_m", (1.5, 2)), ("height_m", (1.4, 1.4)), ("sill_m", (.9, 1.1))):
        assert [row[field] for row in rows] == pytest.approx(expected)


@pytest.mark.parametrize("fault", ["empty", "partial", "nan", "inf", "zero_band"])
def test_invalid_floor_is_refused(fault):
    walls, refs, lo, hi = _fixture()
    if fault == "empty":
        walls.clear()
    elif fault == "partial":
        del walls["source_east"]
    elif fault == "zero_band":
        hi = lo
    else:
        walls["source_west"][0, 0, 0] = float(fault)
    with pytest.raises(ValueError):
        _measure(walls, refs, lo, hi)


def test_section_schedule_recovers_only_contour_and_measures_sill_at_band_start():
    # The requested lower level equals a physical sill, not a sealed crop cap.
    # This reference is deliberately much smaller than the actual wall aperture.
    walls, refs, _, _ = _fixture()
    plan, report = _measure(walls, refs, 12, 14.2, section_schedule={
        "levels_m": [13.8, 14], "closure_polygons_xy_m": [[[.5, .04], [1, -.01], [1.5, .04]]],
    })
    assert plan["z0"] == 12 and plan["floors"] == 1
    first, = [row for row in report["openings"] if row["window"] == "W1"]
    assert (first["sill_m"], first["width_m"], first["height_m"], first["reveal_m"]) == pytest.approx((0, 1.5, 1.4, .3))
    assert [row["window"] for row in report["unmatched_windows"]] == ["orphan"]
    assert report["cap_deviation_mm"] is None
    assert report["section_reconstruction"]["levels_m"] == [13.8, 14]


@pytest.mark.parametrize("levels,closures", [([], []), ([13.8, 14.2], []), ([13.8, float("nan")], []),
                                                ([13.8, 14], [[[100, 100], [101, 100], [100, 101]]])])
def test_invalid_reconstruction_schedule_refused(levels, closures):
    walls, refs, _, _ = _fixture()
    with pytest.raises(ValueError):
        _measure(walls, refs, 12, 14.2, section_schedule={
            "levels_m": levels, "closure_polygons_xy_m": closures,
        })


def test_native_body_contains_only_new_wall_mesh(tmp_path):
    blender = os.environ.get("AGR_TEST_BLENDER")
    if not blender:
        pytest.skip("set AGR_TEST_BLENDER to exercise fresh native readback")
    plan, _ = _measure(*_fixture())
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schemas/BodyPlan.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(plan, schema)
    input_file, out = tmp_path / "plan.json", tmp_path / "new_body"
    input_file.write_text(json.dumps(plan, allow_nan=False), encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "body", "--blender", blender,
                             str(input_file), str(out)], capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads((out / "build.json").read_bytes())["openings"] == 2
    readback = subprocess.run([blender, "-b", "--factory-startup", "--disable-autoexec", str(out / "body.blend"),
                               "--python-exit-code", "1", "--python-expr",
                               "import bpy; meshes=[o.name for o in bpy.context.scene.objects if o.type=='MESH']; "
                               "assert meshes == ['SM_Body_Main'], meshes"],
                              capture_output=True, text=True, timeout=60)
    assert readback.returncode == 0, readback.stdout + readback.stderr
