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
    ("tools/export/export_mesh_blender.py", ["dump.json", "review.blend", "main.fbx"]),
    ("tools/export/export_modules_blender.py", ["modules.json", "modules.blend"]),
    ("tools/blender/npm_ids.py", ["apply", "source.fbx", "ids.blend", "--assignments", "assignments.json"]),
    ("tools/materials/finish_trial_blender.py", ["source.blend", "request.json", "trial"]),
    ("tools/methods/body/decor_blender.py", ["apply", "source.blend", "body.blend", "packet.json", "out"]),
])
def test_direct_blender_writers_stop_before_host_import(tmp_path, script, paths):
    result = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / script), "--", *paths],
                            cwd=tmp_path, capture_output=True, encoding="utf-8", check=False)
    assert result.returncode != 0 and STOP in result.stderr
    assert not list(tmp_path.iterdir())


def test_max_batch_export_does_not_load_scene_without_confirmation(tmp_path, monkeypatch):
    import runpy

    out = tmp_path / "out"
    scene = tmp_path / "working.max"
    scene.write_bytes(b"fixture; not a native scene")
    request = tmp_path / "request.json"
    request.write_text(json.dumps(dict(scene=str(scene), format="fbx", nodes=[], out_dir=str(out),
                                      log_path=str(out / "run.jsonl"))), encoding="utf-8")
    fake = ModuleType("pymxs")
    calls = []

    def load(*args, **kwargs):
        calls.append(args)
        raise AssertionError("must not load a scene")

    from types import SimpleNamespace
    fake.runtime = SimpleNamespace(loadMaxFile=load)
    monkeypatch.setitem(sys.modules, "pymxs", fake)
    monkeypatch.setenv("AGR_BATCH_EXPORT_REQUEST", str(request))
    monkeypatch.delenv("AGR_JOB", raising=False)
    with pytest.raises(SystemExit, match="Gate 1"):
        runpy.run_path(str(ROOT / "tools/export/batch_export_max.py"), run_name="__main__")
    assert not calls and not out.exists()


@pytest.mark.parametrize("writer", ["flora-light", "body-cleanup", "body-blender"])
def test_native_writer_admission_missing_granted_and_revoked(tmp_path, monkeypatch,
                                                             admitted_writer_inprocess_dcc, writer):
    import runpy
    from types import SimpleNamespace

    from dt_ai.parts.gate1 import Gate1Refused
    from tools.flora.build_flora_npm_light import max_stage

    class HostReached(BaseException):
        pass

    class Host:
        def __getattr__(self, name):
            raise HostReached

    monkeypatch.setitem(sys.modules, "pymxs", SimpleNamespace(runtime=Host()))
    monkeypatch.setitem(sys.modules, "bpy", SimpleNamespace(ops=Host(), app=SimpleNamespace(version_string="fake")))
    monkeypatch.setitem(sys.modules, "bmesh", ModuleType("bmesh"))
    monkeypatch.setitem(sys.modules, "mathutils", SimpleNamespace(Vector=object()))
    monkeypatch.setitem(sys.modules, "mathutils.geometry", SimpleNamespace(tessellate_polygon=object()))
    source = tmp_path / "source.json"
    source.write_bytes(b'{"vertices":[],"faces":[]}')
    result = tmp_path / "report.json"

    def native():
        if writer == "flora-light":
            max_stage(dict(action="build", copy=str(source), stage=str(tmp_path / "stage"),
                           species=[{"objects": {"NPM": "Species"}}], result=str(result)))
        elif writer == "body-cleanup":
            runpy.run_path(str(ROOT / "tools/methods/body/max_cleanup_pymxs.py"), init_globals={
                "CONFIG": dict(src=str(source), out=str(tmp_path / "out.fbx"), report=str(result))})
        else:
            script = ROOT / "tools/methods/body/body_blender.py"
            monkeypatch.setattr(sys, "argv", [str(script), "--", "export-mesh", str(source),
                                              str(tmp_path / "out.fbx"), "Example_Main"])
            runpy.run_path(str(script), run_name="__main__")

    job = os.environ["AGR_JOB"]
    with monkeypatch.context() as patch:
        patch.delenv("AGR_JOB")
        with pytest.raises((Gate1Refused, SystemExit), match="Gate 1"):
            native()
    assert set(tmp_path.iterdir()) == {source}
    with pytest.raises(HostReached):
        native()
    parts = admitted_writer_inprocess_dcc / "jobs" / job / "parts.json"
    parts.write_bytes(parts.read_bytes() + b"\n")
    with pytest.raises((Gate1Refused, SystemExit), match="Gate 1"):
        native()
    assert set(tmp_path.iterdir()) == {source}


@pytest.mark.parametrize("writer", ["flora-library", "flora-rebind", "body-benchmark", "maf-colour"])
def test_additional_native_writer_routes_refuse_before_staging(tmp_path, monkeypatch, writer):
    import runpy
    from types import SimpleNamespace

    from dt_ai.parts.gate1 import Gate1Refused

    class Host:
        def __getattr__(self, key):
            pytest.fail(f"reached Max runtime: {key}")

    monkeypatch.setitem(sys.modules, "pymxs", SimpleNamespace(runtime=Host()))
    monkeypatch.delenv("AGR_JOB", raising=False)
    source = tmp_path / "source.max"
    source.write_bytes(b"synthetic source")
    target = tmp_path / "out"
    report = tmp_path / "report.json"
    if writer == "flora-library":
        from tools.flora.build_flora_library_max import assemble

        def run():
            assemble(dict(catalogue=str(source), audit=str(source), scenes={}, copy_sha256={},
                          out_dir=str(target), report=str(report)))
    elif writer == "flora-rebind":
        from tools.flora.rebind_flora_library_maps import run_in_max

        request = tmp_path / "request.json"
        request.write_text(json.dumps(dict(output=str(target), report=str(report),
                                           protected=[str(source)], bindings=[])), encoding="utf-8")

        def run():
            run_in_max(str(request))
    elif writer == "maf-colour":
        set_path = tmp_path / "set.json"
        set_path.write_text(json.dumps({"positions": [{"set_id": "fixture", "npm": {"fbx": str(source)},
                                                       "vpm": {"fbx": str(source)}}]}), encoding="utf-8")
        request_text = json.dumps(dict(ids=str(ROOT / "library/maf/material_ids_v006.json"),
                                       set=str(set_path), out_dir=str(target), report=str(report)))
        read_text = Path.read_text

        def read(path, *args, **kwargs):
            if path == Path(r"C:\x\889-maf-colour-zones\apply-job.json"):
                return request_text
            return read_text(path, *args, **kwargs)

        def run():
            with monkeypatch.context() as patch:
                patch.setattr(Path, "read_text", read)
                runpy.run_path(str(ROOT / "tools/review/maf_colour_apply_max.py"), run_name="__main__")
    else:
        launch = runpy.run_path(str(ROOT / "tools/methods/body/run_benchmarks.py"))["_max"]
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("launched DCC"))

        def run():
            launch(source, target, report)

    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    with pytest.raises((Gate1Refused, SystemExit), match="Gate 1"):
        run()
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_package_cli_unbound(tmp_path):
    output = tmp_path / "out.zip"
    result = subprocess.run([sys.executable, "-X", "utf8", "-m", "dt_ai.cli.agr", "package", "triangulate",
                             "--in", str(tmp_path / "input.zip"), "--out", str(output)],
                            capture_output=True, encoding="utf-8", check=False)
    assert result.returncode != 0
    assert STOP in result.stderr
    assert not output.exists()


@pytest.mark.parametrize("route", ["volume", "placement", "ucx-resolve", "ucx-passage", "npm-prepare", "ground-bind",
                                  "body-shell", "exterior", "course-grid", "maf-site", "maf-bench", "profile-export",
                                  "forma-maf", "split-candidate", "kpp1-vpm", "kpp1-npm", "tec26-vpm",
                                  "roof-library", "window-library"])
def test_native_stage_routes_refuse_before_open_or_staging(tmp_path, monkeypatch, route, capfd):
    import runpy

    source = tmp_path / "source.json"
    source.write_bytes(b"{}")
    out = tmp_path / "out"
    fake = ModuleType("bpy")  # Any attempted scene access fails; no DCC executable is contacted.
    from types import SimpleNamespace
    vars(fake)["app"] = SimpleNamespace(background=True, version=(5, 1, 2))
    monkeypatch.setitem(sys.modules, "bpy", fake)
    monkeypatch.setitem(sys.modules, "bmesh", ModuleType("bmesh"))
    mathutils = ModuleType("mathutils")
    vars(mathutils).update(Matrix=object(), Vector=object())
    monkeypatch.setitem(sys.modules, "mathutils", mathutils)
    kdtree = ModuleType("mathutils.kdtree")
    vars(kdtree)["KDTree"] = object()
    monkeypatch.setitem(sys.modules, "mathutils.kdtree", kdtree)
    monkeypatch.delenv("AGR_JOB", raising=False)
    plan = tmp_path / "plan.json"
    if route == "course-grid":
        plan.write_text(json.dumps({"schema": "course-grid-native-finalize/1",
                                    "source_scene": {"path": str(source)}}), encoding="utf-8")
    if route == "profile-export":
        plan.write_text(json.dumps(dict(source_blend=str(source), output_dir=str(out), atlas=str(source),
                                       operation="export")), encoding="utf-8")
    if route == "split-candidate":
        out = tmp_path.with_name(tmp_path.name + "-out")
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    scripts = {
        "volume": ("tools/methods/body/volume_body_blender.py", [source, out]),
        "placement": ("tools/blender/placement_instance.py", ["instance", source, source, out, out / "report.json"]),
        "ucx-resolve": ("tools/blender/ucx_resolve.py", [source, out.with_suffix(".fbx")]),
        "ucx-passage": ("tools/blender/ucx_cut_passage.py", [tmp_path / "source.blend", source, out.with_suffix(".blend")]),
        "npm-prepare": ("tools/blender/vpm_to_npm_bl.py", [tmp_path / "source.fbx", source, out]),
        "ground-bind": ("tools/materials/bind_ground_textures_blender.py", ["bind", tmp_path / "source.fbx", source, out.with_suffix(".fbx")]),
        "body-shell": ("tools/body_shell_blender.py", [tmp_path]),
        "exterior": ("tools/exterior_adapter_blender.py", [tmp_path]),
        "course-grid": ("tools/blender/course_grid_finalize.py", ["--plan", plan, "--output", out]),
        "maf-site": ("tools/blender/maf_site_set_build.py", [source, source, source, out]),
        "maf-bench": ("tools/blender/maf_gen_bench_build.py", [source, source, source, source, out]),
        "profile-export": ("tools/export_profile_snapshot.py", [plan]),
        "forma-maf": ("tools/blender/forma_maf_native.py", [source, plan, out, out.with_suffix('.json'), out.with_suffix('.npz')]),
        "split-candidate": ("tools/blender/split_welded_parts_candidate.py", [source, out, "35"]),
        "kpp1-vpm": ("jobs/KPP1/scripts/export_vpm.py", [source, out]),
        "kpp1-npm": ("jobs/KPP1/scripts/export_npm.py", [source, tmp_path / "atlas", out]),
        "tec26-vpm": ("jobs/TEC26-OKS/scripts/export_vpm.py", [source, out]),
        "roof-library": ("tools/library/build_roof_blender.py", [ROOT, out, source]),
        "window-library": ("tools/library/build_windows_blender.py", [ROOT, out]),
    }
    script, args = scripts[route]
    monkeypatch.setattr(sys, "argv", [script, "--", *map(str, args)])
    with pytest.raises(SystemExit, match="Gate 1"):
        runpy.run_path(str(ROOT / script), run_name="__main__")
    assert STOP in capfd.readouterr().err
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before
    assert not out.exists()


def test_max_export_commit_checks_gate_before_scene_inventory(tmp_path, monkeypatch):
    import runpy

    runtime = runpy.run_path(str(ROOT / "adapters/max/agr_tools/runtime.py"))
    commit = runtime["export_commit"]
    monkeypatch.delenv("AGR_JOB", raising=False)
    monkeypatch.setitem(commit.__globals__, "_targets", lambda nodes: nodes)
    monkeypatch.setitem(commit.__globals__, "_max_source", lambda: tmp_path / "source.max")
    monkeypatch.setitem(commit.__globals__, "_export_scene", lambda *args: pytest.fail("scene inventory reached"))
    with pytest.raises(ValueError, match=STOP):
        commit([], {}, target=tmp_path / "out.fbx")
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("route", ["model.triangulate", "export.zip", "handoff.export"])
def test_max_panel_apply_stops_before_stage_glue(monkeypatch, route):
    import runpy
    from types import SimpleNamespace

    runtime = runpy.run_path(str(ROOT / "adapters/max/agr_tools/runtime.py"))
    dispatch = runtime["_dispatch_edit"]
    scope = dispatch.__globals__
    edit = SimpleNamespace(MODES=("preview", "apply"), check_preview=lambda *args: None)
    monkeypatch.delenv("AGR_JOB", raising=False)
    monkeypatch.setitem(scope, "_edit_core", lambda: edit)
    table = next(runtime[f"EDITS_{v}"] for v in ("080", "090", "100") if route in runtime[f"EDITS_{v}"])
    fake_glue = SimpleNamespace(**{table[route][1]: lambda *args: pytest.fail("stage glue reached")})
    monkeypatch.setitem(scope, "_load_core", lambda *args: fake_glue)
    with pytest.raises(ValueError, match=STOP):
        dispatch(table, (), {}, "#2276", route, "apply", {"plan": {}}, [], None)


@pytest.mark.parametrize("alias", ["input", "other-output"])
def test_output_alias_is_refused_even_with_confirmation(tmp_path, gate_job, alias):
    from dt_ai.parts import gate1

    _, job, _, record_path, record = gate_job
    record_path.write_text(json.dumps(record), encoding="utf-8")
    assert gate1.gate1_confirmed(job)
    source = tmp_path / "source.fbx"
    source.write_bytes(b"original")
    out = tmp_path / "out.fbx"
    outputs = (source.parent / "." / source.name,) if alias == "input" else (out, tmp_path / "unused" / ".." / out.name)
    with pytest.raises(gate1.Gate1Refused, match=STOP):
        gate1.require_write(job.name, source, outputs=outputs)
    assert source.read_bytes() == b"original"
    assert not out.exists()


def test_native_max_bridge_calls_checkout_owner_after_revocation(tmp_path, monkeypatch, admitted_writer_fixture):
    import runpy

    sandbox = admitted_writer_fixture
    shutil.copytree(ROOT / "src/dt_ai", sandbox / "src/dt_ai", ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setenv("AGR_TOOLS_REPO", str(sandbox))
    monkeypatch.setenv("AGR_PYTHON", sys.executable)
    runtime = runpy.run_path(str(ROOT / "adapters/max/agr_tools/runtime.py"))
    admit = runtime["_require_gate1"]
    target = tmp_path / "test.fbx"
    admit(outputs=(target,))
    with (sandbox / "jobs/test-writer/parts.json").open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(ValueError, match=STOP):
        admit(outputs=(target,))
    assert not target.exists()


def test_open_review_preflight_writes_nothing_without_gate(tmp_path, monkeypatch):
    from tools import open_review_scene

    source = tmp_path / "source.blend"
    source.write_bytes(b"BLENDER-v300" + b"\x00" * 32)
    output_root = tmp_path / "review"
    monkeypatch.delenv("AGR_JOB", raising=False)
    monkeypatch.setattr(open_review_scene, "choose_app", lambda *args: ("blender", "fixture"))
    with pytest.raises(ValueError, match="Gate 1"):
        open_review_scene.review(source, job="test", approved=False, root=output_root, prepare_only=True,
                                 executables={"blender": Path(sys.executable)})
    assert not output_root.exists()


@pytest.mark.parametrize("adapter", ["BatchAdapter", "LiveAdapter"])
def test_review_max_adapter_refuses_before_staging(tmp_path, monkeypatch, adapter):
    import importlib

    monkeypatch.syspath_prepend(str(ROOT / "tools/review"))
    max_adapter = importlib.import_module("max_adapter")
    source = tmp_path / "source.fbx"
    source.touch()
    output_root = tmp_path / "review"
    monkeypatch.delenv("AGR_JOB", raising=False)
    monkeypatch.setattr(max_adapter, "max_batch_path", lambda: Path(sys.executable))
    monkeypatch.setattr(max_adapter, "_call", lambda *_: pytest.fail("Max must not run"))
    with pytest.raises(ValueError, match="Gate 1"):
        getattr(max_adapter, adapter)().build(source, output_root / "copy.max", output_root / "preview.png")
    assert not output_root.exists()


@pytest.mark.parametrize(("profile", "extra"), [("npm", []), ("vpm", ["textures", "--no-geojson"])])
def test_package_profile_cli_unbound(tmp_path, profile, extra):
    result = subprocess.run([sys.executable, "-X", "utf8", "-m", "dt_ai.cli.agr", f"package-{profile}",
                             str(tmp_path / "package"), *extra], capture_output=True,
                            encoding="utf-8", check=False)
    assert result.returncode != 0 and STOP in result.stderr
    assert not list(tmp_path.iterdir())


def test_package_requires_gate(tmp_path, gate_job, capsys):
    from test_package_triangulate_2171 import fbx, pack

    _, job, parts, record_path, record = gate_job
    source = pack(tmp_path / "input.zip", **{"mesh.fbx": fbx()})
    original = source.read_bytes()
    output = tmp_path / "out.zip"
    args = ["package", "triangulate", "--in", str(source), "--out", str(output)]
    assert agr.main(args) == 2 and STOP in capsys.readouterr().err
    assert not output.exists()
    record_path.write_text(json.dumps(dict(record, status="local", project_ref=None)), encoding="utf-8")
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
    gate1, job, _, _, _ = gate_job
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

    gate1, job, _, _, _ = gate_job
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


def test_output_cannot_clobber_evidence_through_hardlink(tmp_path, gate_job):
    gate1, job, parts, path, record = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    assert gate1.gate1_confirmed(job)
    original = parts.read_bytes()
    alias = tmp_path / "output.fbx"
    os.link(parts, alias)
    with pytest.raises(gate1.Gate1Refused, match="hardlink"):
        gate1.require_write(job.name, outputs=(alias,))
    assert alias.read_bytes() == parts.read_bytes() == original


@pytest.mark.parametrize("kind,slug,permitted", [
    ("trainer", "kpp1-v004", True), ("trainer", "63b-stage1", False),
    ("research", "b01-fixture", True), ("research", "body-methods", True), ("research", "any-job", False),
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
        assert "not_applicable: " in capsys.readouterr().err
        with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
            gate1.require_write(job_id, outputs=(out,), allow_replay=False)
    else:
        with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
            gate1.require_write(job_id, outputs=(out,))
    for paths in [(), (root / "jobs" / job_id / "delivery.fbx",), (tmp_path / "delivery.fbx",)]:
        with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
            gate1.require_write(job_id, outputs=paths)
    (root / ".git/config").write_text('[remote "origin"]\n url = not-isolated\n', encoding="utf-8")
    with pytest.raises(gate1.Gate1Refused, match="Gate 1"):
        gate1.require_write(job_id, outputs=(out,))


@pytest.mark.parametrize("revoke_on_launch", [False, True])
def test_body_methods_research_launcher_checks_native_script_again(tmp_path, monkeypatch, capsys, revoke_on_launch):
    import runpy
    from types import SimpleNamespace

    from dt_ai.parts import gate1, gate1_host

    root = tmp_path / "wt"
    (root / ".git").mkdir(parents=True)
    (root / ".git/config").write_text("[core]\n bare = false\n", encoding="utf-8")
    job = root / "jobs/research-body-methods/gate1"
    job.mkdir(parents=True)
    receipt = job / "not-applicable.json"
    receipt.write_text('{"schema":"agr-gate1-not-applicable/1","kind":"research","id":"body-methods"}',
                       encoding="utf-8")
    source = tmp_path / "inputs/copy.fbx"
    source.parent.mkdir()
    source.write_bytes(b"synthetic copy")
    target = tmp_path / "built/body.fbx"
    target.parent.mkdir()
    report = target.with_suffix(".json")
    monkeypatch.setattr(gate1, "ROOT", root)
    monkeypatch.setenv("AGR_JOB", "research-body-methods")
    monkeypatch.setattr(gate1_host, "require_host_write", gate1.require_bound_write)
    launch = runpy.run_path(str(ROOT / "tools/methods/body/run_benchmarks.py"))["_max"]

    class HostReached(BaseException):
        pass

    class Host:
        def __getattr__(self, name):
            raise HostReached

    monkeypatch.setitem(sys.modules, "pymxs", SimpleNamespace(runtime=Host()))

    def run_generated(command, *, env, **kwargs):
        assert env["AGR_JOB"] == "research-body-methods"
        if revoke_on_launch:
            receipt.unlink()
        runpy.run_path(command[command.index("--file") + 1])

    monkeypatch.setattr(subprocess, "run", run_generated)
    expected = gate1.Gate1Refused if revoke_on_launch else HostReached
    with pytest.raises(expected):
        launch(source, target, report)
    assert capsys.readouterr().err.count("not_applicable: research") == (1 if revoke_on_launch else 2)
    assert not target.exists() and not report.exists() and source.read_bytes() == b"synthetic copy"


def test_real_stage_sheet_and_proposal_round_trip(tmp_path, monkeypatch):
    from importlib.util import find_spec
    from dt_ai.parts import gate1
    from test_modelling_plan_1896 import inputs
    if any(find_spec(p) is None for p in ("dt_ai.intake.stage_sheet", "dt_ai.parts.proposal_check")):
        pytest.xfail("#2283 and #2289 are not both on this checkout")
    from dt_ai.intake import stage_sheet

    sandbox = tmp_path
    tmp_path = sandbox / "jobs" / "integration"
    tmp_path.mkdir(parents=True)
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
    (sandbox / "schemas").mkdir()
    for name in ("Gate1Confirmation", "PartsList"):
        schema = f"schemas/{name}.schema.json"
        shutil.copyfile(ROOT / schema, sandbox / schema)
    monkeypatch.setattr(gate1, "ROOT", sandbox)
    monkeypatch.delenv("HERMES_KANBAN_TASK", raising=False)
    monkeypatch.delenv("HERMES_PROFILE", raising=False)
    monkeypatch.setenv("AGR_GATE1_WRITER", "human-client")
    # The external adapter only writes local; promote with the operator-side writer.
    promoted = gate1.promote_confirmation(tmp_path.name, ref)
    assert promoted == dict(record, status="project", project_ref=ref)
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


@pytest.mark.parametrize("mismatch", ["held-job", "held-scene", "held-output"])
def test_mcp_apply_rechecks_held_job_scene_and_output(gate_job, monkeypatch, mismatch):
    import anyio
    from agr_mcp.preview_store import PreviewStore
    from agr_mcp.server import build_server
    from mcp.shared.memory import create_connected_server_and_client_session

    gate1, job, _, path, record = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    assert gate1.gate1_confirmed(job)
    for key in ("AGR_MCP_AUDIT", "AGR_JOURNAL_DIR", "AGR_MCP_LOCK_DIR", "AGR_MCP_DATA_DIR"):
        monkeypatch.setenv(key, str(gate1.ROOT / key))
    store = PreviewStore(persist=False)
    foreign = gate1.ROOT / "jobs/another-job"
    doc = str(foreign / "scene.max") if mismatch == "held-scene" else "untitled"
    row = "handoff.export" if mismatch == "held-output" else "model.triangulate"
    options = {"job_dir": str(foreign)} if mismatch == "held-output" else {}
    binding = dict(host="max-live", doc=doc, op=row, gate_job=foreign.name if mismatch == "held-job" else job.name)
    pid = store.put({"plan": {"options": options}}, binding, {"scene": "live", "handles": [1]})
    calls = []

    def transport(*args):
        calls.append(args)
        raise AssertionError("Max must not run")

    async def exercise():
        server = build_server(env={"AGR_JOB": job.name}, max_transport=transport, store=store)
        async with create_connected_server_and_client_session(server) as client:
            return await client.call_tool("agr_op_apply", {"preview_id": pid})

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
    for name in ("Gate1Confirmation", "PartsList"):
        schema = f"schemas/{name}.schema.json"
        (tmp_path / schema).write_bytes((gate1.ROOT / schema).read_bytes())
    digest = hashlib.sha256(parts.read_bytes()).hexdigest()
    request_digest = hashlib.sha256(request.read_bytes()).hexdigest()
    ref = "https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2276#issuecomment-100"
    record = {"schema": "agr-gate1-confirmation/1", "parts_list_sha256": digest, "sheet_sha256": "a" * 64,
              "stage": "gate1", "decision": "accept", "deferred_groups": [], "text": "Принимаю", "who": "artsafro",
              "when": "2026-12-04T10:00:00+01:00", "source": "dsh", "status": "project", "project_ref": ref}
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
    monkeypatch.setattr(gate1, "ROOT", tmp_path)
    monkeypatch.setenv("AGR_JOB", job.name)
    return gate1, job, parts, record_path, record


@pytest.mark.parametrize("case", ["string-bool", "string-number", "missing-synthetic", "missing-triangles",
                                 "non-finite", "numeric-overflow", "extra-field", "empty"])
def test_raw_parts_schema_cannot_authorize_writer_preview_or_promotion(gate_job, monkeypatch, case):
    from PIL import Image

    gate1, job, parts, approval, record = gate_job
    plan, preview = gate1.body_preview_paths(job.name)
    plan.write_text("{}", encoding="utf-8")
    (job / "gate1/request.json").write_text('{"scenario":"ground-vpm","stage":"body","goal":"model"}',
                                          encoding="utf-8")
    fragment = job / "gate1/first-fragment.png"
    Image.new("RGB", (1, 1)).save(fragment)
    record["sheet_sha256"] = hashlib.sha256(fragment.read_bytes()).hexdigest()
    valid = parts.read_bytes()
    approval.write_text(json.dumps(record), encoding="utf-8")
    assert gate1.gate1_confirmed(job)
    raw = json.loads(valid)
    budget = raw["triangle_budget"]
    key = next(iter(budget))
    if case == "string-bool":
        raw["synthetic"] = "false"
    elif case == "string-number":
        budget[key] = str(budget[key])
    elif case == "missing-synthetic":
        del raw["synthetic"]
    elif case == "missing-triangles":
        del budget[key]
    elif case == "extra-field":
        raw["unexpected"] = True
    elif case == "empty":
        raw.clear()
    elif case == "non-finite":
        budget[key] = float("nan")
    elif case == "numeric-overflow":
        budget[key] = "overflow-marker"
    invalid = json.dumps(raw).replace('"overflow-marker"', '1e400').encode("utf-8")
    parts.write_bytes(invalid)
    assert not gate1.gate1_confirmed(job)  # original approval is stale
    regenerated = dict(record, parts_list_sha256=hashlib.sha256(invalid).hexdigest())
    approval.write_text(json.dumps(regenerated), encoding="utf-8")
    assert not gate1.gate1_confirmed(job)  # even with the exact malformed bytes approved
    with pytest.raises(gate1.Gate1Refused, match=STOP):
        gate1.require_write(job.name, outputs=(job / "delivery.fbx",))
    with pytest.raises(gate1.Gate1Refused, match=STOP):
        gate1.reserve_body_preview(job.name, plan, preview)
    assert not preview.exists() and not (job / "delivery.fbx").exists()
    local = json.dumps(dict(regenerated, status="local", project_ref=None)).encode("utf-8")
    approval.write_bytes(local)
    monkeypatch.delenv("HERMES_KANBAN_TASK", raising=False)
    monkeypatch.delenv("HERMES_PROFILE", raising=False)
    monkeypatch.setenv("AGR_GATE1_WRITER", "human-client")
    with pytest.raises(gate1.Gate1Refused, match=STOP):
        gate1.promote_confirmation(job.name, record["project_ref"])
    assert approval.read_bytes() == local and parts.read_bytes() == invalid
    parts.write_bytes(valid)
    approval.write_text(json.dumps(dict(record, status="local", project_ref=None)), encoding="utf-8")
    gate1.promote_confirmation(job.name, record["project_ref"])
    assert gate1.gate1_confirmed(job)


@pytest.mark.parametrize("scenario", ["ground-npm", "ground-vpm", "ucx", "maf", "flora", "unknown"])
def test_uncovered_cells_are_explicit(gate_job, scenario, capsys):
    from io import BytesIO
    from PIL import Image

    gate1, job, parts, path, record = gate_job
    request = job / "gate1/request.json"
    request.write_text(json.dumps({"scenario": scenario, "stage": "body", "goal": "model"}), encoding="utf-8")
    image = BytesIO()
    Image.new("RGB", (1, 1)).save(image, format="PNG")
    (job / "gate1/first-fragment.png").write_bytes(image.getvalue())
    new_sheet = hashlib.sha256(image.getvalue()).hexdigest()
    record["sheet_sha256"] = new_sheet
    path.write_text(json.dumps(record), encoding="utf-8")
    if scenario == "unknown":
        assert not gate1.gate1_confirmed(job)
    else:
        gate1.require_write(job.name)
        assert "proposal_check: not_covered" in capsys.readouterr().err
        (job / "gate1/first-fragment.png").write_bytes(image.getvalue() + b" ")
        assert not gate1.gate1_confirmed(job)


def test_covered_cell_requires_current_stage_sheet_and_checker(gate_job, monkeypatch):
    gate1, job, _, path, record = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "dt_ai.parts.proposal_check", None)
        assert not gate1.gate1_confirmed(job)
    monkeypatch.setattr(sys.modules["dt_ai.intake.stage_sheet"], "validate_sheet", lambda *a: {"sha256": "b" * 64})
    assert not gate1.gate1_confirmed(job)


def test_confirmation_lifecycle(gate_job, monkeypatch):
    gate1, job, parts, record_path, record = gate_job
    assert not gate1.gate1_confirmed(job)
    record_path.write_text(json.dumps(dict(record, status="local", project_ref=None)), encoding="utf-8")
    assert not gate1.gate1_confirmed(job)
    record_path.write_text(json.dumps(record), encoding="utf-8")
    assert gate1.gate1_confirmed(job)
    assert gate1.gate1_confirmed(job)
    original = parts.read_bytes()

    checker = sys.modules["dt_ai.parts.proposal_check"]
    original_check = checker.check_proposal

    def mutate_during_check(*args):
        parts.write_bytes(original + b" ")
        return original_check(*args)

    monkeypatch.setattr(checker, "check_proposal", mutate_during_check)
    assert not gate1.gate1_confirmed(job)
    assert not gate1.gate1_confirmed(job)
    record_path.unlink()
    parts.write_bytes(original)
    assert not gate1.gate1_confirmed(job)


def test_project_with_verbatim_reply_needs_no_signature_or_github(gate_job, monkeypatch):
    gate1, job, _, path, record = gate_job
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("must work offline"))
    path.write_text(json.dumps(dict(record, project_ref="dsh:session-42/message-7")), encoding="utf-8")
    assert gate1.gate1_confirmed(job)


@pytest.mark.parametrize("profile,task,role,permitted", [
    ("dt-worker-codex", None, "orchestrator", False),
    ("dt-reviewer", None, "human-client", False),
    ("default", "t_worker", "orchestrator", False),
    ("default", None, None, False),
    (None, None, "unknown", False),
    ("default", None, "orchestrator", True),
    (None, None, "human-client", True),
])
def test_project_promotion_requires_operator_role(gate_job, monkeypatch, profile, task, role, permitted):
    gate1, job, _, path, record = gate_job
    local = dict(record, status="local", project_ref=None)
    path.write_text(json.dumps(local, ensure_ascii=False), encoding="utf-8")
    before = path.read_bytes()
    for key, value in {"HERMES_PROFILE": profile, "HERMES_KANBAN_TASK": task, "AGR_GATE1_WRITER": role}.items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)
    ref = "dsh:session-42/message-7"
    if permitted:
        promoted = gate1.promote_confirmation(job.name, ref)
        assert promoted == dict(local, status="project", project_ref=ref)
        assert json.loads(path.read_bytes()) == promoted
        assert gate1.gate1_confirmed(job)
    else:
        with pytest.raises(gate1.Gate1Refused, match="local"):
            gate1.promote_confirmation(job.name, ref)
        assert path.read_bytes() == before
        assert not gate1.gate1_confirmed(job)


@pytest.mark.parametrize("ref", [
    "https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2276#issuecomment-100",
    "https://github.com/artsafro/AGR-DigitalTwin-pilot/pull/2293#issuecomment-101",
    "https://t.me/c/123456/77", "https://t.me/agr_channel/77",
    "board:t_example/comment-12", "chat:conv-12/345", "opencode:sess-1/7", "dsh:sess-2/8",
])
def test_reviewable_message_locator_formats(gate_job, ref):
    gate1, job, _, path, record = gate_job
    path.write_text(json.dumps(dict(record, project_ref=ref)), encoding="utf-8")
    assert gate1.gate1_confirmed(job)


def test_promotion_cli_worker_reject_then_human_resume(tmp_path, admitted_writer_fixture):
    from dt_ai.parts import gate1

    root = admitted_writer_fixture
    path = root / "jobs/test-writer/gate1/confirmation.json"
    local = dict(json.loads(path.read_bytes()), source="opencode", text="  Принимаю!  ", status="local", project_ref=None)
    path.write_text(json.dumps(local, ensure_ascii=False), encoding="utf-8")
    before = path.read_bytes()
    ref = "opencode:session-987/message-123"
    env = {**os.environ, "AGR_GATE1_WRITER": "human-client", "HERMES_PROFILE": "dt-worker-codex"}
    env.pop("HERMES_KANBAN_TASK", None)
    # Exercise the same source in a fresh process that owns only test inputs.
    shutil.copytree(ROOT / "src/dt_ai", root / "src/dt_ai", ignore=shutil.ignore_patterns("__pycache__"))
    env["PYTHONPATH"] = str(root / "src")
    args = [sys.executable, "-X", "utf8", "-m", "dt_ai.parts.gate1", "--promote", "test-writer", ref]
    refused = subprocess.run(args, cwd=tmp_path, env=env, capture_output=True, encoding="utf-8")
    assert refused.returncode == 2 and "только status local" in refused.stderr
    assert path.read_bytes() == before
    env.pop("HERMES_PROFILE")
    allowed = subprocess.run(args, cwd=tmp_path, env=env, capture_output=True, encoding="utf-8")
    assert allowed.returncode == 0, allowed.stderr
    assert json.loads(allowed.stdout) == json.loads(path.read_bytes()) == dict(local, status="project", project_ref=ref)
    assert gate1.gate1_confirmed(path.parents[1])


@pytest.mark.parametrize("mutation", ["parts", "record", "hardlink"])
def test_promotion_does_not_replace_changed_or_linked_input(gate_job, monkeypatch, mutation):
    gate1, job, parts, path, record = gate_job
    local = dict(record, status="local", project_ref=None)
    path.write_text(json.dumps(local), encoding="utf-8")
    before = path.read_bytes()
    monkeypatch.delenv("HERMES_PROFILE", raising=False)
    monkeypatch.delenv("HERMES_KANBAN_TASK", raising=False)
    monkeypatch.setenv("AGR_GATE1_WRITER", "orchestrator")
    alt = path.with_name("local-copy.json")
    if mutation == "hardlink":
        os.link(path, alt)
    else:
        checker = sys.modules["dt_ai.parts.proposal_check"]
        check = checker.check_proposal

        def mutating_check(*args):
            target = parts if mutation == "parts" else path
            target.write_bytes(target.read_bytes() + b"\n")
            return check(*args)

        monkeypatch.setattr(checker, "check_proposal", mutating_check)
    files = set(path.parent.iterdir())
    with pytest.raises(gate1.Gate1Refused, match="изменились|linked evidence"):
        gate1.promote_confirmation(job.name, "board:t_example/comment-12")
    assert set(path.parent.iterdir()) == files
    assert path.read_bytes() == before + (b"\n" if mutation == "record" else b"")
    assert not gate1.gate1_confirmed(job)


@pytest.mark.parametrize("result", [{}, {"status": "fail"}, {"status": "pass", "parts_sha256": "b" * 64}])
def test_checker_refusal_is_not_approval(gate_job, monkeypatch, result):
    gate1, job, _, path, record = gate_job
    path.write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(sys.modules["dt_ai.parts.proposal_check"], "check_proposal", lambda *a: result)
    assert not gate1.gate1_confirmed(job)


@pytest.mark.parametrize("field,value", [("source", "email"), ("parts_list_sha256", "a" * 64 + "\n"),
                                        ("when", "2026-02-31T10:00:00Z"), ("stage", "split"),
                                        ("decision", "reject"), ("deferred_groups", ["roof"]),
                                        ("who", "other"), ("project_ref", "https://example.com/comment"),
                                        ("project_ref", "https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2276"),
                                        ("project_ref", "dsh:session/1\n"), ("project_ref", "dsh:123"),
                                        ("project_ref", None), ("text", "не принимаю"), ("text", "ответ: приниМаю"),
                                        ("status", "local"), ("sheet_sha256", float("nan")),
                                        ("sheet_sha256", float("inf")), (None, ""),
                                        (None, "{\"schema\":\"agr-gate1-confirmation/1\""),
                                        (None, '{"status":"local","status":"project"}')])
def test_bad_records(gate_job, field, value):
    gate1, job, _, path, record = gate_job
    path.write_text(value if field is None else json.dumps(dict(record, **{field: value})), encoding="utf-8")
    assert not gate1.gate1_confirmed(job)
