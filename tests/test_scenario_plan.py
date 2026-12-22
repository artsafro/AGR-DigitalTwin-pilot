"""Pattern: new-case. Stage discovery and pinned stop navigation across CLI and MCP."""
import json
import os
import subprocess
import sys

from dt_ai.cli import agr, core_mcp
from dt_ai.core.io import digest, json_bytes, read_json
from dt_ai.intake import dry_pass


def run(capsys, *args, code=0):
    assert agr.main(["scenario-plan", *args]) == code
    return json.loads(capsys.readouterr().out)


def stage(tmp_path, monkeypatch, payload):
    monkeypatch.setenv("AGR_INTAKE_ROOT", str(tmp_path))
    path = tmp_path / "inputs/prior.json"
    path.parent.mkdir(exist_ok=True)
    data = json_bytes(payload)
    path.write_bytes(data)
    return ["--resume", "inputs/prior.json", "--sha256", digest(data)]


def test_every_active_stage_is_discoverable_without_a_workspace(monkeypatch, capsys):
    monkeypatch.delenv("AGR_INTAKE_ROOT", raising=False)
    catalog = read_json(dry_pass.CATALOG.read_bytes())
    for s in catalog["scenarios"]:
        if s["status"] == "frozen":
            assert run(capsys, s["id"], code=2)["status"] == "blocked"
            continue
        for st in s["stages"]:
            p = run(capsys, s["id"], "--stage", st["id"])
            assert p["stage"]["id"] == st["id"] and p["advisory"]
            assert p["stages"] == [x["id"] for x in s["stages"]]
            for cmd in p["commands"]:
                assert ("mcp_name" in cmd) == (cmd["access"] == "agent")
                assert cmd["required"] == catalog["commands"][cmd["id"]]["input_schema"]["required"]
            if s["status"] == "planned":
                assert p["prerequisites"] and p["stage"]["reason"]


def test_stage_mcp_and_operator_boundaries(capsys):
    plan = run(capsys, "ground-npm", "--stage", "validate")
    assert plan["advisories"][0]["mcp_name"] == "ground_repair_check"
    assert plan["commands"][0]["access"] == "operator"
    assert run(capsys, "sintez-fix")["activation"] == "artem-request-only"
    assert run(capsys, "oks-vpm", "--stage", "delivery-export")["commands"][0]["access"] == "human_reply"
    assert run(capsys, "oks-vpm", "--stage", "inspect")["working"]
    cmd = core_mcp.load_commands(dry_pass.CATALOG)["scenario_plan"]
    payload, error = core_mcp.execute(cmd, {"scenario": "ground-npm", "stage": "validate"})
    assert not error and payload["result"] == plan


def test_reopen_stop_without_replaying_answers(tmp_path, monkeypatch, capsys):
    prior = run(capsys, "oks-vpm", "--stage", "inspect")
    args = stage(tmp_path, monkeypatch, prior)
    assert run(capsys, "oks-vpm", *args)["stage"] == prior["stage"]
    run(capsys, "oks-npm", *args, code=2)
    run(capsys, "oks-vpm", "--stage", "body", *args, code=2)
    run(capsys, "oks-vpm", *args[:-1], "0"*64, code=2)
    prior["catalog_sha256"] = "1"*64
    run(capsys, "oks-vpm", *stage(tmp_path, monkeypatch, prior), code=2)
    stop = dict(schema=dry_pass.REPORT_SCHEMA, scenario="oks-vpm", catalog_sha256=digest(dry_pass.CATALOG.read_bytes()),
                failed_stage="inspect", status="fail", missing={"kind": "input", "name": "inspect.manifest"},
                stages=[dict(id="inspect", status="fail", answer={"text": "do not replay"})])
    args = stage(tmp_path, monkeypatch, stop)
    result = run(capsys, "oks-vpm", *args)
    assert result["stage"]["id"] == "inspect" and result["stop"]["name"] == "inspect.manifest"
    assert "do not replay" not in json.dumps(result)
    stop["missing"]["kind"] = "grant"
    run(capsys, "oks-vpm", *stage(tmp_path, monkeypatch, stop), code=2)
    stop["missing"]["kind"] = "input"
    fake = {**stop, "scenario": "ground-npm", "failed_stage": "surfaces",
            "stages": [dict(id="surfaces", status="fail")]}
    run(capsys, "ground-npm", *stage(tmp_path, monkeypatch, fake), code=2)
    stop["status"] = "pass"
    run(capsys, "oks-vpm", *stage(tmp_path, monkeypatch, stop), code=2)


def test_analogs_are_local_and_do_not_advance_the_plan(tmp_path, monkeypatch, capsys):
    from adapters.max.agr_tools import passport_core

    monkeypatch.setenv("AGR_INTAKE_ROOT", str(tmp_path))
    for name in ("west-a", "west-b"):
        root = tmp_path / "jobs" / name
        root.mkdir(parents=True)
        (root / "passport.json").write_bytes(passport_core.dumps(passport_core.new_passport(name)))
        (root / "STATE.md").write_text("body: D336 private-reply")
    p = run(capsys, "oks-vpm", "--job", "west-a", "--stage", "body")
    assert p["experience"]["matches"][0]["job"] == "jobs/west-b"
    assert "private-reply" not in json.dumps(p)
    assert p["stage"]["id"] == "body" and p["advisory"]
    run(capsys, "oks-vpm", "--job", "../west-a", code=2)
    run(capsys, "oks-vpm", "--job", "", code=2)
    args = stage(tmp_path, monkeypatch, p)
    run(capsys, "oks-vpm", "--job", "west-b", *args, code=2)
    run(capsys, "oks-vpm", "--job", "west-a", "--tag", "doors", *args, code=2)
    (tmp_path / "jobs/west-a/skeleton.json").write_text('{"scenario":"ground-vpm"}')
    run(capsys, "oks-vpm", "--job", "west-a", code=2)


def test_installed_planner_resolves_its_own_k1_contract(tmp_path):
    from adapters.max.agr_tools import passport_core

    job = tmp_path / "jobs/west"
    job.mkdir(parents=True)
    (job / "passport.json").write_bytes(passport_core.dumps(passport_core.new_passport(job.name)))
    env = {**os.environ, "AGR_INTAKE_ROOT": str(tmp_path), "PYTHONPATH": str(dry_pass.ROOT / "src")}
    result = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "scenario-plan", "oks-vpm",
                             "--stage", "body", "--job", "west"], env=env, cwd=tmp_path, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["experience"]["status"] == "none"
