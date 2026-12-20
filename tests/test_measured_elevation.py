"""Synthetic regression for one measured band and a separate facade design study."""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pytest

from dt_ai.core.blender_runner import blender_command
from dt_ai.geometry.facade import measured_study
from dt_ai.intake import scene_prepare
from test_body_plan_2286 import _box, _measure
from test_dry_pass_2385 import FIXTURES, ROOT, sha, write
from test_gate1_check_2372 import _sheet_fixture, _tree
from test_scene_prepare_1867 import box


def source_boxes():
    # Positions are metres. Reference markers are deliberately much smaller than openings.
    walls = [(0, .3, .3, 7.7, 0, 3.6), (11.7, .3, 12, 7.7, 0, 3.6),
             (0, 7.7, 12, 8, 0, 3.6)]
    refs = []
    last = 0
    for left, right in [(1, 2.5), (3.6, 5.1), (6.2, 7.7), (8.8, 11)]:
        walls.extend([(last, 0, left, .3, 0, 3.6), (left, 0, right, .3, 0, .8),
                      (left, 0, right, .3, 2.8, 3.6)])
        centre = (left + right) / 2
        refs.append((centre - .1, .12, centre + .1, .18, 1.5, 2))
        last = right
    walls.append((last, 0, 12, .3, 0, 3.6))
    return [box(f"Базовая стена ADSK_Наружная_уте_{i:07d}", *v) for i, v in enumerate(walls, 1)] + [
        box(f"WB_Окно_1Створка_1Фрамуга 1100х2400 _{i:07d}", *v) for i, v in enumerate(refs, 100)]


def test_band_review(tmp_path):
    build_band(tmp_path)


def build_band(tmp_path):
    exe = os.environ.get("AGR_SCENE_BLENDER")
    if not exe:
        pytest.skip("AGR_SCENE_BLENDER required")
    ws = tmp_path / "ws"
    spec = write(ws / "objects.json", source_boxes())
    fbx = ws / "inputs/synthetic.fbx"
    fbx.parent.mkdir()
    subprocess.run(blender_command(FIXTURES / "make_synthetic_fbx.py", [spec, fbx], executable=exe),
                   capture_output=True, check=True, timeout=90)
    scene_prepare.prepare(fbx, ws / "split", blender=exe)
    sandbox, job, scene, sheet, record, env = _sheet_fixture(tmp_path, "vpm", ws)
    for directory in ("tools/methods/body", "adapters/max/agr_tools", "standards"):
        shutil.copytree(ROOT / directory, sandbox / directory, ignore=shutil.ignore_patterns("__pycache__"))
    env.update(AGR_JOB=job.name, PYTHONPATH=os.pathsep.join([str(sandbox / "src"), str(sandbox)]))

    def agr(*args, code=0):
        proc = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", *map(str, args)], cwd=sandbox,
                              env=env, text=True, capture_output=True, timeout=120)
        assert proc.returncode == code, (proc.stdout[-1000:], proc.stderr[-1500:])

    copied, plan, body, sheet_dir = [tmp_path / d for d in ("copy", "plan", "body", "review")]
    decision = job / "gate1/confirmation.json"
    cmd = ["scene", "apply-decision", job, "--split", ws / "split", "--decision", decision,
           "--out", copied, "--blender", exe]
    agr(*cmd, code=2)
    assert not copied.exists()
    # This project record exists only in the temporary test checkout.
    write(decision, dict(record, status="project",
                         project_ref="https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2276#issuecomment-100"))
    before = _tree(job)
    agr(*cmd)
    agr("body-plan", copied, "--floor", "0..3.6", "--out", plan, "--blender", exe)
    report = json.loads((plan / "measurements.json").read_bytes())
    assert report["matched"] == report["window_count"] == 4
    assert not report["unmatched_wall_openings"] and not report["unmatched_windows"]
    agr("body", "--blender", exe, plan / "BodyPlan.json", body)
    agr("body-sheet", copied, plan, body, "--out", sheet_dir, "--blender", exe)
    review = json.loads((sheet_dir / "receipt.json").read_bytes())
    assert review["status"] == "awaiting_decision" and review["matched"] == 4
    assert sha(sheet_dir / "sheet.png") == review["sha256"]
    assert _tree(job) == before and sha(scene) == sha(fbx)
    assert report["contour_deviation_mm"] < 1
    assert [r["width_m"] for r in report["openings"]] == pytest.approx([1.5, 1.5, 1.5, 2.2])
    assert study(report)["type_count"] == 2


def study(report, rows=1, cornice=None, inset=.12):
    standard = json.loads((ROOT / "library/windows/standard.json").read_bytes())
    side = report["openings"][0]["side"]
    layouts = {r["window"]: dict(columns=2 if r["width_m"] < 2 else 3, rows=rows, inset_m=inset)
               for r in report["openings"]}
    return measured_study(report, side, layouts, standard, cornice=cornice)


@pytest.fixture
def rotated():
    walls, windows = {}, {}
    for obj in source_boxes():
        (a, b), _, (c, d), _ = obj["hull"]
        # Rotate a quarter turn, lift to a nonzero floor and move away from the origin.
        faces = _box(a, c, b, d, *obj["z"])
        target = windows if obj["name"].startswith("WB_") else walls
        target[obj["name"]] = faces[:, :, [1, 0, 2]] * [-1, 1, 1] + [14, -5, 9]
    return _measure(walls, windows, 9, 12.6)[1] | {"floor_m": [9, 12.6]}


@pytest.mark.parametrize("rows,trim", [(1, None), (2, [.13, .09, .105, .32])])
def test_study_uses_wall_voids_and_preserves_world_placement(rotated, rows, trim):
    before = json.dumps(rotated)
    result = study(rotated, rows, trim)
    assert json.dumps(rotated) == before and result["status"] == "diagnostic_only"
    assert result["type_count"] == 2
    assert [s["panes"] for s in result["schedule"]] == [rows * n for n in (2, 2, 2, 3)]
    assert len(result["meshes"]) == (8 if trim else 4)
    for i, (left, right) in enumerate([(1, 2.5), (3.6, 5.1), (6.2, 7.7), (8.8, 11)]):
        xyz = np.array(result["meshes"][i]["vertices"])
        assert xyz.min(axis=0) == pytest.approx([13.78, left-5, 9.8])
        assert xyz.max(axis=0) == pytest.approx([13.88, right-5, 11.8])
        if trim:
            attached = np.array(result["meshes"][4+i]["vertices"])
            assert attached.min(axis=0) == pytest.approx([14, left-5.13, 11.89])
            assert attached.max(axis=0) == pytest.approx([14.32, right-4.87, 11.995])


@pytest.mark.parametrize("fault", ["missing", "duplicate", "recess", "thickness", "outside", "collision", "inset"])
def test_refuse_unresolved_measurements_and_unsafe_placement(rotated, fault):
    first, second = rotated["openings"][:2]
    options = {}
    if fault == "missing":
        rotated["unmatched_windows"].append("orphan")
    elif fault == "duplicate":
        first["window"] = second["window"]
    elif fault == "recess":
        first["jambs_world_xy_m"][0][0] -= .04
    elif fault == "thickness":
        first["source_face_depths_m"]["head"] = .23
    elif fault == "outside":
        options["cornice"] = [.13, .84, .1, .32]
    elif fault == "collision":
        options["cornice"] = [.6, .05, .1, .32]
    else:
        options["inset"] = .28
    with pytest.raises(ValueError):
        study(rotated, **options)


def test_sheet_font_falls_back_to_cyrillic(monkeypatch):
    from PIL import ImageFont


    def linux_font(name, size):
        if name.startswith("DejaVuSans"):
            return (name, size)
        raise OSError("Windows font absent")

    monkeypatch.setattr(ImageFont, "truetype", linux_font)
    assert scene_prepare._font(22) == ("DejaVuSans.ttf", 22)
    assert scene_prepare._font(17, True) == ("DejaVuSans-Bold.ttf", 17)
