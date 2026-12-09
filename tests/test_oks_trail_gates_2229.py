"""OKS trail gates from the Sokolniki cold run (#2229): closure, per-project ID scheme, ZIP completeness, scorer.

new-case: tests/test_oks_trail_gates_2229.py - RED fixtures for tools/qa/oks_trail_gates.py and the cold-run scorer.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import re
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _mod(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


g = _mod("oks_trail_gates", "tools/qa/oks_trail_gates.py")
cos = _mod("cold_oks_score_2229", "docs/research/cold-oks-sokolniki-2001/cold_oks_score.py")

# ----------------------------------------------------------------------------- closure fixtures

XS, ZS = [0.0, 4.0, 6.0, 10.0], [0.0, 2.0, 4.0, 6.0]  # hole = cell (1, 1): x 4..6, z 2..4


def _wall(y=0.0, hole=True, label="WALL"):
    faces = []
    for i in range(3):
        for j in range(3):
            if hole and (i, j) == (1, 1):
                continue
            x0, x1, z0, z1 = XS[i], XS[i + 1], ZS[j], ZS[j + 1]
            faces.append({"label": label, "v": [[x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1]]})
    return faces


def _reveals(depth=0.3):
    x0, x1, z0, z1 = 4.0, 6.0, 2.0, 4.0
    return [{"label": "REVEAL", "v": v} for v in (
        [[x0, 0, z0], [x1, 0, z0], [x1, depth, z0], [x0, depth, z0]],
        [[x1, 0, z0], [x1, 0, z1], [x1, depth, z1], [x1, depth, z0]],
        [[x1, 0, z1], [x0, 0, z1], [x0, depth, z1], [x1, depth, z1]],
        [[x0, 0, z1], [x0, 0, z0], [x0, depth, z0], [x0, depth, z1]])]


def _pane(y):
    return {"label": "WINDOW", "v": [[4.0, y, 2.0], [6.0, y, 2.0], [6.0, y, 4.0], [4.0, y, 4.0]]}


def _fp(faces):
    return {"faces": faces}


def _delivery_cli(package, target, out, *args):
    return subprocess.run([sys.executable, str(ROOT / "tools/qa/oks_trail_gates.py"),
                           "delivery-facts", str(package), "--member", target,
                           "--out", str(out), *map(str, args)],
                          capture_output=True, text=True, timeout=120)


@pytest.mark.blender
def test_delivery_facts_reads_exact_native_member(tmp_path):
    from dt_ai.core.blender_runner import blender_executable, run_blender

    exe = blender_executable()
    if not Path(exe).is_file():
        pytest.skip(f"Blender not found: {exe}")
    closed, opened, tunnel = (tmp_path / f"{name}.fbx" for name in ("closed", "open", "tunnel"))
    source = tmp_path / "source.json"
    source.write_text(json.dumps([_wall() + _reveals() + [_pane(0.25)], _wall() + _reveals(), _closed_tunnel()]))
    script = tmp_path / "export_fixture.py"
    script.write_text('''import sys, json, bpy
from pathlib import Path
source, *outputs = sys.argv[sys.argv.index('--') + 1:]
for geometry, output in zip(json.loads(Path(source).read_text()), outputs, strict=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    vertices = list(dict.fromkeys(tuple(v) for f in geometry for v in f['v']))
    lookup = {v: i for i, v in enumerate(vertices)}
    mesh = bpy.data.meshes.new('Wall')
    mesh.from_pydata(vertices, [], [[lookup[tuple(v)] for v in f['v']] for f in geometry])
    obj = bpy.data.objects.new('Wall', mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.ops.export_scene.fbx(filepath=output, add_leaf_bones=False)
''', encoding="utf-8")
    run_blender(script, [source, closed, opened, tunnel], outputs=[closed, opened, tunnel], log_path=tmp_path / "fixture.log")
    package = tmp_path / "delivery.zip"
    with zipfile.ZipFile(package, "x") as zf:
        zf.write(closed, "0000_Object_01.fbx")  # clean decoy first
        zf.write(opened, "0000_Object_02.fbx")
        zf.write(tunnel, "0000_Object_03.fbx")
    for n, state, source_fbx in [(2, "no", opened), (1, "yes", closed), (3, "no", tunnel), (2, "no", opened)]:
        out = tmp_path / f"facts-{len(list(tmp_path.glob('facts-*.json')))}.json"
        result = _delivery_cli(package, f"0000_Object_{n:02}.fbx", out)
        assert result.returncode == 1, result.stderr  # No accepted ID scheme or atlas.
        report = json.loads(out.read_text(encoding="utf-8"))
        assert report["fbx_sha256"] == hashlib.sha256(source_fbx.read_bytes()).hexdigest()
        assert report["facts"]["readback_ok"]["answer"] == "yes"
        assert report["facts"]["openings_closed"]["answer"] == state
        fact = report["facts"]["openings_closed"]
        assert fact["through_holes"] == (n == 2)
        assert len(fact["unsupported_components"]) == (n == 3)


@pytest.mark.parametrize("names, target, error", [
    ([], "building.fbx", "missing exact ZIP member"),
    (["building.fbx"], "absent.fbx", "missing exact ZIP member"),
    (["building.fbx", "Building.FBX"], "building.fbx", "ambiguous ZIP member"),
    (["building.fbx", "building.fbx"], "building.fbx", "ambiguous ZIP member"),
    (["building_Ground.fbx"], "building_Ground.fbx", "expected an OKS FBX member"),
    (["building.txt"], "building.txt", "expected an OKS FBX member"),
    (["../building.fbx"], "../building.fbx", "non-flat"),
    (["building.fbx"], "building.fbx", "empty or unsupported binary FBX"),
])
def test_delivery_facts_rejects_invalid_target(tmp_path, names, target, error):
    from warnings import catch_warnings, simplefilter

    package, out = tmp_path / "delivery.zip", tmp_path / "facts.json"
    with catch_warnings(), zipfile.ZipFile(package, "x") as zf:
        simplefilter("ignore", UserWarning)  # deliberate duplicate archive entry
        for name in names:
            zf.writestr(name, b"")  # empty member is also invalid
    result = _delivery_cli(package, target, out)
    assert result.returncode == 2 and error in result.stderr and not out.exists(), result.stderr


def test_delivery_facts_protects_input(tmp_path):
    package = tmp_path / "delivery.zip"
    package.write_bytes(b"existing bytes")
    out = tmp_path / "facts.json"
    out.hardlink_to(package)
    result = _delivery_cli(package, "building.fbx", out)
    assert result.returncode == 2 and "exists or is an input" in result.stderr
    assert out.read_bytes() == package.read_bytes() == b"existing bytes"


def test_through_hole_fails_closure_and_is_listed():
    fp = _fp(_wall() + _reveals() + _wall(y=10.0, hole=False))  # back wall 10 m away: still see-through
    res = g.closure_gate(fp)
    assert res["status"] == "fail" and res["openings"] == 1 and len(res["through_holes"]) == 1
    hole = res["through_holes"][0]
    assert hole["centre"] == [5.0, 0.3, 3.0] and hole["width_m"] == 2.0 and hole["height_m"] == 2.0


def test_hole_without_reveals_fails_closure():
    assert g.closure_gate(_fp(_wall()))["status"] == "fail"


def test_pane_at_reveal_depth_closes_the_opening():
    res = g.closure_gate(_fp(_wall() + _reveals() + [_pane(0.25)]))
    assert res["status"] == "pass" and res["openings"] == 1 and res["closed"] == 1


def test_pane_beyond_max_depth_does_not_close():
    fp = _fp(_wall() + _reveals() + [_pane(1.5)])
    assert g.closure_gate(fp)["status"] == "fail"
    assert g.closure_gate(fp, max_depth=1.3)["status"] == "pass"  # pane at 1.2 m behind the reveal back


def test_exactly_at_max_depth_closes():
    # reveal back at y 0.3, pane at y 1.3: |t| = 1.0 = max_depth
    assert g.closure_gate(_fp(_wall() + _reveals() + [_pane(1.3)]), max_depth=1.0)["status"] == "pass"


def test_island_patch_is_not_an_opening():
    res = g.closure_gate(_fp([_pane(0.0)]))
    assert res["status"] == "pass" and res["openings"] == 0


def test_listed_opening_without_closure_fails():
    fp = _fp(_wall(hole=False))
    ok = g.closure_gate(fp, openings=[{"id": "W1", "centre": [5, 0, 3], "normal": [0, -1, 0]}])
    assert ok["status"] == "pass"
    bad = g.closure_gate(fp, openings=[{"id": "W2", "centre": [20, 0, 3], "normal": [0, -1, 0]}])
    assert bad["status"] == "fail" and bad["through_holes"][0]["id"] == "W2"


@pytest.mark.parametrize("fp, kwargs", [
    ({"faces": []}, {}),
    ({}, {}),
    ({"faces": [{"v": [[0, 0, 0], [1, 0, float("nan")], [1, 0, 1]]}]}, {}),
    ({"faces": [{"v": [[0, 0, 0], [1, 0, float("inf")], [1, 0, 1]]}]}, {}),
    ({"faces": [{"v": [[0, 0, 0], [1, 0, 0]]}]}, {}),
    ({"faces": _wall(hole=False) + [{"vertices": [[0, 0, 0], [1, 0, 0], [1, 0, 1]]}]}, {}),
    ({"faces": _wall()}, {"max_depth": float("nan")}),
    ({"faces": _wall()}, {"max_depth": 0.0}),
    ({"faces": _wall()}, {"openings": []}),
    ({"faces": _wall()}, {"openings": [{"centre": [0, 0], "normal": [0, 1, 0]}]}),
    ({"faces": _wall()}, {"openings": [{"centre": [0, 0, 0], "normal": [0, 0, 0]}]}),
])
def test_closure_fail_closed_inputs(fp, kwargs):
    with pytest.raises(g.GateInputError):
        g.closure_gate(fp, **kwargs)


def test_probe_generated_walls_every_unclosed_hole_listed():
    """Generated probe: N holes on a wall grid, a random subset closed; the gate lists exactly the others."""
    import random

    rnd = random.Random(2229)
    for trial in range(20):
        n = rnd.randint(1, 6)
        closed = {k for k in range(n) if rnd.random() < 0.5}
        faces = []
        for k in range(n):
            ox = 12.0 * k
            for f in _wall() + _reveals():
                faces.append({"label": f["label"], "v": [[x + ox, y, z] for x, y, z in f["v"]]})
            if k in closed:
                faces.append({"label": "WINDOW", "v": [[x + ox, y, z] for x, y, z in _pane(0.2)["v"]]})
        res = g.closure_gate(_fp(faces))
        open_x = sorted(round(h["centre"][0], 3) for h in res["through_holes"])
        assert open_x == [5.0 + 12.0 * k for k in range(n) if k not in closed], trial
        assert res["openings"] == n


# ----------------------------------------------------------------------------- review r1 (PR #2236): non-convex
# openings and a door notch merged into an open bottom loop must not pass silently

S_GRID = 0.25


def _grid_wall(holes, w=10.0, h=6.0, y=0.0):
    """Facade y=const of S_GRID quads; cells inside any hole rect (x0, x1, z0, z1) removed."""
    faces = []
    for i in range(int(w / S_GRID)):
        for k in range(int(h / S_GRID)):
            cx, cz = (i + 0.5) * S_GRID, (k + 0.5) * S_GRID
            if any(a < cx < b and c < cz < d for a, b, c, d in holes):
                continue
            x0, x1, z0, z1 = i * S_GRID, (i + 1) * S_GRID, k * S_GRID, (k + 1) * S_GRID
            faces.append({"label": "WALL", "v": [[x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1]]})
    return faces


def _back(y=10.0):
    return [{"label": "WALL", "v": [[0, y, 0], [0, y, 6], [10, y, 6], [10, y, 0]]}]


def _panes(holes, y=0.2):
    return [{"label": "WINDOW", "v": [[a, y, c], [b, y, c], [b, y, d], [a, y, d]]} for a, b, c, d in holes]


R2_HOLE = (2.0, 4.0, 2.0, 4.0)


def _r2_inset(panes):
    reveals = [{"label": f["label"], "v": [[x - 2, y, z] for x, y, z in f["v"]]}
               for f in _reveals(depth=0.2)]
    return _fp(_grid_wall([R2_HOLE]) + _back() + reveals + panes)


def _gap_points(result):
    assert result["status"] == "fail", result["status"]
    return [p for hole in result["through_holes"] for p in hole["see_through_at"]]


def test_narrow_pane_lists_both_side_gaps():
    points = _gap_points(g.closure_gate(_r2_inset(_panes([(2.5, 3.5, 2, 4)]))))
    assert any(2 < x < 2.5 and 2 < z < 4 for x, _, z in points)
    assert any(3.5 < x < 4 and 2 < z < 4 for x, _, z in points)


def test_short_pane_lists_top_strip():
    points = _gap_points(g.closure_gate(_r2_inset(_panes([(2, 4, 2, 3.9)]))))
    assert any(2 < x < 4 and 3.9 < z < 4 for x, _, z in points)


def test_full_inset_pane_passes():
    res = g.closure_gate(_r2_inset(_panes([R2_HOLE])))
    assert res["status"] == "pass" and not res["unclassified_loops"] and not res["through_holes"], res


def test_l_opening_with_partial_panes_fails():
    hole = [(2, 3, 1, 4), (3, 6, 3, 4)]
    panes = _panes([(2.25, 2.75, 1, 4), (3.6, 5.4, 3, 4)])
    points = _gap_points(g.closure_gate(_fp(_grid_wall(hole) + _back() + panes)))
    assert any(2.75 < x < 3 and 1 < z < 3 for x, _, z in points)
    assert any(5.4 < x < 6 and 3 < z < 4 for x, _, z in points)


def test_open_boundary_chain_is_reported():
    faces = _panes([(0, 1, 0, 1), (1, 2, 0, 1)], y=0)
    faces[1]["v"].reverse()  # exact shared edge, inconsistent winding on the two exterior chains
    res = g.closure_gate(_fp(faces))
    assert res["status"] == "fail"
    chains = res["unclassified_loops"]
    assert len(chains) == 2 and all(c["reason"] == "open boundary chain" for c in chains)
    assert all(len(c["vertices"]) == 4 and c["vertices"][0] != c["vertices"][-1] for c in chains)


@pytest.mark.parametrize("axis", [0, 2], ids=["vertical", "horizontal"])
@pytest.mark.parametrize("offset", [0.13, 0.37, 0.56, 1.19, 1.81])
def test_generated_partial_pane_gaps(axis, offset):
    lo, hi = 2 + offset, 2 + offset + 0.08
    panes = [(2, lo, 2, 4), (hi, 4, 2, 4)] if axis == 0 else [(2, 4, 2, lo), (2, 4, hi, 4)]
    points = _gap_points(g.closure_gate(_r2_inset(_panes(panes, y=0.23))))
    assert any(lo < p[axis] < hi for p in points)


def _open_bottom_box(holes):
    """Facade y=0 with HOLES + three walls and a roof, no base slab: the bottom edge is one open loop."""
    return _grid_wall(holes) + [{"label": "WALL", "v": v} for v in (
        [[10, 0, 0], [10, 10, 0], [10, 10, 6], [10, 0, 6]],
        [[10, 10, 0], [0, 10, 0], [0, 10, 6], [10, 10, 6]],
        [[0, 10, 0], [0, 0, 0], [0, 0, 6], [0, 10, 6]],
        [[0, 0, 6], [10, 0, 6], [10, 10, 6], [0, 10, 6]])]


NON_CONVEX = {
    "L balcony door+window": [(2, 2.75, 0.5, 3.0), (2.75, 6, 2.25, 3.0)],
    "L balcony v2": [(2, 3, 0.5, 3.0), (3, 8, 2.5, 3.0)],
    "U around a pier": [(2, 2.5, 1, 4), (2.5, 6, 3.5, 4), (6, 6.5, 1, 4)],
}


@pytest.mark.parametrize("name", sorted(NON_CONVEX))
def test_non_convex_through_hole_fails_and_is_listed(name):
    res = g.closure_gate(_fp(_grid_wall(NON_CONVEX[name]) + _back()))
    assert res["status"] == "fail" and len(res["through_holes"]) == 1, (name, res["status"], res["openings"])


@pytest.mark.parametrize("name", sorted(NON_CONVEX))
def test_non_convex_opening_closed_by_panes_passes(name):
    holes = NON_CONVEX[name]
    res = g.closure_gate(_fp(_grid_wall(holes) + _back() + _panes(holes)))
    assert res["status"] == "pass" and res["openings"] == 1 and res["closed"] == 1, res


@pytest.mark.parametrize("name", sorted(NON_CONVEX))
def test_non_convex_opening_partly_closed_fails(name):
    holes = NON_CONVEX[name]
    res = g.closure_gate(_fp(_grid_wall(holes) + _back() + _panes(holes[:1])))
    assert res["status"] == "fail" and len(res["through_holes"]) == 1, res


def test_corner_touching_windows_both_listed():
    holes = [(2, 3, 2, 3), (3, 4, 3, 4)]
    res = g.closure_gate(_fp(_grid_wall(holes) + _back()))
    assert res["status"] == "fail" and len(res["through_holes"]) == 2, res
    assert sorted(h["centre"][0] for h in res["through_holes"]) == [2.5, 3.5]
    one = g.closure_gate(_fp(_grid_wall(holes) + _back() + _panes(holes[:1])))
    assert one["status"] == "fail" and [h["centre"][0] for h in one["through_holes"]] == [3.5], one
    both = g.closure_gate(_fp(_grid_wall(holes) + _back() + _panes(holes)))
    assert both["status"] == "pass" and both["openings"] == 2, both


def test_door_notch_on_open_bottom_shell_fails_and_is_listed():
    res = g.closure_gate(_fp(_open_bottom_box([(4, 5, 0, 2.25)])))
    assert res["status"] == "fail", res
    listed = res["through_holes"] + res.get("unclassified_loops", [])
    assert any(3.9 < h["centre"][0] < 5.1 for h in listed), listed


def test_door_notch_closed_by_a_door_leaf_passes():
    door = [(4, 5, 0, 2.25)]
    res = g.closure_gate(_fp(_open_bottom_box(door) + _panes(door)))
    assert res["status"] == "pass" and res["openings"] == 1 and res["closed"] == 1, res


def test_window_on_open_bottom_shell_fails():
    res = g.closure_gate(_fp(_open_bottom_box([(4, 5, 1, 2.25)])))
    assert res["status"] == "fail" and len(res["through_holes"]) == 1, res


def test_t_junction_seams_are_not_openings():
    """Side walls and roof as single quads against a subdivided facade: collinear seams, no hole."""
    res = g.closure_gate(_fp(_open_bottom_box([])))
    assert res["status"] == "pass" and res["openings"] == 0 and not res["unclassified_loops"], res


def test_non_planar_unclassifiable_loop_fails_closed():
    """A twisted open loop that is neither a facade opening nor a planar horizontal edge is listed, fail."""
    fp = _fp([{"label": "WALL", "v": [[0, 0, 0], [4, 0, 0], [4, 0, 3]]},
              {"label": "WALL", "v": [[4, 0, 0], [4, 4, 1.5], [4, 0, 3]]},
              {"label": "WALL", "v": [[4, 4, 1.5], [0, 4, 3], [4, 0, 3]]}])
    res = g.closure_gate(fp)
    assert res["status"] == "fail" and res["unclassified_loops"], res


def test_probe_generated_non_convex_openings():
    """Generated probe: random staircase/L/U unions of 2-3 rects per opening; open ones listed, closed pass."""
    import random

    rnd = random.Random(22362)
    for trial in range(15):
        x0 = rnd.choice([1.0, 1.5, 2.0])
        rects, x = [], x0
        for _ in range(rnd.randint(2, 3)):
            w = rnd.choice([0.5, 0.75, 1.0])
            z0 = rnd.choice([0.5, 1.0, 1.5])
            rects.append((x, x + w, z0, z0 + rnd.choice([1.0, 1.5, 2.0])))
            x += w
        # adjacent rects must overlap in z to make one opening
        if any(min(a[3], b[3]) - max(a[2], b[2]) < S_GRID for a, b in zip(rects, rects[1:])):
            continue
        open_res = g.closure_gate(_fp(_grid_wall(rects) + _back()))
        assert open_res["status"] == "fail" and len(open_res["through_holes"]) == 1, (trial, rects)
        shut = g.closure_gate(_fp(_grid_wall(rects) + _back() + _panes(rects)))
        assert shut["status"] == "pass" and shut["openings"] == 1, (trial, rects, shut)


# ----------------------------------------------------------------------------- #2240 closure coverage

def _closed_tunnel(split=False):
    depth = 0.3
    xs, zs = [0, 2, 4, 10], [0, 2, 4, 6]
    front = _panes([(x0, x1, z0, z1) for i, (x0, x1) in enumerate(zip(xs, xs[1:]))
                    for j, (z0, z1) in enumerate(zip(zs, zs[1:])) if (i, j) != (1, 1)], y=0)
    back = [dict(f, v=[[x, depth, z] for x, _, z in reversed(f["v"])]) for f in front]
    outer = ([(0, z) for z in zs] + [(x, 6) for x in xs[1:]]
             + [(10, z) for z in zs[-2::-1]] + [(x, 0) for x in xs[-2:0:-1]])
    if split:
        outer = [(0, 0), (0, 6), (10, 6), (10, 0)]  # caps are long edges against gridded wall
    inner = [(2, 2), (4, 2), (4, 4), (2, 4)]
    caps = [{"label": "WALL", "v": [[ax, 0, az], [bx, 0, bz], [bx, depth, bz], [ax, depth, az]]}
            for ring in (outer, inner) for (ax, az), (bx, bz) in zip(ring, ring[1:] + ring[:1])]
    return front + back + caps


def _assert_tunnel_refusal(result):
    assert result["status"] == "fail"
    assert result["through_holes"] == result["unclassified_loops"] == []
    [body] = result["unsupported_components"]
    assert body["reason"] == "closed component: boundary-loop closure cannot assess tunnels"
    assert body["bounds"] == [[0, 0, 0], [10, 0.3, 6]]


def test_closed_tunnel_is_refused():
    _assert_tunnel_refusal(g.closure_gate(_fp(_closed_tunnel())))


def test_scorer_explains_closed_tunnel_refusal():
    check = cos.closure_check(_fp(_closed_tunnel()))
    assert check["status"] == "fail"
    assert check["value"]["through"] == 0 and check["value"]["unsupported"] == 1
    assert check["value"]["first_unsupported"][0]["bounds"] == [[0, 0, 0], [10, 0.3, 6]]


@pytest.mark.parametrize("split", [False, True])
@pytest.mark.parametrize("triangles", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_mixed_closed_tunnel_is_not_hidden(split, triangles, reverse):
    faces = _closed_tunnel(split)
    if triangles:
        faces = [dict(f, v=[f["v"][k] for k in idx]) for f in faces for idx in ((0, 1, 2), (0, 2, 3))]
    shell = _wall() + _reveals() + [_pane(0.25)]
    faces += [dict(f, v=[[x + 20, y, z] for x, y, z in f["v"]]) for f in shell]
    if reverse:
        faces.reverse()
    result = g.closure_gate(_fp(faces))
    _assert_tunnel_refusal(result)
    assert result["closed"] == 1


def _sloped(faces, nz, reverse=False):
    nz_complement = math.sqrt(1 - nz * nz)
    return [dict(f, v=[[x, y * nz_complement - z * nz, y * nz + z * nz_complement]
                       for x, y, z in (f["v"][::-1] if reverse else f["v"])]) for f in faces]


@pytest.mark.parametrize("nz", [0.3, 0.5, math.sin(math.pi / 4), math.sin(5 * math.pi / 12)])
@pytest.mark.parametrize("reverse", [False, True])
def test_sloped_hole_is_unclassified(nz, reverse):
    faces = _sloped(_grid_wall([(2, 4, 2, 4)]), nz, reverse)
    result = g.closure_gate(_fp(faces))
    assert result["status"] == "fail"
    [hole] = result["unclassified_loops"]
    assert hole["centre"] == pytest.approx([3, -3 * nz, 3 * math.sqrt(1 - nz * nz)], abs=0.0001)
    assert hole["area_m2"] == 4 and "sloped" in hole["reason"]


def test_sloped_wall_outline_is_not_an_opening():
    result = g.closure_gate(_fp(_sloped(_grid_wall([]), 0.5)))
    assert result["status"] == "pass" and result["unclassified_loops"] == []


def _open_tunnels(split=False):
    faces = _closed_tunnel(split)
    # Only exterior top/bottom caps have constant z at 0 or 6 and span the wall depth.
    return [faces[:i] + faces[i + 1:] for i, face in enumerate(faces)
            if len({y for _, y, _ in face["v"]}) == 2
            and {z for _, _, z in face["v"]} in ({0}, {6})]


def _assert_open_tunnel_component(result):
    assert result["status"] == "fail"
    [body] = result["unsupported_components"]
    assert "handle" in body["reason"]
    assert body["bounds"] == [[0, 0, 0], [10, 0.3, 6]]


@pytest.mark.parametrize("triangles", [False, True])
@pytest.mark.parametrize("split", [False, True])
def test_open_tunnel_is_not_hidden(split, triangles):
    variants = _open_tunnels(split)
    assert len(variants) == (2 if split else 6)
    shell = _wall() + _reveals() + [_pane(0.25)]
    for faces in variants:
        if triangles:
            faces = [dict(f, v=[f["v"][k] for k in idx]) for f in faces for idx in ((0, 1, 2), (0, 2, 3))]
        faces += [dict(f, v=[[x + 20, y, z] for x, y, z in f["v"]]) for f in shell]
        result = g.closure_gate(_fp(faces))
        _assert_open_tunnel_component(result)
        assert result["closed"] == 1
        assert result["through_holes"] == result["unclassified_loops"] == []


@pytest.mark.parametrize("reverse", [False, True])
def test_open_tunnel_and_sloped_aperture_are_both_reported(reverse):
    tunnel = _open_tunnels()[0]
    sloped = _sloped(_grid_wall([(2, 4, 2, 4)]), 0.5, reverse)
    faces = tunnel + [dict(f, v=[[x + 20, y, z] for x, y, z in f["v"]]) for f in sloped]
    result = g.closure_gate(_fp(faces[::-1] if reverse else faces))
    _assert_open_tunnel_component(result)
    [aperture] = result["unclassified_loops"]
    assert "sloped" in aperture["reason"] and aperture["centre"][0] == 23


def test_multiple_horizontal_rims_are_not_tunnels():
    result = g.closure_gate(_fp(_open_bottom_box([])[:-1]))
    assert result["status"] == "pass" and result["openings"] == 0
    assert result["unsupported_components"] == result["unclassified_loops"] == []


def test_scorer_explains_open_tunnel_refusal():
    verdict = cos.closure_check(_fp(_open_tunnels()[0]))
    assert verdict["status"] == "fail"
    assert verdict["value"]["through"] == 0 and verdict["value"]["unsupported"] == 1
    assert "handle" in verdict["value"]["first_unsupported"][0]["reason"]


def test_duplicate_face_cannot_hide_boundary():
    faces = _wall(hole=False)
    result = g.closure_gate(_fp(faces + [faces[4]]))
    assert result["status"] == "fail"
    [component] = result["unsupported_components"]
    assert "non-manifold" in component["reason"]


def _closure_cli(source, out):
    return subprocess.run([sys.executable, str(ROOT / "tools/qa/oks_trail_gates.py"),
                           "closure", str(source), "--out", str(out)], capture_output=True, text=True)


def test_closure_cli_repeats_negative_and_resets(tmp_path):
    source = tmp_path / "faces.json"
    tunnel = _open_tunnels()[0]
    for i, faces in enumerate([tunnel, _open_bottom_box([]), tunnel]):
        source.write_text(json.dumps(_fp(faces)), encoding="utf-8")
        out = tmp_path / f"result-{i}.json"
        run = _closure_cli(source, out)
        assert run.returncode == (0 if i == 1 else 1), run.stderr
        result = json.loads(out.read_text(encoding="utf-8"))
        if i == 1:
            assert result["status"] == "pass" and result["unsupported_components"] == []
        else:
            _assert_open_tunnel_component(result)
    first = tmp_path / "result-0.json"
    before = first.read_bytes()
    assert _closure_cli(source, first).returncode == 2
    assert first.read_bytes() == before == out.read_bytes()


def test_closure_cli_rejects_input_alias(tmp_path):
    source, out = tmp_path / "faces.json", tmp_path / "alias.json"
    before = json.dumps(_fp(_closed_tunnel())).encode()
    source.write_bytes(before)
    out.hardlink_to(source)
    run = _closure_cli(source, out)
    assert run.returncode == 2 and "exists or is an input" in run.stderr
    assert source.read_bytes() == out.read_bytes() == before


# ----------------------------------------------------------------------------- ID scheme fixtures


def _scheme(rows, accepted=True):
    s = {"project": "fixture", "ids": rows}
    if accepted:
        s["accepted"] = {"by": "Artem", "ref": "Gate 1 fixture"}
    return s


def _scheme_fp(labels_areas):
    faces, x = [], 0.0
    for label, area in labels_areas:
        side = math.sqrt(area)
        faces.append({"label": label, "v": [[x, 0, 0], [x + side, 0, 0], [x + side, 0, side], [x, 0, side]]})
        x += side + 1
    return {"faces": faces}


PROJECT_A = [{"id": 1, "finish": "brick", "kind": "finish"}, {"id": 2, "finish": "metal", "kind": "finish"},
             {"id": 3, "finish": "reveals", "kind": "reveal"}]


def test_merged_id_fixture_fails():
    fp = _scheme_fp([("M_brick", 100), ("M_metal_and_reveals", 30)])
    res = g.id_scheme_gate(_scheme(PROJECT_A), fp, {"M_brick": 1, "M_metal_and_reveals": [2, 3]}, 10)
    assert res["status"] == "fail" and res["first_failing"] == "scheme_ids_not_merged"
    merged = next(c for c in res["checks"] if c["check"] == "scheme_ids_not_merged")["value"]
    assert merged == [{"label": "M_metal_and_reveals", "ids": [2, 3], "area_m2": 30.0}]


def test_missing_id_fails():
    fp = _scheme_fp([("M_brick", 100), ("M_reveal", 5)])
    res = g.id_scheme_gate(_scheme(PROJECT_A), fp, {"M_brick": 1, "M_metal": 2, "M_reveal": 3}, 10)
    assert res["first_failing"] == "scheme_ids_present"
    assert next(c for c in res["checks"] if c["check"] == "scheme_ids_present")["value"] == [2]


@pytest.mark.parametrize("n_finish, n_window", [(2, 1), (9, 8), (4, 0), (14, 3)])
def test_per_project_schemes_of_any_size_pass(n_finish, n_window):
    """No template [D452]: any accepted scheme, whatever its ID count, passes when every ID has faces."""
    rows = [{"id": 100 + i, "finish": f"finish {i}", "kind": "finish"} for i in range(n_finish)]
    rows += [{"id": 500 + i, "finish": f"window {i}", "kind": "window", "window_type": f"OK-{i}"}
             for i in range(n_window)]
    rows.append({"id": 7, "finish": "reveals", "kind": "reveal"})
    fp = _scheme_fp([(f"L{r['id']}", 4.0) for r in rows])
    res = g.id_scheme_gate(_scheme(rows), fp, {f"L{r['id']}": r["id"] for r in rows}, 10)
    assert res["status"] == "pass", res


def test_reveal_area_per_opening_threshold():
    rows = PROJECT_A
    m = {"A": 1, "B": 2, "R": 3}
    at = g.id_scheme_gate(_scheme(rows), _scheme_fp([("A", 9), ("B", 9), ("R", 1.0)]), m, 10)
    assert at["status"] == "pass"  # exactly 0.1 m2 per opening
    low = g.id_scheme_gate(_scheme(rows), _scheme_fp([("A", 9), ("B", 9), ("R", 0.81)]), m, 10)
    assert low["first_failing"] == "reveal_area_per_opening"


def test_scheme_without_reveal_id_fails_reveal_check():
    rows = PROJECT_A[:2]
    res = g.id_scheme_gate(_scheme(rows), _scheme_fp([("A", 9), ("B", 9)]), {"A": 1, "B": 2}, 4)
    assert res["first_failing"] == "reveal_area_per_opening"


@pytest.mark.parametrize("scheme, id_map, n", [
    (_scheme(PROJECT_A, accepted=False), {"A": 1, "B": 2, "R": 3}, 1),  # proposed, not accepted
    (_scheme(PROJECT_A), {"A": 1, "B": 2}, 1),  # face label R unmapped
    (_scheme(PROJECT_A), {"A": 1, "B": 2, "R": 99}, 1),  # ID outside the scheme
    (_scheme(PROJECT_A), {}, 1),
    (_scheme(PROJECT_A), {"A": 1, "B": 2, "R": 3}, -1),
    (_scheme(PROJECT_A), {"A": 1, "B": 2, "R": 3}, float("nan")),
    (_scheme(PROJECT_A + [PROJECT_A[0]]), {"A": 1, "B": 2, "R": 3}, 1),  # duplicate ID
    (_scheme([]), {"A": 1}, 1),
])
def test_id_scheme_fail_closed_inputs(scheme, id_map, n):
    with pytest.raises(g.GateInputError):
        g.id_scheme_gate(scheme, _scheme_fp([("A", 9), ("B", 9), ("R", 2)]), id_map, n)


def test_unmapped_label_error_names_it():
    with pytest.raises(g.GateInputError, match="R"):
        g.id_scheme_gate(_scheme(PROJECT_A), _scheme_fp([("A", 9), ("B", 9), ("R", 2)]), {"A": 1, "B": 2}, 1)


# ----------------------------------------------------------------------------- ZIP fixtures (binary FBX)


def _prop(v):
    if isinstance(v, bytes):
        return b"R" + struct.pack("<I", len(v)) + v
    if isinstance(v, str):
        b = v.encode("utf-8")
        return b"S" + struct.pack("<I", len(b)) + b
    return b"L" + struct.pack("<q", v)


def _node(name, props=(), children=(), at=0):
    pb = b"".join(_prop(p) for p in props)
    head_len = 13 + len(name)
    body, cur = b"", at + head_len + len(pb)
    for ch in children:
        raw = ch(cur)
        body += raw
        cur += len(raw)
    if children:
        body += b"\x00" * 13
    end = at + head_len + len(pb) + len(body)
    return struct.pack("<III", end, len(props), len(pb)) + bytes([len(name)]) + name.encode() + pb + body


def N(name, props=(), children=()):
    return lambda at: _node(name, props, children, at)


def _fbx(files, embed=False):
    objs, conns = [N("Material", (101, "M_Main\x00\x01Material", ""))], []
    for k, f in enumerate(files):
        tid, vid = 200 + k, 300 + k
        objs.append(N("Texture", (tid, "tex\x00\x01Texture", ""), [N("RelativeFilename", (f,))]))
        objs.append(N("Video", (vid, "vid\x00\x01Video", "Clip"),
                      [N("RelativeFilename", (f,)), N("Content", (b"PNG" + f.encode() if embed else b"",))]))
        conns.append(N("C", ("OO", vid, tid)))
        conns.append(N("C", ("OP", tid, 101, "DiffuseColor" if k == 0 else "TransparencyFactor")))
    head = b"Kaydara FBX Binary  \x00\x1a\x00" + struct.pack("<I", 7400)
    out, at = head, len(head)
    for top in (N("Objects", (), objs), N("Connections", (), conns)):
        raw = top(at)
        out += raw
        at += len(raw)
    return out + b"\x00" * 13


MAPS = ["T_Main_d_1.png", "T_Main_o_1.png"]


def _zip(tmp_path, name, members):
    p = tmp_path / name
    with zipfile.ZipFile(p, "w") as z:
        for n, data in members.items():
            z.writestr(n, data)
    return p


def test_fbx_only_zip_fails_stage6(tmp_path):
    res = g.zip_gate(_zip(tmp_path, "fbx_only.zip", {"0000_X_01.fbx": _fbx(MAPS)}))
    assert res["status"] == "fail" and res["first_failing"] == "maps_referenced_present"
    assert next(c for c in res["checks"] if c["check"] == "maps_referenced_present")["value"] == sorted(MAPS)


def test_zip_with_maps_passes(tmp_path):
    members = {"0000_X_01.fbx": _fbx(MAPS), MAPS[0]: b"d", MAPS[1]: b"o"}
    assert g.zip_gate(_zip(tmp_path, "full.zip", members))["status"] == "pass"


def test_zip_missing_one_map_fails(tmp_path):
    members = {"0000_X_01.fbx": _fbx(MAPS), MAPS[0]: b"d"}
    res = g.zip_gate(_zip(tmp_path, "partial.zip", members))
    assert next(c for c in res["checks"] if c["check"] == "maps_referenced_present")["value"] == [MAPS[1]]


def test_embedded_maps_count_as_contained(tmp_path):
    assert g.zip_gate(_zip(tmp_path, "emb.zip", {"a.fbx": _fbx(MAPS, embed=True)}))["status"] == "pass"


@pytest.fixture
def delivery(tmp_path, monkeypatch):
    from dt_ai.core import blender_runner
    from dt_ai.ops import xview_gate

    # Real ZIP and existing gate logic; stub only the two costly DCC readback boundaries.
    member = "0000_Object_02.fbx"
    contents = {"0000_Object_01.fbx": _fbx(["decoy.png"], embed=True),
                member: _fbx(MAPS), MAPS[0]: b"d", MAPS[1]: b"o"}
    package = _zip(tmp_path, "delivery.zip", contents)
    records = {
        "atlas": {"passed": True, "maps": {role: {"file": name,
                  "sha256": hashlib.sha256(contents[name]).hexdigest()}
                  for role, name in zip(("d", "o"), MAPS)}},
        "scheme": {"accepted": {"by": "synthetic", "ref": "Gate 1"},
                   "ids": [{"id": 1, "finish": "wall"}]},
        "map": {"WALL": 1},
    }
    for key, value in records.items():
        (tmp_path / f"{key}.json").write_text(json.dumps(value), encoding="utf-8")
    inputs = [str(package), "--member", member]
    sidecars = [value for key in records for value in (f"--{key}", str(tmp_path / f"{key}.json"))]
    sidecars += ["--openings-count", "0"]
    expected_sha = hashlib.sha256(contents[member]).hexdigest()

    def read_faces(_script, args, **kw):
        assert hashlib.sha256(Path(args[1]).read_bytes()).hexdigest() == expected_sha
        return _fp(_wall(hole=False))

    xview = {"passed": True, "input": {"sha256": expected_sha}, "parts": [{"part": "Wall"}],
             "totals": {"vertex_pairs": 0, "face_pairs": 0, "bowtie_vertices": 0, "parts_without_faces": 0}}
    monkeypatch.setattr(blender_runner, "run_blender", read_faces)
    monkeypatch.setattr(xview_gate, "run", lambda *a, **kw: xview)
    return package, inputs, sidecars, xview


@pytest.mark.parametrize("damaged, key, answer", [
    ("missing", "accepted_id_scheme_present", "unknown"),
    ("fail", "atlas_passed", "no"),
    ("nonfinite", "atlas_maps_in_zip", "unknown"),
    ("unmapped", "id_scheme_matches", "unknown"),
    ("stale", "xview_clean", "unknown"),
    ("partial", "xview_clean", "unknown"),
    ("contradictory", "xview_clean", "unknown"),
    ("false", "xview_clean", "no"),
])
def test_delivery_facts_does_not_promote_unmeasured(delivery, tmp_path, damaged, key, answer):
    _, inputs, sidecars, xv = delivery
    atlas = tmp_path / "atlas.json"
    mapping = tmp_path / "map.json"
    original = atlas.read_text(encoding="utf-8")
    if damaged == "missing":
        args = []
    else:
        args = sidecars
        if damaged == "fail":
            atlas.write_text(original.replace("true", "false"), encoding="utf-8")
        elif damaged == "nonfinite":
            atlas.write_text(original.replace("true", "NaN"), encoding="utf-8")
        elif damaged == "unmapped":
            mapping.write_text('{"OTHER": 1}', encoding="utf-8")
        elif damaged == "stale":
            xv["input"] = {"sha256": "0" * 64}
        elif damaged == "partial":
            xv.pop("parts")
        elif damaged in ("false", "contradictory"):
            xv["passed"] = damaged == "contradictory"
            xv["totals"]["face_pairs"] = 1
    out = tmp_path / "facts.json"
    assert g.main(["delivery-facts", *inputs, *args, "--out", str(out)]) == 1
    facts = json.loads(out.read_text(encoding="utf-8"))["facts"]
    assert facts[key]["answer"] == answer
    assert facts["openings_closed"]["answer"] == "yes"
    if damaged == "unmapped":
        assert "WALL" in facts[key]["reason"]


@pytest.mark.parametrize("bad", ['[]', '[{"centre":[0,0,0],"normal":[NaN,0,0]}]',
                                 '[{"centre":[0,0,0],"normal":[1e999,0,0]}]'])
def test_delivery_facts_bad_schedule_does_not_hide_an_open_hole(delivery, tmp_path, monkeypatch, bad):
    from dt_ai.core import blender_runner

    _, inputs, sidecars, _ = delivery
    schedule = tmp_path / "openings.json"
    schedule.write_text(bad, encoding="utf-8")
    for i, (hole, expected) in enumerate([(True, "no"), (False, "unknown")]):
        monkeypatch.setattr(blender_runner, "run_blender", lambda *a, **kw: _fp(_wall(hole=hole)))
        out = tmp_path / f"facts-{i}.json"
        assert g.main(["delivery-facts", *inputs, *sidecars, "--openings", str(schedule), "--out", str(out)]) == 1
        result = json.loads(out.read_bytes())["facts"]["openings_closed"]
        assert result["answer"] == expected and result["listed_openings_error"]


def test_delivery_facts_with_complete_checks_and_replay(delivery, tmp_path):
    _, inputs, sidecars, _ = delivery
    for i in range(2):
        out = tmp_path / f"facts-{i}.json"
        assert g.main(["delivery-facts", *inputs, *sidecars, "--out", str(out)]) == 0
        assert all(fact["answer"] == "yes" for fact in json.loads(out.read_bytes())["facts"].values())
    assert (tmp_path / "facts-0.json").read_bytes() == (tmp_path / "facts-1.json").read_bytes()


@pytest.mark.parametrize("mutated", ["package", "atlas", "race"])
def test_delivery_facts_refuses_changed_input(delivery, tmp_path, monkeypatch, mutated):
    from dt_ai.core import blender_runner

    package, inputs, sidecars, _ = delivery
    out = tmp_path / "facts.json"
    target = tmp_path / "atlas.json" if mutated == "atlas" else package
    before = target.read_bytes()
    read_faces = blender_runner.run_blender

    def change(*args, **kwargs):
        result = read_faces(*args, **kwargs)
        if mutated == "race":
            out.hardlink_to(target)
        else:
            with target.open("ab") as stream:
                stream.write(b"\n")
        return result

    monkeypatch.setattr(blender_runner, "run_blender", change)
    assert g.main(["delivery-facts", *inputs, *sidecars, "--out", str(out)]) == 2
    if mutated == "race":
        assert out.read_bytes() == target.read_bytes() == before
    else:
        assert not out.exists() and target.read_bytes() == before + b"\n"


def test_zip_without_any_map_fails(tmp_path):
    res = g.zip_gate(_zip(tmp_path, "nomaps.zip", {"a.fbx": _fbx([])}))
    assert res["first_failing"] == "maps_exist"


def test_zip_atlas_not_passed_or_different_fails(tmp_path):
    members = {"a.fbx": _fbx(MAPS), MAPS[0]: b"d", MAPS[1]: b"o"}
    z = _zip(tmp_path, "full.zip", members)
    sha = {m: hashlib.sha256(members[m]).hexdigest() for m in MAPS}
    atlas = {"passed": True, "maps": {"d": {"file": MAPS[0], "sha256": sha[MAPS[0]]},
                                      "o": {"file": MAPS[1], "sha256": sha[MAPS[1]]}}}
    assert g.zip_gate(z, atlas)["status"] == "pass"
    assert g.zip_gate(z, dict(atlas, passed=False, status="incomplete"))["first_failing"] == "atlas_passed"
    other = dict(atlas, maps={"d": {"file": MAPS[0], "sha256": "0" * 64}})
    assert g.zip_gate(z, other)["first_failing"] == "atlas_maps_in_zip"


def test_zip_fail_closed_inputs(tmp_path):
    with pytest.raises(g.GateInputError):
        g.zip_gate(_zip(tmp_path, "nofbx.zip", {"a.png": b"x"}))
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    with pytest.raises(g.GateInputError):
        g.zip_gate(bad)
    with pytest.raises(g.GateInputError):
        g.zip_gate(_zip(tmp_path, "trunc.zip", {"a.fbx": _fbx(MAPS)[:40]}))


def test_cli_fresh_process_refuses_alias_and_writes_nothing(tmp_path):
    z = _zip(tmp_path, "fbx_only.zip", {"a.fbx": _fbx(MAPS)})
    cli = [sys.executable, str(ROOT / "tools/qa/oks_trail_gates.py")]
    before = z.read_bytes()
    r = subprocess.run(cli + ["zip", str(z), "--out", str(z)], capture_output=True, text=True)
    assert r.returncode == 2 and z.read_bytes() == before
    out = tmp_path / "zip.json"
    r = subprocess.run(cli + ["zip", str(z), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 1 and json.loads(out.read_text(encoding="utf-8"))["status"] == "fail"
    faces = tmp_path / "faces.json"
    faces.write_text(json.dumps({"faces": []}), encoding="utf-8")
    out2 = tmp_path / "closure.json"
    r = subprocess.run(cli + ["closure", str(faces), "--out", str(out2)], capture_output=True, text=True)
    assert r.returncode == 2 and not out2.exists()


def test_closure_cli_does_not_overwrite_late_output_alias(tmp_path, monkeypatch):
    faces, out = tmp_path / "faces.json", tmp_path / "report.json"
    decoy = out.with_suffix(".partial")
    before = json.dumps(_fp(_wall())).encode("utf-8")
    faces.write_bytes(before)
    decoy.write_bytes(b"another writer's temporary file")
    check = g.closure_gate

    def check_while_destination_changes(*args):
        result = check(*args)
        out.hardlink_to(faces)
        return result

    monkeypatch.setattr(g, "closure_gate", check_while_destination_changes)
    rc = g.main(["closure", str(faces), "--out", str(out)])
    assert faces.read_bytes() == out.read_bytes() == before
    assert decoy.read_bytes() == b"another writer's temporary file"
    assert rc == 2


def test_faces_mode_refuses_input_alias_before_import(tmp_path):
    faces = tmp_path / "source.fbx"
    faces.write_bytes(b"do not open or change this input")
    cli = [sys.executable, str(ROOT / "tools/qa/oks_trail_gates.py")]
    result = subprocess.run(cli + ["faces", str(faces), str(faces)], capture_output=True, text=True)
    assert result.returncode == 2 and "exists or is an input" in result.stderr
    assert faces.read_bytes() == b"do not open or change this input"


# ----------------------------------------------------------------------------- scorer wiring


def _keyed(tmp_path, stages, frame="site"):
    key = tmp_path / "key"
    key.mkdir()
    (key / "k.fbx").write_bytes(b"key")
    digest = hashlib.sha256(b"key").hexdigest()
    (key / "SHA256SUMS.txt").write_text(f"{digest}  k.fbx\n", encoding="utf-8")
    xv = tmp_path / "xv.json"
    xv.write_text(json.dumps({"totals": {"overlapping_faces": 0, "overlapping_vertices": 0}}), encoding="utf-8")
    ks = {"score_stops": False, "stages": {}}
    if frame is not None:
        ks["frame"] = frame
    for sid, fp in stages.items():
        p = tmp_path / f"key_{sid}.json"
        p.write_text(json.dumps(dict(fp, source_sha256=digest)), encoding="utf-8")
        ks["stages"][sid] = {"fingerprint": str(p), "key_file": "k.fbx", "xview": str(xv)}
    return key, ks, xv


def _cstage(tmp_path, name, fp, xv, **extra):
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps(fp), encoding="utf-8")
    return dict({"fingerprint": str(p), "xview": str(xv)}, **extra)


def _row(res, sid):
    return next(r for r in res["stages"] if r["id"] == sid)


def _checks(row):
    return {c["check"]: c for c in row["checks"]}


def test_scorer_3i_fails_closure_on_through_hole(tmp_path):
    closed = _fp(_wall() + _reveals() + [_pane(0.25)])
    key, ks, xv = _keyed(tmp_path, {"3i": closed})
    ok = cos.score(key, ks, {"stages": {"3i": _cstage(tmp_path, "ok", closed, xv)}})
    assert _checks(_row(ok, "3i"))["closure"]["status"] == "pass"
    holed = _fp(_wall() + _reveals())
    res = cos.score(key, ks, {"stages": {"3i": _cstage(tmp_path, "hole", holed, xv)}})
    assert _checks(_row(res, "3i"))["closure"]["status"] == "fail"


def test_scorer_stage5_without_accepted_scheme_fails(tmp_path):
    closed = _fp(_wall() + _reveals() + [_pane(0.25)])
    key, ks, xv = _keyed(tmp_path, {"5": closed})
    res = cos.score(key, ks, {"stages": {"5": _cstage(tmp_path, "c5", closed, xv)}})
    assert _checks(_row(res, "5"))["id_scheme"]["status"] == "fail"


def test_scorer_stage5_merged_scheme_fails(tmp_path):
    closed = _fp(_wall() + _reveals() + [_pane(0.25)])
    key, ks, xv = _keyed(tmp_path, {"5": closed})
    scheme = tmp_path / "scheme.json"
    scheme.write_text(json.dumps(_scheme([{"id": 1, "finish": "wall", "kind": "finish"},
                                          {"id": 2, "finish": "reveal", "kind": "reveal"},
                                          {"id": 3, "finish": "window", "kind": "window"}])), encoding="utf-8")
    good, merged = tmp_path / "good.json", tmp_path / "merged.json"
    good.write_text(json.dumps({"WALL": 1, "REVEAL": 2, "WINDOW": 3}), encoding="utf-8")
    merged.write_text(json.dumps({"WALL": [1, 2], "REVEAL": [1, 2], "WINDOW": 3}), encoding="utf-8")
    for m, want in ((good, "pass"), (merged, "fail")):
        st = _cstage(tmp_path, f"c5{want}", closed, xv, id_scheme=str(scheme), id_map=str(m))
        res = cos.score(key, ks, {"stages": {"5": st}})
        assert _checks(_row(res, "5"))["id_scheme"]["status"] == want, _checks(_row(res, "5"))["id_scheme"]


def test_scorer_stage6_fbx_only_zip_fails(tmp_path):
    key, ks, _xv = _keyed(tmp_path, {})
    v = tmp_path / "v.json"
    v.write_text(json.dumps({"stages": [{"id": "V001", "status": "pass"}]}), encoding="utf-8")
    ks["stages"]["6"] = {"validate": str(v)}
    run = tmp_path / "run"
    run.mkdir()
    _zip(run, "pkg.zip", {"a.fbx": _fbx(MAPS)})
    _zip(run, "full.zip", {"a.fbx": _fbx(MAPS), MAPS[0]: b"d", MAPS[1]: b"o"})
    for name, want in (("pkg.zip", "fail"), ("full.zip", "pass")):
        res = cos.score(key, ks, {"stages": {"6": {"zip": name, "validate": str(v)}}}, run_dir=run)
        assert _checks(_row(res, "6"))["zip_complete"]["status"] == want
    res = cos.score(key, ks, {"stages": {"6": {"validate": str(v)}}}, run_dir=run)
    assert _checks(_row(res, "6"))["zip_complete"]["status"] == "fail"  # no ZIP named: not a pass


def test_scorer_stage3_counts_cut_holes_without_opening_faces(tmp_path):
    """A body that cuts holes but has no opening faces is measured geometrically, not recall 0 by construction."""
    key_fp = _fp(_wall() + [_pane(0.0)])  # key: labelled window in the hole
    key, ks, xv = _keyed(tmp_path, {"3": key_fp})
    cand = _fp(_wall())  # builder: the same hole, no window face
    res = cos.score(key, ks, {"stages": {"3": _cstage(tmp_path, "c3", cand, xv)}})
    op = _checks(_row(res, "3"))["openings"]
    assert op["value"]["cand"] == 1 and op["value"]["recall"] == 1.0, op


@pytest.mark.parametrize("frame", [None, "centred"])
def test_scorer_requires_site_frame(tmp_path, frame):
    fp = _fp(_wall(hole=False))
    key, ks, xv = _keyed(tmp_path, {"3": fp}, frame=frame)
    res = cos.score(key, ks, {"stages": {"3": _cstage(tmp_path, "c3", fp, xv)}})
    assert _checks(_row(res, "3"))["frame"]["status"] == "fail"


# ----------------------------------------------------------------------------- route / docs


ROUTE = (ROOT / "routes/npm-oks.md").read_text(encoding="utf-8")


def _route_stop_rows():
    return re.findall(r"^\| `(S[0-9]i?-[a-z]+)` \| ([0-9i]+) \| `STOP-NN-([a-z-]+)\.md` \|", ROUTE, re.MULTILINE)


def test_route_lists_every_protocol_stop_with_its_exact_slug():
    rows = _route_stop_rows()
    protocol = {s.split(":")[0]: sid for sid, stops in cos.STOPS.items() for s in stops}
    assert {r[0] for r in rows} == set(protocol), rows
    for stop_id, stage, slug in rows:
        assert protocol[stop_id] == stage
        assert cos.STOP_TOPIC_IDS[slug] == stop_id
        assert cos._stop_entries([f"STOP-07-{slug}.md"]) == ({stop_id}, [])


def test_route_carries_the_new_gates_and_decisions():
    for needle in ("[D452]", "[D453]", "3c. Closure gate", "oks_trail_gates.py closure", "oks_trail_gates.py zip",
                   "oks_trail_gates.py id-scheme", "PR #2223"):
        assert needle in ROUTE, needle


def test_no_fixed_material_id_template():
    """[D452]: the route and the gate carry no fixed ID list; the scheme is per project."""
    gate_src = (ROOT / "tools/qa/oks_trail_gates.py").read_text(encoding="utf-8")
    for text in (ROUTE, gate_src):
        assert not re.search(r"\b(?:ID|IDs)\s*(?:1\s*[-–]\s*15|21\s*[-–]\s*28|12)\b", text)
        assert "21–28" not in text and "1–15" not in text
