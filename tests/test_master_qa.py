"""new-case: read-only `agr master-qa` over the shared delivery pre-export core (#2379)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sysconfig
from pathlib import Path

import numpy as np
import pytest
from test_delivery_export import mesh_reader, source  # noqa: F401 - shared synthetic Blender reader fixtures

from dt_ai.cli import agr, delivery_export
from dt_ai.core import blender_runner
from dt_ai.ops import xview_gate


def snapshot(folder: Path) -> dict:
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def invoke(scene, capsys, scope="oks-vpm"):
    code = agr.main(["master-qa", str(scene), "--scope", scope])
    return code, json.loads(capsys.readouterr().out)


def invoke_console(scene, *args):
    exe = Path(sysconfig.get_path("scripts")) / ("agr.exe" if os.name == "nt" else "agr")
    return subprocess.run([str(exe), "master-qa", str(scene), *args], cwd=Path(scene).parent,
                          capture_output=True, text=True, timeout=300)


def test_pass_only_when_both_checks_pass_and_nothing_is_written(source, mesh_reader, capsys):
    stale = source.with_suffix(".report.json")
    stale.write_text('{"status":"fail"}')
    before = snapshot(source.parent)
    code, receipt = invoke(source, capsys)
    assert code == 0 and receipt["status"] == "pass" and receipt["code"] == "pass" and receipt["exit_code"] == 0
    assert receipt["command"] == "agr master-qa"
    assert receipt["scope"] == {"cell": "oks-vpm", "stage": "master-qa", "xview_profile": "VPM-OKS"}
    assert receipt["input"] == {"path": str(source.resolve()), "sha256": hashlib.sha256(before[source.name]).hexdigest()}
    assert {name: data["status"] for name, data in receipt["checks"].items()} == {"master_topology": "pass",
                                                                                 "xview": "pass"}
    assert mesh_reader["calls"] == ["master_topology_dump.py", "xview_dump.py"]
    assert snapshot(source.parent) == before


@pytest.mark.parametrize("defect,failed", [("ngon", "master_topology"), ("vertex_threshold", "xview"),
                                           ("both", "master_topology")])
def test_either_failed_check_fails(source, mesh_reader, capsys, defect, failed):
    if defect in {"ngon", "both"}:
        mesh_reader["faces"] = [(0, 1, 2, 3, 4)]
    if defect in {"vertex_threshold", "both"}:
        mesh_reader["vertices"][1] = (0.002, 0., 0.)
    before = snapshot(source.parent)
    code, receipt = invoke(source, capsys)
    assert code == 1 and receipt["status"] == "fail" and receipt["code"] == "check_failed"
    assert receipt["checks"][failed]["status"] == "fail" and failed in receipt["reason"]
    assert snapshot(source.parent) == before


@pytest.mark.parametrize("case", ["empty", "partial", "nan", "inf", "duplicate", "partial_xview"])
def test_unmeasured_evidence_is_never_pass(source, mesh_reader, capsys, case):
    if case == "empty":
        mesh_reader["faces"] = []
    elif case == "partial":
        mesh_reader["manifest"]["master_topology_dump.py"] = {"objects": [{"name": "SM_Test_Main"}]}
    elif case in {"nan", "inf"}:
        mesh_reader["vertices"][1, 0] = float(case)
    elif case == "duplicate":
        mesh_reader["extra_parts"] = [xview_gate.Part(mesh_reader["name"], mesh_reader["vertices"],
                                                     tuple(mesh_reader["faces"]), np.zeros(3))]
    else:
        mesh_reader["manifest"]["xview_dump.py"] = {"objects": []}
    code, receipt = invoke(source, capsys)
    assert code != 0 and receipt["status"] in {"fail", "error"} and receipt["code"] != "pass" and receipt["reason"]


@pytest.mark.parametrize("field,value", [("sha256", "0" * 64), ("status", "not_run"), ("status", True)])
def test_stale_or_unmeasured_evidence_is_an_error(source, mesh_reader, capsys, monkeypatch, field, value):
    real_check = delivery_export._master_check

    def stale_check(*args):
        result = real_check(*args)
        (result["input"] if field == "sha256" else result)[field] = value
        return result

    monkeypatch.setattr(delivery_export, "_master_check", stale_check)
    code, receipt = invoke(source, capsys)
    assert code == 2 and receipt["status"] == "error" and receipt["code"] == "check_error"
    assert receipt["checks"]["master_topology"]["status"] == "error"
    assert receipt["checks"]["xview"]["status"] == "pass"


def test_source_changed_during_run(source, mesh_reader, capsys):
    mesh_reader["after_read"] = lambda name: source.write_bytes(b"changed") if name.startswith("xview") else None
    code, receipt = invoke(source, capsys)
    assert code == 2 and receipt["status"] == "error" and receipt["code"] == "source_changed"


def test_uses_the_shared_pre_export_core(source, monkeypatch, capsys):
    calls = []

    def core(src, digest, *, profile):
        assert profile == "VPM-OKS"
        calls.append((src, digest))
        return 1, "check_failed", "sentinel", {"master_topology": {"status": "fail"}, "xview": {"status": "pass"}}

    monkeypatch.setattr(delivery_export, "pre_export_checks", core)
    code, receipt = invoke(source, capsys)
    assert code == 1 and receipt["reason"] == "sentinel" and calls == [(source.resolve(), receipt["input"]["sha256"])]


@pytest.mark.parametrize("case", ["missing", "empty", "unsupported", "directory"])
def test_invalid_input_refuses_without_checks(tmp_path, mesh_reader, capsys, case):
    scene = tmp_path / {"unsupported": "scene.npz", "directory": "dir.fbx"}.get(case, "scene.fbx")
    if case == "empty":
        scene.write_bytes(b"")
    elif case == "unsupported":
        scene.write_bytes(b"x")
    elif case == "directory":
        scene.mkdir()
    code, receipt = invoke(scene, capsys)
    assert code == 2 and receipt["status"] == "error" and receipt["code"] == "invalid_input"
    assert mesh_reader["calls"] == [] and all(c["status"] == "not_run" for c in receipt["checks"].values())


@pytest.mark.parametrize("scope", ["", "oks-npm-lite", "OKS-VPM", "VPM-OKS", None, ["oks-vpm"]])
def test_scope_is_explicit_and_typed(source, mesh_reader, scope):
    from dt_ai.cli import master_qa

    code, receipt = master_qa.run(str(source), scope)
    assert code == 2 and receipt["status"] == "error" and receipt["code"] == "invalid_scope"
    assert mesh_reader["calls"] == []


def test_missing_scope_is_a_usage_error_in_fresh_process(source):
    proc = invoke_console(source)
    assert proc.returncode == 2 and "--scope" in proc.stderr and not proc.stdout


def test_max_master_requires_native_dcc_in_fresh_process(tmp_path):
    scene = tmp_path / "working.max"
    scene.write_bytes(b"synthetic Max master")
    proc = invoke_console(scene, "--scope", "oks-vpm")
    receipt = json.loads(proc.stdout)
    assert proc.returncode == 2 and receipt["status"] == "error" and receipt["code"] == "max_required"
    assert "3ds Max" in receipt["reason"] and all(c["status"] == "not_run" for c in receipt["checks"].values())
    assert receipt["input"]["sha256"] == hashlib.sha256(b"synthetic Max master").hexdigest()
    assert snapshot(tmp_path) == {"working.max": b"synthetic Max master"}


def _blend(tmp_path, name, ngon):
    scene = tmp_path / name
    build = tmp_path / f"make_{scene.stem}.py"
    shape = ("bpy.ops.mesh.primitive_circle_add(vertices=6, fill_type='NGON')" if ngon
             else "bpy.ops.mesh.primitive_plane_add(size=2)")
    build.write_text("import bpy, sys\nbpy.ops.wm.read_factory_settings(use_empty=True)\n"
                     f"{shape}\nbpy.context.object.name = 'SM_Test_Main'\n"
                     "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])\n", encoding="utf-8")
    blender_runner.run_blender(build, [scene], outputs=[scene], log_path=tmp_path / f"{scene.stem}.log", timeout=60)
    build.unlink()
    return scene


def test_native_blender_pass_and_fail_in_fresh_process(tmp_path):
    if not Path(blender_runner.blender_executable()).is_file():
        pytest.skip("pinned Blender is unavailable")
    for name, ngon, exit_code in [("clean.blend", False, 0), ("ngon.blend", True, 1)]:
        scene = _blend(tmp_path, name, ngon)
        before = snapshot(tmp_path)
        proc = invoke_console(scene, "--scope", "oks-vpm")
        receipt = json.loads(proc.stdout)
        assert proc.returncode == exit_code == receipt["exit_code"], receipt
        assert receipt["status"] == ("pass" if exit_code == 0 else "fail")
        assert receipt["checks"]["master_topology"]["status"] == receipt["status"]
        assert snapshot(tmp_path) == before

def test_npm_xview_receives_the_npm_profile(source, mesh_reader, capsys, monkeypatch):
    profiles = []
    run = xview_gate.run

    def observe(*args, **kwargs):
        profiles.append(kwargs["profile"])
        return run(*args, **kwargs)

    monkeypatch.setattr(xview_gate, "run", observe)
    code, receipt = invoke(source, capsys, scope="oks-npm")
    assert code == 0 and receipt["scope"]["xview_profile"] == "NPM-OKS"
    assert profiles == ["NPM-OKS"]
