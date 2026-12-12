"""new-case: smoothing-group rule fixtures (arch, cylinder, chamfered box) and FBX round-trip (#2252)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from dt_ai.geometry import smoothing_fixtures as fx
from dt_ai.geometry import smoothing_rule as sr

ROOT = Path(__file__).resolve().parents[1]


def arch(segments=5, triangulate=False):
    return fx.arch(segments, tri=triangulate)


def cylinder(segments=8, radius=0.05, triangulate=False):
    return fx.cylinder(segments, radius, tri=triangulate)


def extrude_profile(profile, depth=1.0, triangulate=False):
    return fx.extrude_profile(profile, depth, tri=triangulate)


CHAMFER_BOX = fx.CHAMFER_BOX


def hard_of(verts, faces, mode: str | float = "rule", **kw):
    w_verts, w_faces, _ = sr.weld(verts, faces)
    if mode == "rule":
        hard, info = sr.classify_rule(w_verts, w_faces, sr.RuleParams(**kw))
    else:
        hard, info = sr.classify_angle(w_verts, w_faces, float(mode))
    manifold, dropped, normals = sr.topology(w_verts, w_faces)
    return hard, manifold, normals, info


# ---------------------------------------------------------------- RED fixtures
@pytest.mark.parametrize("tri", [False, True])
def test_arch_fully_smooth_inside_curve(tri):
    verts, faces, inside = arch(segments=5, triangulate=tri)
    hard, manifold, normals, _ = hard_of(verts, faces)
    assert inside <= set(manifold)
    assert not (hard & inside), "arch has hard edges inside the curve"
    # baseline witness: 36 deg steps defeat auto smooth 30
    base, *_ = hard_of(verts, faces, mode=30.0)
    assert base & inside


@pytest.mark.parametrize("tri", [False, True])
def test_cylinder_sides_smooth_caps_hard(tri):
    verts, faces = cylinder(8, triangulate=tri)
    hard, manifold, normals, _ = hard_of(verts, faces)
    for e in manifold:
        a = sr.dihedral(normals, manifold[e])
        if 40 < a < 50:
            assert e not in hard, "8-segment cylinder side must be smooth"
        if a > 80:
            assert e in hard, "cap edge must be hard"


@pytest.mark.parametrize("tri", [False, True])
def test_box_with_chamfer_keeps_hard_edges(tri):
    verts, faces = extrude_profile(CHAMFER_BOX, 1.0, triangulate=tri)
    hard, manifold, normals, _ = hard_of(verts, faces)
    want = {e for e, pr in manifold.items() if sr.dihedral(normals, pr) > 1.0}
    assert len(want) == 15  # 5 side creases (two of them 45 deg chamfer) + 10 cap edges
    assert hard == want
    base60, *_ = hard_of(verts, faces, mode=60.0)
    assert base60 != want  # auto smooth 60 smooths the chamfer


def test_chamfered_box_all_edges_stays_hard():
    """Box with every long edge chamfered: chamfers narrow, faces wide -> no curve chain."""
    c = 0.1
    prof = [(c, 0.0), (1 - c, 0.0), (1.0, c), (1.0, 1 - c), (1 - c, 1.0), (c, 1.0), (0.0, 1 - c), (0.0, c)]
    verts, faces = extrude_profile(prof, 1.0)
    hard, manifold, normals, _ = hard_of(verts, faces)
    assert hard == {e for e, pr in manifold.items() if sr.dihedral(normals, pr) > 1.0}


def test_octagon_regular_is_curve_scale_free():
    verts, faces = cylinder(8, radius=1.0)
    hard, manifold, normals, _ = hard_of(verts, faces)
    assert hard and all(sr.dihedral(normals, manifold[e]) > 80 for e in hard)


# ---------------------------------------------------------------- groups and metric
def test_groups_reproduce_hard_edges():
    for verts, faces in (arch(5)[:2], cylinder(8), extrude_profile(CHAMFER_BOX)):
        w_verts, w_faces, _ = sr.weld(verts, faces)
        hard, _ = sr.classify_rule(w_verts, w_faces)
        manifold, _, _ = sr.topology(w_verts, w_faces)
        groups, unrep = sr.smoothing_groups(w_faces, hard, manifold)
        assert not unrep
        assert sr.hard_edges_from_groups(groups, manifold) == hard


def test_random_hard_sets_roundtrip_through_groups():
    """Probe: any hard set whose regions are closed round-trips exactly through group bitmasks."""
    import random

    rng = random.Random(2252)
    verts, faces = cylinder(12, triangulate=True)
    w_verts, w_faces, _ = sr.weld(verts, faces)
    manifold, _, _ = sr.topology(w_verts, w_faces)
    edges = sorted(manifold)
    ok = 0
    for _ in range(200):
        hard = {e for e in edges if rng.random() < 0.3}
        groups, unrep = sr.smoothing_groups(w_faces, hard, manifold)
        back = sr.hard_edges_from_groups(groups, manifold)
        assert back - hard == set()  # groups never invent a hard edge
        assert hard - back == set(unrep)  # only reported open edges are lost
        ok += 1
    assert ok == 200


def test_metric_counts():
    m = sr.edge_metric({(0, 1), (1, 2)}, {(1, 2), (2, 3)}, {(0, 1), (1, 2), (2, 3), (3, 4)})
    assert (m["tp"], m["fp"], m["fn"]) == (1, 1, 1)
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["agreement"] == 0.5


# ---------------------------------------------------------------- fail-closed
@pytest.mark.parametrize("verts,faces", [
    ([], []),
    ([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 5)]),
    ([(0, 0, 0), (1, 0, float("nan")), (0, 1, 0)], [(0, 1, 2)]),
    ([(0, 0, 0), (1, 0, float("inf")), (0, 1, 0)], [(0, 1, 2)]),
    ([(0, 0, 0), (1, 0, 0)], [(0, 1)]),
])
def test_bad_mesh_is_an_error(verts, faces):
    with pytest.raises(ValueError):
        sr.classify_rule(verts, faces)
    with pytest.raises(ValueError):
        sr.classify_angle(verts, faces, 30.0)


@pytest.mark.parametrize("kw", [dict(smooth_below_deg=float("nan")), dict(hard_above_deg=180.0),
                                dict(smooth_below_deg=60.0, hard_above_deg=50.0), dict(min_segments=0),
                                dict(width_ratio=0.5), dict(weld=float("inf"))])
def test_bad_params_are_an_error(kw):
    verts, faces = cylinder(8)
    with pytest.raises(ValueError):
        sr.classify_rule(verts, faces, sr.RuleParams(**kw))


@pytest.mark.parametrize("angle", [0.0, 180.0, float("nan"), -5.0])
def test_bad_angle_is_an_error(angle):
    verts, faces = cylinder(8)
    with pytest.raises(ValueError):
        sr.classify_angle(verts, faces, angle)


def test_exactly_at_threshold():
    verts, faces = cylinder(8)  # 45 deg sides
    hard45, manifold, normals, _ = hard_of(verts, faces, mode=45.0)
    side = {e for e, pr in manifold.items() if abs(sr.dihedral(normals, pr) - 45.0) < 1e-6}
    assert side and not (hard45 & side)  # == threshold stays smooth (Blender semantics)
    hard_band, *_ = hard_of(verts, faces, hard_above_deg=44.999, smooth_below_deg=20.0)
    assert side <= hard_band  # just above hard_above -> hard


def test_boundary_edges_are_dropped_with_reason():
    verts = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0.5)]
    hard, info = sr.classify_rule(verts, [(0, 1, 2), (1, 3, 2)])
    assert set(info["dropped"].values()) == {"boundary"} and len(info["dropped"]) == 4
    assert info["classified"] == 1


def test_metric_empty_or_stray_is_error():
    with pytest.raises(ValueError):
        sr.edge_metric(set(), set(), set())
    with pytest.raises(ValueError):
        sr.edge_metric({(7, 8)}, set(), {(0, 1)})


# ---------------------------------------------------------------- Blender tool + FBX round-trip
@pytest.mark.blender
def test_blender_tool_fbx_roundtrip(tmp_path):
    from dt_ai.core.blender_runner import run_blender

    report = tmp_path / "report.json"
    out_fbx = tmp_path / "fixtures_smoothed.fbx"
    run_blender(ROOT / "tools" / "blender" / "assign_smoothing.py",
                ["--fixtures", "--output", out_fbx, "--report", report], output_json=report,
                outputs=[out_fbx], timeout=600, log_path=tmp_path / "blender.log")
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["status"] == "pass", data
    objs = {o["name"]: o for o in data["objects"]}
    assert objs["fx_arch5"]["hard_inside_curve"] == 0
    assert objs["fx_cyl8"]["hard"] == 16
    assert objs["fx_chamfer_box"]["hard"] == 15
    for o in data["objects"]:
        assert o["roundtrip"]["equal"], o["name"]


@pytest.mark.blender
@pytest.mark.usefixtures("staged_writer")
def test_blender_cli_fail_closed(tmp_path):
    """Existing output, output == input, unknown parameter: nonzero exit and nothing written."""
    import subprocess

    from dt_ai.core.blender_runner import blender_command

    script = ROOT / "tools" / "blender" / "assign_smoothing.py"
    existing = tmp_path / "in.fbx"
    existing.write_bytes(b"not an fbx")
    cases = [
        (["--fixtures", "--output", existing, "--report", tmp_path / "r1.json"], 2),
        (["--input", existing, "--output", existing, "--report", tmp_path / "r2.json"], 2),
        (["--fixtures", "--output", tmp_path / "o.fbx", "--report", tmp_path / "o.fbx"], 2),
        (["--input", tmp_path / "missing.fbx", "--output", tmp_path / "o3.fbx", "--report", tmp_path / "r3.json"], 2),
        (["--input", existing, "--output", str(existing).upper(), "--report", tmp_path / "r5.json"], 2),
        (["--fixtures", "--output", tmp_path / "in.fbx" / ".." / "in.fbx", "--report", tmp_path / "r6.json"], 2),
    ]
    (tmp_path / "busy.partial.fbx").write_bytes(b"other run")
    cases.append((["--fixtures", "--output", tmp_path / "busy.fbx", "--report", tmp_path / "r7.json"], 2))
    for args, code in cases:
        proc = subprocess.run(blender_command(script, args), capture_output=True, text=True, timeout=300)
        assert proc.returncode == code, (args, proc.returncode, proc.stderr[-500:])
    assert existing.read_bytes() == b"not an fbx"
    assert (tmp_path / "busy.partial.fbx").read_bytes() == b"other run"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["busy.partial.fbx", "in.fbx"]
    proc = subprocess.run(blender_command(script, ["--fixtures", "--output", tmp_path / "o4.fbx", "--report",
                                                   tmp_path / "r4.json", "--param", "bogus=1"]),
                          capture_output=True, text=True, timeout=300)
    assert proc.returncode != 0 and not (tmp_path / "o4.fbx").exists() and not (tmp_path / "r4.json").exists()


@pytest.mark.blender
def test_blender_cli_unhandled_error_exits_nonzero(tmp_path):
    """Review r1 P1-2: an unhandled Python error (corrupt .blend input) -> exit 1 and nothing written."""
    import subprocess

    from dt_ai.core.blender_runner import blender_command

    bad = tmp_path / "corrupt.blend"
    bad.write_bytes(b"not a blend file")
    cmd = blender_command(ROOT / "tools" / "blender" / "assign_smoothing.py",
                          ["--input", bad, "--output", tmp_path / "out.fbx", "--report", tmp_path / "rep.json",
                           "--dump", tmp_path / "dump.jsonl"])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    assert proc.returncode == 1, (proc.returncode, proc.stderr[-500:])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["corrupt.blend"]


@pytest.mark.blender
@pytest.mark.parametrize("mode", ["member", "rule", "angle"])
@pytest.mark.parametrize("distance,weld,face_index", [(5e-6, 1e-5, 1), (2**-17, 2**-17, 0)])
def test_blender_cli_reports_weld_collapsed_faces(tmp_path, mode, distance, weld, face_index):
    import subprocess

    from dt_ai.core.blender_runner import blender_command, run_blender

    source, out, report = (tmp_path / name for name in ("in.blend", "out.blend", "report.json"))
    create = tmp_path / "create.py"
    verts = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (distance, 0, 0)]
    good = [(0, 1, 2), (1, 0, 3)]  # an unambiguous 90-degree crease
    collapsed = [(0, 2, 4)]
    sliver = good[:face_index] + collapsed + good[face_index:]
    faces = {"sliver": sliver, "good": good, "all_collapsed": collapsed}
    create.write_text(
        "import bpy\nbpy.ops.wm.read_factory_settings(use_empty=True)\n"
        f"for name, polys in {faces!r}.items():\n"
        "    m = bpy.data.meshes.new(name)\n"
        f"    m.from_pydata({verts!r}, [], polys)\n"
        "    bpy.context.scene.collection.objects.link(bpy.data.objects.new(name, m))\n"
        "bpy.context.scene.collection.objects.link(bpy.data.objects.new('instance', bpy.data.meshes['sliver']))\n"
        f"bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})\n",
        encoding="utf-8",
    )
    run_blender(create, [], outputs=[source], log_path=tmp_path / "create.log")
    source_bytes = source.read_bytes()
    command = blender_command(ROOT / "tools/blender/assign_smoothing.py", [
        "--input", source, "--output", out, "--report", report, "--mode", mode, "--param", f"weld={weld}",
    ])
    proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert proc.returncode == 1 and report.is_file() and out.is_file(), (proc.stdout, proc.stderr)
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["status"] == "fail" and data["mode"] == mode
    rows = {r["name"]: r for r in data["objects"]}
    assert len(data["objects"]) == len(rows) == 4
    assert rows["good"]["dropped"] == []
    assert rows["good"]["hard"] == rows["sliver"]["hard"] == 1
    assert rows["good"]["shading_mismatch"] == rows["sliver"]["shading_mismatch"] == 0
    assert rows["sliver"]["dropped"] == rows["instance"]["dropped"] == [
        {"face": face_index, "reason": "collapsed-by-weld"},
    ]
    assert rows["instance"]["instance_of"] == "sliver"
    assert rows["all_collapsed"]["dropped"] == [{"face": 0, "reason": "collapsed-by-weld"}]
    assert rows["all_collapsed"]["hard"] == 0

    dump = tmp_path / "native.jsonl"
    run_blender(ROOT / "tools/blender/smoothing_truth_dump.py", [out, dump],
                outputs=[dump], log_path=tmp_path / "readback.log")
    native = {r["name"]: r for r in map(json.loads, dump.read_text(encoding="utf-8").splitlines())}
    assert set(native) == set(rows)
    for name, polys in {**faces, "instance": sliver}.items():
        assert native[name]["faces"] == list(map(list, polys))
        assert native[name]["hard"] == ([[0, 1]] if name != "all_collapsed" else [])
        assert native[name]["flat_faces"] == 0
    assert source.read_bytes() == source_bytes


def test_howto_headless_command_exits_nonzero_on_python_error():
    """Review r1 P1-2: the documented command carries blender_command's fail-closed flags."""
    from dt_ai.core.blender_runner import blender_command

    text = (ROOT / "docs" / "procedure" / "smoothing-groups.md").read_text(encoding="utf-8")
    run = text.split("## Run", 1)[1].split("```", 2)[1]
    flags = [a for a in blender_command(ROOT / "x.py", []) if a.startswith("--") and a != "--python"]
    for flag in flags + ["--python-exit-code 1"]:
        assert flag in run, flag
    assert "1 = also an unhandled Python error" in run


# ---------------------------------------------------------------- scorer on a Max-style dump
def _scorer():
    import importlib.util

    spec = importlib.util.spec_from_file_location("smoothing_score", ROOT / "tools" / "research" / "smoothing_score.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _dump_rows():
    rows = []
    for name, build in fx.FIXTURES.items():
        verts, faces = build()
        faces = fx.triangulate(faces)
        hard, _ = sr.classify_rule(verts, faces)
        manifold, _, _ = sr.topology(verts, faces)
        groups, _ = sr.smoothing_groups(faces, hard, manifold)
        rows.append({"name": name, "verts": verts, "faces": faces, "sg": groups, "instances": [name]})
    return rows


def test_scorer_rule_matches_its_own_truth_and_baseline_misses_curves(tmp_path):
    mod = _scorer()
    path = tmp_path / "meshes.jsonl"
    rows = _dump_rows()
    dup = dict(rows[0], name="fx_arch5_copy", instances=[rows[0]["name"], "fx_arch5_copy"])
    path.write_text("\n".join(json.dumps(r) for r in rows + [dup]), encoding="utf-8")
    loaded = mod.load(path)
    assert len(loaded) == 3  # the instance copy is scored once
    obs = mod.observe(loaded)
    assert obs["kinds"] == {"varied": 3}
    res = mod.score(loaded, ["angle30", "angle60", "maxauto45", "rule"], sr.RuleParams(), split="all")
    assert res["table"]["rule"]["f1"] == 1.0 and res["table"]["rule"]["curve_hard"] == 0
    assert res["table"]["angle30"]["curve_hard"] > 0
    assert res["table"]["angle60"]["fn"] > 0  # chamfer smoothed


@pytest.mark.parametrize("bad", [
    {"name": "x", "verts": [], "faces": []},                                   # empty
    {"name": "x", "verts": [[0, 0, 0]], "faces": [[0, 0, 0]], "sg": [1, 2]},  # truncated/misaligned groups
    {"name": "x", "verts": [[0, 0, 0]], "faces": [[0, 0, 0]]},                 # alternate form, no sg
])
def test_scorer_rejects_bad_records(tmp_path, bad):
    mod = _scorer()
    good = _dump_rows()[0]
    path = tmp_path / "m.jsonl"
    path.write_text(json.dumps(good) + "\n" + json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        mod.load(path)


def _polygon_by_turns(turns, side=0.3):
    """Closed CCW polygon whose exterior turn angles (deg) are `turns` (sum 360) with equal sides."""
    import math as _m

    pts, x, y, h = [], 0.0, 0.0, 0.0
    for t in turns:
        pts.append((x, y))
        x, y = x + side * _m.cos(_m.radians(h)), y + side * _m.sin(_m.radians(h))
        h += t
    return pts


def test_round2_chain_passes_through_creases_below_smooth_threshold():
    """Irregular 9-gon (turns 39.5/40.5/40): every side must be smooth with smooth_below=40, hard_above=50.
    Round 1 dropped the <=40 creases from the chain, so the 40.5 creases stayed hard (tree grate T20)."""
    turns = [39.5, 40.5] * 4 + [40.0]
    verts, faces = extrude_profile(_polygon_by_turns(turns), 0.5, triangulate=True)
    hard, manifold, normals, _ = hard_of(verts, faces, smooth_below_deg=40.0, hard_above_deg=50.0)
    sides = {e for e, pr in manifold.items() if 35 < sr.dihedral(normals, pr) < 45}
    assert len(sides) == 9 and not (hard & sides)


def test_round3_open_hard_edges_are_closed_so_groups_reproduce_them():
    """v003 MAF: 44/846 meshes lost hard edges in FBX smoothing groups (a hard edge inside one smooth region).
    close_hard_edges smooths those (iterating until stable) and reports them, so groups == hard edges."""
    import random

    rng = random.Random(3)
    verts, faces = cylinder(12, triangulate=True)
    manifold, _, _ = sr.topology(verts, faces)
    edges = sorted(manifold)
    for _ in range(100):
        hard = {e for e in edges if rng.random() < 0.25}
        closed, opened = sr.close_hard_edges(faces, hard, manifold)
        assert closed | set(opened) == hard and not (closed & set(opened))
        groups, unrep = sr.smoothing_groups(faces, closed, manifold)
        assert not unrep and sr.hard_edges_from_groups(groups, manifold) == closed


@pytest.mark.parametrize("tri", [False, True])
def test_round6_coarse_thick_curves_and_chamfer(tri):
    for v, f, expected_smooth in [
        fx.arch(segments=4, thick=0.3, tri=tri),
        (*cylinder(8, radius=0.5, triangulate=tri), {(i, i + 8) for i in range(8)}),
    ]:
        hard, _ = sr.classify_member(v, f)
        assert not hard & expected_smooth
    v, f = fx.chamfer_box(tri=tri)
    hard, _ = sr.classify_member(v, f)
    assert len(hard) == 15


@pytest.mark.parametrize("tri", [False, True])
def test_round6_wider_bent_tube_not_straight_bar(tri):
    v, f, inside = _bent_square_tube(side=0.055, tri=tri)
    assert not sr.classify_member(v, f)[0] & inside
    v, f = extrude_profile([(0, 0), (0.055, 0), (0.055, 0.055), (0, 0.055)], 1.0,
                           triangulate=tri)
    assert len(sr.classify_member(v, f)[0]) == 12


@pytest.mark.blender
def test_round6_headless_saves_native_blend(tmp_path):
    from dt_ai.core.blender_runner import run_blender

    out = tmp_path / "smoothed.blend"
    report = tmp_path / "report.json"
    run_blender(ROOT / "tools/blender/assign_smoothing.py",
                ["--fixtures", "--output", out, "--report", report],
                output_json=report, outputs=[out], log_path=tmp_path / "assign.log")
    result = json.loads(report.read_text(encoding="utf-8"))
    assert result["status"] == "pass"
    assert all(r["roundtrip"] == {"status": "not_requested"} for r in result["objects"])
    dump = tmp_path / "readback.jsonl"
    run_blender(ROOT / "tools/blender/smoothing_truth_dump.py", [out, dump],
                outputs=[dump], log_path=tmp_path / "readback.log")
    native = {r["name"]: r for r in map(json.loads, dump.read_text(encoding="utf-8").splitlines())}
    assert set(native) == {r["name"] for r in result["objects"]}
    assert [len(native[r["name"]]["hard"]) for r in result["objects"]] == [
        r["hard"] for r in result["objects"]
    ]


@pytest.mark.blender
def test_round6_native_keeps_visible_open_crease_and_refuses_hardlink(tmp_path):
    import os
    import subprocess

    from dt_ai.core.blender_runner import blender_command, run_blender

    profile = [(0, 0), (.8, 0), (1, .2), (1, .8), (.8, 1), (.2, 1), (0, .8)]
    verts, faces = extrude_profile(profile, 1.0)
    shared = (0, 7)  # Only one hard longitudinal edge, but its ends meet hard caps.
    hard, _ = sr.classify_angle(verts, faces, 60)
    manifold, _, _ = sr.topology(verts, faces)
    assert shared in hard and shared not in sr.close_hard_edges(faces, hard, manifold)[0]
    source, out = tmp_path / "source.blend", tmp_path / "copy.blend"
    create = tmp_path / "create.py"
    create.write_text(
        f"import bpy\nbpy.ops.wm.read_factory_settings(use_empty=True)\n"
        f"m=bpy.data.meshes.new('open')\nm.from_pydata({verts!r}, [], {faces!r})\n"
        f"bpy.context.scene.collection.objects.link(bpy.data.objects.new('open', m))\n"
        f"bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})\n", encoding="utf-8")
    run_blender(create, [], outputs=[source], log_path=tmp_path / "create.log")
    source_bytes = source.read_bytes()
    script = ROOT / "tools/blender/assign_smoothing.py"
    alias = tmp_path / "alias.blend"
    os.link(source, alias)
    report = tmp_path / "report.json"
    blocked = subprocess.run(blender_command(script, ["--input", source, "--output", alias, "--report", report]),
                             check=False, capture_output=True, timeout=120)
    assert blocked.returncode == 2 and not report.exists()
    assert alias.read_bytes() == source_bytes
    run_blender(script, ["--input", source, "--output", out, "--report", report, "--mode", "angle", "--angle", 60],
                outputs=[out], log_path=tmp_path / "assign.log")
    dump = tmp_path / "dump.jsonl"
    run_blender(ROOT / "tools/blender/smoothing_truth_dump.py", [out, dump],
                outputs=[dump], log_path=tmp_path / "readback.log")
    read = json.loads(dump.read_text(encoding="utf-8"))
    assert set(map(tuple, read["hard"])) == hard
    assert source.read_bytes() == source_bytes


# ---------------------------------------------------------------- round 5: Artem's NPM truth (groundel_npm_v002)
def _bent_square_tube(segments=12, side=0.04, tri=True):
    """Square 4 cm tube bent over 180 deg (fx.arch with thick == depth): the corner lines on the bend."""
    verts, faces, _ = fx.arch(segments, radius=1.0, thick=side, depth=side, tri=tri)
    w_verts, w_faces, _ = sr.weld(verts, faces)
    n = segments + 3  # ring length: leg, arc start, segments-1 arc points, arc end, leg
    corners = {sr.edge_key(r * n + i, r * n + i + 1) for r in range(4) for i in range(1, segments + 1)}
    return w_verts, w_faces, corners


@pytest.mark.parametrize("tri", [False, True])
def test_round5_bent_thin_tube_is_smooth_straight_bar_is_hard(tri):
    """Artem's truth: thin members bent along a curve (arches, rings) are fully smooth even with 90 deg
    corners; a straight thin square bar keeps its 4 corner lines hard; thick parts keep > 40 deg hard."""
    verts, faces, corners = _bent_square_tube(tri=tri)
    manifold, _, normals = sr.topology(verts, faces)
    assert corners <= set(manifold) and all(sr.dihedral(normals, manifold[e]) > 80 for e in corners)
    hard, info = sr.classify_member(verts, faces)
    assert not (hard & corners), "bent thin tube corner lines must be smooth"
    base, _ = sr.classify_angle(verts, faces, 60.0)
    assert corners <= base  # every angle baseline keeps them hard
    bar_v, bar_f = extrude_profile([(0, 0), (0.04, 0), (0.04, 0.04), (0, 0.04)], 1.0, triangulate=tri)
    bar_v, bar_f, _ = sr.weld(bar_v, bar_f)
    hard, _ = sr.classify_member(bar_v, bar_f)
    m, _, nb = sr.topology(bar_v, bar_f)
    assert hard == {e for e, pr in m.items() if sr.dihedral(nb, pr) > 80}


@pytest.mark.parametrize("tri", [False, True])
@pytest.mark.parametrize("yaw", [0.0, 0.61, 1.35])
def test_open_straight_post_smooth_but_capped_bar_and_partial_strip_hard(tri, yaw):
    """A complete open square post is smooth, not an incomplete patch or a solid bar."""
    side = 0.054
    profile = [(0, 0), (side, 0), (side, side), (0, side)]
    profile = [(146 + x * math.cos(yaw) - y * math.sin(yaw),
                17640 + x * math.sin(yaw) + y * math.cos(yaw)) for x, y in profile]
    v, capped = extrude_profile(profile, 0.748, triangulate=tri)
    side_faces = [face for face in capped if len({v[i][1] for i in face}) == 2]
    v, side_faces, _ = sr.weld(v, side_faces)
    m, _, normals = sr.topology(v, side_faces)
    longitudinal = {e for e, pair in m.items() if sr.dihedral(normals, pair) > 85}
    assert len(longitudinal) == 4
    assert not sr.classify_member(v, side_faces)[0] & longitudinal
    assert longitudinal <= sr.classify_member(v, capped)[0]
    long_v = [(x, y * 3, z) for x, y, z in v]
    assert longitudinal <= sr.classify_member(long_v, side_faces)[0]
    partial = side_faces[:-(2 if tri else 1)]
    assert len(sr.classify_member(v, partial)[0]) == 2
    # A nearby real creased member in the same mesh must not inherit the exception.
    count = len(v)
    mixed_v = v + [(x + 1, y, z) for x, y, z in v]
    mixed_f = side_faces + [tuple(i + count for i in face) for face in capped]
    assert sr.classify_member(mixed_v, mixed_f)[0] == {
        tuple(i + count for i in edge) for edge in sr.classify_member(v, capped)[0]
    }


@pytest.mark.parametrize("width,aspect,max_width", [(0.03125, 12, 0.03125), (0.03125, 8, 0.06),
                                                    (0.03125, 16, 0.06)])
def test_open_straight_post_threshold_keeps_hard_edges(width, aspect, max_width):
    v, capped = extrude_profile([(0, 0), (width, 0), (width, width), (0, width)], width * aspect)
    hard, _ = sr.classify_member(v, capped[:4], sr.MemberParams(open_post_width_m=max_width))
    assert hard == {(0, 4), (1, 5), (2, 6), (3, 7)}


@pytest.mark.parametrize("tri", [False, True])
def test_round5_member_rule_keeps_fixtures(tri):
    verts, faces, inside = arch(segments=5, triangulate=tri)
    w_verts, w_faces, _ = sr.weld(verts, faces)
    hard, _ = sr.classify_member(w_verts, w_faces)
    assert not (hard & inside)
    verts, faces = extrude_profile(CHAMFER_BOX, 1.0, triangulate=tri)
    manifold, _, normals = sr.topology(verts, faces)
    hard, _ = sr.classify_member(verts, faces)
    assert hard == {e for e, pr in manifold.items() if sr.dihedral(normals, pr) > 1.0}


@pytest.mark.parametrize("kw", [{"thin_width_m": float("nan")}, {"bent_width_m": -0.01},
                                {"smooth_below_deg": 50.0, "hard_above_deg": 40.0},
                                {"bend_min_deg": 45.0, "bend_max_deg": 1.0}, {"width_ratio_min": 1.5}])
def test_round5_bad_member_params_are_an_error(kw):
    with pytest.raises(ValueError):
        sr.MemberParams(**kw).validate()


def test_round5_truthmap_assigns_faces_and_reports_drops():
    """Merged reference mesh -> per-object rows: every truth face lands in one object or a reported drop."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("smoothing_score", ROOT / "tools" / "research" / "smoothing_score.py")
    ss = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ss)
    a_v, a_f = extrude_profile([(0, 0), (1, 0), (1, 1), (0, 1)], 1.0, triangulate=True)
    b_v = [(x + 5.0, y, z) for x, y, z in a_v]
    stray = [(50.0, 0.0, 0.0), (51.0, 0.0, 0.0), (50.0, 1.0, 0.0)]
    tv = list(a_v) + list(b_v) + stray
    n = len(a_v)
    tf = [list(f) for f in a_f] + [[k + n for k in f] for f in a_f] + [[2 * n, 2 * n + 1, 2 * n + 2]]
    hard = [list(e) for e in sr.classify_angle(*sr.weld(a_v, a_f)[:2], 30.0)[0]]
    truth = {"verts": tv, "faces": tf, "hard": hard}
    objs = [{"name": "A", "verts": a_v, "faces": a_f}, {"name": "B", "verts": b_v, "faces": a_f},
            {"name": "C", "verts": [(90.0, 0, 0), (91.0, 0, 0), (90.0, 1, 0)], "faces": [(0, 1, 2)]}]
    rows, rep = ss.map_truth(truth, objs)
    assert [r["name"] for r in rows] == ["A", "B"]
    assert rep["assigned_faces"] == 2 * len(a_f) and rep["drops"] == {"no object holds all vertices": 1,
                                                                        "object without truth faces": 1}
    m = ss.prepare(rows[0])
    assert len(m["truth"]) == 12 and ss.prepare(rows[1])["truth"] == set()  # B carries no hard marks


@pytest.fixture
def staged_writer(native_writer, monkeypatch):
    import sys
    monkeypatch.setattr(sys.modules[__name__], "ROOT", native_writer)
