"""new-case: fail-closed VPM OKS delivery-export receipts on synthetic scene evidence."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sysconfig
from pathlib import Path

import numpy as np
import pytest

from dt_ai.cli import agr
from dt_ai.core import blender_runner
from dt_ai.ops import xview_gate


def invoke(scene, out, capsys):
    code = agr.main(["delivery-export", str(scene), "--out", str(out)])
    return code, json.loads(capsys.readouterr().out)


def invoke_console(scene, out, *extra):
    agr_exe = Path(sysconfig.get_path("scripts")) / ("agr.exe" if os.name == "nt" else "agr")
    return subprocess.run([str(agr_exe), "delivery-export", str(scene), "--out", str(out), *extra],
                          cwd=scene.parent, capture_output=True, text=True, timeout=120)


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "working.blend"
    path.write_bytes(b"synthetic scene bytes; substitute only the Blender reader")
    return path


@pytest.fixture
def mesh_reader(monkeypatch):
    vertices = np.array([(0., 0., 0.), (1., 0., 0.), (1., 1., 0.), (0., 1., 0.), (-1., .5, 0.)])
    state = {"name": "SM_Test_Main", "vertices": vertices, "faces": [(0, 1, 2, 3)],
             "calls": [], "manifest": {}, "extra_parts": [], "after_read": None}

    def read(script, args, *, output_json, **_kwargs):
        state["calls"].append(script.name)
        assert not output_json.exists()
        assert output_json.parent != args[0].parent
        name, faces = state["name"], state["faces"]
        if script.name == "master_topology_dump.py":
            manifest = {"objects": [{"name": name, "face_degrees": list(map(len, faces))}],
                        "dropped": [], "blender": "test reader"}
        else:
            parts = [xview_gate.Part(name, state["vertices"], tuple(faces), np.zeros(3)), *state["extra_parts"]]
            xview_gate.save_npz(args[1], parts)
            manifest = {"objects": [{"name": p.name} for p in parts], "dropped": [], "unit_scale": 1.0,
                        "unit_system": "METRIC", "blender": "test reader"}
        manifest.update(state["manifest"].get(script.name, {}))
        if state["after_read"] is not None:
            state["after_read"](script.name)
        return manifest

    monkeypatch.setattr(blender_runner, "run_blender", read)
    return state


def test_checks_pass_but_export_requires_max(source, mesh_reader, capsys):
    out = source.with_name("new-delivery")
    stale = source.with_suffix(".report.json")
    stale.write_text('{"status":"pass","passed":true}')
    foreign_partial = source.with_suffix(".partial")
    foreign_partial.write_bytes(b"foreign")
    original = source.read_bytes()
    for attempt in range(3):
        if attempt == 1:
            mesh_reader["faces"] = [(0, 1, 2, 3, 4)]
        elif attempt == 2:
            mesh_reader["faces"] = [(0, 1, 2, 3)]
        code, receipt = invoke(source, out, capsys)
        assert code == (1 if attempt == 1 else 2)
        assert receipt["code"] == ("check_failed" if attempt == 1 else "max_required")
        assert receipt["status"] == "fail"
        assert receipt["input"]["sha256"] == hashlib.sha256(original).hexdigest()
        assert receipt["output"]["sha256"] is None
        assert receipt["checks"]["master_topology"]["status"] == ("fail" if attempt == 1 else "pass")
        assert receipt["checks"]["xview"]["status"] == "pass"
        assert not out.exists()
    assert mesh_reader["calls"] == ["master_topology_dump.py", "xview_dump.py"] * 3
    assert source.read_bytes() == original
    assert stale.read_text() == '{"status":"pass","passed":true}'
    assert foreign_partial.read_bytes() == b"foreign"


@pytest.mark.parametrize("defect", ["ngon", "vertex_threshold"])
def test_existing_gates_refuse(source, mesh_reader, capsys, defect):
    if defect == "ngon":
        mesh_reader["faces"] = [(0, 1, 2, 3, 4)]
        failed = "master_topology"
    else:
        mesh_reader["vertices"][1] = (0.002, 0., 0.)
        failed = "xview"
    out = source.with_name("out")
    code, receipt = invoke(source, out, capsys)
    assert code == 1 and receipt["code"] == "check_failed" and failed in receipt["reason"]
    assert receipt["checks"][failed]["status"] == "fail"
    assert receipt["output"]["sha256"] is None and not out.exists()
    assert mesh_reader["calls"] == ["master_topology_dump.py", "xview_dump.py"]


@pytest.mark.parametrize("case", ["empty", "partial", "nan", "inf", "duplicate", "unsupported", "partial_xview"])
def test_incomplete_measurement_refuses(source, mesh_reader, capsys, case):
    if case == "empty":
        mesh_reader["faces"] = []
    elif case == "partial":
        mesh_reader["manifest"]["master_topology_dump.py"] = {"objects": [{"name": "SM_Test_Main"}]}
    elif case in {"nan", "inf"}:
        mesh_reader["vertices"][1, 0] = float(case)
    elif case == "duplicate":
        mesh_reader["extra_parts"] = [xview_gate.Part(mesh_reader["name"], mesh_reader["vertices"],
                                                     tuple(mesh_reader["faces"]), np.zeros(3))]
    elif case == "partial_xview":
        mesh_reader["manifest"]["xview_dump.py"] = {"objects": []}
    else:
        source = source.rename(source.with_suffix(".npz"))
    out = source.with_name("out")
    code, receipt = invoke(source, out, capsys)
    assert code != 0 and receipt["status"] in {"fail", "error"}
    assert receipt["code"] in {"check_failed", "check_error", "invalid_input"}
    assert receipt["reason"] and not out.exists()


def test_changed_source_refuses(source, mesh_reader, capsys):
    mesh_reader["after_read"] = lambda name: source.write_bytes(b"changed") if name.startswith("xview") else None
    out = source.with_name("out")
    code, receipt = invoke(source, out, capsys)
    assert code != 0 and receipt["code"] == "source_changed"
    assert receipt["output"]["sha256"] is None and not out.exists()
    assert source.read_bytes() == b"changed"


@pytest.mark.parametrize("field,value", [("sha256", "0" * 64), ("status", "not_run"), ("status", True)])
def test_stale_or_unmeasured_check_refuses(source, mesh_reader, capsys, monkeypatch, field, value):
    from dt_ai.cli import delivery_export

    real_check = delivery_export._master_check

    def invalid_check(*args):
        result = real_check(*args)
        target = result["input"] if field == "sha256" else result
        target[field] = value
        return result

    monkeypatch.setattr(delivery_export, "_master_check", invalid_check)
    out = source.with_name("out")
    code, receipt = invoke(source, out, capsys)
    assert code == 2 and receipt["code"] == "check_error"
    assert receipt["checks"]["master_topology"]["status"] == "error"
    assert receipt["checks"]["xview"]["status"] == "pass" and not out.exists()


@pytest.mark.parametrize("kind", ["same", "hardlink", "existing_partial"])
def test_output_aliases_are_untouched(source, mesh_reader, capsys, kind):
    out = source if kind == "same" else source.with_suffix(".partial")
    if kind == "hardlink":
        os.link(source, out)
    elif kind == "existing_partial":
        out.write_bytes(b"foreign partial")
    before = source.read_bytes(), out.read_bytes()
    code, receipt = invoke(source, out, capsys)
    assert code == 2 and receipt["code"] == "invalid_output"
    assert (source.read_bytes(), out.read_bytes()) == before and mesh_reader["calls"] == []


def test_max_refusal_in_fresh_process(tmp_path):
    scene, out = tmp_path / "working.max", tmp_path / "export"
    scene.write_bytes(b"synthetic refusal witness")
    proc = invoke_console(scene, out)
    receipt = json.loads(proc.stdout)
    assert proc.returncode == 2 and receipt["code"] == "max_required"
    assert receipt["input"]["sha256"] == hashlib.sha256(scene.read_bytes()).hexdigest()
    assert "3ds Max" in receipt["reason"] and "01:00" in receipt["reason"]
    assert receipt["output"]["sha256"] is None and not out.exists()


def test_duplicate_input_argument_refuses(tmp_path):
    scene, out = tmp_path / "working.max", tmp_path / "export"
    scene.write_bytes(b"synthetic source")
    proc = invoke_console(scene, out, str(scene))
    assert proc.returncode == 2 and "unrecognized arguments" in proc.stderr
    assert not out.exists() and scene.read_bytes() == b"synthetic source"


def test_native_blender_clean_master(tmp_path):
    if not Path(blender_runner.blender_executable()).is_file():
        pytest.skip("pinned Blender is unavailable")
    scene, out = tmp_path / "synthetic.blend", tmp_path / "export"
    build = tmp_path / "make_fixture.py"
    build.write_text('import bpy, sys\n'
                     'bpy.ops.wm.read_factory_settings(use_empty=True)\n'
                     'bpy.ops.mesh.primitive_plane_add(size=2)\n'
                     'bpy.context.object.name = "SM_Test_Main"\n'
                     'bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])\n', encoding="utf-8")
    blender_runner.run_blender(build, [scene], outputs=[scene], log_path=tmp_path / "fixture.log", timeout=60)
    proc = invoke_console(scene, out)
    receipt = json.loads(proc.stdout)
    assert proc.returncode == 2 and receipt["code"] == "max_required", receipt
    assert all(result["status"] == "pass" for result in receipt["checks"].values())
    assert not out.exists()
