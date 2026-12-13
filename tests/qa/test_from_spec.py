"""Engine from_spec (archive/2026-11:docs/HARNESS_PLAN.md §9): spec -> model -> benchmark checkers, before the real B01 etalon.

The etalon here is the SYNTHETIC box of test_geometry_checks (not the user's etalon, issue #12);
the spec is tests/fixtures/spec-b01-v0.3.json. Build inputs the spec does not carry (parapet
thickness, material IDs) are given explicitly, as `jobs/<object>/materials.json` will.
"""
import json
from dataclasses import replace
import subprocess
from pathlib import Path

import numpy as np
import pytest
import shapely
from shapely.geometry import Polygon

from dt_ai.geometry.from_spec import BuildError, BuildInputs, build
from dt_ai.spec.model import Spec
from test_geometry_checks import FACADE, PLANE, REVEAL, ROOF, TOL, box_dump
from twinqa.geometry import checks
import run_benchmark
from twinqa.geometry.mesh import edge_uses, from_dump, weld
from twinqa.scene import find_blender

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = json.loads((ROOT / "tests/fixtures/spec-b01-v0.3.json").read_text(encoding="utf-8"))
INPUTS = BuildInputs(parapet_thickness_m=0.3, facade_id=FACADE, reveal_id=REVEAL, roof_id=ROOF, opening_id=PLANE)


def spec(**changes):
    data = json.loads(json.dumps(FIXTURE))
    for key, value in changes.items():
        data[key] = value
    return Spec.model_validate(data)


def by_id(report):
    return {c["id"]: c for c in report["checks"]}


def t_junctions(dump):
    """Vertices lying strictly inside an edge of another face (a geometric T-junction)."""
    soup = from_dump(dump)
    v = soup.vertices
    edges = {tuple(sorted((int(a), int(b)))) for t in soup.triangles for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))}
    hits = 0
    for a, b in edges:
        p, q = v[a], v[b]
        d = q - p
        length2 = float(d @ d)
        s = (v - p) @ d / length2
        off = np.linalg.norm(v - p - np.outer(s, d), axis=1)
        hits += int(np.sum((s > 1e-6) & (s < 1 - 1e-6) & (off < 1e-6)))
    return hits


def test_b01_spec_builds_a_model_that_passes_every_check_against_the_synthetic_etalon():
    model = from_dump(build(spec(), INPUTS))
    report = checks.run(model, from_dump(box_dump()), spec(), TOL)
    assert report["passed"], [(c["id"], c["value"]) for c in report["checks"] if c["status"] != "pass"]
    assert [o["cover"] for o in by_id(report)["opening_planes"]["details"]["openings"]] == [1.0, 1.0]
    assert by_id(report)["silhouettes"]["value"] == 1.0


def test_model_is_all_quads_welded_and_open_only_at_the_bottom_and_the_roof_inset():
    dump = build(spec(), INPUTS)
    body = dump["meshes"][0]
    assert set(body["polygon_sizes"]) == {4} and len(body["triangles"]) == 2 * len(body["polygon_sizes"])
    soup = from_dump(dump)
    ids = weld(soup.vertices, TOL["weld_m"])
    edges, counts, _ = edge_uses(soup.triangles, ids)
    assert counts.max() <= 2                                   # no fin
    assert t_junctions(dump) == 0
    open_z = soup.vertices[np.unique(ids, return_index=True)[1]][edges[counts == 1].ravel(), 2]
    # only the bottom ring and the inset roof joint: the hole at 6.6, the plate 5 mm above it (user 2026-10-10 [D038])
    assert set(np.round(open_z, 6).tolist()) == {0.0, 6.6, 6.605}
    assert {lv["name"] for lv in dump["helpers"]} == {"LEVEL_L0", "LEVEL_L1", "LEVEL_roof"}


def test_faces_point_out_and_up():
    soup = from_dump(build(spec(), INPUTS))
    c = soup.corners()
    n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    centre = c.mean(1)
    walls = (soup.material_ids == FACADE)
    out = centre[walls, :2] - [5, 5]
    assert np.all(np.einsum("ij,ij->i", n[walls, :2], out) > 0)
    flat = soup.material_ids == ROOF
    horizontal = flat & (np.abs(n[:, 2]) > 0)
    assert np.all(n[horizontal, 2] > 0)


def test_windows_on_other_walls_match_the_etalon_built_the_same_way():
    # wall 2 runs from (10, 10) to (0, 10): x_m is measured from its start point
    data = json.loads(json.dumps(FIXTURE))
    data["floors"][0]["openings"].append({**data["floors"][0]["openings"][0], "wall": 2, "x_m": 6.0, "w_m": 1.0})
    data["floors"][0]["openings"].append({**data["floors"][0]["openings"][0], "wall": 1, "x_m": 4.0, "sill_m": 0.0,
                                          "h_m": 2.1, "kind": "door"})
    s = Spec.model_validate(data)
    windows = [(0, 2.0, 3.5, 0.9, 2.4), (2, 6.0, 7.0, 0.9, 2.4), (1, 4.0, 5.5, 0.0, 2.1),
               (0, 2.0, 3.5, 4.2, 5.7), (2, 6.0, 7.0, 4.2, 5.7), (1, 4.0, 5.5, 3.3, 5.4)]
    report = checks.run(from_dump(build(s, INPUTS)), from_dump(box_dump(windows=windows)), s, TOL)
    assert report["passed"], report["failed"] + report["not_measured"]
    assert len(by_id(report)["opening_planes"]["details"]["openings"]) == 6


def test_plane_id_from_the_opening_then_its_type_then_the_default():
    data = json.loads(json.dumps(FIXTURE))
    data["floors"][0]["openings"][0]["material_id"] = 12
    soup = from_dump(build(Spec.model_validate(data), INPUTS))
    assert 12 in set(soup.material_ids.tolist()) and PLANE not in set(soup.material_ids.tolist())
    by_type = BuildInputs(**{**INPUTS.__dict__, "opening_ids_by_type": {5: 13}})
    assert 13 in set(from_dump(build(spec(), by_type)).material_ids.tolist())


def test_grille_gets_no_hole():
    data = json.loads(json.dumps(FIXTURE))
    data["floors"][0]["openings"][0]["kind"] = "grille"
    soup = from_dump(build(Spec.model_validate(data), INPUTS))
    assert REVEAL not in set(soup.material_ids.tolist()) and PLANE not in set(soup.material_ids.tolist())


@pytest.mark.parametrize("change, message", [
    ({"contour": [[0, 0], [10, 0], [10, 10, {"r": 1.0}], [0, 10]]}, "rounded corners"),
])
def test_what_this_step_cannot_build_is_an_error_not_a_guess(change, message):
    data = json.loads(json.dumps(FIXTURE))
    data["floors"][0].update(change)
    with pytest.raises(BuildError, match=message):
        build(Spec.model_validate(data), INPUTS)


# pattern floor-step: a contour per floor; at each step a ledge (up, roof ID) or a soffit (down, facade ID)


def stepped(lower, upper, openings_l1=()):
    def edit(d):
        d["floors"] = [{"level": "L0", "contour": lower, "openings": [d["floors"][0]["openings"][0]]},
                       {"level": "L1", "contour": upper, "openings": list(openings_l1)}]
    return edited(edit)


def horizontal(soup, z, mid, up):
    c = soup.corners()
    n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    sel = (soup.material_ids == mid) & np.all(np.abs(c[:, :, 2] - z) < 1e-9, axis=1) & ((n[:, 2] > 0) == up)
    return float(np.linalg.norm(n[sel], axis=1).sum() / 2)


def topology_ok(dump):
    soup = from_dump(dump)
    _, counts, _ = edge_uses(soup.triangles, weld(soup.vertices, TOL["weld_m"]))
    loops = checks.check_mesh(soup, TOL, checks.load_ranges())["details"]["open_loops"]
    # open only at the bottom and at the inset slab joints (pattern roof-inset-plane, user rule 2026-10-10 [D038])
    return counts.max() <= 2 and t_junctions(dump) == 0 and all(lp["allowed"] for lp in loops)         and [lp["kind"] for lp in loops].count("bottom") == 1


def test_ledge_where_the_floor_below_reaches_out():
    s = stepped([[0, 0], [10, 0], [10, 10], [0, 10]], [[4, 0], [10, 0], [10, 10], [4, 10]])
    dump = build(s, INPUTS)
    soup = from_dump(dump)
    assert horizontal(soup, 3.3, ROOF, True) == pytest.approx(40.0)      # ledge 4 x 10 m at L1
    assert horizontal(soup, 3.3, FACADE, False) == 0.0
    assert topology_ok(dump)


def test_soffit_where_the_floor_above_overhangs():
    # user 2026-10-10 [D043]: the soffit under an overhang takes the facade ID
    s = stepped([[4, 0], [10, 0], [10, 10], [4, 10]], [[0, 0], [10, 0], [10, 10], [0, 10]])
    dump = build(s, INPUTS)
    soup = from_dump(dump)
    assert horizontal(soup, 3.3, FACADE, False) == pytest.approx(40.0)
    assert horizontal(soup, 3.3, ROOF, True) == 0.0
    assert topology_ok(dump)


def test_window_on_the_wall_above_the_ledge():
    window = {"wall": 3, "x_m": 4.0, "sill_m": 0.9, "w_m": 1.5, "h_m": 1.5, "kind": "window"}   # wall 3: (4,10)->(4,0)
    s = stepped([[0, 0], [10, 0], [10, 10], [0, 10]], [[4, 0], [10, 0], [10, 10], [4, 10]], [window])
    dump = build(s, INPUTS)
    soup = from_dump(dump)
    planes = soup.corners()[soup.material_ids == PLANE]
    assert np.allclose(planes[planes[:, :, 2].min(1) > 3.3][:, :, 0], 4.2)   # npm_min: full 0.2 m depth, inward +x
    assert topology_ok(dump)


def test_l_shaped_upper_floor_over_a_rectangle():
    s = stepped([[0, 0], [10, 0], [10, 10], [0, 10]], [[0, 0], [10, 0], [10, 4], [4, 4], [4, 10], [0, 10]])
    dump = build(s, INPUTS)
    assert horizontal(from_dump(dump), 3.3, ROOF, True) == pytest.approx(36.0)
    assert topology_ok(dump)


def test_step_model_passes_the_checks_against_itself():
    s = stepped([[0, 0], [10, 0], [10, 10], [0, 10]], [[4, 0], [10, 0], [10, 10], [4, 10]])
    soup = from_dump(build(s, INPUTS))
    report = checks.run(soup, soup, s, TOL)
    assert report["passed"], report["failed"] + report["not_measured"]


# Codex review 1 of PR #50


def edited(edit):
    data = json.loads(json.dumps(FIXTURE))
    edit(data)
    return Spec.model_validate(data)


@pytest.mark.parametrize("edit, message", [
    (lambda d: d["floors"][0]["openings"][0].update({"plane_conflict": True}), "plane_conflict"),
    (lambda d: d["floors"][0]["openings"][0].update({"x_m": 0.0}), "wall end"),
    (lambda d: d["floors"][0]["openings"][0].update({"x_m": 8.5}), "wall end"),
    (lambda d: d["floors"][0]["openings"][0].update({"depth_m": 0.0}), "depth 0"),
    (lambda d: d["floors"][0]["openings"].append({**d["floors"][0]["openings"][0], "x_m": 3.5}), "touch or overlap"),
    (lambda d: d["floors"][0]["openings"].append({**d["floors"][0]["openings"][0], "x_m": 3.0}), "touch or overlap"),
    (lambda d: d["attachments"].append({"kind": "balcony"}), "attachments"),
])
def test_unsupported_or_unresolved_openings_are_errors(edit, message):
    with pytest.raises(BuildError, match=message):
        build(edited(edit), INPUTS)


def test_opening_reaching_the_roof_level_is_an_error():
    def edit(d):
        d["floors"][1] = {"level": "L1", "contour": d["floors"][0]["contour"], "openings": [
            {"wall": 0, "x_m": 2.0, "sill_m": 3.1, "w_m": 1.5, "h_m": 0.5, "kind": "window", "depth_m": 0.4}]}
    with pytest.raises(BuildError, match="below the roof level"):
        build(edited(edit), INPUTS)


def test_floors_must_cover_every_level():
    def edit(d):
        d["floors"] = [{"level": "L1", "contour": d["floors"][0]["contour"], "openings": []}]
    with pytest.raises(BuildError, match="cover every level"):
        build(edited(edit), INPUTS)


def test_cross_level_opening_in_a_typical_template_is_asked_not_copied():
    def edit(d):
        d["levels"] = [{"name": "L0", "elev_m": 0.0}, {"name": "L1", "elev_m": 3.3}, {"name": "L2", "elev_m": 6.6},
                       {"name": "roof", "elev_m": 9.9}]
        d["floors"] = [{"level": "L0", "contour": d["floors"][0]["contour"], "openings": [
                           {"wall": 0, "x_m": 2.0, "sill_m": 0.0, "w_m": 1.5, "h_m": 3.5, "kind": "window",
                            "level_from": "L0", "level_to": "L1"}]},
                       {"level": "L1", "typical_of": "L0", "repeat_to": "L2"}]
    with pytest.raises(BuildError, match="ask the user"):
        build(edited(edit), INPUTS)


@pytest.mark.parametrize("profile, seat", [("npm_min", 0.2), ("mid", 0.1)])
def test_plane_seat_follows_the_profile(profile, seat):
    # C24 final, user decision 2026-10-10 [D037]: npm_min at the full opening depth (0.2 m), mid at half of it
    soup = from_dump(build(edited(lambda d: d.update({"profile": profile})), INPUTS))
    c = soup.corners()
    planes, reveals = c[soup.material_ids == PLANE], c[soup.material_ids == REVEAL]
    assert np.allclose(planes[:, :, 1], seat)                  # wall 0 at y = 0
    assert np.isclose(reveals[:, :, 1].max(), seat)            # no reveal behind the plane


def test_planes_face_out_and_reversed_planes_fail_the_checker():
    dump = build(spec(), INPUTS)
    soup = from_dump(dump)
    c = soup.corners()[soup.material_ids == PLANE]
    n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    assert np.all(n[:, 1] < 0)                                 # wall 0 faces -y
    body = dump["meshes"][0]
    body["triangles"] = [t[::-1] if m == PLANE else t for t, m in zip(body["triangles"], body["material_ids"])]
    report = checks.run(from_dump(dump), from_dump(box_dump()), spec(), TOL)
    assert "opening_planes" in report["failed"]


@pytest.mark.parametrize("contour", [
    [[0, 0], [10, 0], [10, 4], [6, 4], [6, 10], [0, 10]],                              # L
    [[0, 0], [10, 0], [10, 10], [7, 10], [7, 6], [3, 6], [3, 10], [0, 10]],            # U
])
def test_rectilinear_contours_build_without_t_junctions(contour):
    def edit(d):
        d["floors"][0]["contour"] = contour
    dump = build(edited(edit), INPUTS)
    soup = from_dump(dump)
    _, counts, _ = edge_uses(soup.triangles, weld(soup.vertices, TOL["weld_m"]))
    assert counts.max() <= 2 and t_junctions(dump) == 0


def test_floor_records_in_any_order_build_the_same_model():
    # Codex review 2 of PR #50
    reversed_floors = edited(lambda d: d.update({"floors": d["floors"][::-1]}))
    assert build(reversed_floors, INPUTS) == build(spec(), INPUTS)



def test_checker_wants_the_plane_at_the_profiles_seat():
    # C24 final: npm_min plane at the full depth (0.2 m) +- opening_plane_offset_m; a plane at half fails
    half = box_dump(depth=0.1)
    report = checks.run(from_dump(half), from_dump(box_dump()), spec(), TOL)
    assert "opening_planes" in report["failed"]
    mid = edited(lambda d: d.update({"profile": "mid"}))
    assert by_id(checks.run(from_dump(half), from_dump(half), mid, TOL))["opening_planes"]["status"] == "pass"
# The chain from an etalon FBX to the checker report (tools/qa/run_benchmark.py), synthetic etalon


@pytest.fixture
def admitted_mesh_export(admitted_writer_fixture, monkeypatch):
    import shutil
    import sys

    checkout = admitted_writer_fixture
    rel = Path("tools/export/export_mesh_blender.py")
    (checkout / rel).parent.mkdir(parents=True)
    shutil.copyfile(ROOT / rel, checkout / rel)
    shutil.copytree(ROOT / "src/dt_ai", checkout / "src/dt_ai", ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(ROOT / name, checkout / name)
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(Path(sys.executable).parents[1]))
    monkeypatch.setattr(run_benchmark, "EXPORT", checkout / rel)
    return checkout / rel


@pytest.mark.blender
@pytest.mark.skipif(find_blender() is None, reason="Blender not installed")
def test_chain_from_a_synthetic_etalon_fbx_to_a_green_report(tmp_path, admitted_mesh_export):
    src = tmp_path / "etalon-src.json"
    src.write_text(json.dumps({**box_dump(), "source": "etalon.fbx"}), encoding="utf-8")
    base = [find_blender(), "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1"]
    subprocess.run(base + ["--python", str(admitted_mesh_export), "--", str(src),
                           str(tmp_path / "etalon.blend"), str(tmp_path / "etalon.fbx")], check=True, capture_output=True)
    bench = ROOT / "benchmark/bench-b01-box"
    argv = ["--etalon", str(tmp_path / "etalon.fbx"), "--object", str(bench / "object.json"),
            "--tolerances", str(bench / "tolerances.json"), "--output", str(tmp_path / "run")]
    assert run_benchmark.main(argv) == 0
    summary = json.loads((tmp_path / "run/summary.json").read_text(encoding="utf-8"))
    assert summary["steps"]["spec"] == {"status": "done", "questions": 0}
    assert summary["steps"]["etalon_self"]["passed"] and summary["steps"]["model_check"]["passed"]
    spec = json.loads((tmp_path / "run/spec.json").read_text(encoding="utf-8"))
    assert [lv["elev_m"] for lv in spec["levels"]] == pytest.approx([0.0, 3.3, 6.6], abs=1e-3)
    assert run_benchmark.main(argv) == 2                       # the run folder is never reused


def test_build_inputs_come_from_object_json_and_are_never_defaulted():
    obj = json.loads((ROOT / "benchmark/bench-b01-box/object.json").read_text(encoding="utf-8"))
    assert BuildInputs.from_object(obj) == INPUTS
    with pytest.raises(BuildError, match="no build block"):
        BuildInputs.from_object({"id": "x"})
    with pytest.raises(BuildError, match="build block"):
        BuildInputs.from_object({"id": "x", "build": {"parapet_thickness_m": 0.3, "ids": {"facade": 1}}})


# Codex review 1 of PR #51


def export(tmp_path, script, mesh, name="x"):
    src = tmp_path / f"{name}.json"
    src.write_text(json.dumps({"meshes": [mesh], "helpers": []}), encoding="utf-8")
    base = [find_blender(), "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1"]
    done = subprocess.run(base + ["--python", str(script), "--", str(src),
                                  str(tmp_path / f"{name}.blend"), str(tmp_path / f"{name}.fbx")],
                          capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


CONCAVE = {"name": "q", "vertices": [[0, 0, 0], [2, 0, 0], [2, 2, 0], [1.5, 0.5, 0]]}


@pytest.mark.blender
@pytest.mark.skipif(find_blender() is None, reason="Blender not installed")
@pytest.mark.parametrize("mesh, ok, message", [
    ({**CONCAVE, "triangles": [[0, 1, 3], [1, 2, 3]], "material_ids": [1, 1], "polygon_sizes": [4]}, True, ""),
    ({**CONCAVE, "triangles": [[0, 1, 2], [0, 2, 3]], "material_ids": [1, 0], "polygon_sizes": [4]}, False, "id 0"),
    ({**CONCAVE, "triangles": [[0, 1, 2], [0, 2, 3]], "material_ids": [6]}, False, "material ids for 2 triangles"),
    ({**CONCAVE, "triangles": [[0, 1, 2], [0, 2, 3]], "material_ids": [1, 6], "polygon_sizes": [4]}, False, "has ids"),
])
def test_exporter_rebuilds_polygons_exactly_or_refuses(tmp_path, admitted_mesh_export, mesh, ok, message):
    code, log = export(tmp_path, admitted_mesh_export, mesh)
    assert (code == 0) == ok, log[-400:]
    assert message in log
    if ok:                                                     # a non-fan quad stays two triangles, none lost
        dump = tmp_path / "x-dump.json"
        subprocess.run([find_blender(), "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code",
                        "1", "--python", str(ROOT / "tools/source/measure_spec_blender.py"), "--",
                        str(tmp_path / "x.fbx"), str(dump)], check=True, capture_output=True)
        assert sum(len(m["triangles"]) for m in json.loads(dump.read_text(encoding="utf-8"))["meshes"]) == 2


@pytest.mark.parametrize("bad", ["object", "tolerances", "object-list"])
def test_runner_input_errors_stop_with_a_summary_and_exit_2(tmp_path, bad, monkeypatch):
    monkeypatch.setattr(run_benchmark, "blender_run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no run")))
    etalon = tmp_path / "etalon.fbx"
    etalon.write_bytes(b"x")
    bench = ROOT / "benchmark/bench-b01-box"
    broken = tmp_path / "broken.json"
    broken.write_text({"object": "{", "object-list": "[]"}.get(bad, json.dumps({"profile": "npm_min"})), encoding="utf-8")
    argv = ["--etalon", str(etalon), "--object", str(broken if bad.startswith("object") else bench / "object.json"),
            "--tolerances", str(broken if bad == "tolerances" else bench / "tolerances.json"),
            "--output", str(tmp_path / "run"), "--blender", "blender"]
    assert run_benchmark.main(argv) == 2
    assert "stopped" in json.loads((tmp_path / "run/summary.json").read_text(encoding="utf-8"))


def test_runner_refuses_a_step_that_left_no_file(tmp_path):
    with pytest.raises(RuntimeError, match="model.blend"):
        run_benchmark.produced(tmp_path / "model.blend")


def test_etalon_self_check_runs_even_when_the_engine_cannot_build(tmp_path, monkeypatch):
    # B02 (2026-10-10): the etalon is checked against itself before the engine is asked to build it
    def fake_blender(blender, script, *args, **kw):
        Path(args[-1]).write_text(json.dumps({**box_dump(), "source": "etalon.fbx"}), encoding="utf-8")
    monkeypatch.setattr(run_benchmark, "blender_run", fake_blender)
    monkeypatch.setattr(run_benchmark, "build", lambda *a, **k: (_ for _ in ()).throw(BuildError("not built yet")))
    etalon = tmp_path / "etalon.fbx"
    etalon.write_bytes(b"x")
    bench = ROOT / "benchmark/bench-b01-box"
    argv = ["--etalon", str(etalon), "--object", str(bench / "object.json"), "--tolerances", str(bench / "tolerances.json"),
            "--output", str(tmp_path / "run"), "--blender", "blender"]
    assert run_benchmark.main(argv) == 2
    summary = json.loads((tmp_path / "run/summary.json").read_text(encoding="utf-8"))
    assert summary["steps"]["etalon_self"]["passed"] and "not built yet" in summary["stopped"]
    assert (tmp_path / "run/etalon-self.json").is_file() and "model_check" not in summary["steps"]



@pytest.mark.parametrize("tol_change, code", [
    ({"triangles_max": 0}, 1),                                     # a failure
    ({"opening_plane_kinds": []}, 2),                              # not measured only
    ({"triangles_max": 0, "opening_plane_kinds": []}, 1),          # Codex review 1 of PR #53: a failure wins
])
def test_runner_exit_code_precedence(tmp_path, monkeypatch, tol_change, code):
    def fake_blender(blender, script, *args, **kw):
        if script == run_benchmark.EXPORT:
            for out in args[1:]:
                Path(out).write_bytes(b"x")
        else:
            src = box_dump() if "etalon" in Path(args[-1]).name else build(spec(), INPUTS)
            Path(args[-1]).write_text(json.dumps({**src, "source": "etalon.fbx"}), encoding="utf-8")
    monkeypatch.setattr(run_benchmark, "blender_run", fake_blender)
    bench = ROOT / "benchmark/bench-b01-box"
    tol = json.loads((bench / "tolerances.json").read_text(encoding="utf-8"))
    tol["geometry"].update(tol_change)
    (tmp_path / "t.json").write_text(json.dumps(tol), encoding="utf-8")
    etalon = tmp_path / "etalon.fbx"
    etalon.write_bytes(b"x")
    argv = ["--etalon", str(etalon), "--object", str(bench / "object.json"), "--tolerances", str(tmp_path / "t.json"),
            "--output", str(tmp_path / "run"), "--blender", "blender"]
    assert run_benchmark.main(argv) == code


# Codex review 1 of PR #55: unsupported floor-step inputs are errors, not broken geometry

SQ = [[0, 0], [10, 0], [10, 10], [0, 10]]


def test_openings_of_two_floors_overlapping_on_one_wall_line_are_an_error():
    o0 = {"wall": 0, "x_m": 2.0, "sill_m": 2.5, "w_m": 1.5, "h_m": 2.0, "kind": "window",
          "level_from": "L0", "level_to": "L1"}
    o1 = {"wall": 0, "x_m": 2.0, "sill_m": 0.2, "w_m": 1.5, "h_m": 1.0, "kind": "window"}
    def edit(d):
        d["floors"] = [{"level": "L0", "contour": SQ, "openings": [o0]},
                       {"level": "L1", "contour": SQ, "openings": [o1]}]
    with pytest.raises(BuildError, match="touch or overlap"):
        build(edited(edit), INPUTS)


def test_frame_across_a_level_onto_a_shorter_upper_wall_is_an_error():
    o0 = {"wall": 0, "x_m": 2.0, "sill_m": 2.8, "w_m": 1.5, "h_m": 1.2, "kind": "window",
          "level_from": "L0", "level_to": "L1"}
    def edit(d):
        d["floors"] = [{"level": "L0", "contour": SQ, "openings": [o0]},
                       {"level": "L1", "contour": [[3, 0], [10, 0], [10, 10], [3, 10]], "openings": []}]
    with pytest.raises(BuildError, match="no wall of floor 1 holds"):
        build(edited(edit), INPUTS)


@pytest.mark.parametrize("upper", [[[10, 3], [20, 3], [20, 7], [10, 7]], [[10, 10], [20, 10], [20, 20], [10, 20]]])
def test_floors_meeting_only_along_an_edge_or_at_a_corner_are_an_error(upper):
    def edit(d):
        d["floors"] = [{"level": "L0", "contour": SQ, "openings": []},
                       {"level": "L1", "contour": upper, "openings": []}]
    with pytest.raises(BuildError, match="do not meet over area only"):
        build(edited(edit), INPUTS)


def test_upper_floor_overhanging_past_one_wall_is_built():
    s = stepped(SQ, [[0, 0], [10, 0], [10, 10], [6, 10], [6, 14], [0, 14]])
    dump = build(s, INPUTS)
    assert horizontal(from_dump(dump), 3.3, FACADE, False) == pytest.approx(24.0) and topology_ok(dump)



def test_shifted_wall_origins_still_catch_overlapping_openings():
    # Codex review 2 of PR #55: lower wall 0 starts at x=3, upper at x=0; physical spans overlap
    o0 = {"wall": 0, "x_m": 1.0, "sill_m": 2.5, "w_m": 1.5, "h_m": 2.0, "kind": "window", "level_from": "L0", "level_to": "L1"}
    o1 = {"wall": 0, "x_m": 4.0, "sill_m": 0.2, "w_m": 1.5, "h_m": 1.0, "kind": "window"}
    def edit(d):
        d["floors"] = [{"level": "L0", "contour": [[3, 0], [10, 0], [10, 10], [3, 10]], "openings": [o0]},
                       {"level": "L1", "contour": SQ, "openings": [o1]}]
    with pytest.raises(BuildError, match="touch or overlap"):
        build(edited(edit), INPUTS)


def test_opposite_u_shapes_meeting_in_two_areas_are_built():
    # Codex review 2 of PR #55: the floors overlap in two separate rails (60 m2)
    lower = [[0, 0], [10, 0], [10, 10], [7, 10], [7, 3], [3, 3], [3, 10], [0, 10]]
    upper = [[0, 0], [3, 0], [3, 7], [7, 7], [7, 0], [10, 0], [10, 10], [0, 10]]
    dump = build(stepped(lower, upper), INPUTS)
    assert topology_ok(dump)



def test_overlap_areas_touching_at_a_corner_are_an_error():
    # Codex review 3 of PR #55: two 4 m2 overlaps touching at (2, 2) would leave a non-manifold vertex
    def edit(d):
        d["floors"] = [{"level": "L0", "contour": [[0, 0], [4, 0], [4, 2], [2, 2], [2, 4], [0, 4]], "openings": []},
                       {"level": "L1", "contour": [[2, 0], [4, 0], [4, 4], [0, 4], [0, 2], [2, 2]], "openings": []}]
    with pytest.raises(BuildError, match="do not meet over area only"):
        build(edited(edit), INPUTS)


# pattern non-90-corner: oblique walls; horizontal faces cut into trapezoids by vertical strips


def b02_spec():
    data = json.loads((ROOT / "benchmark/bench-b02-corner-niche/spec.json").read_text(encoding="utf-8"))
    return Spec.model_validate(data)


def test_b02_spec_builds_with_its_oblique_wall_niche_and_step():
    dump = build(b02_spec(), INPUTS)
    assert topology_ok(dump)
    soup = from_dump(dump)
    planes = soup.corners()[soup.material_ids == PLANE]
    oblique = planes[planes[:, :, 2].min(1) > 3.3]
    n = np.cross(oblique[:, 1] - oblique[:, 0], oblique[:, 2] - oblique[:, 0])
    assert np.allclose(n[:, :2] / np.linalg.norm(n[:, :2], axis=1)[:, None], [0.7071068, 0.7071068], atol=1e-6)


def test_b02_model_passes_the_checks_against_itself():
    s = b02_spec()
    soup = from_dump(build(s, INPUTS))
    report = checks.run(soup, soup, s, TOL)
    assert report["passed"], report["failed"] + report["not_measured"]


@pytest.mark.parametrize("contour", [
    [[0, 0], [10, 0], [10, 6], [7, 9], [0, 9]],                      # one 45° corner cut
    [[0, 0], [10, 0], [12, 6], [12, 9], [0, 9]],                     # a wall leaning out, obtuse corners
    [[0, 0], [10, 0], [10, 10], [5, 7], [0, 10]],                    # a V notch in the north wall
])
def test_oblique_contours_build_without_t_junctions(contour):
    def edit(d):
        d["floors"][0]["contour"] = contour
    dump = build(edited(edit), INPUTS)
    assert topology_ok(dump)



# Codex review 1 of PR #58: inputs that would weld into collapsed quads are errors


@pytest.mark.parametrize("contour, window", [
    ([[0, 0], [10, 0], [10, 6], [7.878679656440357, 8.121320343559642], [0, 8.121320343559642]], None),
    ([[0, 0], [10, 0], [10, 3], [10.000002, 6], [10.000002, 9], [0, 9]],
     {"wall": 2, "x_m": 0.5, "sill_m": 0.9, "w_m": 1.0, "h_m": 1.5, "kind": "window"}),
    ([[0, 0], [10, 0], [10, 0.00001], [0, 10]],
     {"wall": 3, "x_m": 1.0, "sill_m": 0.9, "w_m": 0.2, "h_m": 1.5, "kind": "window"}),
])
def test_near_degenerate_inputs_build_clean_or_stop(contour, window):
    def edit(d):
        d["floors"][0]["contour"] = contour
        d["floors"][0]["openings"] = [window] if window else []
        d["roof"] = {"parapet_h_m": 0.0}
    try:
        dump = build(edited(edit), INPUTS)
    except BuildError:
        return
    soup = from_dump(dump)
    c = soup.corners()
    area = np.linalg.norm(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]), axis=1) / 2
    assert area.min() > 1e-9 and topology_ok(dump)
    if window:
        assert PLANE in set(soup.material_ids.tolist())     # never a window silently turned into facade



@pytest.mark.parametrize("contour, wall, x_m", [
    ([[0, 0], [10, 0], [10, 10], [0, 10]], 0, 0.0031),               # just past the 3 mm weld from the start
    ([[0, 0], [10, 0], [10, 10], [0, 10]], 0, 8.9969),               # just past it from the end (user 2026-10-13 [D068])
])
def test_windows_just_past_the_weld_are_built(contour, wall, x_m):
    def edit(d):
        d["floors"][0]["contour"] = contour
        d["floors"][0]["openings"] = [{"wall": wall, "x_m": x_m, "sill_m": 0.9, "w_m": 1.0, "h_m": 1.5, "kind": "window"}]
        d["roof"] = {"parapet_h_m": 0.0}
    dump = build(edited(edit), INPUTS)
    assert topology_ok(dump) and PLANE in set(from_dump(dump).material_ids.tolist())


def test_window_within_the_weld_of_a_wall_end_is_welded_to_it():
    # user 2026-10-13 [D068]: 3 mm (inclusive) is the building's weld - the window's end is the wall's end, a corner opening
    def edit(d):
        d["floors"][0]["openings"] = [{"wall": 0, "x_m": 0.003, "sill_m": 0.9, "w_m": 1.0, "h_m": 1.5, "kind": "window"}]
    with pytest.raises(BuildError, match="reaches the wall end"):
        build(edited(edit), INPUTS)



def test_window_close_to_a_steep_oblique_corner_is_a_clear_error():
    # Codex review 2 of PR #58: 1 mm along a steep oblique wall is 0.03 mm in x; under the 3 mm weld (user
    # 2026-10-13) the window's end is the corner, a clear error, never merged geometry
    def edit(d):
        d["floors"][0]["contour"] = [[0, 0], [10, 0], [10, 6], [9.9, 9], [0, 9]]
        d["floors"][0]["openings"] = [{"wall": 2, "x_m": 0.001, "sill_m": 0.9, "w_m": 1.0, "h_m": 1.5, "kind": "window"}]
    with pytest.raises(BuildError, match="reaches the wall end"):
        build(edited(edit), INPUTS)



def test_inputs_at_the_limit_that_would_break_under_the_weld_are_errors():
    # Codex review 3 of PR #58: both built "valid" raw quads that collapse or leave a hole at 0.1 mm
    def window_case(d):
        d["floors"][0]["contour"] = [[.00005, 0], [10.00005, 0], [10.00005, 6], [9.00005, 7], [.00005, 7]]
        d["floors"][0]["openings"] = [{"wall": 2, "x_m": .0001414213562373095, "sill_m": 0.9, "w_m": 0.5,
                                       "h_m": 1.5, "kind": "window"}]
        d["roof"] = {"parapet_h_m": 0.0}

    def step_case(d):
        d["floors"] = [{"level": "L0", "contour": [[0, 0], [10, 0], [10, 6], [9.9999, 9], [0, 9]], "openings": []},
                       {"level": "L1", "contour": [[0, 0], [10, 0], [10, 5.9999], [9.9999, 8.9999], [0, 8.9999]],
                        "openings": []}]
        d["roof"] = {"parapet_h_m": 0.0}
    with pytest.raises(BuildError):
        build(edited(window_case), INPUTS)
    # user 2026-10-13 [D068]: the two floors 0.1 mm apart are one line under the 3 mm weld - built, closed
    assert topology_ok(build(edited(step_case), INPUTS))


@pytest.mark.parametrize("shift", [(0.0029, 0.0029), (-0.0029, -0.0029)])
def test_plan_weld_refuses_a_diagonal_move_beyond_weld_m(shift):
    # Synthetic issue #102: independent 2.9 mm x/y welds move a corner 4.101 mm.
    def edit(d):
        upper = (np.asarray(SQ) + shift).tolist()
        d["floors"] = [{"level": "L0", "contour": SQ, "openings": []},
                       {"level": "L1", "contour": upper, "openings": []}]
        d["roof"] = {"parapet_h_m": 0.0}
    with pytest.raises(BuildError, match="2D.*weld_m"):
        build(edited(edit), INPUTS)


def test_generated_plan_weld_refuses_a_diagonal_move_onto_fixed_lines():
    # Synthetic: the parapet inset (0.3, 0.3) lies 2.9 mm off each lower-floor line.
    def edit(d):
        lower = [[0.2971, 0.2971], [9.7029, 0.2971], [9.7029, 9.7029], [0.2971, 9.7029]]
        d["floors"] = [{"level": "L0", "contour": lower, "openings": []},
                       {"level": "L1", "contour": SQ, "openings": []}]
        d["roof"] = {"parapet_h_m": 0.6}
    with pytest.raises(BuildError, match="2D.*weld_m"):
        build(edited(edit), INPUTS)


def test_opening_end_weld_refuses_a_diagonal_move_beyond_weld_m():
    # Synthetic: the contour moves only along y, but an opening end also snaps along x.
    def edit(d):
        lower = (np.asarray(SQ) + [1, 0]).tolist()
        upper = (np.asarray(SQ) + [0, 0.0029]).tolist()
        window = {"wall": 0, "x_m": 1.0029, "sill_m": 0.9, "w_m": 1.0, "h_m": 1.5, "kind": "window"}
        d["floors"] = [{"level": "L0", "contour": lower, "openings": []},
                       {"level": "L1", "contour": upper, "openings": [window]}]
        d["roof"] = {"parapet_h_m": 0.0}
    with pytest.raises(BuildError, match="2D.*weld_m"):
        build(edited(edit), INPUTS)


@pytest.mark.parametrize("shift", [(0.003, 0), (0, 0.003), (0.0018, 0.0024),
                                   (0.002, 0.002), (0.0029, -0.0029)])
def test_plan_weld_within_2d_bound_still_builds(shift):
    # Synthetic boundary controls: 3 mm inclusive, also mixed signs (one axis per floor).
    def edit(d):
        d["floors"] = [{"level": "L0", "contour": SQ, "openings": []},
                       {"level": "L1", "contour": (np.asarray(SQ) + shift).tolist(), "openings": []}]
        d["roof"] = {"parapet_h_m": 0.0}
    sp = edited(edit)
    dump = build(sp, INPUTS)
    assert topology_ok(dump)
    vertices = np.asarray(dump["meshes"][0]["vertices"])
    for floor, z in zip(sp.expanded_floors(), [0, 6.6]):
        plan = vertices[np.isclose(vertices[:, 2], z), :2]
        distances = np.linalg.norm(np.asarray(floor.contour)[:, None, :] - plan[None, :, :], axis=2)
        assert distances.min(axis=1).max() <= sp.weld_m + 1e-9


# pattern terrace (spec v0.4, user decisions 2026-10-10 [D041]): a parapet along a ledge's outer edges


def terraced(spec_data_edit, h=0.6):
    def edit(d):
        spec_data_edit(d)
        d["spec_version"] = "0.4"
        d["terraces"] = [{"level": "L1", "parapet_h_m": h}]
    return edited(edit)


def west_ledge(d):
    d["floors"] = [{"level": "L0", "contour": SQ, "openings": [d["floors"][0]["openings"][0]]},
                   {"level": "L1", "contour": [[4, 0], [10, 0], [10, 10], [4, 10]], "openings": []}]


def test_terrace_parapet_on_a_ledge():
    s = terraced(west_ledge)
    dump = build(s, INPUTS)
    soup = from_dump(dump)
    assert topology_ok(dump)
    assert horizontal(soup, 3.3, ROOF, True) == 0.0                              # the hole (user rule 2026-10-10 [D038])
    assert horizontal(soup, 3.305, ROOF, True) == pytest.approx(3.74 * 9.44)     # walkable plate: 3.7 x 9.4 + 20 mm
    assert horizontal(soup, 3.9, ROOF, True) == pytest.approx(5.22)             # cap: 0.3 x 10 + 2 x 0.3 x 3.7
    c = soup.corners()
    hidden = (soup.material_ids == FACADE) & np.all(np.abs(c[:, :, 0] - 4) < 1e-9, axis=1) \
        & (c[:, :, 2].mean(1) > 3.3) & (c[:, :, 2].mean(1) < 3.9) \
        & ((c[:, :, 1].mean(1) < 0.3) | (c[:, :, 1].mean(1) > 9.7))
    assert not hidden.any()                                                      # upper wall behind the parapet ends
    report = checks.run(soup, soup, s, TOL)
    assert report["passed"], report["failed"] + report["not_measured"]


def test_b02_with_a_terrace_parapet_builds_and_closes():
    data = json.loads((ROOT / "benchmark/bench-b02-corner-niche/spec.json").read_text(encoding="utf-8"))
    data.update({"spec_version": "0.4", "terraces": [{"level": "L1", "parapet_h_m": 0.6}]})
    dump = build(Spec.model_validate(data), INPUTS)
    soup = from_dump(dump)
    assert topology_ok(dump)
    ledge = 6 * 9 - 3.5 * 0.6
    assert horizontal(soup, 3.3, ROOF, True) == 0.0 and horizontal(soup, 3.9, ROOF, True) == pytest.approx(6.48)
    assert horizontal(soup, 3.305, ROOF, True) == pytest.approx(46.0096)        # 45.42 m2 walkable grown 20 mm, as B02t
    assert ledge == pytest.approx(45.42 + 6.48)


def test_terrace_errors():
    with pytest.raises(BuildError, match="does not reach out"):
        build(terraced(lambda d: None), INPUTS)                                  # no step under the terrace
    with pytest.raises(BuildError, match="parapet_thickness_m"):
        build(terraced(west_ledge), BuildInputs(**{**INPUTS.__dict__, "parapet_thickness_m": 0.0}))
    data = json.loads(json.dumps(FIXTURE))
    data["terraces"] = [{"level": "L1", "parapet_h_m": 0.6}]
    with pytest.raises(ValueError, match="spec_version 0.4"):
        Spec.model_validate(data)
    data["spec_version"] = "0.4"
    data["terraces"] = [{"level": "roof", "parapet_h_m": 0.6}]
    with pytest.raises(ValueError, match="between the first and the roof"):
        Spec.model_validate(data)


# Codex review 1 of PR #59: a ledge in several parts (the floor above splits it) carries a parapet on each


def test_terrace_on_a_ledge_in_two_parts():
    def split(d):
        d["floors"] = [{"level": "L0", "contour": SQ, "openings": []},
                       {"level": "L1", "contour": [[2, 0], [8, 0], [8, 10], [2, 10]], "openings": []}]
    dump = build(terraced(split), INPUTS)
    soup = from_dump(dump)
    assert topology_ok(dump)
    assert horizontal(soup, 3.9, ROOF, True) == pytest.approx(2 * (0.3 * 10 + 2 * 0.3 * 1.7))   # two caps
    assert horizontal(soup, 3.305, ROOF, True) == pytest.approx(2 * 1.74 * 9.44)                # two walkable plates


# Terrace PR B: the extractor reads the terrace parapet back (engine model -> spec, round trip)

SYNTH_OBJECT = {"id": "bench-synth-terrace", "frame": {"to_object": np.eye(4).tolist()}}


def split_ledge(d):
    d["floors"] = [{"level": "L0", "contour": SQ, "openings": []},
                   {"level": "L1", "contour": [[2, 0], [8, 0], [8, 10], [2, 10]], "openings": []}]


@pytest.mark.parametrize("edit, h", [(west_ledge, 0.3), (west_ledge, 0.6), (west_ledge, 1.2), (split_ledge, 0.6)])
def test_extractor_reads_the_terrace_parapet_back(edit, h):
    from dt_ai.spec import extract_spec
    s = terraced(edit, h)
    spec, report = extract_spec(build(s, INPUTS), SYNTH_OBJECT)
    assert spec.spec_version == "0.6" and [t.model_dump() for t in spec.terraces] == [{"level": "L1", "parapet_h_m": h}]
    assert spec.roof.parapet_thickness_m == INPUTS.parapet_thickness_m        # rule 4: read back from the model
    assert [f.contour for f in spec.expanded_floors()] == [f.contour for f in s.expanded_floors()]
    assert report["questions"] == []
    t = report["floors"]["L1"]["terrace"]
    assert t["walkable_m2"] + t["cap_m2"] == pytest.approx(t["ledge_m2"])


def test_extractor_reads_no_terrace_on_a_plain_step():
    from dt_ai.spec import extract_spec
    spec, report = extract_spec(build(edited(west_ledge), INPUTS), SYNTH_OBJECT)
    assert spec.terraces == [] and spec.spec_version == "0.6" and "terrace" not in report["floors"]["L1"]


def test_b02_terrace_spec_round_trip():
    from dt_ai.spec import extract_spec
    data = json.loads((ROOT / "benchmark/bench-b02t-terrace/spec.json").read_text(encoding="utf-8"))
    s = Spec.model_validate(data)
    spec, report = extract_spec(build(s, INPUTS), {**SYNTH_OBJECT, "id": s.id,
                                                   "opening_depth_default_m": s.opening_depth_default_m})  # as object.json
    keep = lambda x: {k: v for k, v in x.model_dump().items() if k not in ("frame", "spec_version", "roof")}   # noqa: E731
    assert keep(spec) == keep(s) and report["questions"] == []
    # rule 4 (spec v0.6): the parapet thickness the model was built with is read back
    assert spec.roof.parapet_h_m == s.roof.parapet_h_m and spec.roof.parapet_thickness_m == INPUTS.parapet_thickness_m


def _west_terrace_dump():
    d = build(terraced(west_ledge), INPUTS)
    m = d["meshes"][0]
    m.pop("polygons", None)
    m.pop("polygon_sizes", None)
    return d, m, np.asarray(m["vertices"], float)


def _drop(m, v, where):
    keep = [i for i, t in enumerate(m["triangles"]) if not where(v[t])]
    m["triangles"] = [m["triangles"][i] for i in keep]
    m["material_ids"] = [m["material_ids"][i] for i in keep]


def test_extractor_wants_the_whole_parapet_inner_face_not_its_area():
    # Codex review 2 of PR #61: the west inner face is missing; copies of the south one make up its area
    from dt_ai.spec import SpecError, extract_spec
    d, m, v = _west_terrace_dump()
    west = lambda t: np.all(np.abs(t[:, 0] - 0.3) < 1e-6) and t[:, 2].max() <= 3.9 + 1e-6   # noqa: E731
    _drop(m, v, west)                                       # 9.4 x 0.6 = 5.64 m2 gone
    for xa, xb in ((0.3, 4.0), (0.3, 4.0), (0.3, 2.3)):    # 2.22 + 2.22 + 1.2 = 5.64 m2 more on the south face
        n = len(m["vertices"])
        m["vertices"] += [[xa, 0.3, 3.3], [xb, 0.3, 3.3], [xb, 0.3, 3.9], [xa, 0.3, 3.9]]
        m["triangles"] += [[n, n + 2, n + 1], [n, n + 3, n + 2]]
        m["material_ids"] += [ROOF, ROOF]
    with pytest.raises(SpecError, match="no section shape is both at the two storey ends"):
        extract_spec(d, SYNTH_OBJECT)


def test_extractor_asks_about_anything_else_standing_on_a_terrace():
    # Codex review 2 of PR #61: a block on the walkable part is no parapet and never disappears silently
    from dt_ai.spec import extract_spec
    d, m, v = _west_terrace_dump()
    n = len(m["vertices"])
    x0, y0, x1, y1, z0, z1 = 0.3, 0.3, 0.8, 0.8, 3.3, 4.3          # welded at the walkable corner
    m["vertices"] += [[x, y, z] for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    quads = [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    for a, b, c, e in quads:
        m["triangles"] += [[n + a, n + b, n + c], [n + a, n + c, n + e]]
        m["material_ids"] += [FACADE, FACADE]
    spec, report = extract_spec(d, SYNTH_OBJECT)
    assert [t.level for t in spec.terraces] == ["L1"]
    kinds = [(q["kind"], q["levels"]) for q in report["questions"]]
    assert ("ledge-structure", ["L1"]) in kinds                  # (its open foot is a second hole under the plate,
    assert [k for k, _ in kinds] in (["ledge-structure"], ["ledge-structure", "plate-params"])  # also asked)


def test_inner_face_cover_does_not_depend_on_extra_points_on_its_line():
    # Codex review 3 of PR #61: a collinear point on the inner line (a walkable part split in two) must not
    # drop the faces that cross it
    from shapely.geometry import LineString
    from dt_ai.spec.mesh import _wall_cover
    v = np.array([[0.3, 0.3, 3.3], [0.3, 9.7, 3.3], [0.3, 9.7, 3.9], [0.3, 0.3, 3.9]])
    tris = np.array([[0, 1, 2], [0, 2, 3]])
    whole = _wall_cover(v, tris, LineString([(0.3, 0.3), (0.3, 9.7)]), 3.3, 3.9)
    split = _wall_cover(v, tris, LineString([(0.3, 0.3), (0.3, 5.0), (0.3, 9.7)]), 3.3, 3.9)
    assert whole == pytest.approx(9.4 * 0.6) and split == pytest.approx(whole)


def test_a_fin_across_the_parapet_inner_face_is_a_question():
    # Codex review 3 of PR #61: a face standing across the inner line is not the parapet
    from dt_ai.spec import extract_spec
    d, m, v = _west_terrace_dump()
    west = lambda t: np.all(np.abs(t[:, 0] - 0.3) < 1e-6) and t[:, 1].min() >= 0.3 - 1e-6         and t[:, 1].max() <= 9.7 + 1e-6 and t[:, 2].min() >= 3.3 - 1e-6 and t[:, 2].max() <= 3.9 + 1e-6  # noqa: E731
    _drop(m, v, west)                                       # the west inner face, rebuilt in two at y = 5
    n = len(m["vertices"])
    m["vertices"] += [[0.3, y, z] for y in (0.3, 5.0, 9.7) for z in (3.3, 3.9)]
    for a in (0, 2):
        m["triangles"] += [[n + a, n + a + 1, n + a + 3], [n + a, n + a + 3, n + a + 2]]
        m["material_ids"] += [ROOF, ROOF]
    m["vertices"] += [[0.1, 5.0, 3.6], [0.5, 5.0, 3.6]]   # a fin welded at (0.3, 5, 3.9), across the face
    m["triangles"] += [[n + 3, n + 6, n + 7]]
    m["material_ids"] += [ROOF]
    spec, report = extract_spec(d, SYNTH_OBJECT)
    assert [(q["kind"], q["levels"]) for q in report["questions"]] == [("ledge-structure", ["L1"])]


# Codex review 1 of PR #63: every slab inset, only where the spec implies one, inputs in range


def _split_terrace():
    def split(d):
        d["floors"] = [{"level": "L0", "contour": SQ, "openings": []},
                       {"level": "L1", "contour": [[2, 0], [8, 0], [8, 10], [2, 10]], "openings": []}]
    return terraced(split)


def test_an_inset_slab_never_hides_a_solid_one_on_its_level():
    s = _split_terrace()
    d = build(s, INPUTS)
    m = d["meshes"][0]
    v = np.asarray(m["vertices"], float)
    east_plate = [i for i, t in enumerate(m["triangles"]) if np.all(np.abs(v[t][:, 2] - 3.305) < 1e-9) and v[t][:, 0].min() > 7]
    for i in east_plate:                                    # the east plate put down on the level: a solid slab
        for k in m["triangles"][i]:
            m["vertices"][k] = [m["vertices"][k][0], m["vertices"][k][1], 3.3]
    m.pop("polygons", None)
    mesh = by_id(checks.run(from_dump(d), from_dump(build(s, INPUTS)), s, TOL))["mesh"]
    assert mesh["status"] == "fail" and mesh["details"]["slabs_not_inset"] == ["L1"] and "L1" in mesh["details"]["solid_slab_m2"]


def test_a_slab_joint_the_spec_implies_no_slab_for_is_not_allowed():
    s = _split_terrace()
    plain = Spec.model_validate({**s.model_dump(), "terraces": []})
    soup = from_dump(build(s, INPUTS))
    mesh = by_id(checks.run(soup, soup, plain, TOL))["mesh"]
    assert mesh["status"] == "fail" and mesh["value"]["open_loops_not_allowed"] == 4


def test_a_plate_gap_within_the_weld_is_no_spec():
    # user 2026-10-13 [D068]: every gap of the spec lies beyond weld_m, else it would weld shut
    with pytest.raises(ValueError, match="larger than weld_m"):
        Spec.model_validate({**spec().model_dump(), "plate_gap_m": 0.003})


@pytest.mark.parametrize("gap, embed", [(0.012, 0.02), (0.005, 0.009), (0.005, 0.051)])
def test_inset_inputs_outside_the_pattern_are_build_errors(gap, embed):
    with pytest.raises(BuildError, match="outside the pattern"):
        build(Spec.model_validate({**spec().model_dump(), "plate_gap_m": gap, "plate_overlap_m": embed}), INPUTS)


@pytest.mark.parametrize("dz", [0.001, 0.0105])
def test_the_extractor_reads_no_terrace_plate_the_checker_rejects(dz):
    from dt_ai.spec import SpecError, extract_spec
    d = build(terraced(west_ledge), INPUTS)
    m = d["meshes"][0]
    v = np.asarray(m["vertices"], float)
    for i, p in enumerate(v):
        if abs(p[2] - 3.305) < 1e-9:
            m["vertices"][i] = [p[0], p[1], 3.3 + dz]
    with pytest.raises(SpecError, match="no section shape is both at the two storey ends"):
        extract_spec(d, SYNTH_OBJECT)


def test_a_lower_terrace_cap_at_a_slab_level_is_no_solid_slab():
    # Codex review 2 of PR #63: the parapet cap of an L1 terrace 3.3 m high lies at the roof level, off the roof
    s = terraced(west_ledge, h=3.3)
    soup = from_dump(build(s, INPUTS))
    report = checks.run(soup, soup, s, TOL)
    assert report["passed"], [(c["id"], c["details"].get("solid_slab_m2")) for c in report["checks"] if c["status"] != "pass"]


def test_the_extractor_wants_the_plate_flat_as_the_checker_welds_it():
    # Codex review 2 of PR #63: half the plate 0.5 mm higher is no flat plate (the checker sees other loops)
    from dt_ai.spec import SpecError, extract_spec
    d = build(terraced(west_ledge), INPUTS)
    m = d["meshes"][0]
    for i, p in enumerate(m["vertices"]):
        if abs(p[2] - 3.305) < 1e-9 and p[0] > 3:
            m["vertices"][i] = [p[0], p[1], 3.3055]
    with pytest.raises(SpecError, match="no section shape is both at the two storey ends"):
        extract_spec(d, SYNTH_OBJECT)


# Codex review 3 of PR #63


def test_a_solid_slab_is_found_whatever_its_triangulation():
    # a closed solid slab under a split terrace whose two top triangles have their centres off the ledges
    s = _split_terrace()
    d = build(s, INPUTS)
    lo_, hi_ = 0.29, 9.71
    box = {"name": "slab", "vertices": [[x, y, z] for z in (3.2, 3.3) for x, y in ((lo_, lo_), (hi_, lo_), (hi_, hi_), (lo_, hi_))],
           "triangles": [[4, 5, 6], [4, 6, 7], [0, 2, 1], [0, 3, 2], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
                         [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]],
           "material_ids": [ROOF] * 12, "polygon_sizes": [3] * 12}
    d["meshes"].append(box)
    d["meshes"][0].pop("polygons", None)
    mesh = by_id(checks.run(from_dump(d), from_dump(build(s, INPUTS)), s, TOL))["mesh"]
    assert mesh["status"] == "fail" and "L1" in mesh["details"]["solid_slab_m2"]


def test_a_plate_sloping_across_its_strips_is_no_inset_plate():
    # four strips, each nearly flat, rising 0.15 mm over the plate: not flat as the checker welds it
    from dt_ai.spec import SpecError, extract_spec
    d = build(terraced(west_ledge), INPUTS)
    m = d["meshes"][0]
    v = np.asarray(m["vertices"], float)
    _drop(m, v, lambda t: np.all(np.abs(t[:, 2] - 3.305) < 1e-9))
    xs = np.linspace(0.28, 4.02, 5)
    n = len(m["vertices"])
    m["vertices"] += [[x, y, 3.305 + 0.0375e-3 * i] for i, x in enumerate(xs) for y in (0.28, 9.72)]
    for i in range(4):
        a, b, c_, e = n + 2 * i, n + 2 * i + 2, n + 2 * i + 3, n + 2 * i + 1
        m["triangles"] += [[a, b, c_], [a, c_, e]]
        m["material_ids"] += [ROOF, ROOF]
    m.pop("polygons", None)
    m.pop("polygon_sizes", None)
    with pytest.raises(SpecError, match="no section shape is both at the two storey ends"):
        extract_spec(d, SYNTH_OBJECT)


def test_a_plate_wider_than_the_faces_around_it_is_a_build_error():
    with pytest.raises(BuildError, match="reaches out of the building outline"):
        build(spec(), BuildInputs(**{**INPUTS.__dict__, "parapet_thickness_m": 0.01}))


# plate_gap_m / plate_overlap_m: building parameters in the spec (user 2026-10-10 [D039])


def test_the_extractor_reads_the_plate_parameters_back():
    from dt_ai.spec import extract_spec
    s = Spec.model_validate({**terraced(west_ledge).model_dump(), "plate_gap_m": 0.008, "plate_overlap_m": 0.03})
    spec, report = extract_spec(build(s, INPUTS), SYNTH_OBJECT)
    assert (spec.plate_gap_m, spec.plate_overlap_m) == (0.008, 0.03) and report["questions"] == []
    one = {"plates": [{"gap_m": 0.008, "overlap_m": 0.03}], "problems": []}
    assert report["plates"] == {"roof": one, "L1": one}
    soup = from_dump(build(s, INPUTS))
    assert checks.run(soup, soup, spec, TOL)["passed"]


def test_plates_that_disagree_are_a_question():
    from dt_ai.spec import extract_spec
    d = build(terraced(west_ledge), INPUTS)
    m = d["meshes"][0]
    for i, p in enumerate(m["vertices"]):
        if abs(p[2] - 3.305) < 1e-9:                    # the terrace plate 8 mm up, the roof plate stays at 5 mm
            m["vertices"][i] = [p[0], p[1], 3.308]
    spec, report = extract_spec(d, SYNTH_OBJECT)
    assert [(q["kind"], q["levels"]) for q in report["questions"]] == [("plate-params", ["L1", "roof"])] or \
        [(q["kind"], q["levels"]) for q in report["questions"]] == [("plate-params", ["roof", "L1"])]


# Codex review 1 of PR #64


def _moved(d, pick, to):
    m = d["meshes"][0]
    for i, p in enumerate(m["vertices"]):
        if pick(p):
            m["vertices"][i] = to(p)
    return d


def _kinds(d):
    from dt_ai.spec import extract_spec
    spec, report = extract_spec(d, SYNTH_OBJECT)
    return spec, [(q["kind"], q["levels"]) for q in report["questions"]], report


def test_plates_that_disagree_between_themselves_are_asked_whatever_the_median():
    d = _moved(build(terraced(west_ledge), INPUTS), lambda p: abs(p[2] - 3.305) < 1e-9, lambda p: [p[0], p[1], 3.3056])
    _, kinds, _ = _kinds(d)
    assert kinds == [("plate-params", ["L1", "roof"])]


def test_an_uneven_or_unflat_or_holeless_plate_is_asked_not_dropped():
    # the roof plate's east edge 3 mm further out: uneven overlap
    d = _moved(build(spec(), INPUTS), lambda p: abs(p[2] - 6.605) < 1e-9 and p[0] > 9, lambda p: [p[0] + 0.003, p[1], p[2]])
    spec_, kinds, report = _kinds(d)
    assert kinds == [("plate-params", ["roof"])] and report["plates"]["roof"]["problems"] == ["a plate that overlaps its hole unevenly"]
    # the roof plate tilted by 0.5 mm: no flat plate
    d = _moved(build(spec(), INPUTS), lambda p: abs(p[2] - 6.605) < 1e-9 and p[0] > 5, lambda p: [p[0], p[1], 6.6055])
    _, kinds, report = _kinds(d)
    assert kinds == [("plate-params", ["roof"])] and report["plates"]["roof"]["problems"] == ["a plate that is not flat"]


def test_split_plates_are_each_flat_on_their_own():
    s = Spec.model_validate({**_split_terrace().model_dump(), "plate_gap_m": 0.0052})
    d = _moved(build(_split_terrace(), INPUTS), lambda p: abs(p[2] - 3.305) < 1e-9 and p[0] > 5,
               lambda p: [p[0], p[1], 3.3054])
    spec_, kinds, report = _kinds(d)
    assert [t.level for t in spec_.terraces] == ["L1"] and kinds == []
    assert sorted(p["gap_m"] for p in report["plates"]["L1"]["plates"]) == [0.005, 0.0054]
    assert by_id(checks.run(from_dump(d), from_dump(d), s, TOL))["mesh"]["status"] == "pass"


def test_a_terrace_builds_under_a_roof_without_a_parapet():
    for edit in (west_ledge, ):
        s = Spec.model_validate({**terraced(edit).model_dump(), "roof": {"parapet_h_m": 0.0}})
        assert topology_ok(build(s, INPUTS))
    s = Spec.model_validate({**_split_terrace().model_dump(), "roof": {"parapet_h_m": 0.0}})
    assert topology_ok(build(s, INPUTS))


def test_a_perforated_plate_is_asked_not_read():
    # Codex review 2 of PR #64: every outline of the plate counts, a hole in its overlap strip too
    import shapely
    d = build(spec(), INPUTS)
    m = d["meshes"][0]
    v = np.asarray(m["vertices"], float)
    _drop(m, v, lambda t: np.all(np.abs(t[:, 2] - 6.605) < 1e-9))
    plate = shapely.Polygon([(0.28, 0.28), (9.72, 0.28), (9.72, 9.72), (0.28, 9.72)],
                            [[(0.281, 4), (0.285, 4), (0.285, 6), (0.281, 6)]])
    for tri in shapely.get_parts(shapely.constrained_delaunay_triangles(plate)):
        a, b, c_ = list(tri.exterior.coords)[:3]
        if (b[0] - a[0]) * (c_[1] - a[1]) - (b[1] - a[1]) * (c_[0] - a[0]) < 0:
            b, c_ = c_, b
        n = len(m["vertices"])
        m["vertices"] += [[*a, 6.605], [*b, 6.605], [*c_, 6.605]]
        m["triangles"].append([n, n + 1, n + 2])
        m["material_ids"].append(ROOF)
    m.pop("polygons", None)
    m.pop("polygon_sizes", None)
    _, kinds, report = _kinds(d)
    assert kinds == [("plate-params", ["roof"])]
    assert report["plates"]["roof"]["problems"] == ["a plate that overlaps its hole unevenly"]


def test_plate_parameters_keep_their_precision_and_the_agreement_limit():
    # Codex review 3 of PR #64: split terrace plates 5.051 mm and a roof plate 4.561 mm (spread 0.49 mm) agree;
    # the spec keeps the median to the micron, so the same geometry passes against it
    d = build(_split_terrace(), INPUTS)
    d = _moved(d, lambda p: abs(p[2] - 3.305) < 1e-9, lambda p: [p[0], p[1], 3.305051])
    d = _moved(d, lambda p: abs(p[2] - 6.605) < 1e-9, lambda p: [p[0], p[1], 6.604561])
    spec_, kinds, _ = _kinds(d)
    assert kinds == [] and spec_.plate_gap_m == pytest.approx(0.005051, abs=1e-7)
    assert by_id(checks.run(from_dump(d), from_dump(d), spec_, TOL))["mesh"]["status"] == "pass"
    # exactly 0.5 mm apart (roof 5 mm, terrace 4.5 mm): agreeing
    d = _moved(build(terraced(west_ledge), INPUTS), lambda p: abs(p[2] - 3.305) < 1e-9, lambda p: [p[0], p[1], 3.3045])
    _, kinds, _ = _kinds(d)
    assert kinds == []


@pytest.mark.parametrize("inner, read", [(0.02, True), (0.03, False)])
def test_the_extractor_reads_a_plate_around_a_shaft(inner, read):
    # KPP1 (user 2026-10-10 [D038]): a shaft stands in the hole as a part of its own; its foot is an inner outline
    from dt_ai.spec import extract_spec
    from test_geometry_checks import shaft_roof
    spec_, report = extract_spec(shaft_roof(inner), SYNTH_OBJECT)
    kinds = [q["kind"] for q in report["questions"]]
    assert (report["plates"]["roof"]["plates"] == [{"gap_m": 0.005, "overlap_m": 0.02}]) == read
    assert (kinds == []) == read and (kinds == ["plate-params"]) != read


def test_engine_takes_the_parapet_thickness_from_the_spec():
    """Rule 4 (spec v0.6): roof.parapet_thickness_m wins over the build input; neither is an error."""
    from dataclasses import replace
    from dt_ai.spec import extract_spec
    s = edited(lambda d: d.update({"spec_version": "0.6", "roof": {**d["roof"], "parapet_thickness_m": 0.45}}))
    back, _ = extract_spec(build(s, INPUTS), SYNTH_OBJECT)
    assert back.roof.parapet_thickness_m == 0.45
    with pytest.raises(BuildError, match="a parapet needs a thickness"):
        build(spec(), replace(INPUTS, parapet_thickness_m=0.0))


def test_terrace_parapet_takes_the_roof_thickness_of_the_spec():
    """Review 1 of #81 / user 2026-10-13 [D065] (Q10 a): one parapet thickness per building - with the spec's roof
    thickness 0.2 and a build input of 0.3 the terrace parapet is 0.2 too and the model builds."""
    from dt_ai.spec import extract_spec

    def edit(d):
        west_ledge(d)
        d["spec_version"] = "0.6"
        d["terraces"] = [{"level": "L1", "parapet_h_m": 0.6}]
        d["roof"] = {**d["roof"], "parapet_thickness_m": 0.2}
    s = edited(edit)
    back, report = extract_spec(build(s, INPUTS), SYNTH_OBJECT)
    assert back.roof.parapet_thickness_m == 0.2 and [t.level for t in back.terraces] == ["L1"]


# --- spec v0.7 roof_structures (pattern roof-screen-enclosure, user 2026-10-13 [D067]) ----------------------------

SCREEN = {"kind": "screen", "outline": [[3, 3], [7, 3], [7, 7], [3, 7]], "z_top_m": 9.0}


def with_screen(profile="npm_min"):
    return edited(lambda d: d.update({"spec_version": "0.7", "roof_structures": [SCREEN], "profile": profile}))


def test_engine_builds_a_screen_enclosure_as_planes_with_roof_ids():
    dump = build(with_screen(), INPUTS)
    rs = next(m for m in dump["meshes"] if m["name"] == "roof_structures")
    v = np.asarray(rs["vertices"])
    assert set(rs["material_ids"]) == {INPUTS.roof_id}
    assert v[:, 2].min() == pytest.approx(6.6) and v[:, 2].max() == pytest.approx(9.0)
    assert rs["polygon_sizes"].count(4) == 4 and rs["polygon_sizes"].count(3) == 2   # four walls, a top, no bottom
    soup = from_dump(dump)
    structures = [(__import__("shapely").Polygon(SCREEN["outline"]), 6.6)]
    loops = checks.check_mesh(soup, TOL, checks.load_ranges(), structures=structures)["details"]["open_loops"]
    assert all(lp["allowed"] for lp in loops) and [lp["kind"] for lp in loops].count("roof-structure") == 1
    plain = checks.check_mesh(soup, TOL, checks.load_ranges())["details"]["open_loops"]
    assert not all(lp["allowed"] for lp in plain)          # without the spec's structure its bottom is an open loop


def _shell(outline, z_top, t, inputs=INPUTS):
    """Build a mid screen enclosure with `t` (None = no thickness_m in the spec) and return its mesh."""
    rs_ = {"kind": "screen", "outline": outline, "z_top_m": z_top, **({"thickness_m": t} if t is not None else {})}
    dump = build(edited(lambda d: d.update({"spec_version": "0.7", "roof_structures": [rs_], "profile": "mid"})),
                 inputs)
    return dump, next(m for m in dump["meshes"] if m["name"] == "roof_structures")


def _shell_facts(rs_):
    """(closed manifold, consistently oriented, signed volume) of a built enclosure mesh."""
    v = np.asarray(rs_["vertices"], float)
    edges = {}
    for poly in rs_["polygons"]:
        for a, b in zip(poly, poly[1:] + poly[:1]):
            edges.setdefault((a, b), 0)
            edges[(a, b)] += 1
    closed = all(edges.get((b, a), 0) == 1 and n == 1 for (a, b), n in edges.items())
    t = v[np.asarray(rs_["triangles"])]
    vol = float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6)
    return closed, vol


def test_engine_builds_a_screen_enclosure_as_a_shell_for_mid():
    """Issue #91 (pattern roof-screen-enclosure rule 3): mid / VPM - the npm_min planes with the screen's thickness
    inward (a Shell): outer walls and top, inner walls and a ceiling t below the top, the rim on the roof; closed,
    roof ids, nothing inside (the equipment is not decided)."""
    dump, rs_ = _shell(SCREEN["outline"], 9.0, 0.2)
    v = np.asarray(rs_["vertices"])
    assert set(rs_["material_ids"]) == {INPUTS.roof_id}
    assert v[:, 2].min() == pytest.approx(6.6) and v[:, 2].max() == pytest.approx(9.0)
    assert sorted({round(z, 6) for z in v[:, 2]}) == [6.6, 8.8, 9.0]          # roof, ceiling, top
    assert sorted({round(x, 6) for x in v[:, 0]}) == [3.0, 3.2, 6.8, 7.0]      # outline and its 0.2 m inset
    closed, vol = _shell_facts(rs_)
    assert closed and vol == pytest.approx(4 * 4 * 2.4 - 3.6 * 3.6 * 2.2)      # outward normals, box minus hollow
    soup = from_dump(dump)
    structures = [(shapely.Polygon(SCREEN["outline"]), 6.6, 9.0)]
    mesh_ = checks.check_mesh(soup, TOL, checks.load_ranges(), structures=structures)
    assert not any(lp["kind"].startswith("roof-structure") for lp in mesh_["details"]["open_loops"])
    assert checks.check_horizontal_faces(soup, TOL)["status"] == "pass"


def _clean(rs_):
    """No repeated vertex in a polygon and no polygon under 1 um^2 (a face the output grid did not collapse)."""
    v = np.asarray(rs_["vertices"], float)
    def area(p):
        q = v[p]
        return float(np.linalg.norm(sum(np.cross(q[i], q[(i + 1) % len(q)]) for i in range(len(q)))) / 2)
    return all(len(set(p)) == len(p) and area(p) > 1e-12 for p in rs_["polygons"])


SUBGRID = [1e-8, 1e-7, 4e-7, 1e-6, 1.5e-6, 2e-6]   # 2e-6: exactly at the floor, a stop
SHIFTS = [(0.0, 0.0), (0.4e-6, 0.0), (0.5e-6, 0.5e-6), (0.49e-6, -0.51e-6), (1.2345678, -0.7000004)]


def _shell_by_input(outline, t):
    """The build-input fallback alone: no thickness_m on the screen, the building's parapet keeps its own 0.3 m
    from the spec (rule 4), so only the screen sees the build input's `t`."""
    rs_ = {"kind": "screen", "outline": outline, "z_top_m": 9.0}
    def edit(d):
        d.update({"spec_version": "0.7", "roof_structures": [rs_], "profile": "mid"})
        d["roof"] = {**(d.get("roof") or {}), "parapet_thickness_m": 0.3}
    dump = build(edited(edit), replace(INPUTS, parapet_thickness_m=t))
    return dump, next(m for m in dump["meshes"] if m["name"] == "roof_structures")


@pytest.mark.parametrize("t", SUBGRID)
@pytest.mark.parametrize("dx,dy", SHIFTS)
def test_a_screen_shell_thinner_than_the_output_grid_is_a_stop(t, dx, dy):
    """Review PR #500 round 1 (P1): a thickness whose surfaces collapse on the 1 um output grid (degenerate
    polygons, zero volume, non-manifold) is a named BuildError, never returned geometry and never clamped; also
    with the outline moved off the grid, and for the build-input fallback thickness."""
    outline = [[x + dx, y + dy] for x, y in SCREEN["outline"]]
    with pytest.raises(BuildError, match="output grid"):
        _shell(outline, 9.0, t)
    with pytest.raises(BuildError, match="output grid"):
        _shell_by_input(outline, t)


@pytest.mark.parametrize("t", [2.5e-6, 1e-5, 1e-3, 0.1, 0.2, 0.3])
@pytest.mark.parametrize("dx,dy", SHIFTS)
def test_an_ordinary_screen_shell_stays_a_clean_closed_solid(t, dx, dy):
    """Controls for the grid guard: ordinary and thin-but-representable shells build closed, clean, positive."""
    outline = [[x + dx, y + dy] for x, y in SCREEN["outline"]]
    for got in (_shell(outline, 9.0, t)[1], _shell_by_input(outline, t)[1]):
        closed, vol = _shell_facts(got)
        assert closed and _clean(got) and vol == pytest.approx(16 * 2.4 - (4 - 2 * t) ** 2 * (2.4 - t), rel=1e-6)


def _box(m, lo, hi, drop=0, flip=False):
    """An axis-aligned box of quads into `m` (outward normals; `flip` inward; `drop` faces left out)."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    c = [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)][drop:]
    for f in faces:
        ids = [m.vertex(c[i]) for i in f]
        m.faces.append((ids[::-1] if flip else ids, ROOF))


@pytest.mark.parametrize("hi, drop, flip, why", [
    ((1, 1, 4e-7), 0, False, "collapses a face"),      # top and bottom weld: repeated vertices
    ((1, 1, 1), 1, False, "not closed"),               # a face missing
    ((1, 1, 1), 0, True, "no volume"),                 # inside out
])
def test_the_shell_grid_check_stops_each_failure(hi, drop, flip, why):
    """The safety net behind SHELL_MIN_M, one witness per check; a clean unit box passes."""
    from dt_ai.geometry.from_spec import _check_closed_solid, _Mesh
    m = _Mesh()
    _box(m, (0, 0, 0), hi, drop, flip)
    with pytest.raises(BuildError, match=why):
        _check_closed_solid(m, "probe", 0.0)
    ok = _Mesh()
    _box(ok, (0, 0, 0), (1, 1, 1))
    _check_closed_solid(ok, "probe", 0.0)


def test_the_merged_check_stops_two_boxes_welded_on_a_face():
    """The backstop after the cross-structure weld: two clean boxes sharing a face are not one closed solid."""
    from dt_ai.geometry.from_spec import _check_closed_solid, _Mesh
    m = _Mesh()
    _box(m, (0, 0, 0), (1, 1, 1))
    _box(m, (1, 0, 0), (2, 1, 1))
    with pytest.raises(BuildError, match="the weld of the shells leaves the shell not closed"):
        _check_closed_solid(m, "roof structures (merged)", None)


def _two_shells(shift, t1=0.2, t2=0.2, by_input=False):
    """Two mid screens: SCREEN and SCREEN moved by `shift` (dx, dy); `by_input` drops thickness_m (build input t1)."""
    first = {**SCREEN, **({} if by_input else {"thickness_m": t1})}
    second = {**SCREEN, "outline": [[x + shift[0], y + shift[1]] for x, y in SCREEN["outline"]],
              **({} if by_input else {"thickness_m": t2})}
    def edit(d):
        d.update({"spec_version": "0.7", "profile": "mid", "roof_structures": [first, second]})
        d["roof"] = {**(d.get("roof") or {}), "parapet_thickness_m": 0.3}
    dump = build(edited(edit), replace(INPUTS, parapet_thickness_m=t1) if by_input else INPUTS)
    return next(m for m in dump["meshes"] if m["name"] == "roof_structures")


CONTACTS = [(4.0, 0.0), (4.0000004, 0.0), (4.0000009, 0.0), (4.0, 4.0), (4.0000004, 3.9999996), (2.0, 0.0),
            (0.0, 0.0), (1.0, 1.0), (4.0, 1.0)]   # shared wall, wall welded on the grid, corner, overlap, same, T


@pytest.mark.parametrize("shift", CONTACTS)
@pytest.mark.parametrize("by_input", [False, True])
def test_mid_screen_shells_that_touch_are_a_stop(shift, by_input):
    """Review PR #500 round 2 (P1): two shells that are each clean but touch, overlap or weld on the 1 um output
    grid would merge into a non-manifold mesh; a named BuildError naming both structures, never returned geometry
    (spec thickness and the build-input fallback)."""
    with pytest.raises(BuildError, match=r"roof structures 0 \(screen\) and 1 \(screen\) touch"):
        _two_shells(shift, by_input=by_input)


@pytest.mark.parametrize("t", [1e-8, 1e-6, 2e-6])
@pytest.mark.parametrize("shift", [(4.0, 0.0), (4.0000004, 0.0), (5.0, 0.0)])
def test_the_thickness_floor_still_stops_with_a_second_shell(t, shift):
    """Combined with round 1: a sub-grid second shell is still the thickness stop, touching or not."""
    with pytest.raises(BuildError, match="roof structure 1 .*output grid"):
        _two_shells(shift, t2=t)


@pytest.mark.parametrize("shift", [(4.000002, 0.0), (4.00001, 0.0), (5.0, 0.0), (0.0, 4.000002), (4.000002, 4.000002)])
@pytest.mark.parametrize("by_input", [False, True])
def test_separated_mid_screen_shells_build_as_two_clean_solids(shift, by_input):
    """Controls: shells apart by two grid steps or more build; the mesh is closed, clean, twice one shell."""
    got = _two_shells(shift, by_input=by_input)
    closed, vol = _shell_facts(got)
    assert closed and _clean(got) and vol == pytest.approx(2 * (16 * 2.4 - 3.6 ** 2 * 2.2), rel=1e-9)


def test_two_screen_shell_contact_probe():
    """Probe (seed 501): random gaps -1e-5..1e-5 m between two shells along x and y: at or under SHELL_MIN_M a
    named BuildError, over it a clean closed mesh of both volumes; never a non-manifold mesh returned."""
    from dt_ai.geometry.from_spec import SHELL_MIN_M
    rng = np.random.default_rng(501)
    n = 0
    for _ in range(40):
        gap = float(rng.uniform(-1e-5, 1e-5))
        axis = int(rng.integers(2))
        shift = (4.0 + gap, 0.0) if axis == 0 else (0.0, 4.0 + gap)
        if gap <= SHELL_MIN_M:
            with pytest.raises(BuildError, match="touch"):
                _two_shells(shift)
        else:
            got = _two_shells(shift)
            closed, vol = _shell_facts(got)
            assert closed and _clean(got), gap
        n += 1
    assert n == 40


def test_screen_shell_grid_probe_random_thickness_and_offsets():
    """Probe (seed 500): log-uniform thickness 1e-9..1e-3 m and sub-grid / far offsets: every build is a named
    BuildError at or under SHELL_MIN_M, and over it a clean closed solid of the expected volume; never a
    collapsed shell returned."""
    from dt_ai.geometry.from_spec import SHELL_MIN_M
    rng = np.random.default_rng(500)
    n = 0
    for _ in range(60):
        t = float(10 ** rng.uniform(-9, -3))
        dx, dy = (float(c) for c in rng.uniform(-1.5, 1.5, 2) + rng.uniform(-1e-6, 1e-6, 2))
        outline = [[x + dx, y + dy] for x, y in SCREEN["outline"]]
        if t <= SHELL_MIN_M:
            with pytest.raises(BuildError, match="output grid"):
                _shell(outline, 9.0, t)
        else:
            got = _shell(outline, 9.0, t)[1]
            closed, vol = _shell_facts(got)
            assert closed and _clean(got), (t, dx, dy)
            assert vol == pytest.approx(16 * 2.4 - (4 - 2 * t) ** 2 * (2.4 - t), rel=1e-6)
        n += 1
    assert n == 60

def test_screen_shell_thickness_falls_back_to_the_build_input():
    """Rule 4 as the parapet's: the spec's thickness_m wins, else the build input's parapet thickness, else a stop."""
    from dataclasses import replace
    _, rs_ = _shell(SCREEN["outline"], 9.0, None)
    assert sorted({round(x, 6) for x in np.asarray(rs_["vertices"])[:, 0]}) == [3.0, 3.3, 6.7, 7.0]   # INPUTS 0.3
    _, rs_ = _shell(SCREEN["outline"], 9.0, 0.1, replace(INPUTS, parapet_thickness_m=0.3))
    assert sorted({round(x, 6) for x in np.asarray(rs_["vertices"])[:, 0]}) == [3.0, 3.1, 6.9, 7.0]
    with pytest.raises(BuildError, match="needs a thickness"):
        _shell(SCREEN["outline"], 9.0, None, replace(INPUTS, parapet_thickness_m=0.0))


@pytest.mark.parametrize("outline, z_top, t, why", [
    ([[3, 3], [7, 3], [7, 7], [3, 7]], 9.0, 2.0, "leaves no single hollow"),        # exactly half the side
    ([[3, 3], [7, 3], [7, 7], [3, 7]], 9.0, 2.5, "leaves no single hollow"),
    ([[3, 3], [5, 3], [5, 3.8], [6, 3.8], [6, 3], [8, 3], [8, 5], [6, 5], [6, 4.2], [5, 4.2], [5, 5], [3, 5]], 9.0, 0.3,
     "leaves no single hollow"),                                                    # a 0.4 m neck splits it
    ([[3, 3], [7, 3], [7, 7], [3, 7]], 6.8, 0.2, "no hollow under the top"),        # exactly at the threshold
    ([[3, 3], [7, 3], [7, 7], [3, 7]], 6.7, 0.2, "no hollow under the top"),
])
def test_a_screen_shell_that_leaves_no_hollow_is_a_stop(outline, z_top, t, why):
    with pytest.raises(BuildError, match=why):
        _shell(outline, z_top, t)


@pytest.mark.parametrize("bad", [0.0, -0.1, float("nan"), float("inf")])
def test_a_screen_thickness_must_be_positive_and_finite(bad):
    with pytest.raises(ValueError):
        edited(lambda d: d.update({"spec_version": "0.7", "roof_structures": [{**SCREEN, "thickness_m": bad}]}))


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_a_screen_top_must_be_finite(bad):
    """Probe: a NaN / inf top never reaches the engine (SpecPart allow_inf_nan=False)."""
    with pytest.raises(ValueError):
        edited(lambda d: d.update({"spec_version": "0.7", "roof_structures": [{**SCREEN, "z_top_m": bad}]}))


def test_npm_min_keeps_the_planes_whatever_the_thickness():
    """npm_min builds planes (no thickness) even with thickness_m in the spec: the rule is per profile."""
    dump = build(edited(lambda d: d.update({"spec_version": "0.7", "profile": "npm_min",
                                             "roof_structures": [{**SCREEN, "thickness_m": 0.2}]})), INPUTS)
    rs_ = next(m for m in dump["meshes"] if m["name"] == "roof_structures")
    assert rs_["polygon_sizes"].count(4) == 4 and rs_["polygon_sizes"].count(3) == 2


def test_screen_shell_probe_random_outlines():
    """Probe: for generated simple orthogonal outlines (seeded) and thicknesses, every mid shell that builds is closed,
    outward, roof ids only, and its volume is outline x height minus the mitred hollow; the others are a BuildError."""
    rng = np.random.default_rng(91)
    built = stopped = 0
    for _ in range(60):
        x0, y0 = rng.uniform(1, 3, 2)
        w, h = rng.uniform(1, 6, 2)
        poly = shapely.box(x0, y0, x0 + w, y0 + h)
        if rng.random() < 0.5:                                   # an L: a notch out of one corner
            poly = poly.difference(shapely.box(x0 + w * rng.uniform(0.3, 0.7), y0 + h * rng.uniform(0.3, 0.7),
                                               x0 + w + 1, y0 + h + 1))
        outline = [list(map(float, p)) for p in list(poly.exterior.coords)[:-1]]
        t = float(rng.uniform(0.05, 1.5))
        z_top = 6.6 + float(rng.uniform(0.1, 3))
        try:
            _, rs_ = _shell(outline, z_top, t)
        except BuildError:
            hollow = poly.buffer(-t, join_style="mitre")
            assert hollow.is_empty or hollow.geom_type != "Polygon" or z_top - t <= 6.6
            stopped += 1
            continue
        closed, vol = _shell_facts(rs_)
        hollow = poly.buffer(-t, join_style="mitre")
        assert closed and set(rs_["material_ids"]) == {INPUTS.roof_id}
        assert vol == pytest.approx(poly.area * (z_top - 6.6) - hollow.area * (z_top - t - 6.6), rel=1e-6)
        built += 1
    assert built >= 20 and stopped >= 5


@pytest.mark.parametrize("t", [0.08, 0.2])
def test_a_mid_screen_shell_round_trips(t):
    """The extractor reads the engine's mid shell back: same outline, top and thickness (measured)."""
    from dt_ai.spec import extract_spec
    dump, _ = _shell(SCREEN["outline"], 9.0, t)
    for m in dump["meshes"]:
        if m["name"] == "roof_structures":
            m["name"] = "Screens"
    back, report = extract_spec(dump, {**SYNTH_OBJECT, "roof_screens": ["Screens"]})
    (rs,) = back.roof_structures
    assert rs.z_top_m == 9.0 and rs.thickness_m == t and report["roof_structures"][0]["thickness"]["by"] == "measured"
    assert np.allclose(sorted(map(tuple, rs.outline)), sorted(map(tuple, SCREEN["outline"])), atol=0.01)


def test_screen_shell_round_trip_probe():
    """Probe (seed 9101): every generated mid shell the engine builds is read back with its top and its thickness,
    ceilings below and above the screens' mid height alike."""
    from dt_ai.spec import extract_spec
    rng = np.random.default_rng(9101)
    read = 0
    for _ in range(20):
        x0, y0 = rng.uniform(1, 3, 2)
        w, h = rng.uniform(2, 5, 2)
        outline = [[x0, y0], [x0 + w, y0], [x0 + w, y0 + h], [x0, y0 + h]]
        t = round(float(rng.uniform(0.03, 0.9)), 3)
        z_top = round(6.6 + float(rng.uniform(t + 0.2, 3)), 3)
        dump, _ = _shell(outline, z_top, t)
        for m in dump["meshes"]:
            if m["name"] == "roof_structures":
                m["name"] = "Screens"
        (rs,) = extract_spec(dump, {**SYNTH_OBJECT, "roof_screens": ["Screens"]})[0].roof_structures
        assert (rs.z_top_m, rs.thickness_m) == (z_top, t), (outline, z_top, t)
        read += 1
    assert read == 20


def test_the_extractor_reads_a_marked_screen_enclosure_back():
    from dt_ai.spec import extract_spec
    dump = build(with_screen(), INPUTS)
    for m in dump["meshes"]:
        if m["name"] == "roof_structures":
            m["name"] = "Screens"
    spec_back, report = extract_spec(dump, {**SYNTH_OBJECT, "roof_screens": ["Screens"]})
    (rs,) = spec_back.roof_structures
    assert spec_back.spec_version == "0.7" and rs.z_top_m == 9.0
    assert np.allclose(sorted(map(tuple, rs.outline)), sorted(map(tuple, SCREEN["outline"])), atol=0.01)
    assert report["roof_structures"][0]["meshes"] == ["Screens"]


def test_a_degenerate_screen_outline_is_rejected():
    with pytest.raises(ValueError, match="simple polygon with an area"):
        edited(lambda d: d.update({"spec_version": "0.7", "roof_structures": [
            {"kind": "screen", "outline": [[3, 3], [3, 3], [3, 3]], "z_top_m": 9.0}]}))


def test_a_shaft_top_on_a_screen_outline_is_no_screen_bottom():
    """Review 1 of #92: an open-topped shaft (facade ids, walls below the loop) on the outline stays an open loop."""
    import shapely
    from test_spec_extract import Mesh
    dump = build(spec(), INPUTS)
    shaft = Mesh("Shaft")
    ring = [(3, 3), (7, 3), (7, 7), (3, 7)]
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        shaft.quad((x0, y0, 5.6), (x1, y1, 5.6), (x1, y1, 6.6), (x0, y0, 6.6))
    sd = shaft.dump()
    sd["material_ids"] = [FACADE] * len(sd["triangles"])
    dump["meshes"].append(sd)
    loops = checks.check_mesh(from_dump(dump), TOL, checks.load_ranges(),
                              structures=[(shapely.Polygon(ring), 6.6)])["details"]["open_loops"]
    assert not any(lp["kind"] == "roof-structure" for lp in loops) and not all(lp["allowed"] for lp in loops)


# the building's weld (spec weld_m 3 mm inclusive, user 2026-10-13 [D068]): lines closer than it are one, never an error


@pytest.mark.parametrize("off, merged", [(0.002, True), (0.003, True), (0.0035, False)])
def test_floor_lines_within_the_weld_are_one_line(off, merged):
    """Two floors whose walls stand off by up to 3 mm (a panelised source's jitter) are welded into one line and
    built closed; 3.5 mm stays a step of its own (closer than the old 0.1 mm limit was an error)."""
    def edit(d):
        d["floors"] = [{"level": "L0", "contour": [[0, 0], [10, 0], [10, 6], [0, 6]], "openings": []},
                       {"level": "L1", "contour": [[0, 0], [10 + off, 0], [10 + off, 6], [0, 6]], "openings": []}]
        d["roof"] = {"parapet_h_m": 0.0}
    dump = build(edited(edit), INPUTS)
    xs = {round(v[0], 6) for m in dump["meshes"] for v in m["vertices"]}
    assert topology_ok(dump)
    assert (10 + off not in xs) == merged and 10.0 in xs


def test_a_near_axis_wall_is_welded_straight():
    """A wall 1 mm off an axis (OBJ03: 56.415 -> 56.416) is straightened by the weld, not a triangle sliver."""
    def edit(d):
        d["floors"][0]["contour"] = [[0, 0], [10, 0], [10.001, 3], [10.002, 6], [0, 6]]
        d["floors"][0]["openings"] = []
        d["roof"] = {"parapet_h_m": 0.0}
    dump = build(edited(edit), INPUTS)
    assert topology_ok(dump)
    assert {round(v[0], 6) for m in dump["meshes"] for v in m["vertices"]} <= {0.0, 10.0}


@pytest.mark.parametrize("contour", [
    [[0, 0], [10, 0], [12, 10], [0, 10]],                              # an x-extreme sharp corner (was refused)
    [[0, 0], [10, 0], [10, 10], [0, 10], [0, 6], [-0.5, 5], [0, 4]],   # a pointed tip (OBJ03 panel facade)
    [[0, 0], [10, 0], [10, 4], [10.4, 5], [10, 6], [10, 10], [0, 10]],
])
def test_pointed_corners_build_as_triangle_fans(contour):
    """User 2026-10-13 [D145]: a face piece with one side a point on a strip line is a triangle (a fan to the other
    side's cuts); the model stays closed, welded, without T-junctions."""
    def edit(d):
        d["floors"][0]["contour"] = contour
        d["floors"][0]["openings"] = []
    dump = build(edited(edit), INPUTS)
    assert topology_ok(dump)
    assert 3 in dump["meshes"][0]["polygon_sizes"]
    soup = from_dump(dump)                         # the roof in plan covers the whole contour, tip included
    c = soup.corners()
    n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    top = shapely.union_all([Polygon(t[:, :2]) for t, nz in zip(c, n[:, 2]) if nz > 1e-9])
    assert top.area == pytest.approx(Polygon([p[:2] for p in contour]).area, abs=1e-6)


@pytest.mark.parametrize("edge_s", [2, 3], ids=["start", "end"])
def test_near_vertical_opening_refuses_amplified_strip_weld(edge_s):
    """Synthetic #103 review: a 2 mm X snap must not move either hole edge by 200 mm."""
    u = np.array([0.1, 10.0]) / np.hypot(0.1, 10.0)
    contour = [[0, 0], [10, 0], [10.1, 10], [14, 10], [14, 14],
               [float(10 + edge_s * u[0] - 0.002), 14], [0, 14],
               [0, float(2 * u[1] - 0.001)]]
    opening = dict(wall=1, x_m=2, w_m=1, sill_m=0.9, h_m=1.5, kind="window")

    def edit(d):
        d["floors"] = [
            {"level": "L0", "contour": contour, "openings": [opening]},
            {"level": "L1", "contour": contour, "openings": []},
        ]
        d["roof"] = {"parapet_h_m": 0.0}

    with pytest.raises(BuildError, match=r"canonical opening boundary.*beyond weld_m"):
        build(edited(edit), INPUTS)


@pytest.mark.parametrize("wall_dx, snap_x", [(0.1, 0), (0.1, 0.00001), (0, 0)],
                         ids=["near-vertical-exact", "near-vertical-bounded-snap", "vertical"])
def test_near_vertical_opening_keeps_bounded_source_endpoints(wall_dx, snap_x):
    """Synthetic controls: steep/vertical walls remain buildable within the source weld budget."""
    u = np.array([wall_dx, 10.0]) / np.hypot(wall_dx, 10.0)
    contour = [[0, 0], [10, 0], [10 + wall_dx, 10], [14, 10], [14, 14]]
    if snap_x:
        contour.append([float(10 + 3 * u[0] - snap_x), 14])
    contour += [[0, 14], [0, float(2 * u[1] - 0.001)]]
    opening = dict(wall=1, x_m=2, w_m=1, sill_m=0.9, h_m=1.5, kind="window")

    def edit(d):
        d["floors"] = [
            {"level": "L0", "contour": contour, "openings": [opening]},
            {"level": "L1", "contour": contour, "openings": []},
        ]
        d["roof"] = {"parapet_h_m": 0.0}

    source = edited(edit)
    dump = build(source, INPUTS)
    assert topology_ok(dump) and t_junctions(dump) == 0
    soup = from_dump(dump)
    reveals = soup.corners()[soup.material_ids == REVEAL]
    assert len(reveals) == 8                         # all four reveal quads
    xy = reveals[:, :, :2].reshape(-1, 2)
    # Measure actual exterior reveal vertices, excluding their recessed seat.
    rel = xy - [10, 0]
    exterior = xy[np.abs(rel[:, 0] * u[1] - rel[:, 1] * u[0]) < 1e-7]
    assert len(exterior) > 0
    expected = np.array([[10, 0] + u * s for s in (2, 3)])
    distances = np.linalg.norm(exterior[:, None, :] - expected[None, :, :], axis=2)
    assert np.all(distances.min(axis=0) <= source.weld_m + 1e-7)
    assert np.all(distances.min(axis=1) <= source.weld_m + 1e-7)
    if snap_x:
        assert distances.min(axis=0)[1] > 0.0005     # exercise an actual bounded reconstruction


# Task #103: oblique wall opening with projected weld mismatch


def test_oblique_wall_opening_reveals_and_topology():
    """An opening on an oblique wall (wall 1: [10,0]->[12,10]) with parapet_h_m=0 must build
    a closed, T-junction-free model with all four reveal sides (left jamb, right jamb, head, sill)
    and one opening plane.  The current engine fails with an open edge at 0.9 m because the
    projected welded opening s0 (0.498734720) differs from the strip cut (0.5)."""
    contour = [[0, 0], [10, 0], [12, 10], [14, 10], [14, 14], [0, 14], [0, 0.489]]
    opening = {"wall": 1, "x_m": 0.5, "sill_m": 0.9, "w_m": 1, "h_m": 1.5, "kind": "window"}
    def edit(d):
        d["floors"] = [
            {"level": "L0", "contour": contour, "openings": [opening]},
            {"level": "L1", "contour": contour, "openings": []},
        ]
        d["roof"] = {"parapet_h_m": 0.0}
    dump = build(edited(edit), INPUTS)

    # --- polygon count ---
    body = dump["meshes"][0]
    # Historical f05d28c produces 70 for this exact one-opening synthetic fixture.
    assert len(body["polygon_sizes"]) == 70

    # --- topology: no open edges except the bottom ring ---
    soup = from_dump(dump)
    ids = weld(soup.vertices, TOL["weld_m"])
    edges, counts, _ = edge_uses(soup.triangles, ids)
    assert counts.max() <= 2                                    # no fin
    assert t_junctions(dump) == 0
    open_z = soup.vertices[np.unique(ids, return_index=True)[1]][edges[counts == 1].ravel(), 2]
    assert set(np.round(open_z, 6).tolist()) == {0.0}          # open only at the bottom

    # --- all four reveal sides present ---
    c = soup.corners()
    reveal_mask = soup.material_ids == REVEAL
    reveal_faces = c[reveal_mask]
    # each reveal face is a quad (2 triangles); the four sides of the reveal around one opening
    # are: left jamb, right jamb, head (horizontal top), sill (horizontal bottom).
    # Identify them by their normal directions relative to the oblique wall's outward normal.
    n = np.cross(reveal_faces[:, 1] - reveal_faces[:, 0], reveal_faces[:, 2] - reveal_faces[:, 0])
    # wall 1 direction: from [10,0] to [12,10], tangent (2,10)/|..|, outward normal is 90° CW: (10,-2)/|..|
    wall_dir = np.array([2.0, 10.0])
    wall_len = np.linalg.norm(wall_dir)
    outward = np.array([10.0, -2.0]) / wall_len
    tangent = wall_dir / wall_len
    # classify by dominant normal component
    n_tan = n[:, :2] @ tangent                                 # component along wall tangent
    n_z = n[:, 2]
    has_head = np.any(n_z < -1e-9)                             # downward into the opening
    has_sill = np.any(n_z > 1e-9)                              # upward into the opening
    has_left_jamb = np.any(n_tan > 1e-9)                       # along the wall tangent
    has_right_jamb = np.any(n_tan < -1e-9)                      # against the wall tangent
    assert has_head, "head reveal missing"
    assert has_sill, "sill reveal missing"
    assert has_left_jamb, "left jamb reveal missing"
    assert has_right_jamb, "right jamb reveal missing"

    # --- opening plane present and facing outward ---
    plane_mask = soup.material_ids == PLANE
    assert plane_mask.any(), "opening plane missing"
    plane_faces = c[plane_mask]
    pn = np.cross(plane_faces[:, 1] - plane_faces[:, 0], plane_faces[:, 2] - plane_faces[:, 0])
    assert np.all(pn[:, :2] @ outward > 0), "opening plane does not face outward"


@pytest.mark.blender
@pytest.mark.skipif(find_blender() is None, reason="Blender not installed")
@pytest.mark.parametrize("case", ["bench-b01-box", "bench-b02-corner-niche", "bench-b02t-terrace"])
@pytest.mark.parametrize("prefix", [None, "MILLI"])
def test_synthetic_ifc_envelope_survives_fbx(tmp_path, admitted_mesh_export, case, prefix):
    """Optional pilot integration. Use the normal exporter and a disposable Gate 1 fixture."""
    import importlib.util

    pytest.importorskip("ifcopenshell")
    path = ROOT / "experiments/revit-ifc-offline-intake/pilot.py"
    module = importlib.util.spec_from_file_location("pilot", path)
    pilot = importlib.util.module_from_spec(module)
    module.loader.exec_module(pilot)
    bench = ROOT / "benchmark" / case
    original = Spec.model_validate_json((bench / "spec.json").read_bytes())
    source, output = tmp_path / "source.ifc", tmp_path / "result"
    pilot.generate(original, prefix, source)
    assert pilot.main(["--ifc", str(source), "--object", str(bench / "object.json"), "--out", str(output)]) == 0
    spec = Spec.model_validate_json((output / "spec.json").read_bytes())
    assert max(pilot.independent_devs(original, spec)) < 1e-6
    fbx, dump = tmp_path / "body.fbx", tmp_path / "readback.json"
    base = [find_blender(), "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1"]
    subprocess.run(base + ["--python", str(admitted_mesh_export), "--", str(output / "mesh.json"),
                           str(tmp_path / "body.blend"), str(fbx)], check=True)
    subprocess.run(base + ["--python", str(ROOT / "tools/source/measure_spec_blender.py"), "--",
                           str(fbx), str(dump)], check=True)
    measured = pilot.verify_mesh(spec, json.loads(dump.read_bytes()))
    (tmp_path / "fbx-check.json").write_text(json.dumps(measured, indent=2), encoding="utf-8")
    assert measured["counts"] == pilot.expect_counts(original)
    assert max(measured["errors_m"].values()) <= 0.001
