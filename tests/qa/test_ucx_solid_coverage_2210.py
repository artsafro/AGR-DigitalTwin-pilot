"""UCX audit and methods ucx_fit do not measure solid coverage on open shells (#2210).

Generated FBXs (real Blender 5.1, opt-in ``-m blender``): a 1 m UCX cube, a 0.9 m render face inside
it at Z=0.75 (``SM_Synth_Main``) and a tiny render anchor outside. Controls: closed near, closed far
(+3 m X), open near (top removed) and mixed (closed near + open far piece). The audit JSON and the
real ``ucx_fit`` (through ``run_variant.main``, bound to the verified FBX SHA) must name the rejected
hulls and give no inside share / 0 m / volume for an incomplete solid measurement; closed controls
keep their numbers. Raw diagnostic metrics only; never a delivery verdict.

Pattern: new-case: generated-FBX regressions for audit/ucx_fit solid measurability (#2210).
"""
import hashlib
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "tools/blender/ucx_audit.py"
TOOLS = ROOT / "tools" / "methods"
OPEN_REASON = "open"
CUBE = "UCX_SM_Synth_Main_001"
FAR_PIECE = "UCX_SM_Synth_Main_002"


def _load(name, path):
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mm = _load("methods_metrics", TOOLS / "methods_metrics.py")
rv = _load("run_variant", TOOLS / "run_variant.py")
rmd = _load("results_md", TOOLS / "results_md.py")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def blender_exe():
    exe = os.environ.get("DT_BLENDER") or r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
    return exe if Path(exe).is_file() else None


MAKE = """
import bpy, sys
from pathlib import Path

folder = Path(sys.argv[sys.argv.index("--") + 1])

def add(name, verts, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    bpy.context.collection.objects.link(bpy.data.objects.new(name, mesh))

def cube(name, dx=0.0, open_top=False):
    verts = [(x + dx, y, z) for z in (0.0, 1.0) for x, y in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
    faces = [(3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    if not open_top:
        faces.append((4, 5, 6, 7))
    add(name, verts, faces)

for case in ("closed_near", "closed_far", "open_near", "mixed"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    add("SM_Synth_Main", [(-.45, -.45, .75), (.45, -.45, .75), (.45, .45, .75), (-.45, .45, .75)], [(0, 1, 2, 3)])
    add("SM_Synth_Anchor", [(1.5, 1.5, 0.0), (1.51, 1.5, 0.0), (1.5, 1.51, 0.0)], [(0, 1, 2)])
    cube("UCX_SM_Synth_Main_001", 3.0 if case == "closed_far" else 0.0, open_top=case == "open_near")
    if case == "mixed":
        cube("UCX_SM_Synth_Main_002", 3.0, open_top=True)
    bpy.ops.export_scene.fbx(filepath=str(folder / (case + ".fbx")))
"""


@pytest.fixture(scope="module")
def fbxs(tmp_path_factory):
    exe = blender_exe()
    if exe is None:
        pytest.skip("Blender 5.1 not found (DT_BLENDER)")
    folder = tmp_path_factory.mktemp("ucx_solid_2210")
    run = subprocess.run([exe, "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
                          "--python-expr", MAKE, "--", str(folder)], capture_output=True, text=True, timeout=300,
                         encoding="utf-8", errors="replace")
    assert run.returncode == 0, (run.stdout[-1000:], run.stderr[-1000:])
    return folder


_AUDITS = {}


def audit(fbxs, case, samples=256):
    key = (case, samples)
    if key not in _AUDITS:
        source = fbxs / f"{case}.fbx"
        before = sha(source)
        out = fbxs / f"{case}.audit.json"
        run = subprocess.run([blender_exe(), "--background", "--factory-startup", "--disable-autoexec",
                              "--python-exit-code", "1", "--python", str(AUDIT), "--", str(source), str(out),
                              str(samples)], capture_output=True, text=True, timeout=600, encoding="utf-8",
                             errors="replace")
        assert run.returncode == 0, (run.stdout[-1000:], run.stderr[-1000:])
        assert sha(source) == before
        report = json.loads(out.read_text(encoding="utf-8"))
        assert report["readback_ok"] is True and report["scope"] == "UCX measurement only; not a delivery verdict"
        _AUDITS[key] = report
    return _AUDITS[key]


# ---- audit JSON boundary -----------------------------------------------------------------------------------------

@pytest.mark.blender
def test_audit_open_hull_is_not_a_full_solid_coverage(fbxs):
    report = audit(fbxs, "open_near")
    assert report["pieces"][0]["pair_unmeasurable_reason"] == OPEN_REASON  # existing shape guard
    solid = report["solid_measurability"]
    assert solid == {"contract": solid["contract"], "complete": False, "measurable": [],
                     "rejected": {CUBE: OPEN_REASON}}
    assert "hull_unmeasurable_reason" in solid["contract"]
    cov = report["coverage"]["SM_Synth_Main"]
    # before #2210: inside_ucx == 1.0 and main_to_ucx.max_m == 0 on an open shell
    assert cov["inside_ucx"] is None and cov["main_to_ucx"] is None and cov["by_height"] is None
    assert cov["ucx_exposed_share"] is None and cov["ucx_exposed_to_surface"] is None
    assert cov["solid_unmeasured"]["rejected"] == {CUBE: OPEN_REASON}
    assert cov["solid_unmeasured"]["reason"].startswith("not measured:")
    assert cov["partial_measurable_hulls"] is None  # no measurable hull: no subset diagnostic
    surf = cov["main_to_ucx_surface"]  # ordinary surface-only distance, labelled, never 0 for an inside face
    assert surf["surface_only"] is True and surf["n"] == 256 and surf["max_m"] > 0
    assert report["ucx"]["volume_m3"] is None
    assert report["ucx"]["volume_unmeasured"]["rejected"] == {CUBE: OPEN_REASON}


@pytest.mark.blender
def test_audit_closed_near_control_keeps_semantics(fbxs):
    report = audit(fbxs, "closed_near")
    assert report["solid_measurability"]["complete"] is True
    assert report["solid_measurability"]["rejected"] == {} and report["solid_measurability"]["measurable"] == [CUBE]
    cov = report["coverage"]["SM_Synth_Main"]
    assert cov["inside_ucx"] == 1.0 and cov["main_to_ucx"]["max_m"] == 0 and cov["main_to_ucx"]["n"] == 256
    assert "solid_unmeasured" not in cov and "partial_measurable_hulls" not in cov
    assert cov["ucx_exposed_share"] is not None and cov["ucx_exposed_to_surface"] is not None
    assert cov["main_to_ucx_surface"]["surface_only"] is True
    assert report["ucx"]["volume_m3"] == 1.0 and "volume_unmeasured" not in report["ucx"]


@pytest.mark.blender
def test_audit_closed_far_control_keeps_semantics(fbxs):
    cov = audit(fbxs, "closed_far")["coverage"]["SM_Synth_Main"]
    assert cov["inside_ucx"] == 0 and cov["main_to_ucx"]["max_m"] == 2.946 and cov["main_to_ucx"]["n"] == 256
    # outside every hull the surface-only and solid distances agree
    assert cov["main_to_ucx_surface"]["max_m"] == cov["main_to_ucx"]["max_m"]


@pytest.mark.blender
def test_audit_mixed_hulls_give_explicit_partial_only(fbxs):
    report = audit(fbxs, "mixed")
    assert report["solid_measurability"]["rejected"] == {FAR_PIECE: OPEN_REASON}
    assert report["solid_measurability"]["measurable"] == [CUBE]
    cov = report["coverage"]["SM_Synth_Main"]
    assert cov["inside_ucx"] is None and cov["main_to_ucx"] is None
    assert cov["solid_unmeasured"]["rejected"] == {FAR_PIECE: OPEN_REASON}
    part = cov["partial_measurable_hulls"]
    assert part["partial"] is True and part["hulls"] == [CUBE] and part["excluded"] == {FAR_PIECE: OPEN_REASON}
    assert part["inside_ucx"] == 1.0 and part["main_to_ucx"]["max_m"] == 0
    assert report["ucx"]["volume_m3"] is None and report["ucx"]["volume_unmeasured"]["partial_measurable_m3"] == 1.0


# ---- ucx_fit through run_variant, bound to the verified FBX SHA --------------------------------------------------

_ROWS = {}


def fit_row(fbxs, case, tmp_path_factory):
    if case not in _ROWS:
        work = tmp_path_factory.mktemp(f"fit_{case}")
        out = work / "SM_Synth.fbx"
        shutil.copyfile(fbxs / f"{case}.fbx", out)
        bench = work / "benchmarks.json"
        bench.write_text(json.dumps({"schema": "methods-benchmarks/1", "objects": [
            {"id": "synth", "classes": ["ucx-collisions"], "source": {
                "kind": "fbx", "local_path": "C:/synthetic/SM_Synth.fbx", "sha256": "0" * 64},
             "reference_pictures": {}}]}), encoding="utf-8")
        res = work / "results.jsonl"
        code = rv.main([str(out), "--bench", "synth", "--class", "ucx-collisions", "--variant", case,
                        "--results", str(res), "--benchmarks", str(bench), "--synthetic", "generated #2210 control"])
        assert code == 0
        row = json.loads(res.read_text(encoding="utf-8").splitlines()[-1])
        assert row["output_sha256"] == sha(out)
        _ROWS[case] = row
    return _ROWS[case]


@pytest.mark.blender
@pytest.mark.parametrize("case, rejected", [("open_near", {CUBE: OPEN_REASON}),
                                            ("mixed", {FAR_PIECE: OPEN_REASON})])
def test_fit_rejects_open_hull_by_name(fbxs, tmp_path_factory, case, rejected):
    row = fit_row(fbxs, case, tmp_path_factory)
    fit = row["class_metrics"]["ucx_fit"]
    # before #2210: reason=None and ucx_volume_m3=1.0 on an open shell
    assert fit["reason"].startswith("not measured:") and all(n in fit["reason"] for n in rejected)
    assert fit["rejected_hulls"] == rejected
    assert fit["model_to_ucx_max_m"] is None
    assert all(fit.get(k) is None for k in ("ucx_volume_m3", "ucx_outside_share", "envelope_uncovered_share",
                                            "model_to_ucx_p95_m", "share_over_m"))
    table = rmd.render([row], "ucx-collisions")
    assert f"ucx_fit: {fit['reason']}" in table


@pytest.mark.blender
@pytest.mark.parametrize("case, volume", [("closed_near", 1.0), ("closed_far", 1.0)])
def test_fit_closed_controls_stay_measured(fbxs, tmp_path_factory, case, volume):
    fit = fit_row(fbxs, case, tmp_path_factory)["class_metrics"]["ucx_fit"]
    assert fit["reason"] is None and fit["ucx_volume_m3"] == volume
    assert "rejected_hulls" not in fit
    assert math.isfinite(fit["model_to_ucx_max_m"]) and fit["model_to_ucx_max_m"] > 0  # the anchor is in fit
