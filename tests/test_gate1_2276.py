"""new-case: observe Gate 1 at the writer boundary, with no live DCC call."""
import sys
import subprocess
import hashlib
import json
from pathlib import Path
from types import ModuleType

import pytest

from dt_ai.cli import agr


STOP = "Gate 1 не подтверждён: предъяви перечень партов и первый фрагмент"
ROOT = Path(__file__).resolve().parents[1]


def test_external_body_without_job(tmp_path, monkeypatch, capsys):
    output = tmp_path / "outside-jobs" / "body"
    launches = []
    monkeypatch.setattr(agr.subprocess, "run", lambda *args, **kw: launches.append(args) or subprocess.CompletedProcess([], 0))
    monkeypatch.setenv("TWINQA_BLENDER", sys.executable)
    assert agr.main(["body", str(tmp_path / "PLAN.json"), str(output)]) != 0
    assert STOP in capsys.readouterr().err
    assert not output.exists()
    assert not launches


@pytest.mark.parametrize(("script", "paths"), [
    ("tools/methods/body/body_lattice_blender.py", ["PLAN.json", "body"]),
    ("tools/derive/export_npm.py", ["master.blend", "spec.json", "atlas", "export"]),
])
def test_direct_blender_writers_stop_before_host_import(tmp_path, script, paths):
    result = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / script), "--",
                             *(str(tmp_path / p) for p in paths)], capture_output=True,
                            encoding="utf-8", check=False)
    assert result.returncode != 0 and STOP in result.stderr
    assert not list(tmp_path.iterdir())


def test_package_cli_unbound(tmp_path):
    output = tmp_path / "out.zip"
    result = subprocess.run([sys.executable, "-X", "utf8", "-m", "dt_ai.cli.agr", "package", "triangulate",
                             "--in", str(tmp_path / "input.zip"), "--out", str(output)],
                            capture_output=True, encoding="utf-8", check=False)
    assert result.returncode != 0
    assert STOP in result.stderr
    assert not output.exists()


@pytest.mark.parametrize(("profile", "extra"), [("npm", []), ("vpm", ["textures", "--no-geojson"])])
def test_package_profile_cli_unbound(tmp_path, profile, extra):
    result = subprocess.run([sys.executable, "-X", "utf8", "-m", "dt_ai.cli.agr", f"package-{profile}",
                             str(tmp_path / "package"), *extra], capture_output=True,
                            encoding="utf-8", check=False)
    assert result.returncode != 0 and STOP in result.stderr
    assert not list(tmp_path.iterdir())


def test_package_requires_gate(tmp_path, gate_job, capsys):
    from test_package_triangulate_2171 import fbx, pack

    _, _, parts, record_path, record, _ = gate_job
    source = pack(tmp_path / "input.zip", **{"mesh.fbx": fbx()})
    original = source.read_bytes()
    output = tmp_path / "out.zip"
    args = ["package", "triangulate", "--in", str(source), "--out", str(output)]
    assert agr.main(args) == 2 and STOP in capsys.readouterr().err
    assert not output.exists()
    record_path.write_text(json.dumps(record), encoding="utf-8")
    assert agr.main(args) == 0
    assert json.loads(capsys.readouterr().out)["triangles_after"] == 2
    assert output.is_file() and source.read_bytes() == original
    parts.write_bytes(parts.read_bytes() + b"\n")
    assert agr.main([*args[:-1], str(tmp_path / "another.zip")]) == 2
    assert STOP in capsys.readouterr().err
    assert not (tmp_path / "another.zip").exists()


def test_inspect_help_does_not_require_gate():
    assert agr.main(["inspect", "--help"]) == 0


def test_mcp_write_requires_gate(tmp_path, monkeypatch):
    import anyio
    from mcp.shared.memory import create_connected_server_and_client_session
    from agr_mcp.server import build_server

    for key, value in {"AGR_MCP_AUDIT": "audit.jsonl", "AGR_JOURNAL_DIR": "journal",
                       "AGR_MCP_LOCK_DIR": "locks", "AGR_MCP_DATA_DIR": "data"}.items():
        monkeypatch.setenv(key, str(tmp_path / value))
    calls = []

    def no_live_max(*args):
        calls.append(args)
        raise AssertionError("Max must not run")

    async def exercise():
        server = build_server(env={}, max_transport=no_live_max)
        async with create_connected_server_and_client_session(server) as client:
            return await client.call_tool("agr_op_apply", {"preview_id": "a" * 64})

    result = anyio.run(exercise)
    assert result.isError and STOP in result.content[0].text
    assert not calls


@pytest.fixture
def gate_job(tmp_path, monkeypatch):
    from dt_ai.parts import gate1

    job = tmp_path / "jobs" / "test_oks"
    record_path = job / "gate1" / "confirmation.json"
    record_path.parent.mkdir(parents=True)
    original = (gate1.ROOT / "jobs/COD-20207/parts.json").read_bytes()
    raw = json.loads(original)
    raw.update(object_id=job.name, status="draft", gate1=None)
    parts = job / "parts.json"
    parts.write_text(json.dumps(raw), encoding="utf-8")
    request = job / "gate1/request.json"
    request.write_text('{"scenario":"oks-vpm","stage":"body","goal":"model"}', encoding="utf-8")
    (tmp_path / "schemas").mkdir()
    schema = "schemas/Gate1Confirmation.schema.json"
    (tmp_path / schema).write_bytes((gate1.ROOT / schema).read_bytes())
    digest = hashlib.sha256(parts.read_bytes()).hexdigest()
    request_digest = hashlib.sha256(request.read_bytes()).hexdigest()
    ref = "https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2276#issuecomment-100"
    record = {"schema": "agr-gate1-confirmation/1", "parts_list_sha256": digest, "sheet_sha256": "a" * 64,
              "stage": "gate1", "decision": "accept", "deferred_groups": [], "text": "Принимаю", "who": "artsafro",
              "when": "2026-12-04T10:00:00+01:00", "source": "dsh", "status": "project", "project_ref": ref}
    comment = {"html_url": ref, "id": 100, "user": {"login": "artsafro"}, "author_association": "OWNER",
               "body": f"Принимаю\nGate 1 accept {job.name} {digest} {'a' * 64} {request_digest}"}
    # The sibling PR owns the checker. This double tests only the gate's integration seam.
    proposal = ModuleType("dt_ai.parts.proposal_check")

    def check_proposal(request_path, parts_path, plan_dir=None):
        assert request_path == request and parts_path == parts and plan_dir is None
        return {"status": "pass", "parts_sha256": digest, "request_sha256": request_digest}

    proposal.check_proposal = check_proposal
    monkeypatch.setitem(sys.modules, proposal.__name__, proposal)
    monkeypatch.setattr(gate1, "_issue_comment", lambda _: comment)
    monkeypatch.setattr(gate1, "ROOT", tmp_path)
    monkeypatch.setenv("AGR_JOB", job.name)
    return gate1, job, parts, record_path, record, comment


def test_confirmation_lifecycle(gate_job, monkeypatch):
    gate1, job, parts, record_path, record, comment = gate_job
    assert not gate1.gate1_confirmed(job)
    record_path.write_text(json.dumps(dict(record, status="local", project_ref=None)), encoding="utf-8")
    assert not gate1.gate1_confirmed(job)
    record_path.write_text(json.dumps(record), encoding="utf-8")
    assert gate1.gate1_confirmed(job)
    assert gate1.gate1_confirmed(job)
    original = parts.read_bytes()

    def mutated_comment(_):
        parts.write_bytes(original + b" ")
        return comment

    monkeypatch.setattr(gate1, "_issue_comment", mutated_comment)
    assert not gate1.gate1_confirmed(job)
    assert not gate1.gate1_confirmed(job)
    record_path.unlink()
    parts.write_bytes(original)
    assert not gate1.gate1_confirmed(job)


@pytest.mark.parametrize("result", [{}, {"status": "fail"}, {"status": "pass", "parts_sha256": "b" * 64}])
def test_checker_refusal_is_not_approval(gate_job, monkeypatch, result):
    gate1, job, _, path, record, _ = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(gate1, "_project_accepts", lambda *a: True)
    monkeypatch.setattr(sys.modules["dt_ai.parts.proposal_check"], "check_proposal", lambda *a: result)
    assert not gate1.gate1_confirmed(job)


@pytest.mark.parametrize("field,value", [("source", "email"), ("parts_list_sha256", "a" * 64 + "\n"),
                                        ("when", "2026-02-31T10:00:00Z"), ("stage", "split"),
                                        ("decision", "reject"), ("deferred_groups", ["roof"]),
                                        ("who", "other"), ("project_ref", "https://example.com/comment"),
                                        ("status", "local"), ("sheet_sha256", float("nan")),
                                        ("sheet_sha256", float("inf")), (None, ""),
                                        (None, "{\"schema\":\"agr-gate1-confirmation/1\""),
                                        (None, '{"status":"local","status":"project"}')])
def test_bad_records(gate_job, field, value):
    gate1, job, _, path, record, _ = gate_job
    path.write_text(value if field is None else json.dumps(dict(record, **{field: value})), encoding="utf-8")
    assert not gate1.gate1_confirmed(job)


@pytest.mark.parametrize("mutation", ["author", "association", "url", "not-accept", "other-job", "wrong-sheet"])
def test_project_proof_not_a_local_assertion(gate_job, mutation):
    gate1, job, _, path, record, comment = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    if mutation == "author":
        comment["user"]["login"] = "another-user"
    elif mutation == "association":
        comment["author_association"] = "NONE"
    elif mutation == "url":
        comment["html_url"] += "0"
    elif mutation == "not-accept":
        comment["body"] = comment["body"].replace("accept", "reject")
    elif mutation == "other-job":
        comment["body"] = comment["body"].replace(job.name, "other-oks")
    elif mutation == "wrong-sheet":
        comment["body"] = comment["body"].replace(record["sheet_sha256"], "b" * 64)
    assert not gate1.gate1_confirmed(job)
