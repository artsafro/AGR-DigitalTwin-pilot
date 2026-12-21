"""Pattern: new-case. Operator-only copy and hash-bound diagnostics on staged relief."""
import json
import os

import pytest

from dt_ai.cli import agr, core_mcp
from dt_ai.core.io import digest, json_bytes, read_json
from dt_ai.intake import dry_pass
from test_ground_repair import patch


def staged(tmp_path, monkeypatch, mesh):
    monkeypatch.setenv("AGR_INTAKE_ROOT", str(tmp_path))
    path = tmp_path / "inputs/mesh.json"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(json_bytes(mesh))
    return path, ["ground-repair-check", "inputs/mesh.json", "--sha256", digest(path.read_bytes()), "--tex-px", "2048"]


def test_copy_or_no_output(monkeypatch, tmp_path, capsys):
    src, args = staged(tmp_path, monkeypatch, patch())
    original = src.read_bytes()
    out = tmp_path / "previews/check.json"
    out.parent.mkdir()
    assert agr.main(args) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["status"] == "repaired" and "mesh" not in plan and not out.exists()
    write = [*args, "--out", str(out)]
    assert agr.main(write) == 0
    receipt = json.loads(capsys.readouterr().out)
    saved = out.read_bytes()
    assert receipt["candidate_sha256"] == digest(saved) == plan["candidate_sha256"]
    assert read_json(saved)["faces"] != patch()["faces"]
    assert agr.main(write) == 2 and out.read_bytes() == saved and src.read_bytes() == original
    src.write_bytes(original + b" ")
    assert agr.main(args) == 2


def test_unsafe_change_is_withheld(tmp_path, monkeypatch, capsys):
    mesh = patch()
    mesh["mat"] = [0, 1]
    src, args = staged(tmp_path, monkeypatch, mesh)
    out = tmp_path / "previews/check.json"
    out.parent.mkdir()
    assert agr.main([*args, "--out", str(out)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "review" and "candidate_sha256" not in report
    assert not out.exists() and read_json(src.read_bytes()) == mesh


def test_no_input_or_output_alias(tmp_path, monkeypatch):
    src, args = staged(tmp_path, monkeypatch, patch())
    for path in (src, tmp_path / "inputs/new.json", tmp_path / "jobs/job/parts.json"):
        assert agr.main([*args, "--out", str(path)]) == 2
    try:
        (tmp_path / "previews").symlink_to(src.parent, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation unavailable")
    assert agr.main([*args, "--out", str(tmp_path / "previews/out.json")]) == 2
    assert not (src.parent / "out.json").exists()
    os.link(src, src.with_name("hardlink"))
    assert agr.main(args) == 2


def test_mcp_checks_never_write(tmp_path, monkeypatch):
    src, args = staged(tmp_path, monkeypatch, patch())
    cmd = core_mcp.load_commands(dry_pass.CATALOG)["ground_repair_check"]
    params = dict(source=args[1], sha256=args[3], tex_px=2048)
    payload, error = core_mcp.execute(cmd, params)
    assert not error and payload["result"]["status"] == "repaired"
    for extra in (dict(out="preview.json"), dict(source="../mesh.json"), dict(model="--out")):
        assert core_mcp.execute(cmd, {**params, **extra})[1]
    assert list(tmp_path.rglob("*.json")) == [src]


def test_fbx_measurement_never_issues_a_geometry_verdict(tmp_path, monkeypatch, capsys):
    from dt_ai.cli import ground_repair_check

    monkeypatch.setenv("AGR_INTAKE_ROOT", str(tmp_path))
    fbx = tmp_path / "inputs/site.fbx"
    fbx.parent.mkdir()
    fbx.write_bytes(b"scene")
    sha = digest(fbx.read_bytes())
    args = ["ground-repair-check", "inputs/site.fbx", "--sha256", sha, "--tex-px", "512"]
    assert agr.main(args) == 2
    args += ["--model", "Relief"]
    assert agr.main([*args, "--out", str(tmp_path / "previews/forbidden.json")]) == 2
    capsys.readouterr()
    td = dict(source_sha256=sha, ok=False)
    monkeypatch.setattr(ground_repair_check, "check_fbx", lambda *a, **kw: td)
    assert agr.main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["scope"] == "texel-only" and report["status"] == "review"
    td.update(ok=True, source_sha256="1"*64)
    assert agr.main(args) == 2
