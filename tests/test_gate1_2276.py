"""new-case: observe Gate 1 at the writer boundary, with no live DCC call."""
import sys
import subprocess
import hashlib
import json
import os
import shutil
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


def test_package_requires_gate(tmp_path, gate_job, capsys, sign_gate1):
    from test_package_triangulate_2171 import fbx, pack

    _, job, parts, record_path, record, _ = gate_job
    source = pack(tmp_path / "input.zip", **{"mesh.fbx": fbx()})
    original = source.read_bytes()
    output = tmp_path / "out.zip"
    args = ["package", "triangulate", "--in", str(source), "--out", str(output)]
    assert agr.main(args) == 2 and STOP in capsys.readouterr().err
    assert not output.exists()
    record_path.write_text(json.dumps(record), encoding="utf-8")
    assert agr.main(args) == 2 and "подпис" in capsys.readouterr().err
    assert not output.exists()
    sign_gate1(job)
    assert agr.main(args) == 0
    assert json.loads(capsys.readouterr().out)["triangles_after"] == 2
    assert output.is_file() and source.read_bytes() == original
    parts.write_bytes(parts.read_bytes() + b"\n")
    assert agr.main([*args[:-1], str(tmp_path / "another.zip")]) == 2
    assert STOP in capsys.readouterr().err
    assert not (tmp_path / "another.zip").exists()


def test_inspect_help_does_not_require_gate():
    assert agr.main(["inspect", "--help"]) == 0


@pytest.mark.parametrize("args", [["derive", "atlas", "{spec}", "{out}"],
                                   ["ground", "site", "{spec}", "{out}"],
                                   ["ground", "v015", "--adapter-json", "{spec}", "--source-master", "{spec}",
                                    "--d150-reference", "{spec}", "--out", "{out}"],
                                   ["place", "site", "{spec}", "--out", "{out}", "--seed", "1"],
                                   ["derive", "maf-npm-light", "{spec}", "--out", "{out}"]])
def test_dt_scene_routes_refuse_writes(args, tmp_path, monkeypatch):
    monkeypatch.delenv("AGR_JOB", raising=False)
    args = [a.format(spec=tmp_path / "spec.json", out=tmp_path / "export") for a in args]
    result = subprocess.run([sys.executable, "-X", "utf8", "-m", "dt_ai.cli.main", *args],
                            cwd=tmp_path, capture_output=True, encoding="utf-8", check=False)
    assert result.returncode != 0 and STOP in result.stderr, result.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(("script", "args"), [
    ("tools/ground/build_ground_site.py", ["spec.json", "out"]),
    ("tools/derive/npm_atlas.py", ["spec.json", "out"]),
    ("tools/windows/generate.py", ["--ids", "W01", "--out", "out"]),
])
def test_direct_python_writers_are_not_cli_bypasses(script, args, tmp_path):
    result = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / script), *args],
                            cwd=tmp_path, capture_output=True, encoding="utf-8", check=False)
    assert result.returncode != 0 and STOP in result.stderr, result.stderr
    assert not list(tmp_path.iterdir())


def test_first_body_preview_cannot_change_scope_or_repeat(gate_job):
    gate1, job, _, _, _, _ = gate_job
    plan = job / "gate1/preview-plan.json"
    plan.write_text("{}", encoding="utf-8")
    out = job / "gate1/first-preview"
    with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
        gate1.reserve_body_preview(job.name, plan, out.parent / "second-preview")
    assert not out.exists()
    gate1.reserve_body_preview(job.name, plan, out)
    assert out.is_dir()
    with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
        gate1.reserve_body_preview(job.name, plan, out)
    with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
        gate1.require_write(job.name, outputs=(out / "body.fbx",))


def test_concurrent_preview_reservation_has_one_winner(gate_job):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    gate1, job, _, _, _, _ = gate_job
    plan, out = gate1.body_preview_paths(job.name)
    plan.write_text("{}", encoding="utf-8")
    barrier = Barrier(8, timeout=15)

    def reserve(_):
        barrier.wait()
        try:
            gate1.reserve_body_preview(job.name, plan, out)
        except gate1.Gate1Refused:
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(reserve, range(8))).count(True) == 1


def test_output_cannot_clobber_evidence_through_hardlink(tmp_path, gate_job, sign_gate1):
    gate1, job, parts, path, record, _ = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    sign_gate1(job)
    assert gate1.gate1_confirmed(job)
    original = parts.read_bytes()
    alias = tmp_path / "output.fbx"
    os.link(parts, alias)
    with pytest.raises(gate1.Gate1Refused, match="hardlink"):
        gate1.require_write(job.name, outputs=(alias,))
    assert alias.read_bytes() == parts.read_bytes() == original


@pytest.mark.parametrize("kind,slug,permitted", [
    ("trainer", "kpp1-v004", True), ("trainer", "63b-stage1", False),
    ("research", "b01-fixture", True), ("research", "any-job", False),
])
def test_only_listed_isolated_replays_can_write(tmp_path, monkeypatch, capsys, kind, slug, permitted):
    from dt_ai.parts import gate1

    root = tmp_path / "wt"
    (root / ".git").mkdir(parents=True)
    (root / ".git/config").write_text("[core]\n bare = false\n", encoding="utf-8")
    (tmp_path / "built").mkdir()
    job_id = f"{kind}-{slug}"
    job = root / "jobs" / job_id / "gate1"
    job.mkdir(parents=True)
    receipt = job / "not-applicable.json"
    receipt.write_text(json.dumps({"schema": "agr-gate1-not-applicable/1", "kind": kind, "id": slug}), encoding="utf-8")
    monkeypatch.setattr(gate1, "ROOT", root)
    out = tmp_path / "built" / "out.fbx"
    if permitted:
        gate1.require_write(job_id, outputs=(out,))
        assert "not_applicable" in capsys.readouterr().err
    else:
        with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
            gate1.require_write(job_id, outputs=(out,))
    for paths in [(), (root / "jobs" / job_id / "delivery.fbx",), (tmp_path / "delivery.fbx",)]:
        with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
            gate1.require_write(job_id, outputs=paths)
    (root / ".git/config").write_text('[remote "origin"]\n url = not-isolated\n', encoding="utf-8")
    with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
        gate1.require_write(job_id, outputs=(out,))


def test_real_stage_sheet_and_proposal_round_trip(tmp_path, monkeypatch, sign_gate1):
    from importlib.util import find_spec
    from dt_ai.parts import gate1
    from test_modelling_plan_1896 import inputs
    if any(find_spec(p) is None for p in ("dt_ai.intake.stage_sheet", "dt_ai.parts.proposal_check")):
        pytest.xfail("#2283 and #2289 are not both on this checkout")
    from dt_ai.intake import stage_sheet

    scene, split, recipe, _, _, spec = inputs.__wrapped__(tmp_path)
    recipe.write_text(json.dumps(dict(spec, profile="vpm")), encoding="utf-8")
    gate = tmp_path / "gate1"
    gate.mkdir()
    parts = tmp_path / "parts.json"
    payload = json.loads((ROOT / "jobs/4bk-k3/parts/k3_parts_v001.json").read_bytes())
    for part in payload["parts"]:
        if part["part_class"] in {"body", "wall", "floor", "roof"}:
            part["operation"] = "contour_rebuild"
        elif part["operation"] == "keep" and part["part_class"] == "window":
            part.update(operation="library_replace", library_ref="windows/F73/type-a")
        elif part["operation"] == "keep":
            part["operation"] = "from_face"
    parts.write_text(json.dumps(payload), encoding="utf-8")
    request = gate / "request.json"
    request.write_text(json.dumps(dict(
        scenario="oks-vpm", stage="body", goal="model",
        body=dict(operation="lattice", input="BodyPlan", measurements=["Контуры этажей"],
                  acceptance_material=["Сечения и обзор"]),
        windows=dict(type_determination="Обмерить проёмы", library_match="Проверить профиль",
                     generator_when="Нет совпадения в библиотеке"))), encoding="utf-8")
    (tmp_path / "stage-sheet.json").write_text(json.dumps(dict(source=scene.name, split=split.name,
        recipe=recipe.name, parts="parts.json", request="gate1/request.json")), encoding="utf-8")
    sheet = stage_sheet.stage_sheet(tmp_path, "3", plan_only=True)
    record = stage_sheet.stage_decision(tmp_path, "3", sheet["sha256"], "принимаю", who="artsafro",
                                        session="test-only", source="dsh")
    assert record["stage"] == "gate1" and record["status"] == "local"
    assert not gate1.gate1_confirmed(tmp_path)
    ref = "https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2276#issuecomment-100"
    record_path = gate / "confirmation.json"
    record_path.write_text(json.dumps(dict(record, project_ref=ref, status="project")), encoding="utf-8")
    (tmp_path / "schemas").mkdir()
    shutil.copyfile(ROOT / "schemas/Gate1Confirmation.schema.json", tmp_path / "schemas/Gate1Confirmation.schema.json")
    monkeypatch.setattr(gate1, "ROOT", tmp_path)
    sign_gate1(tmp_path)
    digest = hashlib.sha256(request.read_bytes()).hexdigest()
    line = f'Gate 1 accept {tmp_path.name} {record["parts_list_sha256"]} {record["sheet_sha256"]} {digest}'
    monkeypatch.setattr(gate1, "_issue_comment", lambda _: dict(
        html_url=ref, id=100, user={"login": "artsafro"}, author_association="OWNER", body=line))
    assert gate1.gate1_confirmed(tmp_path)
    sheet_path = Path(sheet["png"])
    sheet_path.write_bytes(sheet_path.read_bytes() + b" ")
    assert not gate1.gate1_confirmed(tmp_path)


def test_fresh_process_trainer_admission_runs_real_package_writer(tmp_path):
    from dt_ai.parts.gate1 import declare_trainer_replay
    from test_package_triangulate_2171 import fbx, pack

    root = tmp_path / "wt"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    shutil.copytree(ROOT / "src/dt_ai", root / "src/dt_ai", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "adapters/max/agr_tools", root / "adapters/max/agr_tools",
                    ignore=shutil.ignore_patterns("__pycache__"))
    bank = json.loads((ROOT / "docs/trainer/etalons.json").read_bytes())
    job_id = declare_trainer_replay(root, next(e for e in bank["etalons"] if e["id"] == "kpp1-v004"))
    copied, built = tmp_path / "inputs", tmp_path / "built"
    copied.mkdir()
    built.mkdir()
    source = pack(copied / "in.zip", **{"mesh.fbx": fbx()})
    original = source.read_bytes()
    env = {**os.environ, "AGR_JOB": job_id, "PYTHONPATH": str(root / "src")}
    command = [sys.executable, "-X", "utf8", "-m", "dt_ai.cli.agr", "package", "triangulate", "--in", str(source), "--out"]
    output = built / "out.zip"
    result = subprocess.run([*command, str(output)], cwd=root, env=env, capture_output=True, encoding="utf-8")
    assert result.returncode == 0 and "not_applicable: trainer" in result.stderr, result.stderr
    assert output.is_file() and source.read_bytes() == original
    result = subprocess.run([*command, str(copied / "out.zip")], cwd=root, env=env, capture_output=True, encoding="utf-8")
    assert result.returncode != 0 and STOP in result.stderr
    assert not (copied / "out.zip").exists()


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
    adapter = ModuleType("dt_ai.intake.stage_sheet")
    adapter.validate_sheet = lambda job, stage, sheet: {
        "sha256": "a" * 64, "inputs": {"parts": digest, "request": request_digest}
    }
    monkeypatch.setitem(sys.modules, adapter.__name__, adapter)
    monkeypatch.setattr(gate1, "_issue_comment", lambda _: comment)
    monkeypatch.setattr(gate1, "ROOT", tmp_path)
    monkeypatch.setenv("AGR_JOB", job.name)
    return gate1, job, parts, record_path, record, comment


@pytest.mark.parametrize("scenario", ["ground-npm", "ground-vpm", "ucx", "maf", "flora", "unknown"])
def test_uncovered_cells_are_explicit(gate_job, scenario, capsys, sign_gate1):
    from io import BytesIO
    from PIL import Image

    gate1, job, parts, path, record, comment = gate_job
    request = job / "gate1/request.json"
    old_digest = hashlib.sha256(request.read_bytes()).hexdigest()
    request.write_text(json.dumps({"scenario": scenario, "stage": "body", "goal": "model"}), encoding="utf-8")
    image = BytesIO()
    Image.new("RGB", (1, 1)).save(image, format="PNG")
    (job / "gate1/first-fragment.png").write_bytes(image.getvalue())
    new_sheet = hashlib.sha256(image.getvalue()).hexdigest()
    comment["body"] = comment["body"].replace(record["sheet_sha256"], new_sheet).replace(
        old_digest, hashlib.sha256(request.read_bytes()).hexdigest())
    record["sheet_sha256"] = new_sheet
    path.write_text(json.dumps(record), encoding="utf-8")
    sign_gate1(job)
    if scenario == "unknown":
        assert not gate1.gate1_confirmed(job)
    else:
        gate1.require_write(job.name)
        assert "proposal_check: not_covered" in capsys.readouterr().err
        (job / "gate1/first-fragment.png").write_bytes(image.getvalue() + b" ")
        assert not gate1.gate1_confirmed(job)


def test_covered_cell_requires_current_stage_sheet_and_checker(gate_job, monkeypatch, sign_gate1):
    gate1, job, _, path, record, _ = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    sign_gate1(job)
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "dt_ai.parts.proposal_check", None)
        assert not gate1.gate1_confirmed(job)
    monkeypatch.setattr(sys.modules["dt_ai.intake.stage_sheet"], "validate_sheet", lambda *a: {"sha256": "b" * 64})
    assert not gate1.gate1_confirmed(job)


def test_confirmation_lifecycle(gate_job, monkeypatch, sign_gate1):
    gate1, job, parts, record_path, record, comment = gate_job
    assert not gate1.gate1_confirmed(job)
    record_path.write_text(json.dumps(dict(record, status="local", project_ref=None)), encoding="utf-8")
    assert not gate1.gate1_confirmed(job)
    record_path.write_text(json.dumps(record), encoding="utf-8")
    sign_gate1(job)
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


def test_owner_comment_without_personal_signature_cannot_grant_write(gate_job):
    gate1, job, _, path, record, _ = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(gate1.Gate1Refused, match="подпис"):
        gate1.require_write(job.name)


def test_writer_cannot_target_trust_anchor(gate_job, sign_gate1):
    gate1, job, _, record_path, record, _ = gate_job
    record_path.write_text(json.dumps(record), encoding="utf-8")
    sign_gate1(job)
    pin = gate1.ROOT / gate1.OWNER_KEY
    assert gate1.gate1_confirmed(job)
    for target in (pin, pin.parent, pin.parent.parent):
        with pytest.raises(gate1.Gate1Refused, match="protected job evidence"):
            gate1.require_write(job.name, outputs=(target,))


@pytest.mark.parametrize("mutation", ["missing-pin", "garbage-pin", "wrong-key", "truncated", "corrupt",
                                      "record-bytes", "request-bytes", "other-job", "during-check"])
def test_personal_signature_is_bound_to_current_job_and_inputs(gate_job, sign_gate1, monkeypatch, mutation):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    gate1, job, _, record_path, record, comment = gate_job
    record_path.write_text(json.dumps(record), encoding="utf-8")
    sign_gate1(job)
    assert gate1.gate1_confirmed(job)
    sig, pin, request = job / gate1.SIGNATURE, gate1.ROOT / gate1.OWNER_KEY, job / "gate1/request.json"
    originals = {p: p.read_bytes() for p in (sig, pin, request, record_path)}
    reason = "подпис"
    if mutation == "missing-pin":
        pin.unlink()
    elif mutation == "garbage-pin":
        pin.write_bytes(b"not a key")
    elif mutation == "wrong-key":
        pin.write_bytes(Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    elif mutation == "truncated":
        sig.write_bytes(originals[sig][:-1])
    elif mutation == "corrupt":
        sig.write_bytes(bytes([originals[sig][0] ^ 1]) + originals[sig][1:])
    elif mutation == "record-bytes":
        record_path.write_bytes(originals[record_path] + b"\n")
    elif mutation == "request-bytes":
        request.write_bytes(originals[request] + b"\n")
    elif mutation == "other-job":
        other = job.with_name("other-job")
        shutil.copytree(job, other)
        with pytest.raises(gate1.Gate1Refused, match=reason):
            gate1.require_write(other.name)
        return
    else:
        def mutate_during_lookup(_):
            sig.write_bytes(b"tampered")
            return comment
        monkeypatch.setattr(gate1, "_issue_comment", mutate_during_lookup)
        reason = "изменились во время проверки"
    with pytest.raises(gate1.Gate1Refused, match=reason):
        gate1.require_write(job.name)
    monkeypatch.setattr(gate1, "_issue_comment", lambda _: comment)
    for path, original in originals.items():
        if not path.exists() or path.read_bytes() != original:
            path.write_bytes(original)
    assert gate1.gate1_confirmed(job)


def test_operator_signing_command_round_trip(gate_job):
    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("operator OpenSSL CLI not installed")
    assert openssl is not None
    gate1, job, _, record_path, record, _ = gate_job
    record_path.write_text(json.dumps(record), encoding="utf-8")
    private_key, payload, pin = job.parent / "ephemeral.pem", job.parent / "payload.txt", gate1.ROOT / gate1.OWNER_KEY
    pin.parent.mkdir(parents=True)
    subprocess.run([openssl, "genpkey", "-algorithm", "ED25519", "-out", str(private_key)], check=True)
    subprocess.run([openssl, "pkey", "-in", str(private_key), "-pubout", "-out", str(pin)], check=True)
    result = subprocess.run([sys.executable, "-m", "dt_ai.parts.gate1", "--signature-payload", str(job)],
                            capture_output=True, check=True)
    assert result.stdout.splitlines() == [b"agr-gate1-project/1", b"artsafro/AGR-DigitalTwin-pilot", job.name.encode(),
                                         hashlib.sha256(record_path.read_bytes()).hexdigest().encode(),
                                         hashlib.sha256((job / "gate1/request.json").read_bytes()).hexdigest().encode()]
    payload.write_bytes(result.stdout)
    subprocess.run([openssl, "pkeyutl", "-sign", "-inkey", str(private_key), "-rawin", "-in", str(payload),
                    "-out", str(job / gate1.SIGNATURE)], check=True)
    assert gate1.gate1_confirmed(job)


@pytest.mark.parametrize("result", [{}, {"status": "fail"}, {"status": "pass", "parts_sha256": "b" * 64}])
def test_checker_refusal_is_not_approval(gate_job, monkeypatch, result, sign_gate1):
    gate1, job, _, path, record, _ = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    sign_gate1(job)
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
def test_bad_records(gate_job, field, value, sign_gate1):
    gate1, job, _, path, record, _ = gate_job
    path.write_text(value if field is None else json.dumps(dict(record, **{field: value})), encoding="utf-8")
    sign_gate1(job)  # Invalid content must fail even when its exact bytes are signed.
    assert not gate1.gate1_confirmed(job)


@pytest.mark.parametrize("mutation", ["author", "association", "url", "not-accept", "other-job", "wrong-sheet"])
def test_project_proof_not_a_local_assertion(gate_job, mutation, sign_gate1):
    gate1, job, _, path, record, comment = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    sign_gate1(job)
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
