"""#2380: `agr export-readback` and MCP `agr_oks_export_readback` share one core over the existing readback stage."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from agr_mcp import tools
from dt_ai.cli import agr
from dt_ai.cli import export_readback as stage
from twinqa.report import Finding

SCOPE = {"job_id": "TEST-OKS", "run_id": "run-001", "object_id": "OBJ1", "selection": "Main", "version": "v001"}
BOUNDS = [[0.0, 0.0, 0.0], [3.0, 2.0, 3.0]]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, data) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _finding(status="pass", name="check"):
    return Finding(name, status, "observed", "expected", [1], "SM_Test.fbx")


@pytest.fixture
def case(tmp_path, monkeypatch):
    job = tmp_path / "job"
    export = job / "export"
    export.mkdir(parents=True)
    (job / "job.yaml").write_text("schema_version: 1.0.0\njob_id: TEST-OKS\nrun_id: run-001\n", encoding="utf-8")
    delivery = export / "SM_Test.fbx"
    delivery.write_bytes(b"delivery fbx bytes")
    work = export / "SM_Test_work.fbx"
    work.write_bytes(b"work fbx bytes, not triangulated")
    digest = _sha(delivery)
    meta = {"address": "Test", "h_otn_model_max_z_m": 3.0, "thumbnail": "unknown", "profile": "vpm",
            "exported_files": ["SM_Test.fbx"], "exported_sha256": {"SM_Test.fbx": digest},
            "fbx_records": {"SM_Test.fbx": {"bounds_m": BOUNDS, "fbx_sha256": digest}}}
    _write(export / "export_meta.json", meta)
    udim = {"schema": "agr-vpm-udim-result/1", "status": "pass", "phase": "result", "scope": SCOPE, "errors": [],
            "result": {"export_sha256": digest, "v009": ["pass"]}}
    _write(job / "udim.json", udim)
    request = _write(job / "request.json", {
        "scope": SCOPE, "job": "job.yaml", "export_meta": "export/export_meta.json",
        "delivery_fbx": "export/SM_Test.fbx", "work_fbx": "export/SM_Test_work.fbx", "udim_report": "udim.json"})
    calls = {"readback": [], "xview": [], "judge": []}
    state = {"findings": {"V002": [_finding()], "V003": [_finding()], "V004": [_finding()], "V005": [_finding()],
                          "V009": [_finding("not_run", "texel density")],
                          "V008": [_finding(), _finding("not_run", "UV outside UDIM tile")], "V010": [_finding()],
                          "V013": [_finding()]},
             "xview_passed": True, "readback_ok": True, "mutate": None, "render_bounds": [BOUNDS]}

    def readback(path, blender):
        calls["readback"].append((str(path), blender))
        if state["mutate"]:
            state["mutate"](Path(path))
        return {"source": state.get("source") or str(path), "readback_ok": state["readback_ok"],
                "fbx_units": {"unit_scale_factor": 1.0},
                "meshes": [{"name": "SM_Test", "polygons": 12, "triangles": 12, "bounds_m": b}
                           for b in state["render_bounds"]] + [
                           {"name": "UCX_SM_Test_01", "polygons": 12, "triangles": 12, "bounds_m": BOUNDS}],
                "other_objects": []}

    def judge(rb, record):
        calls["judge"].append(record)
        return state["findings"]

    def xview(path, blender):
        calls["xview"].append(str(path))
        row = {"part": "SM_Test", "faces_count": 12, "passed": state["xview_passed"], "overlapping_vertices": 0,
               "overlapping_faces": 0 if state["xview_passed"] else 2, "reasons": []}
        return {"input": {"sha256": _sha(Path(path)), "dropped": []}, "parts": [row],
                "passed": state["xview_passed"], "totals": {"faces": 12}, "thresholds": {"weld_m": 0.001}}

    monkeypatch.setattr(stage, "_find_blender", lambda: "C:/blender/blender.exe")
    monkeypatch.setattr(stage, "_readback", readback)
    monkeypatch.setattr(stage, "_judge", judge)
    monkeypatch.setattr(stage, "_xview", xview)
    files = [job / "job.yaml", delivery, work, export / "export_meta.json", job / "udim.json", request]
    return dict(request=request, job=job, export=export, delivery=delivery, work=work, meta=meta, udim=udim,
                calls=calls, state=state, files=files, digest=digest)


def _snap(case):
    return {str(p): _sha(p) for p in case["files"]}


def _cli(case, capsys):
    code = stage.main([str(case["request"])])
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1
    return code, json.loads(out[0])


def _mcp(case):
    return tools.catalog()["agr_oks_export_readback"].handler({"request": str(case["request"])})


def test_pass_cli_and_mcp_share_one_result(case, capsys):
    before = _snap(case)
    code, result = _cli(case, capsys)
    assert code == 0 and result["status"] == "pass", result
    assert result["schema"] == "agr-export-readback-result/1" and result["scope"] == SCOPE
    assert result["inputs"]["delivery fbx"]["sha256"] == case["digest"]
    assert result["transform"]["export_meta_bounds_m"] == BOUNDS
    assert result["checks"] == {"export_meta": "pass", "udim_report": "pass", "readback": "pass", "xview": "pass"}
    assert [(d["stage"], d["name"]) for d in result["readback"]["deferred"]] == [
        ("V008", "UV outside UDIM tile"), ("V009", "texel density")]
    assert case["calls"]["judge"] == [{"bounds_m": BOUNDS, "fbx_sha256": case["digest"]}]
    mcp = _mcp(case)
    assert mcp == result
    assert _snap(case) == before
    assert agr.main(["export-readback", str(case["request"])]) == 0


def test_mcp_spec_is_listed_and_read_only():
    spec = tools.catalog()["agr_oks_export_readback"]
    assert spec.read_only and not spec.destructive and "agr_oks_export_readback" in tools.LISTED
    assert spec.input["required"] == ["request"]


@pytest.mark.parametrize("fault, needle", [
    ("xview", "xview"),
    ("finding_fail", "V004"),
    ("finding_not_run", "V013"),
    ("finding_missing", "V010"),
    ("deferred_but_failed", "V009"),
    ("unlisted_not_run", "V012"),
    ("readback_not_ok", "readback"),
])
def test_failed_checks_fail(case, capsys, fault, needle):
    state = case["state"]
    if fault == "xview":
        state["xview_passed"] = False
    elif fault == "finding_fail":
        state["findings"]["V004"] = [_finding(), _finding("fail", "applied transforms")]
    elif fault == "finding_not_run":
        state["findings"]["V013"] = [_finding("not_run", "Z bounds vs export_meta")]
    elif fault == "deferred_but_failed":
        state["findings"]["V009"] = [_finding("fail", "texel density")]
    elif fault == "unlisted_not_run":
        state["findings"]["V012"] = [_finding("not_run", "MainGlass object")]
    elif fault == "finding_missing":
        state["findings"]["V010"] = []
    else:
        state["readback_ok"] = False
    code, result = _cli(case, capsys)
    assert code == 1 and result["status"] == "fail", result
    assert any(needle in e for e in result["errors"]), result["errors"]
    assert _mcp(case)["status"] == "fail"


def test_review_finding_is_needs_human(case, capsys):
    case["state"]["findings"]["V005"] = [_finding("review", "color attributes")]
    code, result = _cli(case, capsys)
    assert code == 1 and result["status"] == "needs_human" and not result["errors"]


def test_missing_blender_is_fail_not_pass(case, capsys, monkeypatch):
    monkeypatch.setattr(stage, "_find_blender", lambda: None)
    code, result = _cli(case, capsys)
    assert code == 1 and result["status"] == "fail" and result["dcc"] == "unavailable"
    assert result["checks"]["readback"] == "not_run" and not case["calls"]["readback"]


def _edit_json(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    _write(path, data)


@pytest.mark.parametrize("fault, needle", [
    ("meta_stale", "exported_sha256"),
    ("meta_unbound", "exported_sha256"),
    ("meta_no_records", "fbx_records"),
    ("meta_stale_record", "fbx_records"),
    ("meta_delivery_false", "delivery"),
    ("meta_npm", "profile"),
    ("meta_invalid", "export-meta check"),
    ("meta_nan", "export-meta check"),
    ("meta_work_stale", "work fbx"),
    ("udim_stale", "udim report"),
    ("udim_needs_human", "udim report"),
    ("udim_scope", "udim report"),
    ("udim_v009", "udim report"),
    ("udim_schema", "udim report"),
    ("udim_nan", "udim report"),
    ("job_run", "job"),
    ("work_same_bytes", "work fbx"),
    ("delivery_name", "delivery fbx"),
])
def test_missing_or_stale_evidence_fails_before_dcc(case, capsys, fault, needle):
    export, job, other = case["export"], case["job"], "0" * 64
    meta, udim = export / "export_meta.json", job / "udim.json"
    match fault:
        case "meta_stale":
            _edit_json(meta, lambda d: d["exported_sha256"].update({"SM_Test.fbx": other}))
        case "meta_unbound":
            _edit_json(meta, lambda d: [d.pop("exported_sha256"), d.pop("exported_files"), d.pop("fbx_records")])
        case "meta_no_records":
            _edit_json(meta, lambda d: d.pop("fbx_records"))
        case "meta_stale_record":
            _edit_json(meta, lambda d: d["fbx_records"]["SM_Test.fbx"].update({"fbx_sha256": other}))
        case "meta_delivery_false":
            _edit_json(meta, lambda d: d.update({"delivery": False}))
        case "meta_npm":
            _edit_json(meta, lambda d: d.update({"profile": "npm"}))
        case "meta_nan":
            meta.write_text(meta.read_text(encoding="utf-8").replace("3.0,", "NaN,", 1), encoding="utf-8")
        case "meta_invalid":
            _edit_json(meta, lambda d: d.update({"unexpected": 1}))
        case "meta_work_stale":
            def add_work(d):
                d["exported_files"].append("SM_Test_work.fbx")
                d["exported_sha256"]["SM_Test_work.fbx"] = other
                d["fbx_records"]["SM_Test_work.fbx"] = {"bounds_m": BOUNDS, "fbx_sha256": other}
            _edit_json(meta, add_work)
        case "udim_stale":
            _edit_json(udim, lambda d: d["result"].update({"export_sha256": other}))
        case "udim_needs_human":
            _edit_json(udim, lambda d: d.update({"status": "needs_human"}))
        case "udim_scope":
            _edit_json(udim, lambda d: d["scope"].update({"version": "v000"}))
        case "udim_v009":
            _edit_json(udim, lambda d: d["result"].update({"v009": ["not_run"]}))
        case "udim_schema":
            _edit_json(udim, lambda d: d.update({"schema": "agr-vpm-uv-result/1"}))
        case "udim_nan":
            udim.write_text(udim.read_text(encoding="utf-8").replace('"errors": []', '"errors": [NaN]'),
                            encoding="utf-8")
        case "job_run":
            (job / "job.yaml").write_text("job_id: TEST-OKS\nrun_id: run-000\n", encoding="utf-8")
        case "work_same_bytes":
            case["work"].write_bytes(case["delivery"].read_bytes())
        case "delivery_name":
            renamed = export / "Test.fbx"
            case["delivery"].rename(renamed)
            _edit_json(case["request"], lambda d: d.update({"delivery_fbx": "export/Test.fbx"}))
    before = {p.name: p.read_bytes() for p in export.iterdir()}
    code, result = _cli(case, capsys)
    assert code == 1 and result["status"] == "fail", result
    assert any(needle in e for e in result["errors"]), result["errors"]
    assert not case["calls"]["readback"] and not case["calls"]["xview"]
    assert {p.name: p.read_bytes() for p in export.iterdir()} == before


@pytest.mark.parametrize("fault", ["missing_delivery", "empty_work", "alias", "request_alias"])
def test_missing_or_aliased_inputs_fail(case, capsys, fault):
    if fault == "missing_delivery":
        case["delivery"].unlink()
    elif fault == "empty_work":
        case["work"].write_bytes(b"")
    elif fault == "alias":
        case["work"].unlink()
        os.link(case["delivery"], case["work"])
    else:
        _edit_json(case["request"], lambda d: d.update({"udim_report": "request.json"}))
    code, result = _cli(case, capsys)
    assert code == 1 and result["status"] == "fail" and result["errors"], result
    assert not case["calls"]["readback"]


def test_checker_crash_is_one_json_fail(case, capsys, monkeypatch):
    def crash(rb, record):
        raise AttributeError("unexpected readback shape")
    monkeypatch.setattr(stage, "_judge", crash)
    code, result = _cli(case, capsys)
    assert code == 1 and result["status"] == "fail" and "AttributeError" in result["errors"][-1]


def test_source_changed_during_readback_fails(case, capsys):
    case["state"]["mutate"] = lambda path: path.write_bytes(b"replaced during readback")
    code, result = _cli(case, capsys)
    assert code == 1 and result["status"] == "fail"
    assert any("changed during the run" in e for e in result["errors"]), result["errors"]


@pytest.mark.parametrize("raw", ["{", "[]", json.dumps({"scope": SCOPE}),
                                 json.dumps({"scope": SCOPE, "job": "job.yaml", "export_meta": "m", "delivery_fbx": "d",
                                             "work_fbx": "w", "udim_report": "u", "extra": "x"})])
def test_invalid_request_exits_2(tmp_path, capsys, raw):
    path = tmp_path / "request.json"
    path.write_text(raw, encoding="utf-8")
    code = stage.main([str(path)])
    result = json.loads(capsys.readouterr().out)
    assert code == 2 and result["status"] == "fail" and result["errors"]


SYNTH_DELIVERY = r"""
import bpy, sys
out = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
mats = {"SM_Test_Main": bpy.data.materials.new("M_Test_Main_1"),
        "SM_Test_MainGlass": bpy.data.materials.new("M_Test_MainGlass_1")}
for name, loc, size in (("SM_Test_Main", (0, 0, 1.5), (3, 2, 3)), ("SM_Test_MainGlass", (5.5, 3.05, 4.5), (1, 0.1, 1)),
                        ("UCX_SM_Test_Main_001", (0, 0, 1.5), (3, 2, 3))):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    ob = bpy.context.active_object
    ob.scale = size
    ob.name = ob.data.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if not name.startswith("UCX"):
        ob.data.materials.append(mats[name])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(island_margin=0.02)
        bpy.ops.object.mode_set(mode="OBJECT")
    ob.modifiers.new("t", "TRIANGULATE")
    bpy.ops.object.modifier_apply(modifier="t")
bpy.ops.export_scene.fbx(filepath=out, use_selection=False, apply_unit_scale=True,
                         apply_scale_options="FBX_SCALE_UNITS", bake_space_transform=False)
"""
REAL_BOUNDS = [[-1.5, -1.0, 0.0], [6.0, 3.1, 5.0]]


def real_case(root: Path, top: float = 5.0, bounds=None) -> Path:
    """Synthetic SM_Test delivery exported by a real Blender plus its bound evidence; returns the request path."""
    from dt_ai.core.blender_runner import blender_executable

    blender = Path(blender_executable())
    if not blender.is_file():
        pytest.skip("Blender required for the real export readback")
    export = root / "export"
    export.mkdir(parents=True)
    script = root / "make_delivery.py"
    script.write_text(SYNTH_DELIVERY, encoding="utf-8")
    delivery = export / "SM_Test.fbx"
    subprocess.run([str(blender), "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
                    "--python", str(script), "--", str(delivery)], check=True, capture_output=True, timeout=120)
    (export / "SM_Test_work.fbx").write_bytes(b"synthetic non-triangulated work FBX stand-in")
    (root / "job.yaml").write_text("job_id: TEST-OKS\nrun_id: run-001\n", encoding="utf-8")
    digest = _sha(delivery)
    bounds = bounds or [REAL_BOUNDS[0], REAL_BOUNDS[1][:2] + [top]]
    _write(export / "export_meta.json", {
        "address": "Test", "h_otn_model_max_z_m": top, "thumbnail": "unknown", "profile": "vpm",
        "exported_files": ["SM_Test.fbx"], "exported_sha256": {"SM_Test.fbx": digest},
        "fbx_records": {"SM_Test.fbx": {"bounds_m": bounds, "fbx_sha256": digest}}})
    _write(root / "udim.json", {"schema": "agr-vpm-udim-result/1", "status": "pass", "scope": SCOPE, "errors": [],
                                "result": {"export_sha256": digest, "v009": ["pass"]}})
    return _write(root / "request.json", {
        "scope": SCOPE, "job": "job.yaml", "export_meta": "export/export_meta.json",
        "delivery_fbx": "export/SM_Test.fbx", "work_fbx": "export/SM_Test_work.fbx", "udim_report": "udim.json"})


@pytest.mark.parametrize("top, code", [(5.0, 0), (5.5, 1), (5.001, 1)])  # 1 mm is exclusive (at threshold fails)
def test_real_blender_readback_fresh_process(tmp_path, top, code):
    """No mocks: fresh `agr` process, real fbx_readback.py, scene checks (V013 vs export_meta) and xView."""
    import sysconfig

    request = real_case(tmp_path, top)
    files = sorted(p for p in tmp_path.rglob("*") if p.is_file())
    before = {p: _sha(p) for p in files}
    exe = Path(sysconfig.get_path("scripts")) / ("agr.exe" if os.name == "nt" else "agr")
    run = subprocess.run([str(exe), "export-readback", str(request)], capture_output=True, text=True, cwd=tmp_path,
                         env={**os.environ, "PYTHONUTF8": "1"}, timeout=600)
    assert run.returncode == code, run.stdout[-3000:] + run.stderr[-3000:]
    lines = run.stdout.strip().splitlines()
    assert len(lines) == 1
    result = json.loads(lines[0])
    assert result["dcc"] == "blender" and result["checks"]["xview"] == "pass"
    if code == 0:
        assert result["status"] == "pass" and not result["errors"]
        assert {d["stage"] for d in result["readback"]["deferred"]} == {"V008", "V009", "V010", "V013"}
        assert result["transform"]["fbx_units"]["unit_scale_factor"] == 100.0
    else:
        assert result["status"] == "fail" and any("V013 Z bounds vs export_meta: fail" in e for e in result["errors"])
    assert sorted(p for p in tmp_path.rglob("*") if p.is_file()) == files
    assert {p: _sha(p) for p in files} == before


@pytest.mark.parametrize("bounds, axis", [
    (REAL_BOUNDS, None),  # unchanged record: the pass control
    ([[98.5, 99.0, 0.0], [106.0, 103.1, 5.0]], "x"),  # XY shifted +100 m
    ([[-6.0, -1.0, 0.0], [1.5, 3.1, 5.0]], "x"),  # mirrored in X
    ([[-1.5, -1.0, 0.0], [6.001, 3.1, 5.0]], "x"),  # X max +0.001 m: exactly at the exclusive threshold
    ([[-1.5, -1.001, 0.0], [6.0, 3.1, 5.0]], "y"),  # Y min -0.001 m: exactly at the exclusive threshold
], ids=["unchanged", "xy+100m", "x-mirror", "x+1mm", "y-1mm"])
def test_real_blender_transform_all_six_coordinates(tmp_path, bounds, axis):
    """#2409 round 1 P1-1: the applied transform is bound on all 6 coordinates, not only Z (fresh process)."""
    import sysconfig

    request = real_case(tmp_path, bounds=bounds)
    exe = Path(sysconfig.get_path("scripts")) / ("agr.exe" if os.name == "nt" else "agr")
    run = subprocess.run([str(exe), "export-readback", str(request)], capture_output=True, text=True, cwd=tmp_path,
                         env={**os.environ, "PYTHONUTF8": "1"}, timeout=600)
    result = json.loads(run.stdout.strip().splitlines()[-1])
    if axis is None:
        assert run.returncode == 0 and result["status"] == "pass" and not result["errors"], result["errors"]
        assert result["checks"]["readback"] == "pass"
    else:
        assert run.returncode == 1 and result["status"] == "fail", run.stdout[-2000:]
        assert result["checks"]["readback"] == "fail"
        assert any(f"transform {axis}" in e for e in result["errors"]), result["errors"]


@pytest.mark.parametrize("render", [
    [],  # only UCX meshes: no render bound was read back
    [[[0.0, 0.0, 0.0], [3.0, 2.0, float("nan")]]],
    [[[0.0, 0.0, 0.0], [3.0, float("inf"), 3.0]]],
    [[[0.0, 0.0], [3.0, 2.0, 3.0]]],
    [None],
], ids=["missing", "nan", "inf", "short", "none"])
def test_missing_or_nonfinite_readback_bounds_fail(case, capsys, render):
    case["state"]["render_bounds"] = render
    code, result = _cli(case, capsys)
    assert code == 1 and result["status"] == "fail" and result["checks"]["readback"] == "fail"
    assert any("bounds" in e for e in result["errors"]), result["errors"]


@pytest.mark.parametrize("axis, delta", [("x", 0.0009), ("y", -0.0009), ("z", 0.0009), ("x", 0.001), ("z", -0.002)])
def test_mocked_transform_tolerance_is_exclusive(case, capsys, axis, delta):
    i = "xyz".index(axis)
    moved = [list(BOUNDS[0]), list(BOUNDS[1])]
    moved[1][i] += delta
    case["state"]["render_bounds"] = [moved]
    code, result = _cli(case, capsys)
    if abs(delta) < 0.001:
        assert code == 0 and result["checks"]["readback"] == "pass", result["errors"]
    else:
        assert code == 1 and result["checks"]["readback"] == "fail"
        assert any(f"transform {axis} max" in e for e in result["errors"]), result["errors"]


def test_source_mismatch_marks_readback_fail(case, capsys):
    case["state"]["source"] = str(case["work"])
    code, result = _cli(case, capsys)
    assert code == 1 and result["checks"]["readback"] == "fail"


def test_fresh_process_cli(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    env = {**os.environ, "PYTHONUTF8": "1"}
    run = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "export-readback", str(bad)], capture_output=True,
                         text=True, env=env, timeout=120)
    assert run.returncode == 2 and json.loads(run.stdout)["status"] == "fail"
    assert "export-readback" in subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "--help"], capture_output=True,
                                               text=True, env=env, timeout=120).stdout


def test_pinned_job_yaml_keeps_strict_keys_and_finite_values():
    from dt_ai.procedure import read_evidence_yaml

    assert read_evidence_yaml(b"job_id: scope") == {"job_id": "scope"}
    for data in (b"a: 1\na: 2", b"1: foo", b"a: .inf", b"a: .nan"):
        with pytest.raises(ValueError):
            read_evidence_yaml(data)
