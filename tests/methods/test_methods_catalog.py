"""Methods catalog (#706): metric runner, variants, RESULTS generator, benchmark set and docs structure.

Pattern: new-case: tests of the methods catalog (#706).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import re
import runpy
import subprocess
import sys
import zipfile
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools" / "methods"


def _load(name, path):
    if name in sys.modules:
        return sys.modules[name]
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


mm = _load("methods_metrics", TOOLS / "methods_metrics.py")
rv = _load("run_variant", TOOLS / "run_variant.py")
rmd = _load("results_md", TOOLS / "results_md.py")
uv_ = _load("ucx_variants", TOOLS / "ucx" / "ucx_variants.py")

BOX_T = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6),
         (3, 0, 4), (3, 4, 7)]
SYNTHETIC_FBX = b"synthetic fbx bytes"
SYNTHETIC_SHA = hashlib.sha256(SYNTHETIC_FBX).hexdigest()


def box(lo, hi):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    return [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1],
            [x0, y1, z1]]


def mesh(name, verts, tris, *, uv=True, materials=("M_Test_Main_1",)):
    polys = [list(t) for t in tris]
    m = {"name": name, "vertices": len(verts), "polygons": len(polys), "triangles": len(polys),
         "polygon_degrees": {"3": len(polys)},
         "bounds_m": [[min(p[i] for p in verts) for i in range(3)], [max(p[i] for p in verts) for i in range(3)]],
         "location": [0.0, 0.0, 0.0], "rotation_euler_deg": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0],
         "world_scale": [1.0, 1.0, 1.0], "parent": None, "uv_channels": 1 if uv else 0,
         "materials": list(materials), "udim_tiles": [1001] if uv else [], "mirrored_uv_triangles": 0,
         "face_geometry": {"vertices": verts, "polygons": polys}}
    if uv:  # 1 m of geometry = 0.5 UV -> 512 px/m on a 1024 map; planar per face
        puv = []
        for p in polys:
            pts = np.array([verts[i] for i in p])
            n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
            drop = int(np.argmax(np.abs(n)))
            keep = [k for k in range(3) if k != drop]
            puv.append([[round(0.5 * pts[j][keep[0]], 6), round(0.5 * pts[j][keep[1]], 6)] for j in range(3)])
        m["face_geometry"]["uv"] = [[0.0, 0.0]] * len(verts)
        m["face_geometry"]["polygon_uv"] = puv
    if name.startswith("UCX_"):
        m["hull"] = {"verts": verts, "tris": [list(t) for t in tris]}
    return m


def scene(ucx_lo=(-0.01, -0.01, -0.01), ucx_hi=(1.01, 1.01, 1.01), with_ucx=True, model=None):
    meshes = [model or mesh("SM_Test_Main", box((0, 0, 0), (1, 1, 1)), BOX_T)]
    if with_ucx:
        meshes.append(mesh("UCX_SM_Test_Main_001", box(ucx_lo, ucx_hi), BOX_T, uv=False, materials=()))
    rb = {"source": "C:/synthetic/SM_Test.fbx", "source_sha256": SYNTHETIC_SHA,
          "readback_ok": True, "blender": "synthetic", "meshes": meshes,
          "other_objects": [], "images": [{"name": "T_Test_Main_d_1", "size": [1024, 1024], "packed": False,
                                           "packed_bytes": 0, "packed_sha256": None, "filepath": "T.png"}],
          "materials": [{"name": "M_Test_Main_1", "maps": [{"image": "T_Test_Main_d_1", "output": "Color",
                                                            "socket": "Base Color"}]}],
          "fbx_units": {"unit_scale_factor": 100.0, "original_unit_scale_factor": 100.0}}
    extra = {"ok": True, "source_sha256": SYNTHETIC_SHA,
             "meshes": {m["name"]: {"slots": list(m["materials"]),
                                    "polygons_by_material_index": {"0": m["polygons"]},
                                    "vertices": m["face_geometry"]["vertices"],
                                    "tris": m["face_geometry"]["polygons"]} for m in meshes}}
    return rb, extra


def bench_file(tmp_path, refs=None, classes=("ucx-collisions",), name="benchmarks.json"):
    data = {"schema": "methods-benchmarks/1", "objects": [
        {"id": "synth", "classes": list(classes), "source": {"kind": "fbx", "local_path": "C:/synthetic/SM_Test.fbx",
                                                             "sha256": "0" * 64}, "reference_pictures": refs or {}}]}
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def cli_args(tmp_path, rb, extra, **kw):
    out = tmp_path / "SM_Test.fbx"
    out.write_bytes(SYNTHETIC_FBX)
    (tmp_path / "rb.json").write_text(json.dumps(rb), encoding="utf-8")
    (tmp_path / "extra.json").write_text(json.dumps(extra), encoding="utf-8")
    args = [str(out), "--bench", "synth", "--class", "ucx-collisions", "--variant", "v1",
            "--benchmarks", str(kw.pop("benchmarks", None) or bench_file(tmp_path)),
            "--readback", str(tmp_path / "rb.json"), "--extra", str(tmp_path / "extra.json"),
            "--results", str(kw.pop("results", tmp_path / "results.jsonl"))]
    for k, v in kw.items():
        args += [f"--{k.replace('_', '-')}", str(v)]
    return args


def last_row(path):
    return json.loads(path.read_text(encoding="utf-8").splitlines()[-1])


# ---- runner: every field ---------------------------------------------------------------------------------------------

def test_row_covers_every_metric_field(tmp_path):
    rb, extra = scene()
    assert rv.main(cli_args(tmp_path, rb, extra, wall_time_s=1.5)) == 0
    row = last_row(tmp_path / "results.jsonl")
    assert row["row"] == "R1" and row["schema"] == mm.SCHEMA
    assert row["wall_time_s"] == 1.5 and row["file_size_bytes"] == len(b"synthetic fbx bytes")
    assert row["triangles"] == {"model": 12, "ucx": 12}
    assert row["objects"] == {"meshes": 2, "model": 1, "ucx": 1, "other": 0}
    x = row["xview"]
    assert (x["vertex_m"], x["face_m"], x["parallel_cos_min"]) == (0.002, 0.005, 0.9999)
    assert (x["overlapping_vertices"], x["overlapping_faces"], x["passed"]) == (0, 0, True)
    u = row["ucx"]
    assert u["checks"]["UCX present"] == "pass" and u["checks"]["UCX intersections"] == "pass"
    assert u["closed_convex"] == 1 and u["limit_triangles"] == 15000 and u["status"] in ("pass", "open")
    assert row["texel"]["min_px_m"] == pytest.approx(512, rel=1e-3)
    assert row["texel"]["median_px_m"] == pytest.approx(512, rel=1e-3) and row["texel"]["reason"] is None
    assert row["matid"]["passed"] is True and row["matid"]["material_ids"] == [0]
    assert row["render_score"]["value"] is None
    assert row["render_score"]["reason"] == "benchmark has no reference picture"
    fit = row["class_metrics"]["ucx_fit"]
    assert fit["model_to_ucx_max_m"] == 0.0 and fit["reason"] is None
    assert fit["ucx_volume_m3"] > 0 and fit["ucx_outside_share"] is not None
    assert row["measure_time_s"] >= 0 and row["output_sha256"]


def test_missing_reference_picture_is_null_never_a_score(tmp_path):
    a = np.full((16, 16, 3), 128, np.uint8)
    from PIL import Image

    Image.fromarray(a).save(tmp_path / "ref.png")
    assert mm.render_score({}, {})["value"] is None
    assert mm.render_score({}, {"east": tmp_path / "ref.png"})["value"] is None  # no reference: never scored
    r = mm.render_score({"east": tmp_path / "ref.png"}, {})
    assert r["value"] is None and r["reason"] == "no variant render given"


def test_ssim_identical_one_different_lower_and_fail_closed(tmp_path):
    from PIL import Image

    rng = np.random.default_rng(7)
    a = rng.integers(0, 255, (32, 40, 3), dtype=np.uint8)
    b = a.copy()
    b[8:20, 8:20] = 0
    Image.fromarray(a).save(tmp_path / "a.png")
    Image.fromarray(b).save(tmp_path / "b.png")
    Image.fromarray(a[:30]).save(tmp_path / "small.png")
    same = mm.render_score({"e": tmp_path / "a.png"}, {"e": tmp_path / "a.png"})
    assert same["value"] == pytest.approx(1.0) and same["per_view"] == {"e": pytest.approx(1.0)}
    assert mm.render_score({"e": tmp_path / "a.png"}, {"e": tmp_path / "b.png"})["value"] < 0.95
    with pytest.raises(mm.MetricError, match="differ in size"):
        mm.render_score({"e": tmp_path / "a.png"}, {"e": tmp_path / "small.png"})
    with pytest.raises(mm.MetricError, match=r"\['w'\] have no render"):
        mm.render_score({"e": tmp_path / "a.png", "w": tmp_path / "a.png"}, {"e": tmp_path / "a.png"})
    with pytest.raises(mm.MetricError, match=r"\['n'\] have no reference"):
        mm.render_score({"e": tmp_path / "a.png"}, {"e": tmp_path / "a.png", "n": tmp_path / "a.png"})


def test_cli_render_score_against_benchmark_reference(tmp_path):
    from PIL import Image

    img = np.zeros((20, 20, 3), np.uint8)
    Image.fromarray(img).save(tmp_path / "ref.png")
    sha = rv.sha256(tmp_path / "ref.png")
    bench = bench_file(tmp_path, refs={"east": {"local_path": str(tmp_path / "ref.png"), "sha256": sha}}, name="b1.json")
    rb, extra = scene()
    assert rv.main(cli_args(tmp_path, rb, extra, benchmarks=bench, render=f"east={tmp_path / 'ref.png'}")) == 0
    assert last_row(tmp_path / "results.jsonl")["render_score"]["value"] == pytest.approx(1.0)
    bad = bench_file(tmp_path, refs={"east": {"local_path": str(tmp_path / "ref.png"), "sha256": "f" * 64}}, name="b2.json")
    assert rv.main(cli_args(tmp_path, rb, extra, benchmarks=bad, results=tmp_path / "r2.jsonl")) == 2
    assert not (tmp_path / "r2.jsonl").exists()


def test_xview_thresholds_are_the_shared_ones_unchanged():
    from dt_ai.ops import inv_xview

    assert (inv_xview.VERTEX_M, inv_xview.FACE_M, inv_xview.PARALLEL_COS_MIN) == (0.002, 0.005, 0.9999)
    assert math.degrees(math.acos(inv_xview.PARALLEL_COS_MIN)) == pytest.approx(0.81, abs=0.005)


def test_xview_counts_overlapping_vertices_inside_2mm_only():
    def two_tris(dx):
        v = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1 + dx, 0, 0], [2, 0, 0], [1 + dx, 1, 0]]
        return mesh("SM_Test_Main", v, [(0, 1, 2), (3, 4, 5)], uv=False)

    for dx, want in ((0.001, True), (0.0019, True), (0.003, False)):
        rb, _ = scene(model=two_tris(dx), with_ucx=False)
        assert (mm.xview(rb)["overlapping_vertices"] > 0) is want, dx


def test_texel_null_without_texture_size_never_guessed():
    rb, _ = scene()
    rb["images"] = []
    rb["materials"] = []
    t = mm.texel(rb)
    assert t["min_px_m"] is None and t["median_px_m"] is None and "texture size" in t["reason"]


def test_texel_from_package_udim_tiles_and_missing_tile_named(tmp_path):
    rb, _ = scene()
    rb["images"], rb["materials"] = [], []
    t = mm.texel(rb, {1001: 1024})
    assert t["min_px_m"] == pytest.approx(512, rel=1e-3) and t["texture_px_source"] == "package diffuse PNG"
    t = mm.texel(rb, {1002: 1024})
    assert t["min_px_m"] is None and "tile 1001 has no diffuse PNG" in t["reason"]
    assert mm.texel(rb, {None: 2048})["median_px_m"] == pytest.approx(1024, rel=1e-3)
    from PIL import Image

    Image.new("RGB", (64, 64)).save(tmp_path / "T_X_Diffuse_1.1001.png")
    Image.new("RGB", (32, 32)).save(tmp_path / "T_X_Normal_1.1001.png")  # not a diffuse map: ignored
    assert mm.package_tile_sides(tmp_path) == {1001: 64}
    Image.new("RGB", (64, 32)).save(tmp_path / "T_X_Diffuse_1.1002.png")
    with pytest.raises(mm.MetricError, match="not square"):
        mm.package_tile_sides(tmp_path)
    assert mm.package_tile_sides(tmp_path / "none") is None


def test_envelope_closes_window_openings_but_keeps_wide_courtyard():
    surface = np.zeros((40, 40, 12), bool)
    surface[5:35, 5, 2:10] = surface[5:35, 34, 2:10] = surface[5, 5:35, 2:10] = surface[34, 5:35, 2:10] = True
    surface[5:35, 5:35, 2] = surface[5:35, 5:35, 9] = True  # closed hollow box 30 x 30 x 8 cells
    surface[15:17, 5, 4:6] = False  # a 2-cell window in a wall
    env = mm._envelope(surface, 2)
    assert env[20, 20, 5]  # interior counted despite the window
    ring = np.zeros((60, 60, 6), bool)  # courtyard 20 cells wide inside a square ring, open at the top
    ring[10:50, 10:50, 1:5] = True
    ring[20:40, 20:40, 1:5] = False
    assert not mm._envelope(ring, 2)[30, 30, 3]


def test_matid_problems_and_unmapped_mesh_named():
    rb, extra = scene()
    extra["meshes"]["UCX_SM_Test_Main_001"]["slots"] = ["M_bad"]
    extra["meshes"]["SM_Test_Main"]["slots"] = ["M_Test_Main_1", "M_unused"]
    r = mm.matid(rb, extra)
    assert r["passed"] is False and any("UCX has 1" in p for p in r["problems"])
    assert any("unused slot(s) [1]" in p for p in r["problems"])
    extra["meshes"]["SM_Test_Main"] = {"slots": [None], "polygons_by_material_index": {"0": 12, "2": 1}, "tris": []}
    r = mm.matid(rb, extra)
    assert any("slot 0 is empty" in p for p in r["problems"]) and any("index 2 without a slot" in p for p in r["problems"])
    del extra["meshes"]["SM_Test_Main"]
    with pytest.raises(mm.MetricError, match="'SM_Test_Main' missing"):
        mm.matid(rb, extra)
    assert mm.matid(rb, None)["passed"] is None


def test_ucx_fit_reports_uncovered_model_part():
    rb, extra = scene(ucx_lo=(0, 0, 0), ucx_hi=(1, 1, 0.5))  # top half of the cube is not covered
    fit = mm.ucx_fit(rb, extra)
    assert fit["model_to_ucx_max_m"] == pytest.approx(0.5, abs=1e-6)
    assert fit["share_over_m"]["0.10"] > 0 and fit["share_over_m"]["1.00"] == 0.0
    rb, extra = scene(ucx_lo=(-1, -1, -1), ucx_hi=(2, 2, 2))  # loose piece: most of it outside the model
    fit = mm.ucx_fit(rb, extra)
    assert fit["model_to_ucx_max_m"] == 0.0 and fit["ucx_outside_share"] > 0.5


@pytest.mark.parametrize("order", list(permutations(range(4))))
def test_ucx_fit_extra_vertex_order(order):
    # The fourth vertex is not sampled: using the wrong index space can put it on the model surface.
    vertices = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 2]]
    rb, extra = scene(model=mesh("SM_Test_Main", vertices, [(0, 1, 2)]))
    fit = mm.ucx_fit(rb, extra)
    assert fit["model_to_ucx_max_m"] == 0.0
    extra["meshes"]["SM_Test_Main"].update(vertices=[vertices[i] for i in order],
                                           tris=[[order.index(i) for i in (0, 1, 2)]])
    assert mm.ucx_fit(rb, extra) == fit


@pytest.mark.parametrize("missing", ["extra sha", "main sha", "extra vertices", "failed extra"])
def test_ucx_fit_incomplete_binding_is_not_measured(missing):
    rb, extra = scene()
    if missing == "extra sha":
        del extra["source_sha256"]
        reason = "extra readback: carries no source_sha256"
    elif missing == "main sha":
        del rb["source_sha256"]
        reason = "intended FBX sha256 not given"
    elif missing == "extra vertices":
        del extra["meshes"]["SM_Test_Main"]["vertices"]
        reason = "index space"
    else:
        extra.update(ok=False, error="import failed")
        reason = "import failed"
    fit = mm.ucx_fit(rb, extra)
    assert fit["model_to_ucx_max_m"] is None
    assert "not measured:" in fit["reason"] and reason in fit["reason"]


@pytest.mark.parametrize("change, message", [
    ({"tris": []}, "declares 12"), ({"tris": [[0, 1]]}, "expected 3"),
    ({"tris": [[0, 1, True]]}, "not an integer"), ({"tris": [[0, 1, 8]]}, "outside the vertex list"),
    ({"vertices": [[0, 0, float("nan")]]}, "non-finite vertex"),
    ({"vertices": [[0, 0, float("inf")]]}, "non-finite vertex"),
    ({"vertices": box((0, 0, 0), (1, 1, 2))}, "are not the readback mesh"),
])
def test_ucx_fit_rejects_bad_extra_geometry(change, message):
    rb, extra = scene()
    extra["meshes"]["SM_Test_Main"].update(change)
    with pytest.raises(mm.MetricError, match=message):
        mm.ucx_fit(rb, extra)


def test_ucx_fit_rejects_duplicate_model_mesh():
    rb, extra = scene()
    rb["meshes"].append(rb["meshes"][0])
    with pytest.raises(mm.MetricError, match="duplicate model mesh 'SM_Test_Main'"):
        mm.ucx_fit(rb, extra)


def test_ucx_fit_rejects_partial_multimesh_evidence():
    rb, extra = scene()
    rb["meshes"].append(mesh("SM_Test_Second", box((0, 0, 0), (1, 1, 1)), BOX_T))
    with pytest.raises(mm.MetricError, match="'SM_Test_Second': missing from the extra readback"):
        mm.ucx_fit(rb, extra)


@pytest.mark.parametrize("stale", ["extra", "both"])
def test_ucx_fit_cli_rejects_foreign_fbx_evidence(tmp_path, stale):
    rb, extra = scene()
    args = cli_args(tmp_path, rb, extra, synthetic="triangle-binding control")
    command = [sys.executable, str(TOOLS / "run_variant.py"), *args]
    clean = subprocess.run(command, capture_output=True, text=True, check=True)
    assert "RUN_VARIANT R1" in clean.stdout
    results = tmp_path / "results.jsonl"
    before = results.read_bytes()
    foreign_sha = hashlib.sha256(b"another synthetic FBX with the same name").hexdigest()
    extra["source_sha256"] = foreign_sha
    if stale == "both":  # agreeing documents cannot override the digest of the actual output bytes
        rb["source_sha256"] = foreign_sha
    cli_args(tmp_path, rb, extra)
    rejected = subprocess.run(command, capture_output=True, text=True)
    assert rejected.returncode == 2
    assert f"{'extra readback' if stale == 'extra' else 'readback'}: source_sha256" in rejected.stderr
    assert "is not the intended FBX" in rejected.stderr
    assert results.read_bytes() == before
    assert (tmp_path / "SM_Test.fbx").read_bytes() == SYNTHETIC_FBX


def test_ucx_fit_cli_rejects_fbx_changed_during_readback(tmp_path, monkeypatch, capsys):
    from twinqa import scene as scene_module

    rb, extra = scene()
    args = cli_args(tmp_path, rb, extra)
    i = args.index("--readback")
    del args[i:i + 2]

    def readback(path):
        path.write_bytes(b"synthetic FBX changed during readback")
        return rb

    monkeypatch.setattr(scene_module, "readback", readback)
    assert rv.main(args) == 2
    assert "FBX changed during readback" in capsys.readouterr().err
    assert not (tmp_path / "results.jsonl").exists()


def test_ucx_main_readback_binding_without_extra(tmp_path):
    rb, extra = scene()
    args = cli_args(tmp_path, rb, extra)
    i = args.index("--extra")
    del args[i:i + 2]
    command = [sys.executable, str(TOOLS / "run_variant.py"), *args]
    results, readback = tmp_path / "results.jsonl", tmp_path / "rb.json"

    def run():
        readback.write_text(json.dumps(rb), encoding="utf-8")
        before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
        proc = subprocess.run(command, capture_output=True, text=True)
        return proc, before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}

    clean, _ = run()
    assert (clean.returncode, last_row(results)["ucx"]["checks"]["UCX shape"]) == (0, "pass")
    original = results.read_bytes()
    # Generated stale hashes differ by one nibble (including the last nibble).
    stale = [SYNTHETIC_SHA[:i] + ("1" if SYNTHETIC_SHA[i] == "0" else "0") + SYNTHETIC_SHA[i + 1:]
             for i in (0, 63)]
    for digest in (*stale, "", "f", [], float("nan"), float("inf")):
        rb["source_sha256"] = digest
        for _ in range(2) if digest == stale[0] else range(1):
            rejected, unchanged = run()
            observed_shape = None if unchanged else last_row(results)["ucx"]["checks"]["UCX shape"]
            assert (rejected.returncode, unchanged, observed_shape) == (2, True, None)
            assert "readback: source_sha256" in rejected.stderr and "is not the intended FBX" in rejected.stderr
    rb["source_sha256"] = SYNTHETIC_SHA
    reset, _ = run()
    assert reset.returncode == 0 and results.read_bytes().startswith(original)
    assert last_row(results)["row"] == "R2"


@pytest.mark.parametrize("with_extra", [False, True])
def test_ucx_unbound_main_readback_is_not_measured(tmp_path, with_extra):
    rb, extra = scene()
    del rb["source_sha256"]
    args = cli_args(tmp_path, rb, extra)
    if not with_extra:
        i = args.index("--extra")
        del args[i:i + 2]
    proc = subprocess.run([sys.executable, str(TOOLS / "run_variant.py"), *args], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    row = last_row(tmp_path / "results.jsonl")
    reason = "not measured: readback without source_sha256"
    assert {key: row["ucx"].get(key) for key in ("status", "checks", "reason")} == {
        "status": "not_run", "checks": None, "reason": reason,
    }
    assert row["class_metrics"]["ucx_fit"] == {"reason": reason, "model_to_ucx_max_m": None}


def test_ucx_unbound_main_readback_rejects_foreign_extra(tmp_path, capsys):
    rb, extra = scene()
    del rb["source_sha256"]
    extra["source_sha256"] = "f" * 64
    args = cli_args(tmp_path, rb, extra)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert rv.main(args) == 2
    assert "extra readback: source_sha256" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_ucx_zip_binding_uses_extracted_fbx(tmp_path, capsys):
    rb, extra = scene()
    args = cli_args(tmp_path, rb, extra)
    i = args.index("--extra")
    del args[i:i + 2]
    archive = tmp_path / "output.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("SM_Test.fbx", SYNTHETIC_FBX)
    args[0] = str(archive)
    assert rv.main(args) == 0
    row = last_row(tmp_path / "results.jsonl")
    assert row["ucx"]["checks"]["UCX shape"] == "pass"
    rb["source_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
    (tmp_path / "rb.json").write_text(json.dumps(rb), encoding="utf-8")
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert rv.main(args) == 2
    assert "readback: source_sha256" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_ucx_fresh_readback_uses_measured_fbx_sha(tmp_path, monkeypatch):
    from twinqa import scene as scene_module

    rb, extra = scene()
    del rb["source_sha256"]
    args = cli_args(tmp_path, rb, extra)
    i = args.index("--readback")
    del args[i:i + 2]
    monkeypatch.setattr(scene_module, "readback", lambda fbx: rb)
    assert rv.main(args) == 0
    row = last_row(tmp_path / "results.jsonl")
    assert row["ucx"]["checks"]["UCX shape"] == "pass"
    assert row["class_metrics"]["ucx_fit"]["model_to_ucx_max_m"] == 0


def test_point_triangle_distance_matches_dense_brute_force():
    """Probe: exact distance == min over a dense barycentric grid (within grid error), 200 random cases."""
    rng = np.random.default_rng(706)
    k = 120
    ii, jj = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing="ij")
    keep = ii + jj <= k
    u, w = ii[keep] / k, jj[keep] / k
    for _ in range(200):
        a, b, c, p = rng.normal(size=(4, 3)) * rng.uniform(0.1, 5)
        grid = a + (b - a) * u[:, None] + (c - a) * w[:, None]
        brute = np.linalg.norm(grid - p, axis=1).min()
        exact = float(mm.point_triangle_distance(p, a, b, c))
        tol = max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b)) / k
        assert exact <= brute + 1e-9 and brute - exact <= tol


# ---- runner: fail closed -----------------------------------------------------------------------------------------------

def test_results_path_aliasing_an_input_is_refused_and_nothing_written(tmp_path):
    rb, extra = scene()
    out = tmp_path / "SM_Test.fbx"
    args = cli_args(tmp_path, rb, extra, results=out)
    before = out.read_bytes()
    assert rv.main(args) == 4
    assert out.read_bytes() == before
    alias = str(tmp_path / "sub" / ".." / "rb.json")
    assert rv.main(cli_args(tmp_path, rb, extra, results=alias)) == 4
    assert json.loads((tmp_path / "rb.json").read_text(encoding="utf-8"))["readback_ok"] is True


@pytest.mark.parametrize("extra_args, code", [
    (["--bench", "nope"], 4), (["--class", "nope"], 4), (["--class", "sources"], 4),
    (["--wall-time-s", "nan"], 4), (["--wall-time-s", "-1"], 4), (["--wall-time-s", "inf"], 4),
    (["--render", "east"], 4)])
def test_bad_arguments_refused(tmp_path, extra_args, code):
    rb, extra = scene()
    args = cli_args(tmp_path, rb, extra) + extra_args
    assert rv.main(args) == code
    assert not (tmp_path / "results.jsonl").exists()


def test_failed_variant_report_and_failed_readback_never_give_a_row(tmp_path):
    rb, extra = scene()
    rep = tmp_path / "v.json"
    rep.write_text(json.dumps({"ok": False, "error": "boom"}), encoding="utf-8")
    assert rv.main(cli_args(tmp_path, rb, extra, variant_report=rep)) == 4
    rep.write_text(json.dumps({"ok": True}), encoding="utf-8")
    assert rv.main(cli_args(tmp_path, rb, extra, variant_report=rep)) == 4
    rb["readback_ok"] = False
    assert rv.main(cli_args(tmp_path, rb, extra)) == 2
    assert not (tmp_path / "results.jsonl").exists()


def test_zip_with_two_fbx_is_an_error(tmp_path):
    z = tmp_path / "pkg.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("a.fbx", b"1")
        f.writestr("b.fbx", b"2")
    with pytest.raises(mm.MetricError, match="holds 2 FBX"):
        rv.fbx_from(z, tmp_path / "x")
    with pytest.raises(rv.Refused, match="unsupported"):
        rv.fbx_from(tmp_path / "model.obj", tmp_path / "x")


def test_ucx_without_hull_is_an_error_not_a_fit():
    rb, extra = scene()
    rb["meshes"][1].pop("hull")
    with pytest.raises(mm.MetricError, match="no hull"):
        mm.ucx_fit(rb, extra)


def test_no_ucx_gives_fail_status(tmp_path):
    rb, extra = scene(with_ucx=False)
    assert rv.main(cli_args(tmp_path, rb, extra)) == 0
    row = last_row(tmp_path / "results.jsonl")
    assert row["ucx"]["status"] == "fail" and row["ucx"]["checks"]["UCX present"] == "fail"


# ---- rows and RESULTS.md -------------------------------------------------------------------------------------------------

def test_ucx_md_distinguishes_unmeasured_from_missing_mesh(tmp_path):
    results = tmp_path / "results.jsonl"
    reason = "not measured: readback without source_sha256"
    for ucx in ({"status": "not_run", "checks": None, "reason": reason},
                {"status": "fail", "checks": {"UCX present": "fail"}, "reason": "no UCX mesh", "pieces": 0}):
        rv.append_row(results, {"class": "ucx-collisions", "variant": "v1", "benchmark": "synth", "ucx": ucx})
    table, _, notes = rmd.write(results).read_text(encoding="utf-8").partition("Null metrics and why:")
    assert "| R1 | synth |" in table and "| not_run | - |" in table
    assert "| R2 | synth |" in table and "| fail | UCX present: fail |" in table
    assert notes.strip() == f"- ucx: {reason} (R1)"


def test_ucx_md_empty_has_no_unmeasured_notes():
    rendered = rmd.render([], "ucx-collisions")
    assert "(0 rows)" in rendered and "Null metrics and why:" not in rendered


def test_rows_are_numbered_and_results_md_generated(tmp_path):
    rb, extra = scene()
    for _ in range(3):
        assert rv.main(cli_args(tmp_path, rb, extra, wall_time_s=0.5)) == 0
    res = tmp_path / "results.jsonl"
    assert [json.loads(ln)["row"] for ln in res.read_text(encoding="utf-8").splitlines()] == ["R1", "R2", "R3"]
    md = rmd.write(res).read_text(encoding="utf-8")
    assert "| R3 | synth | v1 | 0.50 |" in md and not (tmp_path / "RESULTS.md.partial").exists()
    lines = res.read_text(encoding="utf-8").splitlines()
    res.write_text("\n".join([lines[1], lines[0]]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not R1..R2"):
        rmd.read_rows(res)


def test_partial_results_file_refused(tmp_path):
    res = tmp_path / "results.jsonl"
    res.write_text('{"row": "R1"', encoding="utf-8")
    with pytest.raises(mm.MetricError, match="newline"):
        rv.append_row(res, {"x": 1})


# ---- review round 1 (PR #709): no input or unrelated file is ever removed or overwritten ---------------------------

SENTINEL = b"UNRELATED SENTINEL\r\n"


def test_runner_preserves_unrelated_partial_sentinels(tmp_path):
    """P1-2 witness: a pre-existing results.jsonl.partial / RESULTS.md.partial survives byte for byte."""
    rb, extra = scene()
    res = tmp_path / "results.jsonl"
    for name in ("results.jsonl.partial", "RESULTS.md.partial"):
        (tmp_path / name).write_bytes(SENTINEL)
    assert rv.main(cli_args(tmp_path, rb, extra, wall_time_s=1)) == 0  # control: ordinary append works
    assert rv.main(cli_args(tmp_path, rb, extra, wall_time_s=1)) == 0
    assert [json.loads(ln)["row"] for ln in res.read_text(encoding="utf-8").splitlines()] == ["R1", "R2"]
    rmd.write(res)  # control: ordinary regenerate works
    assert "| R2 | synth | v1 |" in (tmp_path / "RESULTS.md").read_text(encoding="utf-8")
    for name in ("results.jsonl.partial", "RESULTS.md.partial"):
        assert (tmp_path / name).read_bytes() == SENTINEL
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith(".")) == []  # no temp left behind


def test_runner_refuses_hardlinked_results_and_results_md(tmp_path):
    """P1-2 alias witness: a results.jsonl / RESULTS.md that is a hard link of another file is never replaced."""
    rb, extra = scene()
    other = tmp_path / "other.txt"
    other.write_bytes(SENTINEL)
    res = tmp_path / "results.jsonl"
    os.link(other, res)
    assert rv.main(cli_args(tmp_path, rb, extra)) == 4
    assert other.read_bytes() == SENTINEL and res.read_bytes() == SENTINEL
    res.unlink()
    assert rv.main(cli_args(tmp_path, rb, extra)) == 0
    os.link(other, tmp_path / "RESULTS.md")
    with pytest.raises(rv.Refused, match="hard link"):
        rmd.write(res)
    assert other.read_bytes() == SENTINEL
    with pytest.raises(rv.Refused, match="aliases"):  # results named RESULTS.md would publish over itself
        rmd.write(tmp_path / "RESULTS.md")


def test_symlinked_results_refused_and_case_alias_of_input_refused(tmp_path):
    rb, extra = scene()
    other = tmp_path / "other.txt"
    other.write_bytes(SENTINEL)
    try:
        os.symlink(other, tmp_path / "results.jsonl")
    except OSError:
        pytest.skip("no symlink privilege on this host")
    assert rv.main(cli_args(tmp_path, rb, extra)) == 4 and other.read_bytes() == SENTINEL
    (tmp_path / "results.jsonl").unlink()
    if sys.platform == "win32":  # case-folded alias of the output FBX
        args = cli_args(tmp_path, rb, extra, results=tmp_path / "sm_test.FBX")
        assert rv.main(args) == 4 and (tmp_path / "SM_Test.fbx").read_bytes() == b"synthetic fbx bytes"


def test_runner_refuses_results_aliasing_a_reference_picture(tmp_path):
    rb, extra = scene()
    res = tmp_path / "ref.png"
    refs = {"south": {"local_path": str(tmp_path / "sub" / ".." / "ref.png"), "sha256": "0" * 64}}
    args = cli_args(tmp_path, rb, extra, results=res, benchmarks=bench_file(tmp_path, refs=refs))
    assert rv.main(args) == 4 and not res.exists()


rbm = _load("run_benchmarks", TOOLS / "ucx" / "run_benchmarks.py")


def _batch_bench(tmp_path, src):
    data = {"schema": "methods-benchmarks/1", "objects": [
        {"id": "synth", "classes": ["ucx-collisions"],
         "source": {"kind": "fbx", "local_path": str(src), "sha256": rv.sha256(src)}}]}
    p = tmp_path / "bench.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def _no_build(*a, **k):
    raise AssertionError("Blender must not start after a refused preflight")


def test_batch_refuses_out_aliasing_its_source_before_any_side_effect(tmp_path, monkeypatch):
    """P1-1 witness: the source at <out>/synth/part-boxes/SM_Test.fbx is neither deleted nor rebuilt."""
    out = tmp_path / "out"
    src = out / "synth" / "part-boxes" / "SM_Test.fbx"
    src.parent.mkdir(parents=True)
    src.write_bytes(b"source bytes")
    bench = _batch_bench(tmp_path, src)
    res = tmp_path / "res" / "results.jsonl"
    monkeypatch.setattr(rbm.subprocess, "run", _no_build)
    base = ["--bench", "synth", "--variant", "part-boxes", "--benchmarks", str(bench), "--results", str(res)]
    assert rbm.main(base + ["--out", str(out)]) == 4
    assert src.read_bytes() == b"source bytes" and not res.parent.exists()
    # hard-linked alias: a stale output that is the same file as the source
    src2 = tmp_path / "src2" / "SM_Test.fbx"
    src2.parent.mkdir()
    src2.write_bytes(b"source 2")
    bench2 = _batch_bench(tmp_path, src2)
    out2 = tmp_path / "out2"
    (out2 / "synth" / "part-boxes").mkdir(parents=True)
    os.link(src2, out2 / "synth" / "part-boxes" / "SM_Test.fbx")
    base2 = ["--bench", "synth", "--variant", "part-boxes", "--benchmarks", str(bench2), "--results", str(res)]
    assert rbm.main(base2 + ["--out", str(out2)]) == 4
    assert src2.read_bytes() == b"source 2"
    # results / RESULTS.md aliasing the manifest or the source
    assert rbm.main(base2[:-1] + [str(bench2), "--out", str(tmp_path / "out3")]) == 4
    assert rbm.main(base2[:-1] + [str(src2), "--out", str(tmp_path / "out3")]) == 4
    assert src2.read_bytes() == b"source 2"
    assert json.loads(bench2.read_text(encoding="utf-8"))["objects"][0]["id"] == "synth"
    assert not (tmp_path / "out3").exists()


def test_batch_distinct_output_control_runs_and_keeps_source(tmp_path, monkeypatch):
    """Control: a distinct --out passes preflight, the (stubbed) build fails -> one failed row, source intact."""
    src = tmp_path / "src" / "SM_Test.fbx"
    src.parent.mkdir()
    src.write_bytes(b"source bytes")
    bench = _batch_bench(tmp_path, src)
    res = tmp_path / "res" / "results.jsonl"
    calls = []

    def fake_run(cmd, **k):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, "", "stub build")

    monkeypatch.setattr(rbm.subprocess, "run", fake_run)
    code = rbm.main(["--bench", "synth", "--variant", "part-boxes", "--benchmarks", str(bench), "--results", str(res),
                     "--out", str(tmp_path / "out")])
    assert code == 1 and len(calls) == 1 and src.read_bytes() == b"source bytes"
    row = last_row(res)
    assert row["row"] == "R1" and row["ucx"]["status"] == "build_failed"
    assert (res.parent / "RESULTS.md").is_file()


def _batch_args(tmp_path, manifest, *requests):
    results = tmp_path / "catalogue" / "results.jsonl"
    out = tmp_path / "variants"
    return results, out, ["--benchmarks", str(manifest), "--results", str(results), "--out", str(out), *requests]


@pytest.mark.parametrize("kind", ["fbx", "zip", "member", "texture"])
@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_batch_preflight_refuses_bad_pin(tmp_path, monkeypatch, capsys, kind, damage):
    src = tmp_path / "SM_Test.fbx"
    src.write_bytes(SYNTHETIC_FBX)
    manifest = _batch_bench(tmp_path, src)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    pinned = tmp_path / {"fbx": "other.fbx", "zip": "other.zip", "member": "member.fbx", "texture": "map.png"}[kind]
    pinned.write_bytes(b"pinned bytes")
    source = dict(data["objects"][0]["source"])
    pin = {"local_path": str(pinned), "sha256": rv.sha256(pinned)}
    if kind == "texture":
        source["textures"] = [pin]
    elif kind == "member":
        archive = tmp_path / "archive.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.write(pinned, pinned.name)
        source.update(kind="zip", local_path=str(archive), sha256=rv.sha256(archive),
                      fbx_local_path=str(pinned), fbx_sha256=pin["sha256"])
    elif kind == "zip":
        with zipfile.ZipFile(pinned, "w") as z:
            z.write(src, src.name)
        source.update(kind="zip", local_path=str(pinned), sha256=rv.sha256(pinned),
                      fbx_local_path=str(src), fbx_sha256=SYNTHETIC_SHA)
    else:
        source.update(pin)
    data["objects"].append({"id": "second", "classes": ["ucx-collisions"], "source": source})
    manifest.write_text(json.dumps(data), encoding="utf-8")
    if damage == "missing":
        pinned.unlink()
    else:
        pinned.write_bytes(b"changed bytes")
    results, _, args = _batch_args(tmp_path, manifest, "--bench", "synth", "--bench", "second", "--variant", "part-boxes")
    results.parent.mkdir()
    results.write_text("previous catalogue\n", encoding="utf-8")
    results.with_name("RESULTS.md").write_text("previous table\n", encoding="utf-8")
    before = {p: p.read_bytes() if p.is_file() else None for p in tmp_path.rglob("*")}
    monkeypatch.setattr(rbm.subprocess, "run", _no_build)
    assert rbm.main(args) == 4
    err = capsys.readouterr().err
    assert "second" in err and pinned.name in err
    assert ("missing" if damage == "missing" else "sha256 differs") in err
    assert {p: p.read_bytes() if p.is_file() else None for p in tmp_path.rglob("*")} == before


@pytest.mark.parametrize("selection", ["unknown", "repeat"])
def test_batch_refuses_invalid_request(tmp_path, monkeypatch, selection):
    src = tmp_path / "SM_Test.fbx"
    src.write_bytes(SYNTHETIC_FBX)
    chosen = ["--variant", "unknown"] if selection == "unknown" else ["--variant", "part-boxes"] * 2
    results, out, args = _batch_args(tmp_path, _batch_bench(tmp_path, src), "--bench", "synth", *chosen)
    monkeypatch.setattr(rbm.subprocess, "run", _no_build)
    assert rbm.main(args) == 4
    assert not results.parent.exists() and not out.exists() and src.read_bytes() == SYNTHETIC_FBX


def test_batch_fresh_cli_refuses_changed_source(tmp_path):
    src = tmp_path / "SM_Test.fbx"
    src.write_bytes(SYNTHETIC_FBX)
    results, out, args = _batch_args(tmp_path, _batch_bench(tmp_path, src), "--bench", "synth", "--variant", "part-boxes")
    src.write_bytes(b"changed FBX")
    proc = subprocess.run([sys.executable, str(TOOLS / "ucx" / "run_benchmarks.py"), *args], cwd=tmp_path,
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 4
    assert "RUN_BENCHMARKS refused: synth:" in proc.stderr and "sha256 differs" in proc.stderr
    assert not results.parent.exists() and not out.exists() and src.read_bytes() == b"changed FBX"


def _stub_build(cmd):
    out = Path(cmd[cmd.index("--") + 2])
    out.write_bytes(SYNTHETIC_FBX)
    out.with_name(out.name + ".variant.json").write_text('{"ok": true, "wall_time_s": 1}', encoding="utf-8")
    return subprocess.CompletedProcess(cmd, 0, "stub build", "")


@pytest.mark.parametrize("fault, expected, diagnostic", [
    ("build-timeout", "build_failed", "timed out"),
    ("bad-report", "build_failed", "JSONDecodeError"),
    ("measure-timeout", "measure_failed", "timed out"),
    ("measure-exit", "measure_failed", "exit 2"),
    ("measure-empty-success", "measure_failed", "without a row"),
    ("measure-row-exit", "pass", "exit 2"),
    ("measure-row-timeout", "pass", "timed out"),
    ("positive-control", "pass", None),
    ("positive-zip", "pass", None),
])
def test_batch_records_attempts(tmp_path, monkeypatch, capsys, fault, expected, diagnostic):
    src = tmp_path / "SM_Test.fbx"
    src.write_bytes(SYNTHETIC_FBX)
    manifest = _batch_bench(tmp_path, src)
    if fault == "positive-zip":
        archive = tmp_path / "source.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.write(src, src.name)
            z.writestr("textures/retained.txt", "synthetic package member")
        archive_sha = rv.sha256(archive)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["objects"][0]["source"].update(kind="zip", local_path=str(archive), sha256=archive_sha,
                                            fbx_local_path=str(src), fbx_sha256=SYNTHETIC_SHA)
        manifest.write_text(json.dumps(data), encoding="utf-8")
    results, out, args = _batch_args(tmp_path, manifest, "--bench", "synth",
                                    "--variant", "part-boxes", "--variant", "single-hull")
    rb, extra = scene()
    rb_path, extra_path = tmp_path / "rb.json", tmp_path / "extra.json"
    rb_path.write_text(json.dumps(rb), encoding="utf-8")
    extra_path.write_text(json.dumps(extra), encoding="utf-8")
    stderr = "x" * 2000 + "\nchild | diagnostic tail"
    calls = []

    def child(cmd, **kw):
        if cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, "synthetic\n", "")
        assert kw["timeout"] > 0
        if "--" in cmd:
            variant = cmd[-1]
            calls.append((variant, "build"))
            if variant == "part-boxes" and fault == "build-timeout":
                raise subprocess.TimeoutExpired(cmd, kw["timeout"], stderr=stderr.encode())
            result = _stub_build(cmd)
            if variant == "part-boxes" and fault == "bad-report":
                fbx = Path(cmd[-2])
                fbx.with_name(fbx.name + ".variant.json").write_text("{", encoding="utf-8")
            return result
        variant = cmd[cmd.index("--variant") + 1]
        calls.append((variant, "measure"))
        case = fault if variant == "part-boxes" else "positive-control"
        if case in {"positive-control", "positive-zip", "measure-row-exit", "measure-row-timeout"}:
            assert rv.main(cmd[2:] + ["--readback", str(rb_path), "--extra", str(extra_path)]) == 0
        if case in {"measure-timeout", "measure-row-timeout"}:
            raise subprocess.TimeoutExpired(cmd, kw["timeout"], stderr=stderr.encode())
        return subprocess.CompletedProcess(cmd, 2 if case in {"measure-exit", "measure-row-exit"} else 0, "", stderr)

    monkeypatch.setattr(rbm.subprocess, "run", child)
    # A completed automated UCX row can pass even if the measurement process later fails.
    # The batch's nonzero exit and diagnostic still carry that process failure.
    assert rbm.main(args) == (0 if diagnostic is None else 1)
    rows = [json.loads(line) for line in results.read_text(encoding="utf-8").splitlines()]
    assert [(r["row"], r["variant"], r["ucx"]["status"]) for r in rows] == [
        ("R1", "part-boxes", expected), ("R2", "single-hull", "pass")]
    assert rows[1]["ucx"]["coverage_and_offsets"]["manual_stage"] == "V016"
    assert calls == [("part-boxes", "build")] + ([] if expected == "build_failed" else [("part-boxes", "measure")]) + [
        ("single-hull", "build"), ("single-hull", "measure")]
    table = results.with_name("RESULTS.md").read_text(encoding="utf-8")
    assert "(2 rows)" in table and "| R1 | synth | part-boxes |" in table and "| R2 | synth | single-hull |" in table
    if expected.endswith("_failed"):
        r = rows[0]
        assert r["failure_stage"] == expected.split("_")[0]
        assert r["triangles"] is None and r["objects"] is None and r["wall_time_s"] is None
        assert diagnostic in r["ucx"]["reason"] and diagnostic in table
        assert len(r["ucx"]["reason"]) <= 500
        if fault in {"build-timeout", "measure-timeout", "measure-exit"}:
            assert "diagnostic tail" in r["ucx"]["reason"]
        assert len(table.splitlines()[7].split(" | ")) == len(table.splitlines()[5].split(" | "))
    elif diagnostic:
        assert diagnostic in capsys.readouterr().err
    assert src.read_bytes() == SYNTHETIC_FBX and out.is_dir()
    if fault == "positive-zip":
        for variant in ("part-boxes", "single-hull"):
            with zipfile.ZipFile(out / "synth" / variant / "SM_Test.zip") as z:
                assert z.read("textures/retained.txt") == b"synthetic package member"
                assert z.read(src.name) == SYNTHETIC_FBX
        assert rv.sha256(tmp_path / "source.zip") == rows[0]["benchmark_source_sha256"]
    if fault == "positive-control":
        # A row from a prior invocation of the same case is not a fresh receipt.
        fault = "measure-exit"
        partial = results.with_name("results.jsonl.partial")
        partial.write_bytes(b"foreign temporary file")
        assert rbm.main(args) == 1
        updated = [json.loads(line) for line in results.read_text(encoding="utf-8").splitlines()]
        assert updated[:2] == rows
        assert [r["ucx"]["status"] for r in updated[2:]] == ["measure_failed", "pass"]
        assert partial.read_bytes() == b"foreign temporary file"


@pytest.mark.parametrize("fault", ["texture-drift", "zip-alias"])
def test_batch_rechecks_texture_at_packaging(tmp_path, monkeypatch, fault):
    src = tmp_path / "SM_Test.fbx"
    src.write_bytes(SYNTHETIC_FBX)
    texture = tmp_path / "map.png"
    texture.write_bytes(b"pinned texture")
    manifest = _batch_bench(tmp_path, src)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["objects"][0]["source"]["textures"] = [{"local_path": str(texture), "sha256": rv.sha256(texture)}]
    manifest.write_text(json.dumps(data), encoding="utf-8")
    results, out, args = _batch_args(tmp_path, manifest, "--bench", "synth", "--variant", "part-boxes")

    def child(cmd, **kw):
        assert "--" in cmd  # never measure a changed texture
        if fault == "texture-drift":
            texture.write_bytes(b"changed after preflight")
        else:
            os.link(src, Path(cmd[-2]).with_suffix(".zip"))
        return _stub_build(cmd)

    monkeypatch.setattr(rbm.subprocess, "run", child)
    assert rbm.main(args) == 1
    row = last_row(results)
    assert row["ucx"]["status"] == "build_failed" and row["failure_stage"] == "package"
    if fault == "texture-drift":
        assert "map.png" in row["ucx"]["reason"] and not list(out.rglob("*.zip"))
    else:
        assert "FileExistsError" in row["ucx"]["reason"]
        assert [path.read_bytes() for path in out.rglob("*.zip")] == [SYNTHETIC_FBX]
    assert src.read_bytes() == SYNTHETIC_FBX


def test_batch_reports_processing_and_render_errors(tmp_path, monkeypatch, capsys):
    src = tmp_path / "SM_Test.fbx"
    src.write_bytes(SYNTHETIC_FBX)
    results, _, args = _batch_args(tmp_path, _batch_bench(tmp_path, src), "--bench", "synth", "--variant", "part-boxes")

    def child(cmd, **kw):
        if "--" in cmd:
            return _stub_build(cmd)
        results.with_name("RESULTS.md").mkdir(parents=True)
        return subprocess.CompletedProcess(cmd, 2, "", "measurement sentinel")

    monkeypatch.setattr(rbm.subprocess, "run", child)
    assert rbm.main(args) == 1
    err = capsys.readouterr().err
    assert "measurement sentinel" in err and "RESULTS.md" in err and "not a regular file" in err
    assert last_row(results)["ucx"]["status"] == "measure_failed"


def test_extra_readback_disables_image_search(tmp_path, monkeypatch):
    src, report = tmp_path / "SM_Test.fbx", tmp_path / "extra.json"
    src.write_bytes(SYNTHETIC_FBX)
    calls = []
    stub = SimpleNamespace(
        ops=SimpleNamespace(wm=SimpleNamespace(read_factory_settings=lambda **kw: None),
                            import_scene=SimpleNamespace(fbx=lambda **kw: calls.append(kw))),
        context=SimpleNamespace(scene=SimpleNamespace(objects=[])),
    )
    monkeypatch.setitem(sys.modules, "bpy", stub)
    script = TOOLS / "extra_readback_blender.py"
    monkeypatch.setattr(sys, "argv", [str(script), "--", str(src), str(report)])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(script))
    assert exc.value.code == 2  # the stub scene is deliberately empty, not a native import
    assert calls == [{"filepath": str(src.resolve()), "use_image_search": False}]
    assert json.loads(report.read_text(encoding="utf-8"))["source_sha256"] == SYNTHETIC_SHA


def test_section_boxes_records_seat_independently_of_report(tmp_path):
    report = tmp_path / "build.json"
    results = tmp_path / "results.jsonl"
    args = cli_args(tmp_path, *scene(), variant_report=report)
    args[args.index("--variant") + 1] = "section-boxes"
    for mode in ("wall", "none"):
        report.write_text(json.dumps({"ok": True, "wall_time_s": 1, "seat": mode}), encoding="utf-8")
        assert rv.main(args) == 0

    rows = rmd.read_rows(results)
    assert [r.get("builder_self_report") for r in rows] == [{"seat": "wall"}, {"seat": "none"}]
    # Compare everything except the new evidence, the row ID and runtime timestamps.
    varying = {"builder_self_report", "row", "measured_at", "measure_time_s"}
    wall, none = ({k: v for k, v in r.items() if k not in varying} for r in rows)
    assert wall == none
    assert rows[0]["ucx"]["status"] == "pass"
    assert rows[0]["ucx"]["checks"]["UCX coverage and offsets"] == "not_run"
    assert rows[0]["class_metrics"]["passages"]["status"] == "not_measured"

    text = rmd.write(results).read_text(encoding="utf-8")
    assert "| R1 | synth | section-boxes [seat: wall] |" in text
    assert "| R2 | synth | section-boxes [seat: none] |" in text
    assert "builder self-report, not R12/R13 acceptance or passage acceptance (R1, R2)" in text


@pytest.mark.parametrize("mode", [{"seat": "wall"}, {}], ids=["wall", "legacy"])
def test_variant_labels_passages_and_seat_self_report(tmp_path, mode):
    report = tmp_path / "build.json"
    report.write_text(json.dumps({"ok": True, "wall_time_s": 1, **mode, "seat_report": {"seated": 2}}),
                      encoding="utf-8")
    results = tmp_path / "results.jsonl"
    args = cli_args(tmp_path, *scene(), variant_report=report)
    args[args.index("--variant") + 1] = "section-boxes"
    assert rv.main(args) == 0
    row = last_row(results)
    assert row["ucx"]["status"] == "pass" and row["ucx"]["checks"]["UCX triangle budget"] == "pass"
    assert row["ucx"]["checks"]["UCX coverage and offsets"] == "not_run"
    assert row["class_metrics"]["passages"]["status"] == "not_measured"
    assert row["builder_self_report"] == {**mode, "seat_report": {"seated": 2}}
    text = rmd.write(results).read_text(encoding="utf-8")
    assert f"| R1 | synth | section-boxes [seat: {mode.get('seat', 'not recorded')}] |" in text
    assert "passages: not measured" in text
    assert "builder self-report, not R12/R13 acceptance or passage acceptance" in text


@pytest.mark.parametrize("variant", ["section-boxes", "part-boxes"])
def test_seat_provenance_does_not_promote_missing_or_inapplicable_modes(tmp_path, variant):
    report = tmp_path / "build.json"
    results = tmp_path / "results.jsonl"
    args = cli_args(tmp_path, *scene(with_ucx=False), variant_report=report)
    args[args.index("--variant") + 1] = variant
    fields = [{}, {"seat": None}, {"seat": ""}, {"seat": "Wall"}, {"seat": []},
              {"seat": math.nan}, {"seat": math.inf}]
    if variant == "part-boxes":
        fields += [{"seat": "wall"}, {"seat": "none"}]
    for field in fields:
        report.write_text(json.dumps({"ok": True, "wall_time_s": 1, **field}), encoding="utf-8")
        assert rv.main(args) == 0  # A recorded attempt is not a passing check.

    rows = rmd.read_rows(results)
    assert len(rows) == len(fields)
    assert all("builder_self_report" not in r and r["ucx"]["status"] == "fail" for r in rows)
    original = results.read_bytes()
    out = rmd.write(results)
    text = out.read_text(encoding="utf-8")
    label = f"{variant} [seat: not recorded]" if variant == "section-boxes" else variant
    assert all(f"| {r['row']} | synth | {label} |" in text for r in rows)
    assert rmd.write(results).read_text(encoding="utf-8") == text
    assert results.read_bytes() == original


# ---- variants ---------------------------------------------------------------------------------------------------------------

def _scene_arrays(*boxes):
    v, t = [], []
    for lo, hi in boxes:
        t += [tuple(i + len(v) for i in tri) for tri in BOX_T]
        v += box(lo, hi)
    return np.array(v, float), np.array(t, np.int64)


def box_hull(points):
    p = np.asarray(points, float)
    return np.array(box(p.min(0), p.max(0))), np.array(BOX_T)


def _min_gap(pieces):
    gaps = [uv_.sat_gap((np.asarray(a[0], float), np.asarray(a[1])), (np.asarray(b[0], float), np.asarray(b[1])))
            for i, a in enumerate(pieces) for b in pieces[i + 1:]]
    return min(gaps) if gaps else math.inf


def test_ucx_variant_blender_driver_loads_without_editable_install(tmp_path):
    # Expose NumPy as Blender does, without processing the venv's editable .pth files.
    probe = """\
import importlib.util
import runpy
import sys

sys.path.append(sys.argv[2])
assert importlib.util.find_spec('twinqa') is None
driver = runpy.run_path(sys.argv[1])
assert driver['ub'].ucx_triangle_limit(300_000) == 15_000
"""
    driver = TOOLS / "ucx" / "build_variant_blender.py"
    numpy_site = Path(np.__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", probe, str(driver), str(numpy_site)],
        cwd=tmp_path, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("variant", uv_.VARIANTS)
def test_every_variant_gives_separated_closed_pieces(variant):
    v, t = _scene_arrays(((0, 0, 0), (4, 4, 3)), ((6, 0, 0), (9, 3, 6)), ((4, 0, 0), (6, 1, 1)))
    pieces, info = uv_.build(variant, v, t, model_triangles=len(t), hull_fn=box_hull)
    assert info["pieces"] == len(pieces) >= 1
    assert _min_gap(pieces) >= uv_.MERGE_GAP_M - 1e-9
    from twinqa.geometry.ucx_audit import is_closed, is_convex

    for pv, pt in pieces:
        pv, pt = [tuple(map(float, p)) for p in pv], [tuple(map(int, f)) for f in pt]
        assert is_closed(pt) and is_convex(pv, pt)


def test_part_boxes_keeps_separated_parts_and_merges_touching_ones():
    v, t = _scene_arrays(((0, 0, 0), (1, 1, 1)), ((3, 0, 0), (4, 1, 1)))
    assert len(uv_.build("part-boxes", v, t, model_triangles=24)[0]) == 2
    v, t = _scene_arrays(((0, 0, 0), (1, 1, 1)), ((1.001, 0, 0), (2, 1, 1)))  # 1 mm apart < 3 mm
    assert len(uv_.build("part-boxes", v, t, model_triangles=24)[0]) == 1
    v, t = _scene_arrays(((0, 0, 0), (1, 1, 1)), ((1.0031, 0, 0), (2, 1, 1)))  # just over the gap: kept apart
    assert len(uv_.build("part-boxes", v, t, model_triangles=24)[0]) == 2


def test_slice_prisms_cut_at_levels():
    v, t = _scene_arrays(((0, 0, 0), (10, 10, 3)), ((0, 0, 3), (5, 5, 6)))
    pieces, info = uv_.build("slice-prisms", v, t, model_triangles=24)
    assert info["levels_m"] == [0.0, 3.0, 6.0] and len(pieces) == 2


def test_slice_prisms_near_collinear_plan_gives_convex_pieces_after_float32():
    """Regression (TOW02 R12: 48/49 non-convex): near-collinear plan points made sliver cap triangles."""
    from twinqa.geometry.ucx_audit import is_closed, is_convex, weld

    ring = []
    for x in np.linspace(0, 30, 61):  # long facade bulging out by < 1 mm: all 61 points are on the hull
        ring.append((100 + x, 200 - 8e-4 * (1 - ((x - 15) / 15) ** 2)))
    ring += [(130, 215), (100, 215)]
    v, t = [], []
    for z0, z1 in ((0, 3), (3, 6)):
        base = len(v)
        v += [(x, y, z0) for x, y in ring] + [(x, y, z1) for x, y in ring]
        k = len(ring)
        t += [(base + i, base + (i + 1) % k, base + k + i) for i in range(k)]
        t += [(base, base + i + 1, base + i) for i in range(1, k - 1)]  # bottom cap: horizontal face -> level
    pieces, _ = uv_.build("slice-prisms", np.array(v, float), np.array(t), model_triangles=len(t))
    for pv, pt in pieces:
        f32 = [tuple(float(c) for c in np.float32(p)) for p in pv]
        wv, wt = weld(f32, [tuple(map(int, f)) for f in pt])
        assert is_closed(wt) and is_convex(wv, wt)
        assert len(pv) <= 2 * 8  # the 61 facade points are one edge after simplification


@pytest.mark.parametrize("bad", [np.zeros((0, 3)), np.array([[0, 0, 0], [1, 0, 0], [np.nan, 1, 0]])])
def test_variants_fail_closed_on_empty_and_nan(bad):
    t = np.zeros((0, 3), np.int64) if len(bad) == 0 else np.array([[0, 1, 2]])
    for variant in uv_.ALL_VARIANTS:
        with pytest.raises(uv_.VariantError):
            uv_.build(variant, bad, t, model_triangles=1, hull_fn=box_hull)


def _inside(pieces, p, eps=1e-6):
    return any(((np.asarray(pv).min(0) - eps <= p) & (p <= np.asarray(pv).max(0) + eps)).all() for pv, _ in pieces)


RING = (((0, 0, 0), (10, 0.3, 3)), ((0, 9.7, 0), (10, 10, 3)), ((0, 0.3, 0), (0.3, 9.7, 3)), ((9.7, 0.3, 0), (10, 9.7, 3)))


def test_section_boxes_keep_courtyard_open_and_fill_roofed_room():
    """#2053: a courtyard (walls, no roof) stays free; the same walls under a roof are one filled room."""
    v, t = _scene_arrays(*RING)
    open_ring, _ = uv_.build("section-boxes", v, t, model_triangles=len(t))
    assert not _inside(open_ring, np.array([5, 5, 1.5])) and _inside(open_ring, np.array([5, 0.15, 1.5]))
    v, t = _scene_arrays(*RING, ((0, 0, 3), (10, 10, 3.3)))
    room, info = uv_.build("section-boxes", v, t, model_triangles=len(t))
    assert _inside(room, np.array([5, 5, 1.5])) and info["pieces"] <= 4
    assert _min_gap(room) >= uv_._load_builder().GAP_M - 1e-9


def test_section_boxes_canopy_over_pavement_is_not_a_pillar():
    """#2053: a cell with a pavement and a canopy above keeps the walkable space between them free."""
    v, t = _scene_arrays(((0, 0, 0), (10, 10, 0.1)), ((0, 0, 3), (10, 3, 3.2)))
    pieces, _ = uv_.build("section-boxes", v, t, model_triangles=len(t))
    assert not _inside(pieces, np.array([5, 1.5, 1.5]))
    assert _inside(pieces, np.array([5, 1.5, 3.1])) and _inside(pieces, np.array([5, 5, 0.05]))


@pytest.mark.parametrize("width, depth, paved", [(4, 15, False), (10, 10, False), (4, 40, False), (4, 15, True)])
def test_section_boxes_keep_low_share_covered_arch_open(width, depth, paved):
    end = 30 + width
    boxes = [((0, 0, 0), (30, depth, 20)), ((end, 0, 0), (end + 30, depth, 20)),
             ((30, 0, 5), (end, depth, 20))]
    if paved:
        boxes.append(((30, 0, 0), (end, depth, 0.1)))
    v, t = _scene_arrays(*boxes)
    pieces, _ = uv_.build("section-boxes", v, t, model_triangles=len(t))
    x, y_mid = 30 + width / 2, depth / 2
    passage = [(x, y, z) for y in np.linspace(0.5, depth - 0.5, 9) for z in (1, 2.5, 4)]
    assert sum(_inside(pieces, p) for p in passage) == 0
    assert all(_inside(pieces, p) for p in ((15, y_mid, 2.5), (end + 15, y_mid, 2.5), (x, y_mid, 8)))
    if paved:
        assert _inside(pieces, (x, y_mid, 0.05))
    assert _min_gap(pieces) >= uv_._load_builder().GAP_M - 1e-9


def test_section_boxes_stack_repeated_storeys_and_fit_the_facade():
    """#2053: the same plan over two levels is one box, its sides on the facade (gap/2 inside), not on the grid."""
    v, t = _scene_arrays(((0.07, 0.11, 0), (10.07, 10.11, 3)), ((0.07, 0.11, 3), (10.07, 10.11, 6)))
    pieces, info = uv_.build("section-boxes", v, t, model_triangles=len(t))
    assert info["levels_m"] == [0.0, 3.0, 6.0] and len(pieces) == 1
    h = uv_._load_builder().GAP_M / 2
    lo, hi = np.asarray(pieces[0][0]).min(0), np.asarray(pieces[0][0]).max(0)
    assert np.allclose(lo, [0.07 + h, 0.11 + h, h], atol=1e-6) and np.allclose(hi, [10.07 - h, 10.11 - h, 6 - h], atol=1e-6)


def _terrain(n=20, size=20.0):
    """Flat for x < 10, a curved slope (up to 63 deg) for x > 10; a welded grid of 2 n^2 triangles."""
    xs = np.linspace(0, size, n + 1)
    gx, gy = np.meshgrid(xs, xs, indexing="ij")
    gz = np.where(gx > 10, 0.1 * (gx - 10) ** 2, 0.0)
    v = np.column_stack([gx.ravel(), gy.ravel(), gz.ravel()])
    t = []
    for i in range(n):
        for j in range(n):
            a, b, c, d = i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1
            t += [(a, b, c), (a, c, d)]
    return v, np.array(t, np.int64)


def test_ground_coarse_faces_flat_coarse_slope_on_existing_faces():
    """#2053 (K16): the flat half is a few large prisms, every slope face keeps its own plane (deviation 0)."""
    from twinqa.geometry.ucx_audit import is_closed, is_convex

    v, t = _terrain()
    pieces, info = uv_.build("ground-coarse-faces", v, t, model_triangles=len(t))
    assert info["flat_pieces"] <= 4 and info["slope_faces"] > 0
    assert info["max_vertical_dev_m"] <= uv_.GROUND_TOL_M and info["flat_max_vertical_dev_m"] <= uv_.GROUND_TOL_M
    strict, sinfo = uv_.build("ground-coarse-faces", v, t, model_triangles=len(t), tol=1e-6)
    assert sinfo["clusters"] == 9 and sinfo["max_vertical_dev_m"] <= 1e-6  # one prism per planar slope strip
    assert info["pieces"] == info["flat_pieces"] + info["clusters"] - info["dropped_slivers"]
    assert _min_gap(pieces) >= 0.002  # [D098] floor between the BSP prisms and the slope prisms too
    for pv, pt in pieces:
        pv, pt = [tuple(map(float, p)) for p in pv], [tuple(map(int, f)) for f in pt]
        assert is_closed(pt) and is_convex(pv, pt)


def test_ground_coarse_faces_never_overlaps_the_bsp_part():
    """#2053 replay case 06 had 4 overlapping pairs (to 3 mm) between BSP prisms and slope prisms: a slope
    prism closer than 3 mm to any piece is shrunk, then dropped."""
    v, t = _terrain()
    k = len(v)  # a steep face hovering over the flat half: highest surface, but over a BSP prism in plan
    v = np.vstack([v, [(2.0, 2.0, 0.05), (4.0, 2.0, 0.05), (3.0, 4.0, 0.9)]])
    t = np.vstack([t, [(k, k + 1, k + 2)]])
    pieces, info = uv_.build("ground-coarse-faces", v, t, model_triangles=len(t))
    assert info["dropped_slivers"] >= 1
    assert info["dropped_plan_area_m2"] == pytest.approx(2.0)
    assert _min_gap(pieces) >= uv_.MERGE_GAP_M - 1e-9


def test_more_than_999_pieces_is_an_error():
    boxes = [((3 * i, 0, 0), (3 * i + 1, 1, 1)) for i in range(1000)]
    v, t = _scene_arrays(*boxes)
    with pytest.raises(uv_.VariantError, match="1000 pieces > 999"):
        uv_.build("part-boxes", v, t, model_triangles=len(t))
    with pytest.raises(uv_.VariantError, match="unknown variant"):
        uv_.build("nope", v, t, model_triangles=len(t))


# ---- benchmark set and docs -------------------------------------------------------------------------------------------------

def test_benchmarks_list_four_objects_with_sha256_and_no_private_file_committed():
    data = json.loads((ROOT / "benchmark/methods/benchmarks.json").read_text(encoding="utf-8"))
    ids = [o["id"] for o in data["objects"]]
    assert ids == ["kpp1", "ac08", "tow02", "vatutino-ground"]
    for o in data["objects"]:
        assert re.fullmatch(r"[0-9a-f]{64}", o["source"]["sha256"]) and o["source"]["fetch"]
        assert set(o["classes"]) <= set(mm.CLASSES)
        for ref in o["reference_pictures"].values():
            assert re.fullmatch(r"[0-9a-f]{64}", ref["sha256"])
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "benchmark/methods", "docs/methods", "tools/methods"],
                             capture_output=True, text=True, check=True).stdout.split()
    assert not [p for p in tracked if p.lower().endswith((".fbx", ".zip", ".max", ".blend", ".png"))]


def test_methods_benchmarks_use_verified_drive_references():
    data = json.loads((ROOT / "benchmark/methods/benchmarks.json").read_text(encoding="utf-8"))
    entries = {row["id"]: row for row in data["objects"]}
    ac08 = entries["ac08"]
    refs = [ac08["source"]["local_path"], ac08["source"]["fbx_local_path"],
            entries["vatutino-ground"]["source"]["local_path"],
            *(r["local_path"] for r in ac08["reference_pictures"].values())]
    assert len(set(refs)) == 7
    assert all(p.startswith("G:/Мой диск/AGR-") for p in refs), refs


def test_docs_structure_six_classes():
    base = ROOT / "docs" / "methods"
    assert (base / "README.md").is_file()
    assert sorted(p.name for p in base.iterdir() if p.is_dir() and p.name != "parametric-parts") == sorted(mm.CLASSES)
    for cls in mm.CLASSES:
        for f in ("VARIANTS.md", "RESULTS.md", "WHEN.md"):
            assert (base / cls / f).is_file(), (cls, f)


def test_ucx_class_has_nine_measured_rows_and_when_rules_cite_rows(tmp_path):
    base = ROOT / "docs" / "methods" / "ucx-collisions"
    rows = rmd.read_rows(base / "results.jsonl")
    measured = [r for r in rows if not r.get("build_error")]
    pairs = {(r["variant"], r["benchmark"]) for r in measured}
    assert len({v for v, _ in pairs}) >= 3 and {"kpp1", "ac08", "tow02"} <= {b for _, b in pairs}
    assert len(measured) >= 9
    committed_results = (base / "results.jsonl").read_bytes()
    copied_results = tmp_path / "results.jsonl"
    copied_results.write_bytes(committed_results)
    assert rmd.write(copied_results).read_bytes() == (base / "RESULTS.md").read_bytes()
    assert copied_results.read_bytes() == committed_results
    ids = {r["row"] for r in rows}
    rules = [ln for ln in (base / "WHEN.md").read_text(encoding="utf-8").splitlines() if ln.startswith("- ")]
    assert 1 <= len(rules) <= 15
    for rule in rules:
        cited = re.findall(r"\bR\d+\b", rule)
        assert cited and set(cited) <= ids, rule


@pytest.mark.blender
def test_end_to_end_tiny_fbx_in_blender(tmp_path):
    """A real FBX: build a cube in Blender, run a variant, measure it (opt-in: -m blender)."""
    from dt_ai.core.blender_runner import blender_executable

    exe = blender_executable()
    src = tmp_path / "SM_Test.fbx"
    make = tmp_path / "make.py"
    make.write_text("import bpy,sys\nbpy.ops.wm.read_factory_settings(use_empty=True)\n"
                    "bpy.ops.mesh.primitive_cube_add(size=2)\nbpy.context.object.name='SM_Test_Main'\n"
                    "bpy.ops.export_scene.fbx(filepath=sys.argv[-1])\n", encoding="utf-8")
    subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(make), "--",
                    str(src)], check=True,
                   capture_output=True, timeout=300)
    out = tmp_path / "v" / "SM_Test.fbx"
    subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1", "--python",
                    str(TOOLS / "ucx" / "build_variant_blender.py"), "--", str(src), str(out), "kernel-boxes"],
                   check=True, capture_output=True, timeout=600)
    bench = bench_file(tmp_path)
    res = tmp_path / "res.jsonl"
    code = rv.main([str(out), "--bench", "synth", "--class", "ucx-collisions", "--variant", "kernel-boxes",
                    "--variant-report", str(out) + ".variant.json", "--results", str(res), "--benchmarks", str(bench)])
    assert code == 0
    row = last_row(res)
    assert row["objects"]["ucx"] >= 1 and row["class_metrics"]["ucx_fit"]["model_to_ucx_max_m"] < 0.01
