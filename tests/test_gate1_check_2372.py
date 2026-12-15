"""#2372: `agr gate1-check` and MCP `agr_gate1_check` over the one #2276 project Gate 1 reader."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_gate1_2276 import gate_job  # noqa: F401  (shared fixture: doubles only the #2280/#2284 seams)

ROOT = Path(__file__).resolve().parents[1]
SCOPE = ["--scenario", "oks-vpm", "--stage", "body"]


def _tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*")) if p.is_file()}


def _cli(argv, capsys) -> tuple[int, dict]:
    from dt_ai.cli import agr

    code = agr.main(["gate1-check", *argv])
    out = capsys.readouterr().out
    assert out.count("\n") == 1, out  # exactly one JSON document on stdout
    return code, json.loads(out)


def _mcp(arguments: dict, monkeypatch, tmp: Path):
    import anyio
    from mcp.shared.memory import create_connected_server_and_client_session
    from agr_mcp.server import build_server

    for key in ("AGR_MCP_AUDIT", "AGR_JOURNAL_DIR", "AGR_MCP_LOCK_DIR", "AGR_MCP_DATA_DIR"):
        monkeypatch.setenv(key, str(tmp / "mcp" / key))

    def no_max(*_):
        raise AssertionError("gate1-check must not reach Max")

    async def exercise():
        server = build_server(env={}, max_transport=no_max)
        async with create_connected_server_and_client_session(server) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            return tools, await client.call_tool("agr_gate1_check", arguments)

    return anyio.run(exercise)


def _confirm(gate_job):
    gate1, job, parts, path, record = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    return gate1, job, parts, path, record


def test_cli_pass_is_one_json_bound_to_exact_evidence(gate_job, capsys):
    gate1, job, parts, path, record = _confirm(gate_job)
    before = _tree(job)
    digest = hashlib.sha256(parts.read_bytes()).hexdigest()
    code, result = _cli([job.name, *SCOPE, "--parts-sha256", digest, "--sheet-sha256", "a" * 64], capsys)
    assert code == 0 and result["status"] == "pass" and result["reason"] is None
    assert result["schema"] == "agr-gate1-check/1"
    assert result["scope"] == {"job": job.name, "scenario": "oks-vpm", "stage": "body",
                               "parts_sha256": digest, "sheet_sha256": "a" * 64}
    evidence = result["evidence"]
    assert evidence["coverage"] == "pass" and evidence["parts_list_sha256"] == digest
    assert evidence["sheet_sha256"] == "a" * 64 and evidence["who"] == "artsafro"
    assert evidence["request_sha256"] == hashlib.sha256((job / "gate1/request.json").read_bytes()).hexdigest()
    assert evidence["project_ref"] == record["project_ref"] and evidence["source"] == "dsh"
    assert _tree(job) == before


def test_mcp_is_the_same_core_call(gate_job, capsys, monkeypatch, tmp_path):
    from dt_ai.cli import gate1_check

    gate1, job, *_ = _confirm(gate_job)
    calls = []
    real = gate1.read_confirmation
    monkeypatch.setattr(gate1, "read_confirmation", lambda j: calls.append(Path(j)) or real(j))
    code, cli = _cli([job.name, *SCOPE], capsys)
    tools, reply = _mcp({"job": job.name, "scenario": "oks-vpm", "stage": "body"}, monkeypatch, tmp_path)
    assert code == 0 and not reply.isError
    assert reply.structuredContent["status"] == "pass" and reply.structuredContent["result"] == cli
    assert calls == [job, job]  # one reader call per entry point, no second implementation
    assert tools["agr_gate1_check"].annotations.readOnlyHint is True
    assert gate1_check.run is not None and "gate1_check" not in dir(gate1)  # core stays the #2276 reader


def _stale(case, gate1, job, parts, path, record, monkeypatch):
    if case == "missing-confirmation":
        path.unlink()
    elif case == "missing-parts":
        parts.unlink()
    elif case == "local-reply":
        path.write_text(json.dumps(dict(record, status="local", project_ref=None)), encoding="utf-8")
    elif case == "stale-parts":
        parts.write_bytes(parts.read_bytes() + b" ")
    elif case == "stale-sheet":
        path.write_text(json.dumps(dict(record, sheet_sha256="b" * 64)), encoding="utf-8")
    elif case == "stale-report":
        module = sys.modules["dt_ai.parts.proposal_check"]
        old = module.check_proposal
        monkeypatch.setattr(module, "check_proposal", lambda *a: dict(old(*a), request_sha256="c" * 64))
    elif case == "failed-report":
        module = sys.modules["dt_ai.parts.proposal_check"]
        old = module.check_proposal
        monkeypatch.setattr(module, "check_proposal", lambda *a: dict(old(*a), status="fail"))
    elif case == "other-actor":
        path.write_text(json.dumps(dict(record, who="agent")), encoding="utf-8")
    elif case == "rejected":
        path.write_text(json.dumps(dict(record, decision="reject")), encoding="utf-8")
    elif case == "not-model-goal":
        (job / "gate1/request.json").write_text('{"scenario":"oks-vpm","stage":"body","goal":"copy"}',
                                               encoding="utf-8")
    elif case == "nan":
        path.write_text(json.dumps(record).replace('"dsh"', '"dsh", "x": NaN'), encoding="utf-8")
    elif case == "truncated":
        path.write_bytes(path.read_bytes()[:-5])
    elif case == "empty":
        path.write_bytes(b"")


STALE = ["missing-confirmation", "missing-parts", "local-reply", "stale-parts", "stale-sheet", "stale-report",
         "failed-report", "other-actor", "rejected", "not-model-goal", "nan", "truncated", "empty"]


@pytest.mark.parametrize("case", STALE)
def test_missing_or_stale_evidence_fails_on_both_entry_points(gate_job, capsys, monkeypatch, tmp_path, case):
    gate1, job, parts, path, record = _confirm(gate_job)
    _stale(case, gate1, job, parts, path, record, monkeypatch)
    before = _tree(job)
    code, cli = _cli([job.name, *SCOPE], capsys)
    assert code == 1 and cli["status"] == "fail" and cli["evidence"] is None
    assert cli["reason"].startswith(gate1.STOP)
    _, reply = _mcp({"job": job.name, "scenario": "oks-vpm", "stage": "body"}, monkeypatch, tmp_path)
    assert reply.structuredContent["status"] == "fail" and reply.structuredContent["result"] == cli
    assert _tree(job) == before


@pytest.mark.parametrize("override", [
    {"scenario": "oks-npm"}, {"stage": "windows"},
    {"parts_sha256": "0" * 64}, {"sheet_sha256": "0" * 64},
])
def test_scope_mismatch_is_fail_not_pass(gate_job, capsys, monkeypatch, tmp_path, override):
    gate1, job, *_ = _confirm(gate_job)
    scope = {"job": job.name, "scenario": "oks-vpm", "stage": "body", **override}
    argv = [scope.pop("job")]
    for key, value in scope.items():
        argv += [f"--{key.replace('_', '-')}", value]
    code, cli = _cli(argv, capsys)
    assert code == 1 and cli["status"] == "fail" and "scope mismatch" in cli["reason"]
    assert cli["evidence"] is not None  # the reader's bindings are shown, never promoted
    _, reply = _mcp({"job": job.name, **scope}, monkeypatch, tmp_path)
    assert reply.structuredContent["status"] == "fail" and reply.structuredContent["result"] == cli


def test_not_covered_is_not_pass(gate_job, capsys):
    from PIL import Image

    gate1, job, parts, path, record = gate_job
    (job / "gate1/request.json").write_text('{"scenario":"oks-vpm","stage":"roof","goal":"model"}',
                                            encoding="utf-8")
    fragment = job / "gate1/first-fragment.png"
    Image.new("RGB", (1, 1)).save(fragment)
    path.write_text(json.dumps(dict(record, sheet_sha256=hashlib.sha256(fragment.read_bytes()).hexdigest())),
                    encoding="utf-8")
    assert gate1.gate1_confirmed(job)  # the writer gate admits it ...
    code, cli = _cli([job.name, "--scenario", "oks-vpm", "--stage", "roof"], capsys)
    assert code == 1 and cli["status"] == "fail"  # ... but the stage check never reports it as pass
    assert cli["evidence"]["coverage"] == "not_covered" and "not_covered" in cli["reason"]


@pytest.mark.parametrize("argv", [
    [], ["--scenario", "oks-vpm", "--stage", "body"], ["../jobs", *SCOPE], ["", *SCOPE], ["a/b", *SCOPE],
    ["test_oks", "--stage", "body"], ["test_oks", "--scenario", "oks-vpm"],
    ["test_oks", "--scenario", "unknown", "--stage", "body"], ["test_oks", "--scenario", "oks-vpm", "--stage", ""],
    ["test_oks", *SCOPE, "--parts-sha256", "A" * 64], ["test_oks", *SCOPE, "--sheet-sha256", "a" * 63],
    ["test_oks", *SCOPE, "--parts-sha256", "nan"], ["test_oks", *SCOPE, "--unknown", "x"],
    ["test_oks", "extra", *SCOPE],
])
def test_invalid_scope_is_one_json_error(gate_job, capsys, argv):
    _confirm(gate_job)
    code, cli = _cli(argv, capsys)
    assert code == 2 and cli["status"] == "error" and cli["evidence"] is None and cli["reason"]


@pytest.mark.parametrize("arguments", [
    {"scenario": "oks-vpm", "stage": "body"},
    {"job": "test_oks", "scenario": "oks-vpm", "stage": 3},
    {"job": "test_oks", "scenario": "oks-vpm", "stage": "body", "parts_sha256": True},
    {"job": "test_oks", "scenario": "oks-vpm", "stage": "body", "extra": "x"},
    {"job": "../x", "scenario": "oks-vpm", "stage": "body"},
])
def test_mcp_rejects_untyped_scope(gate_job, monkeypatch, tmp_path, arguments):
    gate1, job, *_ = _confirm(gate_job)
    before = _tree(job)
    _, reply = _mcp(arguments, monkeypatch, tmp_path)
    assert reply.isError or reply.structuredContent["status"] == "error"
    assert _tree(job) == before


def test_symlinked_job_alias_is_refused(gate_job, capsys):
    gate1, job, *_ = _confirm(gate_job)
    alias = job.parent / "alias_oks"
    try:
        alias.symlink_to(job, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    code, cli = _cli(["alias_oks", *SCOPE], capsys)
    assert code == 1 and cli["status"] == "fail"


def test_fresh_process_cli_fails_closed_without_evidence(tmp_path):
    env = {**os.environ, "PYTHONUTF8": "1"}
    env.pop("AGR_JOB", None)
    result = subprocess.run([sys.executable, "-X", "utf8", "-m", "dt_ai.cli.agr", "gate1-check",
                             "no-such-job-2372", *SCOPE], cwd=tmp_path, env=env, capture_output=True,
                            encoding="utf-8", timeout=120)
    assert result.returncode == 1, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "fail" and payload["evidence"] is None
    assert not (ROOT / "jobs/no-such-job-2372").exists() and not list(tmp_path.iterdir())


def _sheet_fixture(tmp_path, profile, workspace=None):
    from dt_ai.intake import stage_sheet
    from test_modelling_plan_1896 import inputs

    sandbox = tmp_path / "wt"
    job = sandbox / "jobs" / "integration"
    job.mkdir(parents=True)
    scene, split, recipe, _, accepted, spec = inputs.__wrapped__(job)
    if workspace is not None:
        # Isolated operator control. Use the actual imported FBX and every row of its Step 0 census.
        shutil.copyfile(workspace / "inputs/synthetic.fbx", scene)
        census = json.loads((workspace / "split/census.json").read_bytes())
        assert hashlib.sha256(scene.read_bytes()).hexdigest() == census["source_sha256"]
        layers = {row["id"]: row["max_layer"] for row in census["layers"]}
        objects = [dict(name=o["name"], family=o["family"], layer=layers[o["layer"]]) for o in census["objects"]]
        accepted.update(scene_sha256=census["source_sha256"], objects=objects,
                        layers=sorted({obj["layer"] for obj in objects}))
        split.write_text(json.dumps(accepted), encoding="utf-8")
        spec.update(split_sha256=hashlib.sha256(split.read_bytes()).hexdigest(),
                    rows=[dict(layer=layer, family=family, representation="geometry", reason="synthetic control")
                          for layer, family in sorted({(o["layer"], o["family"]) for o in objects})])
    recipe.write_text(json.dumps(dict(spec, profile=profile)), encoding="utf-8")
    (job / "gate1").mkdir()
    if workspace is not None:
        # Model the project record format inside the disposable checkout only. No customer references.
        files = ("scene_layers.blend", "split_PROPOSED.fbx", "census.json")
        sources = [dict(kind="model", reference=name,
                        sha256=hashlib.sha256((workspace / "split" / name).read_bytes()).hexdigest()) for name in files]
        def objects_for(layer):
            return [dict(kind="object", reference=o["name"]) for o in census["objects"] if o["layer"] == layer]

        budget = {"npm": 500, "vpm": 500}
        payload = dict(synthetic=False, object_id="test_only", source_tier="B", sources=sources,
                       triangle_budget={"npm": 1000, "vpm": 1000},
                       parts=[dict(id="walls", part_class="wall", operation="contour_rebuild",
                                   sources=objects_for("BODY"), triangle_budget=budget),
                              dict(id="windows", part_class="window", operation="library_replace",
                                   library_ref="fixtures/window", sources=objects_for("WINDOWS"), triangle_budget=budget)])
    else:
        payload = json.loads((ROOT / "jobs/4bk-k3/parts/k3_parts_v001.json").read_bytes())
        for part in payload["parts"]:
            if part["part_class"] in {"body", "wall", "floor", "roof"}:
                part["operation"] = "contour_rebuild"
            elif part["operation"] == "keep" and part["part_class"] == "window":
                part.update(operation="library_replace", library_ref="windows/F73/type-a")
            elif part["operation"] == "keep":
                part["operation"] = "from_face"
    (job / "parts.json").write_text(json.dumps(payload), encoding="utf-8")
    (job / "gate1/request.json").write_text(json.dumps(dict(
        scenario="oks-" + profile, stage="body", goal="model",
        body=dict(operation="lattice", input="BodyPlan", measurements=["Контуры этажей"],
                  acceptance_material=["Сечения и обзор"]),
        windows=dict(type_determination="Обмерить проёмы", library_match="Проверить профиль",
                     generator_when="Нет совпадения в библиотеке"))), encoding="utf-8")
    (job / "stage-sheet.json").write_text(json.dumps(dict(source=scene.name, split=split.name,
        recipe=recipe.name, parts="parts.json", request="gate1/request.json")), encoding="utf-8")
    sheet = stage_sheet.stage_sheet(job, "3", plan_only=True)
    record = stage_sheet.stage_decision(job, "3", sheet["sha256"], "принимаю", who="artsafro",
                                        session="test-only", source="dsh")
    for tree in ("src/dt_ai", "schemas", "library/scene_layers"):
        shutil.copytree(ROOT / tree, sandbox / tree, ignore=shutil.ignore_patterns("__pycache__"))
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(sandbox / "src")}
    env.pop("AGR_JOB", None)
    return sandbox, job, scene, sheet, record, env


@pytest.mark.parametrize("profile", ["vpm", "npm"])
def test_fresh_process_cli_pass_on_real_stage_sheet(tmp_path, profile):
    from importlib.util import find_spec
    if any(find_spec(p) is None for p in ("dt_ai.intake.stage_sheet", "dt_ai.parts.proposal_check")):
        pytest.xfail("#2283 and #2289 are not both on this checkout")
    sandbox, job, scene, sheet, record, env = _sheet_fixture(tmp_path, profile)
    command = [sys.executable, "-X", "utf8", "-m", "dt_ai.cli.agr", "gate1-check", "integration",
               "--scenario", "oks-" + profile, "--stage", "body",
               "--source-sha256", hashlib.sha256(scene.read_bytes()).hexdigest()]

    def run():
        result = subprocess.run(command, cwd=sandbox, env=env, capture_output=True, encoding="utf-8", timeout=300)
        return result.returncode, json.loads(result.stdout)

    code, local = run()
    assert code == 1 and local["status"] == "fail"  # a local reply is never promoted by the check
    confirmation = job / "gate1/confirmation.json"
    project = dict(record, status="project",
                   project_ref="https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2276#issuecomment-100")
    confirmation.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
    before = _tree(job)
    code, result = run()
    assert code == 0 and result["status"] == "pass", result
    assert result["evidence"]["sheet_sha256"] == sheet["sha256"]
    assert _tree(job) == before
    original = command[-1]
    command[-1] = "1" * 64
    code, wrong_source = run()
    assert code == 1 and "source_sha256" in wrong_source["reason"]
    command[-1] = original
    assert _tree(job) == before
    png = Path(sheet["png"])
    png.write_bytes(png.read_bytes() + b" ")
    code, stale = run()
    assert code == 1 and stale["status"] == "fail"


def test_registry_contract_names_the_working_command():
    stages = json.loads((ROOT / "docs/scenarios/scenarios.json").read_bytes())
    cell = next(c for c in stages["cells"] if c.get("id") == "oks-vpm")
    stage = next(s for s in cell["stage_contracts"] if s["id"] == "inspect")
    assert stage["gap"] is None
    assert any(step.startswith("`uv run agr gate1-check ") for step in stage["steps"])
    text = (ROOT / "docs/scenarios/oks-vpm/inspect/CONTEXT.md").read_text(encoding="utf-8")
    assert "uv run agr gate1-check" in text and "Shared command unavailable" not in text
    from dt_ai.cli.gate1_check import INPUT_SCHEMA

    catalog = json.loads((ROOT / "docs/scenarios/stage-command-catalog.json").read_bytes())
    assert catalog["commands"]["gate1-check"]["input_schema"] == INPUT_SCHEMA  # one scope type, no drift
    row = next(s for s in catalog["scenarios"] if s["id"] == "oks-vpm")
    inspect = next(s for s in row["stages"] if s["id"] == "inspect")
    assert inspect["status"] == "available" and "gate1-check" in inspect["commands"]
