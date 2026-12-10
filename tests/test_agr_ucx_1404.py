"""#1404 [D330]: `agr ucx` = ucx_build (build) -> fresh readback -> ucx10_core.plan gap check + V010.

Pattern: n/a | new-case: CLI chain tests with mocked Blender steps, synthetic convex boxes (synthetic data).
"""
import json
import math
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from dt_ai.core.blender_runner import BlenderRunError
from dt_ai.geometry import ucx_command as uc

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("admitted_writer_fixture")


def box(x0, x1, y0=0.0, y1=1.0, z0=0.0, z1=1.0):
    v = [[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    t = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
         [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    return {"verts": v, "tris": t}


def mesh(name, hull):
    return {"name": name, "hull": hull}


def two(gap):
    return [mesh("UCX_SM_T_Ground_001", box(0, 1)), mesh("UCX_SM_T_Ground_002", box(1 + gap, 2))]


# --- refusals: exit 4, nothing written ---------------------------------------------------------------------------
@pytest.fixture
def model(tmp_path):
    p = tmp_path / "SM_T_Ground.fbx"
    p.write_bytes(b"synthetic model")
    return p


@pytest.mark.parametrize("make", [
    lambda m, d: [],
    lambda m, d: [str(m)],
    lambda m, d: [str(m), str(d / "o.fbx")],
    lambda m, d: [str(m), str(d / "o.fbx"), "Roof"],
    lambda m, d: [str(m), str(d / "o.fbx"), "main"],
    lambda m, d: [str(m), str(d / "o.obj"), "Main"],
    lambda m, d: [str(m), str(m), "Ground"],
    lambda m, d: [str(m), str(d / "o.fbx"), "Main", "cell"],
    lambda m, d: [str(m), str(d / "o.fbx"), "Main", "--gap-m", "NaN"],
    lambda m, d: [str(m), str(d / "o.fbx"), "Main", "--gap-m", "inf"],
    lambda m, d: [str(m), str(d / "o.fbx"), "Main", "--gap-m", "0.0019"],
    lambda m, d: [str(m), str(d / "o.fbx"), "Main", "--gap-m", "0.0101"],
    lambda m, d: [str(m), str(d / "o.fbx"), "Main", "--gap-m"],
    lambda m, d: [str(m), str(d / "o.fbx"), "Main", "--gap-m", "0.004", "--gap-m", "0.004"],
    lambda m, d: [str(m), str(d / "o.fbx"), "Main", "--force"],
    lambda m, d: [str(d / "missing.fbx"), str(d / "o.fbx"), "Main"],
    lambda m, d: [str(d / "model.txt"), str(d / "o.fbx"), "Main"],
])
def test_refused_before_any_write(make, model, tmp_path, monkeypatch, capsys):
    run = Mock()
    monkeypatch.setattr(uc, "run", run)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert uc.main(make(model, tmp_path)) == 4
    assert "refused" in capsys.readouterr().err
    run.assert_not_called()
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize("existing", ["o.fbx", "o.fbx.ucx_build.json", "o.fbx.agr_ucx.json"])
def test_existing_output_or_report_is_never_overwritten(existing, model, tmp_path, monkeypatch):
    (tmp_path / existing).write_text("approved")
    monkeypatch.setattr(uc, "run", Mock())
    assert uc.main([str(model), str(tmp_path / "o.fbx"), "Main"]) == 4
    assert (tmp_path / existing).read_text() == "approved"


def test_alias_through_dotdot_is_refused(model, tmp_path, monkeypatch):
    monkeypatch.setattr(uc, "run", Mock())
    alias = tmp_path / "sub" / ".." / model.name
    (tmp_path / "sub").mkdir()
    assert uc.main([str(model), str(alias), "Ground"]) == 4
    assert model.read_bytes() == b"synthetic model"


def test_fresh_process_refusal(model, tmp_path):
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    r = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "ucx", str(model), str(model), "Ground"],
                       capture_output=True, text=True)
    assert r.returncode == 4 and "nothing written" in r.stderr, r.stderr
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


# --- gap check through ucx10_core.plan ----------------------------------------------------------------------------
@pytest.mark.parametrize("gap,ok", [(0.004, True), (0.0041, True), (0.01, True), (0.5, True),
                                    (0.0039, False), (0.002, False), (0.0, False), (-0.005, False),
                                    (-0.05, False)])
def test_gap_check_measures_only(gap, ok):
    meshes = two(gap)
    snapshot = json.dumps(meshes)
    res = uc.gap_check(meshes, 0.004)
    assert res["ok"] is ok
    assert bool(res["pairs_under_gap"]) is (not ok)
    assert json.dumps(meshes) == snapshot  # the readback is never modified


def test_gap_check_generated_pairs():
    # generated probe: 200 gaps across the threshold; ok iff gap >= 4 mm - 0.01 mm (ucx10_core TOL_M)
    for i in range(200):
        gap = -0.01 + i * 0.0001
        res = uc.gap_check(two(gap), 0.004)
        assert res["ok"] is (gap >= 0.004 - 1e-5), gap


def test_gap_check_empty_and_missing_hull_fail_closed():
    assert uc.gap_check([], 0.004)["ok"] is False
    res = uc.gap_check([mesh("UCX_SM_T_Main_001", None)], 0.004)
    assert res["ok"] is False and res["dropped"][0]["name"] == "UCX_SM_T_Main_001"
    res = uc.gap_check([mesh("UCX_SM_T_Main_001", box(0, 1)), {"name": "UCX_SM_T_Main_002", "hull": {}}], 0.004)
    assert res["ok"] is False and [d["name"] for d in res["dropped"]] == ["UCX_SM_T_Main_002"]


def test_gap_check_non_convex_and_bad_name_fail():
    open_box = box(0, 1)
    open_box["tris"] = open_box["tris"][:-2]
    res = uc.gap_check([mesh("UCX_SM_T_Main_001", open_box)], 0.004)
    assert res["ok"] is False and "UCX_SM_T_Main_001" in res["findings"]
    res = uc.gap_check([mesh("UCX_SM_T_Main_001", box(0, 1)), mesh("UCX_noindex", box(3, 4))], 0.004)
    assert res["ok"] is False and res["skipped"]


@pytest.mark.parametrize("bad", [float("nan"), math.inf, 0.0, 0.02, None])
def test_gap_check_bad_gap_raises(bad):
    with pytest.raises(ValueError):
        uc.gap_check(two(0.004), bad)


# --- chain statuses (Blender steps mocked) --------------------------------------------------------------------------
def _args(model, tmp_path, gap=None):
    a = uc.parse([str(model), str(tmp_path / "o.fbx"), "Ground", "cell=16"] +
                 (["--gap-m", str(gap)] if gap else []))
    return a


def _wire(monkeypatch, build, rb, v010):
    import dt_ai.core.blender_runner as br
    import twinqa.scene as sc
    monkeypatch.setattr(br, "run_blender", build)
    monkeypatch.setattr(sc, "readback", Mock(return_value=rb))
    monkeypatch.setattr(uc, "_v010", Mock(return_value=v010))


BUILD = {"ok": True, "pieces": 2, "triangles": 24, "gap_m": 0.004, "within_tol": True}
RB = {"readback_ok": True, "meshes": [{"name": "SM_T_Ground"}] + two(0.004)}
V_OK = [{"name": "UCX present", "status": "pass"}, {"name": "UCX shape", "status": "pass"}]


@pytest.mark.parametrize("build,rb,v010,code", [
    (Mock(return_value=BUILD), RB, V_OK, 0),
    (Mock(return_value=dict(BUILD, within_tol=False)), RB, V_OK, 1),
    (Mock(return_value=BUILD), {"readback_ok": True, "meshes": [{"name": "SM_T_Ground"}] + two(0.001)}, V_OK, 1),
    (Mock(return_value=BUILD), {"readback_ok": True, "meshes": [{"name": "SM_T_Ground"}]}, V_OK, 1),
    (Mock(return_value=BUILD), RB, V_OK + [{"name": "UCX material slots", "status": "fail"}], 1),
    (Mock(return_value=BUILD), RB, [], 1),
    (Mock(return_value=BUILD), {"readback_ok": False, "error": "import failed"}, V_OK, 2),
    (Mock(return_value=dict(BUILD, ok=False)), RB, V_OK, 2),
    (Mock(return_value=dict(BUILD, gap_m=None)), RB, V_OK, 2),
    (Mock(side_effect=BlenderRunError({"code": "nonzero_exit", "returncode": 2, "message": "build failed"})),
     RB, V_OK, 2),
    (Mock(side_effect=BlenderRunError({"code": "nonzero_exit", "returncode": 3, "message": "tol"})),
     RB, V_OK, 2),  # exit 3 but no FBX/report on disk: never taken as built
])
def test_chain_status(build, rb, v010, code, model, tmp_path, monkeypatch):
    _wire(monkeypatch, build, rb, v010)
    got, report = uc.run(_args(model, tmp_path))
    assert got == code, report
    assert model.read_bytes() == b"synthetic model"


def test_build_exit3_with_outputs_is_a_check_failure(model, tmp_path, monkeypatch):
    a = _args(model, tmp_path)

    def build(*_a, **_k):
        a["out"].write_bytes(b"fbx")
        a["build_report"].write_text(json.dumps(dict(BUILD, within_tol=False)))
        raise BlenderRunError({"code": "nonzero_exit", "returncode": 3, "message": "tol"})
    _wire(monkeypatch, build, RB, V_OK)
    code, report = uc.run(a)
    assert code == 1 and report["passed_checks"]["build_within_tol"] is False


def test_main_writes_report_once(model, tmp_path, monkeypatch):
    _wire(monkeypatch, Mock(return_value=BUILD), RB, V_OK)
    assert uc.main([str(model), str(tmp_path / "o.fbx"), "Ground"]) == 0
    rep = json.loads((tmp_path / "o.fbx.agr_ucx.json").read_text(encoding="utf-8"))
    assert rep["exit"] == 0 and rep["steps"]["gap_check"]["pieces"] == 2 and rep["decision"] == "D330"
    assert uc.main([str(model), str(tmp_path / "o.fbx"), "Ground"]) == 4  # second run: report exists


def _real_v010_command(model, tmp_path, monkeypatch, target, gap):
    """Synthetic readback; mock only the Blender build/import process boundaries."""
    import dt_ai.core.blender_runner as br
    import twinqa.scene as sc

    out = tmp_path / "o.fbx"
    pieces = two(gap)
    if target == "Main":
        for piece in pieces:
            piece["name"] = piece["name"].replace("Ground", "Main")
    meshes = [{"name": f"SM_T_{target}"}] + pieces
    for item in meshes:
        item.update(triangles=12, polygon_degrees={"3": 12}, materials=[],
                    rotation_euler_deg=[0, 0, 0], scale=[1, 1, 1], location=[0, 0, 0],
                    uv_channels=1, mirrored_uv_triangles=0, udim_tiles=[1001])
    rb = {"source": str(out), "readback_ok": True, "meshes": meshes, "other_objects": [], "images": []}
    snapshot = json.dumps(rb)
    monkeypatch.setattr(br, "run_blender", Mock(return_value=dict(BUILD)))
    readback = Mock(return_value=rb)
    monkeypatch.setattr(sc, "readback", readback)

    code = uc.main([str(model), str(out), target])
    report = json.loads((tmp_path / "o.fbx.agr_ucx.json").read_text(encoding="utf-8"))
    readback.assert_called_once_with(out, None, **({"observe_passages": True} if target == "Main" else {}))
    assert json.dumps(rb) == snapshot
    assert model.read_bytes() == b"synthetic model"
    assert report["exit"] == code
    return code, report


@pytest.mark.parametrize("target", ["Main", "Ground"])
def test_command_real_v010_reports_intersecting_pair(model, tmp_path, monkeypatch, target):
    code, report = _real_v010_command(model, tmp_path, monkeypatch, target, gap=-0.05)
    findings = report["steps"]["V010"]
    intersections = [f for f in findings if f["name"] == "UCX intersections"]
    assert len(intersections) == 1, findings
    intersections = intersections[0]
    assert intersections["status"] == "fail"
    assert "1 overlapping pair(s)" in intersections["observed"]
    for index in (1, 2):
        assert f"UCX_SM_T_{target}_{index:03d}" in intersections["observed"]
    assert "no two UCX pieces intersect" in intersections["expected"]
    assert report["passed_checks"]["V010_no_fail"] is False
    assert code == 1


@pytest.mark.parametrize("target", ["Main", "Ground"])
def test_command_real_v010_compliant_pair_has_no_failure(model, tmp_path, monkeypatch, target):
    from twinqa.profiles import load_profiles

    low_cm, high_cm = load_profiles().profile("vpm")["collision"]["recommended_gap_cm"]
    gap = (low_cm + high_cm) / 2 / 100  # profile cm -> readback metres, strictly inside the band
    code, report = _real_v010_command(model, tmp_path, monkeypatch, target, gap)
    findings = report["steps"]["V010"]
    statuses = {f["name"]: f["status"] for f in findings}
    assert statuses["UCX intersections"] == "pass"
    assert statuses["UCX intersections coverage"] == "pass"
    assert statuses["UCX piece gap (advisory)"] == "pass"
    assert not any(f["status"] == "fail" for f in findings)
    assert report["passed_checks"] == {"build_within_tol": True, "gap": True, "V010_no_fail": True}
    assert code == 0


def test_explicit_gap_overrides_build_gap(model, tmp_path, monkeypatch):
    _wire(monkeypatch, Mock(return_value=BUILD), RB, V_OK)
    code, report = uc.run(_args(model, tmp_path, gap=0.006))
    assert code == 1 and report["steps"]["gap_check"]["gap_m"] == 0.006


def test_driver_and_cores_are_the_owners():
    assert uc.DRIVER == ROOT / "tools/blender/ucx_build.py" and uc.DRIVER.is_file()
    assert uc.UCX10 == ROOT / "adapters/max/agr_tools/ucx10_core.py" and uc.UCX10.is_file()
    src = uc.DRIVER.read_text(encoding="utf-8")
    assert "src/dt_ai/geometry/ucx_build.py" in src


# --- #2181: readback BlenderRunError reporting --------------------------------------------------------------------
@pytest.mark.parametrize("target,envelope", [
    ("Main", {"code": "timeout", "message": "Blender timed out after 600 seconds",
              "log": "readback-timeout.log", "returncode": None, "timeout": 600}),
    ("Ground", {"code": "nonzero_exit", "message": "Blender exit 1: FBX import failed",
                "log": "readback-exit1.log", "returncode": 1, "timeout": 600}),
    ("Main", {"code": "invalid_json", "message": "Blender left invalid JSON: readback.json",
              "returncode": 0}),
])
def test_main_readback_blender_error_reports_exit_2_and_preserves_artifacts(target, envelope, model, tmp_path,
                                                                            monkeypatch):
    import dt_ai.core.blender_runner as br
    import twinqa.scene as sc

    out = tmp_path / "o.fbx"
    build_report = tmp_path / "o.fbx.ucx_build.json"
    report_path = tmp_path / "o.fbx.agr_ucx.json"
    receipt = dict(BUILD, model_triangles_excl_ucx=1000, file_ucx_triangles=24)
    err_env = dict(envelope)
    if "log" in err_env:
        err_env["log"] = str(tmp_path / err_env["log"])

    def fake_build(*_a, **_k):
        out.write_bytes(b"synthetic built fbx")
        build_report.write_text(json.dumps(receipt), encoding="utf-8")
        return dict(receipt)

    gap_mock = Mock()
    v010_mock = Mock()
    monkeypatch.setattr(br, "run_blender", fake_build)
    monkeypatch.setattr(sc, "readback", Mock(side_effect=BlenderRunError(err_env)))
    monkeypatch.setattr(uc, "gap_check", gap_mock)
    monkeypatch.setattr(uc, "_v010", v010_mock)

    code = uc.main([str(model), str(out), target])
    assert code == 2
    assert model.read_bytes() == b"synthetic model"
    assert out.read_bytes() == b"synthetic built fbx"
    assert json.loads(build_report.read_text(encoding="utf-8")) == receipt
    assert report_path.is_file()

    rep = json.loads(report_path.read_text(encoding="utf-8"))
    assert rep["exit"] == 2
    assert rep["steps"]["build"]["ok"] is True
    assert rep["steps"]["build"]["pieces"] == 2
    assert rep["steps"]["build"]["report"] == str(build_report)
    assert rep["budget_D012"]["within_D012"] is True

    rb_step = rep["steps"]["readback"]
    assert rb_step["ok"] is False
    assert rb_step["code"] == err_env["code"]
    assert rb_step["error"] == err_env["message"]
    assert rb_step["exit"] == err_env.get("returncode")
    if "timeout" in err_env:
        assert rb_step["timeout"] == err_env["timeout"]
    if "log" in err_env:
        assert rb_step["log"] == err_env["log"]
    else:
        assert "log" not in rb_step

    assert "gap_check" not in rep["steps"]
    assert "V010" not in rep["steps"]
    assert "passages" not in rep["steps"]
    assert "passed_checks" not in rep
    gap_mock.assert_not_called()
    v010_mock.assert_not_called()


def test_main_readback_via_scene_readback_records_log_reference(model, tmp_path, monkeypatch):
    import dt_ai.core.blender_runner as br
    import twinqa.scene as sc

    log_dir = tmp_path / "rb_logs"
    monkeypatch.setenv("TWINQA_LOG_DIR", str(log_dir))
    out = tmp_path / "o.fbx"
    build_report = tmp_path / "o.fbx.ucx_build.json"
    report_path = tmp_path / "o.fbx.agr_ucx.json"

    def fake_build(*_a, **_k):
        out.write_bytes(b"synthetic built fbx")
        build_report.write_text(json.dumps(BUILD), encoding="utf-8")
        return dict(BUILD)

    def fake_readback_blender(*_a, **kwargs):
        raise BlenderRunError({
            "code": "timeout",
            "message": "Blender timed out after 600 seconds",
            "log": str(kwargs["log_path"]),
            "returncode": None,
            "timeout": kwargs["timeout"],
        })

    monkeypatch.setattr(br, "run_blender", fake_build)
    monkeypatch.setattr(sc, "run_blender", fake_readback_blender)

    code = uc.main([str(model), str(out), "Main"])
    assert code == 2
    assert out.read_bytes() == b"synthetic built fbx"
    assert build_report.is_file()
    rep = json.loads(report_path.read_text(encoding="utf-8"))
    assert rep["exit"] == 2
    assert rep["steps"]["build"]["ok"] is True
    assert rep["steps"]["readback"]["ok"] is False
    assert rep["steps"]["readback"]["code"] == "timeout"
    assert rep["steps"]["readback"]["timeout"] == 600
    assert Path(rep["steps"]["readback"]["log"]).parent == log_dir
    assert "gap_check" not in rep["steps"]
    assert "V010" not in rep["steps"]
    assert "passed_checks" not in rep


def test_main_readback_negative_result_and_positive_control(model, tmp_path, monkeypatch):
    import dt_ai.core.blender_runner as br
    import twinqa.scene as sc

    # Negative-result readback control (readback_ok=False)
    out_neg = tmp_path / "neg.fbx"
    build_neg = tmp_path / "neg.fbx.ucx_build.json"
    rep_neg_path = tmp_path / "neg.fbx.agr_ucx.json"

    def fake_build_neg(*_a, **_k):
        out_neg.write_bytes(b"neg fbx")
        build_neg.write_text(json.dumps(BUILD), encoding="utf-8")
        return dict(BUILD)

    monkeypatch.setattr(br, "run_blender", fake_build_neg)
    monkeypatch.setattr(sc, "readback", Mock(return_value={"readback_ok": False, "error": "import failed"}))
    monkeypatch.setattr(uc, "_v010", Mock(return_value=V_OK))

    assert uc.main([str(model), str(out_neg), "Ground"]) == 2
    assert out_neg.read_bytes() == b"neg fbx"
    assert build_neg.is_file()
    rep_neg = json.loads(rep_neg_path.read_text(encoding="utf-8"))
    assert rep_neg["exit"] == 2
    assert rep_neg["steps"]["build"]["ok"] is True
    assert rep_neg["steps"]["readback"] == {"ok": False, "error": "import failed"}
    assert "gap_check" not in rep_neg["steps"]
    assert "V010" not in rep_neg["steps"]
    assert "passed_checks" not in rep_neg

    # Positive control
    out_ok = tmp_path / "ok.fbx"
    rep_ok_path = tmp_path / "ok.fbx.agr_ucx.json"
    monkeypatch.setattr(br, "run_blender", Mock(return_value=dict(BUILD)))
    monkeypatch.setattr(sc, "readback", Mock(return_value=RB))
    assert uc.main([str(model), str(out_ok), "Ground"]) == 0
    rep_ok = json.loads(rep_ok_path.read_text(encoding="utf-8"))
    assert rep_ok["exit"] == 0
    assert rep_ok["steps"]["readback"]["ok"] is True
    assert rep_ok["passed_checks"] == {"build_within_tol": True, "gap": True, "V010_no_fail": True}
