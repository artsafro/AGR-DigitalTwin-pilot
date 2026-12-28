"""new-case: OKS VPM UDIM stage witnesses for CLI and MCP over a fake pinned Max (#2378)."""
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from agr_mcp import tools, udim
from agr_mcp.max_pipe import MaxError
from dt_ai.cli import agr
from dt_ai.intake import vpm_udim_stage as stage
from twinqa.report import Finding, Stage, ValidationReport

ROOT = Path(__file__).resolve().parents[1]
SCOPE = dict(job_id="isolated", run_id="run-2", object_id="fixture", selection="floor-A", version="v002")
SCHED_SHA = "a" * 64


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def put(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def schedule(**over):
    out = dict(schema="agr-texture-schedule-result/1", status="pass", uv_allowed=True, scope=SCOPE,
               schedule_sha256=SCHED_SHA, approval_ref="approval-1",
               rows=[dict(working_id=21, disposition="scheduled", tile=dict(repeat_mm=1200))])
    out.update(over)
    return out


def options():
    return stage._vpm_core().options(dict(address="Fixture", projected_ids=[], glass_ids=[31],
                                          period_by_id={"21": 1.2}))


def preview_report(**plan_over):
    plan = dict(mode="preview", contract="0.5.0", hash="h" * 16, state_hash="s" * 16, skipped=[], ambiguous=[],
                options=options(), done=[
                    dict(part="body", object="shell", udim_table={"21": 1001}, tiles=[1001], faces_in=2,
                         kept_uv_faces=2, projected_faces=0),
                    dict(part="glass", object="shell_glass", udim_table={"31": 1001}, tiles=[1001], faces_in=1,
                         kept_uv_faces=1, projected_faces=0)])
    plan.update(plan_over)
    return dict(schema=1, tool="vpm.build", status="pass", objects=[dict(key=7, name="shell", findings=[])],
                plan=plan)


def v009(target, status="pass", stage_id="V009"):
    statuses = [] if status is None else status.split("+")
    findings = [Finding("V009 texel", s, "800 px/m", "512..1706 px/m", [31]) for s in statuses]
    return ValidationReport("vpm", str(target), sha(target), "0" * 64, False,
                            [Stage(stage_id, "texel density", "blocking", [31], findings)],
                            standards_sha256="c" * 64).to_dict()


@pytest.fixture
def case(tmp_path, monkeypatch):
    """Accepted #2377 UV master + approved schedule (fake verifier) + a saved Max copy; paths relative."""
    ev = tmp_path / "evidence"
    ev.mkdir()
    (ev / "sched.json").write_text("{}", encoding="utf-8")
    (ev / "approval.json").write_text('{"ok": 1}', encoding="utf-8")
    master = ev / "uv_master.blend"
    master.write_bytes(b"BLENDER-master")
    put(ev / "uv_report.json", dict(schema="agr-vpm-uv-result/1", status="pass", scope=SCOPE,
                                    schedule=dict(schedule_sha256=SCHED_SHA, approval_ref="approval-1"),
                                    master=dict(path=str(master), sha256=sha(master)), working_ids=[21],
                                    faces=[dict(face_id="f1", object="shell", index=0, working_id=21,
                                                scale_ratio=1.0)],
                                    udim_assigned=False, next_stage="vpm-udim"))
    scene = tmp_path / "work.max"
    scene.write_bytes(b"MAX-scene")
    state = dict(schedule=schedule(), report=preview_report(), doc=str(scene), calls=[], hook=None)

    def verify(req, app):
        assert Path(req).is_file() and Path(app).is_file()
        return copy.deepcopy(state["schedule"])
    monkeypatch.setattr(stage, "run_texture_schedule", verify)

    def transport(code, timeout):
        sent = [json.loads(bytes.fromhex(h)) for h in re.findall(r'"([0-9a-f]{16,})"', code)
                if bytes.fromhex(h).startswith(b"{")]
        state["calls"].append(sent[0])
        if state["hook"]:
            state["hook"]()
        if isinstance(state["report"], Exception):
            raise state["report"]
        return json.dumps(dict(ok=True, result=state["report"], doc=state["doc"], runtime_version="1.1.0"))
    state["transport"] = transport
    real = udim.max_preview
    monkeypatch.setattr(udim, "max_preview",
                        lambda s, h, o, **k: real(s, h, o, transport=k.get("transport") or state["transport"]))
    request = dict(scope=SCOPE, schedule=dict(request="evidence/sched.json", approval="evidence/approval.json"),
                   uv_report="evidence/uv_report.json", max=dict(scene="work.max", handles=[7]), address="Fixture",
                   glass_ids=[31])
    state.update(tmp=tmp_path, master=master, scene=scene, request=request)
    return state


def write_request(case, **over):
    data = dict(copy.deepcopy(case["request"]), **over)
    path = case["tmp"] / "request.json"
    put(path, data)
    return path


PNG = b"\x89PNG\r\n\x1a\n" + b"fixture"
PARTS = ["SM_Fixture_Main", "SM_Fixture_MainGlass"]


def map_names(mesh="SM_Fixture_Main", udims=(1001,)):
    vm = stage._agr_core("vpmmaps_core")
    return [vm.map_name(mesh, kind, u) for u in udims for kind in vm.KINDS]


def derivation(case, parts=PARTS, master=None, master_sha=None):
    """Export-time record (build_manifest): FBX from the saved .max, SM parts depending on the UV master."""
    bm = stage._agr_core("build_manifest")
    master = master or case["master"]
    dep = [dict(role="oks", master=str(master), master_sha256=master_sha or sha(master), parts=list(parts))]
    rec = bm.derivation_record([case["tmp"] / "out/export.fbx"], case["scene"], "unknown", role="oks",
                               dependencies=dep if parts else None)
    put(case["tmp"] / "out/export.fbx.derivation.json", rec)


def with_result(case, table_over=None, v009_status="pass", stage_id="V009", maps=None, deriv=True):
    tmp = case["tmp"]
    table = dict(schema=1, tool="vpm.build", issue="#1024", scene=str(case["scene"]), core="vpm_core 1.0",
                 options=dict(options(), library_path="C:/lib/library.json"), meshes=[
                     dict(source="shell", object="shell", part="body", udim_table={"21": 1001}, copy="shell_VPM_001"),
                     dict(source="shell", object="shell_glass", part="glass", udim_table={"31": 1001},
                          copy="shell_glass_VPM_001")])
    table.update(table_over or {})
    (tmp / "out/maps").mkdir(parents=True, exist_ok=True)
    put(tmp / "out/vpm_table.json", table)
    for name in map_names() if maps is None else maps:
        (tmp / "out/maps" / name).write_bytes(PNG)
    (tmp / "out/export.fbx").write_bytes(b"FBX-export")
    put(tmp / "out/v009.json", v009(tmp / "out/export.fbx", v009_status, stage_id))
    if deriv:
        derivation(case)
    return write_request(case, result=dict(table="out/vpm_table.json", export="out/export.fbx",
                                           v009="out/v009.json", derivation="out/export.fbx.derivation.json"))


def cli(path, capsys):
    code = agr.main(["vpm-udim", str(path)])
    return code, json.loads(capsys.readouterr().out)


def mcp(case, path):
    return tools.catalog(max_transport=case["transport"])["agr_oks_vpm_udim"].handler({"request": str(path)})


def inputs(case):
    return {p: sha(p) for p in case["tmp"].rglob("*") if p.is_file()}


# ---- phase preview -----------------------------------------------------------------------------------------------
def test_stage_without_adapter_cannot_contact_max(case):
    out = stage.run_vpm_udim(str(write_request(case)), preview=None)
    assert out["status"] == "fail" and out["dcc"] == "unavailable"
    assert case["calls"] == []


def test_preview_cli_and_mcp_answer_needs_human_with_the_same_core(case, capsys):
    path = write_request(case)
    before = inputs(case)
    code, out = cli(path, capsys)
    assert code == 1 and out["status"] == "needs_human" and out["dcc"] == "max-live" and not out["errors"]
    assert out["preview"]["plan_hash"] == "h" * 16 and len(out["preview"]["preview_id"]) == 64
    assert out["options"]["projected_ids"] == [] and "button" in out["next_actions"][0]
    via_mcp = mcp(case, path)
    assert via_mcp == out  # one core: same JSON, same preview id
    assert len(case["calls"]) == 2 and all(c["op"] == "vpm.build" and c["handles"] == [7] and c["scene"] ==
                                           str(case["scene"]) and c["options"]["projected_ids"] == []
                                           for c in case["calls"])
    assert inputs(case) == before  # writes nothing, inputs untouched
    spec = tools.catalog()["agr_oks_vpm_udim"]
    assert spec.read_only and not spec.destructive and "agr_oks_vpm_udim" in tools.LISTED


@pytest.mark.parametrize("error", [MaxError("no Max target pinned: set AGR_MCP_MAX_PID"),
                                   MaxError("timeout: Max may still be running the call; do not resend")])
def test_unavailable_max_is_fail_not_a_material_result(case, capsys, error):
    case["report"] = error
    path = write_request(case)
    code, out = cli(path, capsys)
    assert code == 1 and out["status"] == "fail" and out["dcc"] == "unavailable" and out["preview"] is None
    assert "no result" in out["errors"][0]
    assert mcp(case, path)["dcc"] == "unavailable"


def test_max_refusal_is_fail(case, capsys):
    case["transport"] = lambda code, timeout: json.dumps(dict(ok=False, error="scene_mismatch: other document"))
    path = write_request(case)
    out = mcp(case, path)
    assert out["status"] == "fail" and out["dcc"] == "max-live" and "scene_mismatch" in out["errors"][0]


def _body(**over):
    return dict(dict(part="body", object="shell", udim_table={"21": 1001}, tiles=[1001], faces_in=2,
                     kept_uv_faces=2, projected_faces=0), **over)


GLASS = dict(part="glass", object="shell_glass", udim_table={"31": 1001}, tiles=[1001], faces_in=1, kept_uv_faces=1,
             projected_faces=0)


@pytest.mark.parametrize(("mutate", "needle"), [
    (lambda r: r["plan"].update(done=[_body(projected_faces=2, kept_uv_faces=0), GLASS]), "re-projects UV"),
    (lambda r: r["plan"].update(done=[_body()]), "MainGlass id 31 is in no glass part"),
    (lambda r: r["plan"].update(done=[_body(), dict(GLASS, udim_table={"31": 1002})]), "MainGlass must hold"),
    (lambda r: r["plan"].update(done=[_body(udim_table={"21": 1001, "22": 1003}), GLASS]), "without gaps"),
    (lambda r: r["plan"].update(done=[_body(udim_table={"21": 1001, "22": 1001}), GLASS]), "without gaps"),
    (lambda r: r["plan"].update(done=[_body(udim_table={"22": 1001}), GLASS]), "working ID 21 is in no body"),
    (lambda r: r["plan"].update(done=[_body(udim_table={"21": 1001, "31": 1002}), GLASS]), "left on the body"),
    (lambda r: r.update(objects=[]), "measured handles [] != requested [7]"),
    (lambda r: r["plan"].update(skipped=[dict(item="maps D+ERM+N", reason="no library")]), "skipped maps"),
    (lambda r: r["plan"]["options"].update(projected_ids="all"), "other vpm.build options"),
    (lambda r: r.update(status="fail", objects=[dict(key=7, name="shell", findings=[dict(code="seam")])]),
     "status fail"),
    (lambda r: r["plan"].pop("hash"), "not a hashed preview"),
    (lambda r: r.update(tool="vpm.other"), "no vpm.build report"),
])
def test_preview_defects_fail_closed(case, capsys, mutate, needle):
    mutate(case["report"])
    code, out = cli(write_request(case), capsys)
    assert code == 1 and out["status"] == "fail", out
    assert any(needle in e for e in out["errors"]), out["errors"]


def test_preview_of_another_document_fails(case, capsys):
    case["doc"] = str(case["tmp"] / "other.max")
    code, out = cli(write_request(case), capsys)
    assert code == 1 and any("not" in e and "work.max" in e for e in out["errors"])


def test_scene_changed_during_preview_fails(case, capsys):
    case["hook"] = lambda: case["scene"].write_bytes(b"MAX-scene-edited")
    code, out = cli(write_request(case), capsys)
    assert code == 1 and any("max scene: input changed during the run" in e for e in out["errors"])


# ---- stale / missing evidence ------------------------------------------------------------------------------------
def _uv(case, **over):
    path = case["tmp"] / "evidence/uv_report.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data.update(over)
    put(path, data)


@pytest.mark.parametrize(("setup", "needle"), [
    (lambda c: c["master"].write_bytes(b"BLENDER-other"), "not the accepted #2377 master"),
    (lambda c: _uv(c, schedule=dict(schedule_sha256="b" * 64, approval_ref="approval-1")), "stale"),
    (lambda c: _uv(c, status="fail"), "not a passing #2377"),
    (lambda c: _uv(c, udim_assigned=True), "not a passing #2377"),
    (lambda c: _uv(c, working_ids=[]), "not a passing #2377"),
    (lambda c: _uv(c, scope=dict(SCOPE, version="v001")), "other scope"),
    (lambda c: c["schedule"].update(status="needs_human"), "no approved texture schedule"),
    (lambda c: c["schedule"].update(uv_allowed=False), "no approved texture schedule"),
    (lambda c: c["schedule"]["rows"][0]["tile"].update(repeat_mm=0), "repeat_mm"),
    (lambda c: c["schedule"]["rows"][0]["tile"].update(repeat_mm=float("inf")), "repeat_mm"),
    (lambda c: c["schedule"]["rows"][0]["tile"].update(repeat_mm=float("nan")), "repeat_mm"),
    (lambda c: c["schedule"]["rows"][0].update(disposition="unresolved"), "repeat_mm"),
    (lambda c: c["schedule"].update(rows=[]), "working ID 21"),
    (lambda c: (c["tmp"] / "evidence/uv_report.json").unlink(), "uv report"),
    (lambda c: c["master"].unlink(), "uv master"),
])
def test_missing_or_stale_inputs_fail_before_max(case, capsys, setup, needle):
    setup(case)
    code, out = cli(write_request(case), capsys)
    assert code == 1 and out["status"] == "fail" and any(needle in e for e in out["errors"]), out["errors"]
    assert case["calls"] == []  # Max not asked


@pytest.mark.parametrize(("over", "code"), [
    (dict(glass_ids=[31, 31]), 1), (dict(glass_ids=[21]), 1), (dict(address="bad address"), 1),
    (dict(max=dict(scene="work.max", handles=[7, 7])), 1),
    (dict(max=dict(scene="work.max", handles=[])), 2), (dict(max=dict(scene="work.max", handles=[0])), 2),
    (dict(max=dict(scene="work.blend", handles=[7])), 1), (dict(glass_ids=[1001]), 2), (dict(extra=1), 2),
    (dict(max=dict(scene="work.max", handles=[7], scope="selection")), 2), (dict(glass_ids=[True]), 2),
])
def test_invalid_scope_fails_closed(case, capsys, over, code):
    (case["tmp"] / "work.blend").write_bytes(b"blend")
    got, out = cli(write_request(case, **over), capsys)
    assert got == code and out["status"] == "fail" and out["errors"]
    assert case["calls"] == []


def test_nan_request_and_missing_request_are_invalid(case, capsys):
    path = case["tmp"] / "request.json"
    path.write_text(json.dumps(case["request"])[:-1] + ', "x": NaN}', encoding="utf-8")
    assert cli(path, capsys)[0] == 2
    assert cli(case["tmp"] / "missing.json", capsys)[0] == 2


# ---- phase result ------------------------------------------------------------------------------------------------
def test_fresh_result_passes_through_cli_and_mcp(case, capsys):
    path = with_result(case)
    before = inputs(case)
    code, out = cli(path, capsys)
    assert code == 0 and out["status"] == "pass" and out["phase"] == "result" and not out["errors"], out
    assert out["result"]["v009"] == ["pass"] and out["result"]["meshes"] == 2
    assert mcp(case, path) == out
    assert case["calls"] == [] and inputs(case) == before


@pytest.mark.parametrize(("kwargs", "needle"), [
    (dict(v009_status="not_run"), "V009 is not measured pass"),
    (dict(v009_status="review"), "V009 is not measured pass"),
    (dict(v009_status=None), "V009 is not measured pass"),
    (dict(v009_status="pass+not_run"), "V009 is not measured pass"),  # one measured tile + one unmeasured
    (dict(v009_status="pass+fail"), "V009 is not measured pass"),
    (dict(stage_id="V008"), "V009 is not measured pass"),
    (dict(table_over=dict(options=dict(options(), projected_ids="all"))), "other options"),
    (dict(table_over=dict(scene="C:/elsewhere/other.max")), "not the requested Max copy"),
    (dict(table_over=dict(tool="npm.build")), "not a vpm.build"),
    (dict(table_over=dict(meshes=[])), "no meshes"),
    (dict(table_over=dict(meshes=[dict(object="shell", part="body", udim_table={"21": 1001}, copy=None),
                                  dict(object="g", part="glass", udim_table={"31": 1001}, copy="g")])),
     "not applied"),
    (dict(table_over=dict(meshes=[dict(object="shell", part="body", udim_table={"21": 1002}, copy="c"),
                                  dict(object="g", part="glass", udim_table={"31": 1001}, copy="g")])),
     "without gaps"),
    (dict(table_over=dict(meshes=[dict(object="shell", part="body", udim_table={"21": 1001}, copy="c")])),
     "MainGlass id 31"),
    (dict(table_over=dict(meshes=[dict(object="shell", part="body", udim_table={"21": 1001}, copy="c"),
                                  dict(object="g", part="glass", udim_table={"31": 1002}, copy="g")])),
     "MainGlass must hold"),
    (dict(table_over=dict(meshes=[dict(object="g", part="glass", udim_table={"31": 1001}, copy="g")])),
     "working ID 21"),
])
def test_result_defects_fail(case, capsys, kwargs, needle):
    code, out = cli(with_result(case, **kwargs), capsys)
    assert code == 1 and out["status"] == "fail" and any(needle in e for e in out["errors"]), out["errors"]


def test_stale_result_evidence_fails(case, capsys):
    path = with_result(case)
    (case["tmp"] / "out/export.fbx").write_bytes(b"FBX-export-v2")  # V009 and derivation measured the old bytes
    code, out = cli(path, capsys)
    assert code == 1 and any("v009 report" in e and "stale" in e for e in out["errors"])
    assert any("derivation: no record of the export export.fbx" in e for e in out["errors"])
    with_result(case)
    case["scene"].write_bytes(b"MAX-scene-saved-later")  # Max copy changed after the export
    code, out = cli(path, capsys)
    assert code == 1 and any("not from the saved Max copy work.max" in e for e in out["errors"]), out["errors"]


def test_result_aliasing_an_input_fails(case, capsys):
    with_result(case)
    path = write_request(case, result=dict(table="out/vpm_table.json", export="work.max", v009="out/v009.json",
                                           derivation="out/export.fbx.derivation.json"))
    code, out = cli(path, capsys)
    assert code == 1 and any("aliases" in e for e in out["errors"])


# ---- round 1 P1-1: binding to the accepted #2377 master ---------------------------------------------------------
def _other_building(case):
    """Reviewer probe: another building's master (report sha re-matched), an unrelated .max, table foo/foo_g."""
    case["master"].write_bytes(b"BLENDER-some-other-building")
    _uv(case, master=dict(path=str(case["master"]), sha256=sha(case["master"])))
    case["scene"].write_bytes(b"MAX-unrelated-building")
    return dict(meshes=[dict(source="foo", object="foo", part="body", udim_table={"21": 1001}, copy="foo_VPM_001"),
                        dict(source="foo", object="foo_g", part="glass", udim_table={"31": 1001},
                             copy="foo_g_VPM_001")])


def test_reviewer_probe_unrelated_result_is_not_pass(case, capsys):
    path = with_result(case, table_over=_other_building(case), deriv=False)
    put(case["tmp"] / "out/export.fbx.derivation.json",
        stage._agr_core("build_manifest").derivation_record([case["tmp"] / "out/export.fbx"], case["scene"],
                                                            "unknown", role="oks"))  # honest, no master dependency
    code, out = cli(path, capsys)
    assert code == 1 and out["status"] == "fail", out
    assert any("source 'foo' is not a scoped object" in e for e in out["errors"])
    assert any("scoped master object 'shell' has no body mesh" in e for e in out["errors"])
    assert any("SM_Fixture_Main is not bound to the accepted #2377 master" in e for e in out["errors"])
    assert mcp(case, path)["status"] == "fail"


@pytest.mark.parametrize(("deriv", "needle"), [
    (dict(parts=[]), "SM_Fixture_Main is not bound"),
    (dict(parts=["SM_Fixture_Main"]), "SM_Fixture_MainGlass is not bound"),
    (dict(master_sha="f" * 64), "SM_Fixture_Main is not bound"),
])
def test_export_not_bound_to_the_master_fails(case, capsys, deriv, needle):
    path = with_result(case)
    if deriv.get("master_sha"):  # a dependency on another revision of the master: the record refuses or we do
        rec = json.loads((case["tmp"] / "out/export.fbx.derivation.json").read_text(encoding="utf-8"))
        rec["dependencies"][0]["master_sha256"] = deriv["master_sha"]
        put(case["tmp"] / "out/export.fbx.derivation.json", rec)
    else:
        derivation(case, parts=deriv["parts"])
    code, out = cli(path, capsys)
    assert code == 1 and any(needle in e for e in out["errors"]), out["errors"]


@pytest.mark.parametrize("bad", [None, {"schema": "agr.derivation/1"}, "missing"])
def test_missing_or_malformed_derivation_fails(case, capsys, bad):
    path = with_result(case)
    rec = case["tmp"] / "out/export.fbx.derivation.json"
    if bad == "missing":
        rec.unlink()
    else:
        put(rec, bad)
    code, out = cli(path, capsys)
    assert code == 1 and out["status"] == "fail" and any("derivation" in e for e in out["errors"]), out["errors"]


def test_preview_of_other_objects_than_the_master_fails(case, capsys):
    case["report"]["objects"] = [dict(key=7, name="foo", findings=[])]
    code, out = cli(write_request(case), capsys)
    assert code == 1 and any("are not the scoped objects ['shell']" in e for e in out["errors"]), out["errors"]


@pytest.mark.parametrize("faces", [[], None, [dict(face_id="f1")], [dict(face_id="f1", object="")]])
def test_uv_report_without_scoped_objects_fails_before_max(case, capsys, faces):
    _uv(case, faces=faces)
    code, out = cli(write_request(case), capsys)
    assert code == 1 and any("no measured scoped faces" in e for e in out["errors"]) and case["calls"] == []


# ---- round 1 P1-2: the map set --------------------------------------------------------------------------------------
def test_pass_fixture_of_round_1_without_maps_fails(case, capsys):
    path = with_result(case, maps=[], table_over=dict(options=options()))  # no library, no maps/ files
    code, out = cli(path, capsys)
    assert code == 1 and out["status"] == "fail"
    assert any("without options.library_path" in e for e in out["errors"])
    for kind in ("D", "ERM", "N"):
        assert any(f"map missing: mesh shell tile 1001 kind {kind}" in e for e in out["errors"]), out["errors"]
    assert mcp(case, path)["status"] == "fail"


@pytest.mark.parametrize(("setup", "needle"), [
    (lambda m: (m / map_names()[1]).unlink(), "tile 1001 kind ERM"),
    (lambda m: (m / map_names()[2]).write_bytes(b"not a png"), "tile 1001 kind N"),
    (lambda m: (m / map_names(udims=(1002,))[0]).write_bytes(PNG), "not in the result table"),
    (lambda m: [(m / n).unlink() for n in map_names()] and (m / map_names()[0]).mkdir(), "kind D"),
])
def test_partial_or_alternate_map_set_fails(case, capsys, setup, needle):
    path = with_result(case)
    setup(case["tmp"] / "out/maps")
    code, out = cli(path, capsys)
    assert code == 1 and any(needle in e for e in out["errors"]), out["errors"]


def test_two_body_meshes_needing_one_map_file_fail(case, capsys):
    _uv(case, faces=[dict(face_id="f1", object="shell", index=0, working_id=21),
                     dict(face_id="f2", object="wing", index=0, working_id=21)])
    meshes = [dict(source=s, object=s, part="body", udim_table={"21": 1001}, copy=s + "_VPM") for s in ("shell", "wing")]
    meshes.append(dict(source="shell", object="shell_glass", part="glass", udim_table={"31": 1001}, copy="g"))
    code, out = cli(with_result(case, table_over=dict(meshes=meshes)), capsys)
    assert code == 1 and any("body meshes 'shell' and 'wing' need one file" in e for e in out["errors"]), out


def test_map_changed_during_the_run_fails(case, capsys, monkeypatch):
    path = with_result(case)
    real = stage._check_v009

    def touch(*a):
        (case["tmp"] / "out/maps" / map_names()[0]).write_bytes(PNG + b"edited")
        return real(*a)
    monkeypatch.setattr(stage, "_check_v009", touch)
    code, out = cli(path, capsys)
    assert code == 1 and "maps: changed during the run" in out["errors"]


def test_pass_lists_every_map_with_its_hash(case, capsys):
    code, out = cli(with_result(case), capsys)
    assert code == 0 and sorted(out["result"]["maps"]) == sorted(map_names()), out
    assert all(v == hashlib.sha256(PNG).hexdigest() for v in out["result"]["maps"].values())


# ---- fresh process, registry ---------------------------------------------------------------------------------------
def test_fresh_process_cli_never_passes_without_evidence(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("AGR_MCP_MAX_PID", "MCP_MAX_PID", "MCP_MAX_PIPE")}
    bad = tmp_path / "r.json"
    bad.write_text("{}", encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "vpm-udim", str(bad)], capture_output=True,
                         text=True, env=env, cwd=ROOT)
    assert run.returncode == 2 and json.loads(run.stdout.strip().splitlines()[-1])["status"] == "fail"
    assert "vpm-udim" in subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "--help"], capture_output=True,
                                        text=True, env=env, cwd=ROOT).stdout


def test_registry_names_the_working_command():
    plan = json.loads((ROOT / "docs/scenarios/scenarios.json").read_text(encoding="utf-8"))
    text = json.dumps(plan, ensure_ascii=False)
    assert "agr vpm-udim" in text
    contract = (ROOT / "docs/scenarios/oks-vpm/udim/CONTEXT.md").read_text(encoding="utf-8")
    assert "Shared command unavailable: `agr vpm-udim`" not in contract and "agr vpm-udim" in contract
