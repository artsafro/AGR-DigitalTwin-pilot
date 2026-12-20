"""new-case: dry pass of catalogue scenarios over the core stdio MCP on a synthetic FBX (#2385).

The OKS VPM pass runs the real core MCP server, the real ``agr`` commands and Blender 4.4 on a
14-box FBX built here (seconds, not G22). Blender is required, not optional: without it the gate
cannot be green, so the test fails naming the missing executable instead of skipping.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import anyio
import ezdxf
import pytest

from dt_ai.core.blender_runner import blender_command
from dt_ai.intake import dry_pass, scene_prepare as sp
from test_scene_prepare_1867 import synthetic_dump

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/dry_pass_2385"
CATALOG = json.loads(dry_pass.CATALOG.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def stage_workspace(ws: Path) -> Path:
    """Operator stand-in: a Blender-built synthetic FBX, its real dump and a census DWG request."""
    exe = os.environ.get("AGR_SCENE_BLENDER") or sp.REVIT_BLENDER
    assert Path(exe).is_file(), f"missing input: Blender executable {exe} (set AGR_SCENE_BLENDER)"
    spec = write(ws / "spec.json", synthetic_dump()["objects"])
    fbx = ws / "inputs/synthetic.fbx"
    fbx.parent.mkdir(parents=True)
    made = subprocess.run(blender_command(FIXTURES / "make_synthetic_fbx.py", [spec, fbx], executable=exe),
                          capture_output=True, encoding="utf-8", errors="replace", timeout=300)
    assert made.returncode == 0 and fbx.is_file(), made.stdout[-800:] + made.stderr[-800:]
    job = ws / "jobs/dry-pass"
    job.mkdir(parents=True)
    dump_path = job / "stage-sheet-dump.json"
    sp._prepare_blender(sp.DUMP_SCRIPT, [fbx, job / "dump-report.json"], None, job / "dump-report.json", 300)
    (job / "dump-report.json").replace(dump_path)
    for extra in job.glob("dump-report.*"):
        extra.unlink()
    write(job / "stage-sheet-input.json", {
        "schema": "opencode-stage-sheet-input/1", "source_sha256": sha(fbx), "dump_sha256": sha(dump_path),
        "section": "synthetic 10 x 10 m box", "floor_z_m": [-1.0, 7.0],
        "coverage": "complete-section-at-floor-z", "scope_evidence": "dry pass #2385 synthetic datum"})
    dwg = ws / "inputs/dwg"
    dwg.mkdir()
    source, dxf, receipt = dwg / "source.dwg", dwg / "derived.dxf", dwg / "receipt.json"
    source.write_bytes(b"AC1032 synthetic source identity (not an AutoCAD conversion)")
    doc = ezdxf.new("R2018", units=4)
    doc.layouts.new("L03").add_text("Selected")
    handle = doc.modelspace().add_lwpolyline([(0, 0), (2000, 0), (2000, 1000), (0, 1000)], close=True).dxf.handle
    doc.saveas(dxf)
    size = dxf.stat().st_size
    write(receipt, {"receipt": "dwg-to-dxf/1", "status": "pass", "returncode": 0, "console_outcome": "exited",
                    "source_sha256_after": sha(source), "source": {"sha256": sha(source)},
                    "copy": {"sha256": sha(source), "sha256_after": sha(source)},
                    "dxf_bytes_observed": size, "dxf": {"sha256": sha(dxf), "bytes": size}})
    write(dwg / "scope.json", {"route": "census", "approval_status": "approved", "approval_ref": "dry pass fixture",
                               "source": source.name, "source_sha256": sha(source), "dxf": dxf.name,
                               "dxf_sha256": sha(dxf), "provenance": receipt.name, "sheet": "L03",
                               "region": "West", "handles": [handle], "datum_m": 0.0})
    (ws / "sheets").mkdir()
    return ws


def _env(tmp_path):
    env = {**os.environ, "PYTHONUTF8": "1", "AGR_JOURNAL_DIR": str(tmp_path / "journal")}
    for key in ("LOCK_DIR", "DATA_DIR", "AUDIT"):
        env[f"AGR_MCP_{key}"] = str(tmp_path / key)
    return env


@pytest.mark.parametrize("scenario", ["oks-vpm", "oks-npm"])
def test_dry_pass_walks_the_catalogue_over_core_mcp(tmp_path, scenario):
    ws = tmp_path / "ws"
    ws.mkdir()
    stage_workspace(ws)
    inputs_before = {p: sha(p) for p in ws.rglob("*") if p.is_file()}
    out = tmp_path / "report.json"
    report = dry_pass.run(FIXTURES / f"{scenario}.json", ws, out, env=_env(tmp_path))
    assert json.loads(out.read_text(encoding="utf-8")) == report
    print(f"DRY_PASS {scenario} status={report['status']} seconds={report['seconds']} "
          f"failed_stage={report['failed_stage']} missing={report['missing']}")
    contract = dry_pass._scenario(CATALOG, scenario)
    passing = contract["stages"][:2]
    assert [s["id"] for s in passing] == ["scene-prepare", "sources-dwg"]
    missing = {"kind": "input", "name": "stage_calls.inspect.stage_sheet.stage"}
    assert report["status"] == "fail"
    assert {k: report["missing"][k] for k in ("kind", "name")} == missing
    assert report["seconds"] < 180  # seconds, not a G22 cold run
    assert [stage["id"] for stage in report["stages"] if stage["status"] == "pass"] == [s["id"] for s in passing]
    for stage, contract in zip(report["stages"], passing):
        tools = [CATALOG["commands"][c]["mcp_name"] for c in contract["commands"]
                 if CATALOG["commands"][c]["access"] == "agent"]
        assert [call["tool"] for call in stage["calls"]] == tools  # catalogue order, one call each
        for call in stage["calls"]:
            assert call["exit_code"] == 0 and not call["is_error"] and call["seconds"] >= 0
            assert sha(call["result_file"]) == call["result_sha256"]
    step0 = report["stages"][0]
    assert step0["answer"]["text"] == "Принять" and len(step0["answer"]["sheet_sha256"]) == 64
    failed = report["stages"][-1]
    assert failed["status"] == "fail" and failed["id"] == report["failed_stage"]
    assert failed["id"] == "inspect" and failed["answer"] is None
    assert [c["tool"] for c in failed["calls"]] == ["inspect", "stage_sheet"]
    inspect, sheet = failed["calls"]
    for call in failed["calls"]:
        assert call["exit_code"] == 0 and sha(call["result_file"]) == call["result_sha256"]
    summary = json.loads(Path(inspect["result_file"]).read_bytes())
    assert summary["source_sha256"] == sha(ws / "inputs/synthetic.fbx")
    assert summary["objects"] == 14 and summary["status"] == "proposed"
    result = json.loads(Path(sheet["result_file"]).read_bytes())
    assert result["requested_stage"] == "3" and result["stage"] == "0"
    reached = [s["id"] for s in report["stages"]] + [s["id"] for s in report["not_reached"]]
    assert reached == [s["id"] for s in next(i for i in CATALOG["scenarios"] if i["id"] == scenario)["stages"]]
    assert all(sha(p) == digest for p, digest in inputs_before.items())  # nothing rewrote an input
    _resume_control(tmp_path, ws, scenario)


# --- Blender-free fail-closed checks of the walk ---------------------------------------------------

class _Tool:
    def __init__(self, name, required):
        self.name, self.inputSchema = name, {"required": required}


class _Reply:
    def __init__(self, payload, error):
        self.payload, self.error = payload, error

    def model_dump(self):
        return {"structuredContent": self.payload, "isError": self.error}


class _Session:
    """Stands in for the MCP session; replies are scripted per tool."""

    def __init__(self, tools, replies):
        self.tools, self.replies, self.calls = tools, replies, []

    async def list_tools(self):
        return type("Listed", (), {"tools": [_Tool(n, r) for n, r in self.tools.items()]})()

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        payload = self.replies[name]
        return _Reply(payload, payload.get("exit_code") != 0 or "error" in payload)


def _catalog(stages, commands):
    entries = {cid: {"access": access, "mcp_name": cid.replace("-", "_"), "argv": ["agr", cid],
                     "result": {"channel": "stdout"}} for cid, access in commands.items()}
    return {"commands": entries}, {"id": "s", "status": "contracted", "stages": stages}


def _walk(tmp_path, stages, commands, tools, replies, fixture):
    catalog, scenario = _catalog(stages, commands)
    session = _Session(tools, replies)
    results = tmp_path / "results"
    results.mkdir(exist_ok=True)
    walk = anyio.run(dry_pass._walk, session, catalog, scenario, fixture, tmp_path, results)
    return walk, session


OK = {"exit_code": 0, "result": {"status": "pass"}}
SHEET = {"exit_code": 0, "result": {"png": "x.png", "sha256": "a" * 64}}
A = {"id": "a", "status": "available", "commands": ["one"]}
B = {"id": "b", "status": "available", "commands": ["two"]}
GAP = {"id": "gap", "status": "missing", "commands": [], "missing_command": "agr gap"}


@pytest.mark.parametrize("case", ["no_args", "missing_param", "unlisted", "cli_refusal", "sheet_unanswered",
                                  "blank_answer", "human_reply_unanswered", "empty_stage", "absent_placeholder",
                                  "missing_stage"])
def test_walk_stops_at_first_gap_and_names_it(tmp_path, case):
    stages, commands = [A, B], {"one": "agent", "two": "agent"}
    tools, replies = {"one": ["x"], "two": []}, {"one": OK, "two": OK}
    fixture = {"calls": {"one": {"x": "1"}, "two": {}}, "answers": {}}
    want = ("a", "input", "one.x")
    if case == "no_args":
        del fixture["calls"]["one"]
    elif case == "missing_param":
        fixture["calls"]["one"] = {"y": "1"}
    elif case == "unlisted":
        del tools["one"]
        want = ("a", "command", "agr one")
    elif case == "cli_refusal":
        replies["one"] = {"exit_code": 2, "result": None, "stdout": "refused: stale hash"}
        want = ("a", "input", "one")
    elif case in ("sheet_unanswered", "blank_answer"):
        replies["one"] = SHEET
        fixture["answers"] = {"a": {"text": " "}} if case == "blank_answer" else {"b": {"text": "Да"}}
        want = ("a", "input", "answer:a")
    elif case == "human_reply_unanswered":
        commands["two"] = "human_reply"
        want = ("b", "input", "answer:b")
    elif case == "empty_stage":
        stages = [A, {**B, "commands": []}]
        want = ("b", "command", "b")
    elif case == "absent_placeholder":
        fixture["calls"]["one"] = {"x": "{sha256:nope.json}"}
        want = ("a", "input", "one: nope.json (fixture hash placeholder)")
    elif case == "missing_stage":
        stages = [A, GAP, B]
        want = ("gap", "command", "agr gap")
    walk, session = _walk(tmp_path, stages, commands, tools, replies, fixture)
    assert (walk["failed_stage"], walk["missing"]["kind"], walk["missing"]["name"]) == want
    assert walk["stages"][-1]["status"] == "fail" and walk["stages"][-1]["id"] == want[0]
    assert [s["id"] for s in walk["stages"]] + [s["id"] for s in walk["not_reached"]] == [s["id"] for s in stages]
    if case == "cli_refusal":
        assert "stale hash" in walk["missing"]["reason"] and walk["stages"][0]["calls"][0]["exit_code"] == 2
        assert session.calls == [("one", {"x": "1"})]  # no call after the failed one


@pytest.mark.parametrize("answered", [False, True])
def test_real_delivery_export_stage_is_a_named_human_stop(tmp_path, answered):
    """#2423: on the checked-in catalogue `delivery-export` stops on the operator's answer, not a missing command."""
    from dt_ai.cli.core_mcp import load_commands

    listed = load_commands(dry_pass.CATALOG)
    assert "delivery_export" not in listed and "export_readback" in listed  # human_reply is never an MCP tool
    oks = next(item for item in CATALOG["scenarios"] if item["id"] == "oks-vpm")
    tail = [stage for stage in oks["stages"] if stage["id"] in ("delivery-export", "readback")]
    assert [s["id"] for s in tail] == ["delivery-export", "readback"] and tail[0]["status"] == "available"
    session = _Session({name: c.tool.inputSchema.get("required", []) for name, c in listed.items()}, {})
    fixture = {"calls": {}, "answers": {"delivery-export": {"text": "Экспорт в 3ds Max выполнен"}} if answered else {}}
    results = tmp_path / "results"
    results.mkdir()
    walk = anyio.run(dry_pass._walk, session, CATALOG, {**oks, "stages": tail}, fixture, tmp_path, results)
    assert session.calls == []  # the stage never calls a tool
    if answered:
        assert walk["stages"][0] == {"id": "delivery-export", "status": "pass", "calls": [],
                                     "answer": {"text": "Экспорт в 3ds Max выполнен", "sheet_sha256": None}}
        assert (walk["failed_stage"], walk["missing"]["kind"], walk["missing"]["name"]) == \
            ("readback", "input", "export_readback.request")
    else:
        assert (walk["failed_stage"], walk["missing"]["kind"], walk["missing"]["name"]) == \
            ("delivery-export", "input", "answer:delivery-export")
        assert [s["id"] for s in walk["not_reached"]] == ["readback"]


def test_generated_probe_stops_exactly_at_the_first_gap(tmp_path):
    """Seeded brute force: any mix of passing stages, gaps and refusals stops at the first failure only."""
    import random
    rng = random.Random(2385)
    for case in range(300):
        stages, commands, tools, replies, calls, first = [], {}, {}, {}, {}, None
        for i in range(rng.randint(1, 7)):
            kind = rng.choice(["ok", "ok", "ok", "gap", "refuse", "noargs"])
            sid, cid = f"s{i}", f"c{i}"
            if kind == "gap":
                stages.append({"id": sid, "status": "missing", "commands": [], "missing_command": f"agr gap{i}"})
            else:
                stages.append({"id": sid, "status": "available", "commands": [cid]})
                commands[cid], tools[cid] = "agent", ["x"]
                replies[cid] = OK if kind != "refuse" else {"exit_code": 2, "result": None, "stdout": "no"}
                if kind != "noargs":
                    calls[cid] = {"x": "1"}
            if kind != "ok" and first is None:
                first = (sid, f"agr gap{i}" if kind == "gap" else (cid if kind == "refuse" else f"{cid}.x"))
        root = tmp_path / str(case)
        root.mkdir()
        walk, session = _walk(root, stages, commands, tools, replies, {"calls": calls, "answers": {}})
        got = None if walk["missing"] is None else (walk["failed_stage"], walk["missing"]["name"])
        assert got == first, (case, stages)
        assert [s["id"] for s in walk["stages"]] + [s["id"] for s in walk["not_reached"]] == [s["id"] for s in stages]
        assert all(s["status"] == "pass" for s in walk["stages"][:-1])
        assert len(session.calls) == sum(len(s["calls"]) for s in walk["stages"])


def test_walk_records_each_call_and_answer_when_everything_is_supplied(tmp_path):
    walk, session = _walk(tmp_path, [A, {**B, "commands": ["two", "reply"]}],
                          {"one": "agent", "two": "agent", "reply": "human_reply"},
                          {"one": ["x"], "two": []}, {"one": SHEET, "two": OK},
                          {"calls": {"one": {"x": "{workspace}/f"}, "two": {}},
                           "answers": {"a": {"text": "Принять"}, "b": {"text": "Да"}}})
    assert walk["missing"] is None and walk["failed_stage"] is None and walk["not_reached"] == []
    assert session.calls == [("one", {"x": f"{tmp_path.as_posix()}/f"}), ("two", {})]
    assert walk["stages"][0]["answer"] == {"text": "Принять", "sheet_sha256": "a" * 64}
    assert walk["stages"][1]["answer"] == {"text": "Да", "sheet_sha256": None}
    files = [call["result_file"] for stage in walk["stages"] for call in stage["calls"]]
    assert len(set(files)) == 2 and all(sha(f) == c["result_sha256"] for s in walk["stages"] for f, c in
                                         zip([c["result_file"] for c in s["calls"]], s["calls"]))


def test_report_refuses_existing_or_input_paths_and_bad_fixtures(tmp_path):
    fixture = FIXTURES / "oks-npm.json"
    taken = tmp_path / "taken.json"
    taken.write_text("{}", encoding="utf-8")
    for out in (taken, fixture, dry_pass.CATALOG):
        before = Path(out).read_bytes()
        with pytest.raises(dry_pass.DryPassError):
            dry_pass.run(fixture, tmp_path, out)
        assert Path(out).read_bytes() == before
    for bad in ({}, {"schema": "agr-dry-pass-fixture/1"}, {"schema": "agr-dry-pass-fixture/1", "scenario": "nope"},
                {"schema": "agr-dry-pass-fixture/1", "scenario": "oks-vpm", "calls": []},
                {"schema": "agr-dry-pass-fixture/1", "scenario": "oks-vpm", "calls": {"ghost_tool": {}}},
                {"schema": "agr-dry-pass-fixture/1", "scenario": "oks-vpm", "answers": {"ghost-stage": {"text": "Да"}}},
                '{"schema": "agr-dry-pass-fixture/1", "scenario": "oks-vpm", "calls": {"stage_sheet": {"stage": NaN}}}'):
        path = tmp_path / "bad.json"
        path.write_text(bad, encoding="utf-8") if isinstance(bad, str) else write(path, bad)
        with pytest.raises(dry_pass.DryPassError):
            dry_pass.run(path, tmp_path, tmp_path / "never.json")
        assert not (tmp_path / "never.json").exists()


def test_fresh_process_cli_exit_codes(tmp_path):
    def cli(*args):
        return subprocess.run([sys.executable, "-m", "dt_ai.intake.dry_pass", *map(str, args)], cwd=ROOT,
                              capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    uncovered = write(tmp_path / "uncovered.json", {"schema": dry_pass.FIXTURE_SCHEMA, "scenario": "ground-npm"})
    red = cli(uncovered, "--workspace", tmp_path, "--out", tmp_path / "r.json")
    assert red.returncode == 1 and json.loads(red.stdout)["missing"]["kind"] == "scenario"
    again = cli(uncovered, "--workspace", tmp_path, "--out", tmp_path / "r.json")
    assert again.returncode == 2 and json.loads(again.stdout)["status"] == "error"


@pytest.mark.parametrize("cell,profile,other,other_profile", [
    ("oks-npm", "NPM-OKS", "oks-vpm", "VPM-OKS"),
    ("oks-vpm", "VPM-OKS", "oks-npm", "NPM-OKS"),
])
@pytest.mark.parametrize("case", ["valid", "request", "cell", "stage", "xview_profile", "missing"])
def test_master_qa_scope_matches_scenario_and_receipt(tmp_path, cell, profile, other, other_profile, case):
    scenario = dry_pass._scenario(CATALOG, cell)
    stage = next(s for s in scenario["stages"] if s["id"] == "master-qa")
    args = {"scene": "master.fbx", "scope": other if case == "request" else cell}
    scope = {"cell": cell, "stage": "master-qa", "xview_profile": profile}
    if case in ("cell", "stage", "xview_profile"):
        scope[case] = {"cell": other, "stage": "body", "xview_profile": other_profile}[case]
    result = {"status": "pass", "scope": None if case == "missing" else scope}
    session = _Session({"master_qa": ["scene", "scope"]}, {"master_qa": {"exit_code": 0, "result": result}})
    walk = anyio.run(dry_pass._walk, session, CATALOG, {**scenario, "stages": [stage]},
                     {"calls": {"master_qa": args}}, tmp_path, tmp_path)
    assert session.calls == ([] if case == "request" else [("master_qa", args)])
    if case == "valid":
        assert walk["missing"] is None and walk["stages"][0]["status"] == "pass"
    else:
        assert walk["failed_stage"] == "master-qa"
        assert walk["missing"]["name"] == "master_qa.scope"


@pytest.mark.parametrize("case", ["fallback", "unanswered", "refused", "confirmed"])
def test_inspect_transition_with_scripted_replies(tmp_path, case):
    """Scripted routing only. The real synthetic pass above has no accepted split or Gate 1."""
    scenario = dry_pass._scenario(CATALOG, "oks-vpm")
    stages = scenario["stages"][2:4]
    assert [s["id"] for s in stages] == ["inspect", "body"]
    fixture = json.loads((FIXTURES / "oks-vpm.json").read_bytes())
    fixture["calls"]["inspect"]["source_sha256"] = "0" * 64
    if case != "unanswered":
        fixture["answers"]["inspect"] = {"text": "yes"}
    sheet = {**SHEET["result"], "inputs": {"source": "0" * 64, "parts": "2" * 64},
             "requested_stage": "3", "stage": "0" if case == "fallback" else "3"}
    replies = {"inspect": OK, "stage_sheet": {"exit_code": 0, "result": sheet},
               "gate1_check": {"exit_code": 1, "result": {"reason": "awaiting_decision"}} if case == "refused" else OK}
    tools = {cmd["mcp_name"]: cmd["input_schema"]["required"] for cmd in CATALOG["commands"].values()
             if cmd["access"] == "agent"}
    session = _Session(tools, replies)
    walk = anyio.run(dry_pass._walk, session, CATALOG, {**scenario, "stages": stages}, fixture, tmp_path, tmp_path)
    assert [name for name, _ in session.calls] == ["inspect", "stage_sheet"] + (
        ["gate1_check"] if case in ("confirmed", "refused") else [])
    if case == "confirmed":
        assert walk["failed_stage"] == "body"
        assert walk["missing"]["name"].startswith("scene_apply_decision")
        assert walk["stages"][0]["answer"]["sheet_sha256"] == sheet["sha256"]
    else:
        assert walk["failed_stage"] == "inspect"
        assert walk["missing"]["name"] == {"fallback": "stage_calls.inspect.stage_sheet.stage",
                                            "unanswered": "answer:inspect", "refused": "gate1_check"}[case]
        if case == "refused":
            assert walk["missing"]["reason"] == "awaiting_decision"


def _resume_control(tmp_path, ws, scenario):
    """An isolated copy has its own job and project record. Never install this fixture in a working job."""
    from test_gate1_check_2372 import _sheet_fixture, _tree

    sandbox, job, scene, sheet, record, env = _sheet_fixture(tmp_path, scenario.removeprefix("oks-"), ws)
    for relative in ("adapters/max/agr_tools/udimtile_core.py", "standards/DELIVERY_VALIDATOR.yaml",
                     "tools/methods/body/body_chain_blender.py"):
        (sandbox / relative).parent.mkdir(parents=True, exist_ok=True)
        (sandbox / relative).write_bytes((ROOT / relative).read_bytes())
    (sandbox / "docs/scenarios").mkdir(parents=True)
    (sandbox / "docs/scenarios/stage-command-catalog.json").write_bytes(dry_pass.CATALOG.read_bytes())
    fixture = write(tmp_path / "resume.json", {
        "schema": dry_pass.FIXTURE_SCHEMA, "scenario": scenario,
        "calls": {"inspect": {"manifest": "{workspace}/split/census.json", "source_sha256": sha(scene)},
                  "gate1_check": {"job": job.name, "scenario": scenario, "stage": "body",
                                  "sheet_sha256": sheet["sha256"], "parts_sha256": sha(job / "parts.json")}}})

    def check(tag):
        out = tmp_path / f"resume-{tag}.json"
        before = _tree(job)
        proc = subprocess.run([sys.executable, "-m", "dt_ai.intake.dry_pass", str(fixture), "--resume-gate1",
                               "--workspace", str(ws), "--out", str(out)], cwd=sandbox, timeout=180,
                              env=env, capture_output=True, text=True)
        assert proc.returncode == 1, (proc.stdout, proc.stderr)
        assert _tree(job) == before
        result = json.loads(out.read_bytes())
        print("RESUME", scenario, tag, result["failed_stage"], result["missing"]["name"])
        assert [c["tool"] for c in result["stages"][0]["calls"]] == ["inspect", "gate1_check"]
        assert result["resume"]["verified"] is (tag == "project")
        return result

    assert check("local")["missing"]["name"] == "gate1_check"
    write(job / "gate1/confirmation.json", dict(record, status="project",
          project_ref="https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2276#issuecomment-100"))
    result = check("project")
    assert result["failed_stage"] == "body" and result["missing"]["name"].startswith("scene_apply_decision")
    # Independent writer invocation. It must reopen the exact validated project sheet by hash.
    def apply(out, expected):
        before = _tree(job)
        proc = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "scene", "apply-decision", str(job),
                               "--split", str(ws / "split"), "--decision", str(job / "gate1/confirmation.json"),
                               "--out", str(out)], cwd=sandbox, env={**env, "AGR_JOB": job.name},
                              capture_output=True, text=True, timeout=180)
        assert proc.returncode == expected, proc.stderr[-1200:]
        assert _tree(job) == before

    out = tmp_path / "accepted-copy"
    apply(out, 0)
    applied = json.loads((out / "applied.json").read_bytes())
    assert applied["sheet_sha256"] == sheet["sha256"] and applied["parts_list_sha256"] == sha(job / "parts.json")
    assert applied["source_sha256"] == sha(scene) and len(applied["layers"]["WINDOWS"]) == 1
    assert applied["copy_sha256"]["split_CORRECTED.fbx"] == sha(out / "split_CORRECTED.fbx")
    scene.write_bytes(scene.read_bytes() + b"changed")
    assert check("stale")["missing"]["name"] == "gate1_check"
    stale = tmp_path / "stale-copy"
    apply(stale, 2)
    assert not stale.exists()


@pytest.mark.parametrize("bad", ["answer", "scope", "parts", "source", "extra"])
def test_resume_rejects_partial_or_inconsistent_scope(tmp_path, bad):
    scenario = dry_pass._scenario(CATALOG, "oks-vpm")
    gate = {"job": "test", "scenario": "oks-vpm", "stage": "body", "parts_sha256": "1"*64, "sheet_sha256": "2"*64}
    fixture = {"calls": {"inspect": {"source_sha256": "0"*64}, "gate1_check": gate}}
    if bad == "answer":
        fixture["answers"] = {"inspect": {"text": "yes"}}
    if bad == "scope":
        gate["scenario"] = "oks-npm"
    if bad == "parts":
        del gate["parts_sha256"]
    if bad == "source":
        gate["source_sha256"] = "3"*64
    if bad == "extra":
        fixture["calls"]["body"] = {}
    with pytest.raises(dry_pass.DryPassError):
        dry_pass._resume_gate1(scenario, fixture, tmp_path)


@pytest.mark.parametrize("profile", ["oks-vpm", "oks-npm"])
@pytest.mark.parametrize("stage_id,wrong", [("inspect", "0"), ("scene-prepare", "3")])
def test_wrong_sheet_request_cannot_satisfy_a_human_stop(tmp_path, profile, stage_id, wrong):
    """Even an explicitly scoped call may accidentally copy the other stage's sheet."""
    scenario = dry_pass._scenario(CATALOG, profile)
    stage = next(s for s in scenario["stages"] if s["id"] == stage_id)
    fixture = json.loads((FIXTURES / f"{profile}.json").read_bytes())
    fixture["calls"]["inspect"]["source_sha256"] = "0" * 64
    fixture["answers"][stage_id] = {"text": "yes"}
    write(tmp_path/"split/census.json", {})
    fixture["stage_calls"].setdefault(stage_id, {})["stage_sheet"] = dict(
        fixture["calls"].pop("stage_sheet"), stage=wrong)
    tools = {cmd["mcp_name"]: cmd["input_schema"]["required"] for cmd in CATALOG["commands"].values()
             if cmd["access"] == "agent"}
    session = _Session(tools, {**dict.fromkeys(tools, OK), "stage_sheet": {"exit_code": 0, "result": dict(
        SHEET["result"], stage=wrong, requested_stage=wrong)}})
    walk = anyio.run(dry_pass._walk, session, CATALOG, {**scenario, "stages": [stage]}, fixture, tmp_path, tmp_path)
    assert walk["failed_stage"] == stage_id
    assert walk["missing"]["name"] == f"stage_calls.{stage_id}.stage_sheet.stage"
    assert walk["stages"][0]["answer"] is None
    assert not {"stage_sheet", "gate1_check"}.intersection(name for name, _ in session.calls)
