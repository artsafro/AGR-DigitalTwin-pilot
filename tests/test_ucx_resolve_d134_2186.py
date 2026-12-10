"""#2186: `agr ucx --resolve` reports D134 as unmeasured when a hull set holds an unsupported (open / non-convex) piece.

Pattern: n/a | new-case: real headless-Blender regression for tools/blender/ucx_resolve.py on generated .blend
fixtures (unit cubes and one small model triangle; synthetic data, no production case inferred).

Fixture recipe: a UCX cube spanning +-1 m (`UCX_Box_01`, optionally without its top face) and a model triangle
`Box` (0.2 m wide) centred over it at z=2.25 m or at z=0; the mixed case adds a closed `UCX_Box_02` cube at x=10 m
with a second model triangle inside it; the clipped control overlaps two closed cubes so the resolve cuts one.
"""
import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
from test_ucx_resolve_1540 import box, core, row

from dt_ai.core import blender_runner as br
from dt_ai.geometry import ucx_build as ub
from tools.blender import ucx_resolve as driver
from twinqa.scene import find_blender

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tools" / "blender" / "ucx_resolve.py"
needs_blender = pytest.mark.skipif(find_blender() is None, reason="Blender not on this PC")

GEN = r'''
import json, sys
import bpy
spec = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())
QUADS = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]  # index 1 = top
for path, objs in spec.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for o in objs:
        if o["kind"] == "box":
            (x0, y0, z0), (x1, y1, z1) = o["lo"], o["hi"]
            v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                 (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
            f = [q for i, q in enumerate(QUADS) if not (o.get("open_top") and i == 1)]
        else:
            cx, cy, cz = o["at"]
            v = [(cx - 0.1, cy - 0.1, cz), (cx + 0.1, cy - 0.1, cz), (cx, cy + 0.1, cz)]
            f = [(0, 1, 2)]
        me = bpy.data.meshes.new(o["name"])
        me.from_pydata(v, [], f)
        me.update()
        bpy.context.scene.collection.objects.link(bpy.data.objects.new(o["name"], me))
    bpy.ops.wm.save_as_mainfile(filepath=path)
'''


def _box(name, lo, hi, open_top=False):
    return {"kind": "box", "name": name, "lo": lo, "hi": hi, "open_top": open_top}


def _tri(name, at):
    return {"kind": "tri", "name": name, "at": at}


CUBE = ([-1, -1, -1], [1, 1, 1])
CASES = {
    "open_far": [_box("UCX_Box_01", *CUBE, open_top=True), _tri("Box", [0, 0, 2.25])],
    "closed_far": [_box("UCX_Box_01", *CUBE), _tri("Box", [0, 0, 2.25])],
    "closed_inside": [_box("UCX_Box_01", *CUBE), _tri("Box", [0, 0, 0])],
    "mixed": [_box("UCX_Box_01", *CUBE, open_top=True), _box("UCX_Box_02", [9, -1, -1], [11, 1, 1]),
              _tri("Box", [0, 0, 2.25]), _tri("Box_far", [10, 0, 0])],
    "mixed_inside": [_box("UCX_Box_01", *CUBE, open_top=True), _box("UCX_Box_02", [9, -1, -1], [11, 1, 1]),
                     _tri("Box", [10, 0, 0])],
    "clipped": [_box("UCX_Box_01", *CUBE), _box("UCX_Box_02", [0.5, -1, -1], [2.5, 1, 1]), _tri("Box", [0, 0, 0])],
}


@pytest.fixture(scope="module")
def runs(tmp_path_factory, admitted_writer_native):
    import os

    copy, binding = admitted_writer_native
    driver = copy(DRIVER.relative_to(ROOT))

    d = tmp_path_factory.mktemp("d134_2186")
    spec = {str(d / f"{k}.blend"): v for k, v in CASES.items()}
    (d / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    (d / "gen.py").write_text(GEN, encoding="utf-8")
    subprocess.run(br.blender_command(d / "gen.py", [d / "spec.json"]), check=True, capture_output=True, timeout=300)
    out = {}
    for k in CASES:
        fbx = d / f"{k}_out.fbx"
        p = subprocess.run(br.blender_command(driver, [d / f"{k}.blend", fbx]), capture_output=True, text=True,
                           timeout=300, env={**os.environ, **binding})
        assert (d / f"{k}_out.fbx.ucx_resolve.json").is_file(), p.stdout + p.stderr
        rep = json.loads((d / f"{k}_out.fbx.ucx_resolve.json").read_text(encoding="utf-8"))
        out[k] = (p.returncode, rep, fbx.is_file())
    return out


def _unmeasured(rep, side):
    return {u["item"]: u["reason"] for u in rep["D134_unmeasured"][side]}


@needs_blender
def test_open_far_cube_is_unmeasured_not_zero(runs):
    code, rep, kept = runs["open_far"]
    assert code == 3 and kept  # same exit and kept diagnostic FBX as before #2186
    assert rep["not_convex"] == 1 and "UCX_Box_01" in rep["findings"]
    for side in ("before", "after"):
        assert "open edges=4" in _unmeasured(rep, side)["UCX_Box_01"]
    assert rep["model_to_ucx_max_m"] is None and rep["model_to_ucx_before_max_m"] is None
    assert rep["within_D134"] is None and rep["D134_not_worse"] is None


@needs_blender
def test_closed_far_cube_measures_over_limit(runs):
    code, rep, kept = runs["closed_far"]
    assert code == 3 and kept
    assert rep["model_to_ucx_max_m"] == rep["model_to_ucx_before_max_m"] == 1.25
    assert rep["within_D134"] is False and rep["D134_not_worse"] is True
    assert rep["D134_unmeasured"] == {"before": [], "after": []}


@needs_blender
def test_closed_inside_cube_passes(runs):
    code, rep, kept = runs["closed_inside"]
    assert code == 0 and kept
    assert rep["model_to_ucx_max_m"] == 0.0 and rep["within_D134"] is True and rep["D134_not_worse"] is True
    assert rep["D134_unmeasured"] == {"before": [], "after": []}


@needs_blender
@pytest.mark.parametrize("case", ["mixed", "mixed_inside"])
def test_mixed_set_names_only_the_invalid_piece_and_measures_nothing(runs, case):
    code, rep, kept = runs[case]
    assert code == 3 and kept
    for side in ("before", "after"):
        assert set(_unmeasured(rep, side)) == {"UCX_Box_01"}  # the closed UCX_Box_02 is not a partial whole-set
    assert rep["model_to_ucx_max_m"] is None and rep["within_D134"] is None and rep["D134_not_worse"] is None


@needs_blender
def test_valid_clipped_hull_keeps_finite_coverage_and_status(runs):
    code, rep, kept = runs["clipped"]
    assert code == 0 and kept and rep["pairs_resolved"] == 1 and rep["pieces_changed"] == 1
    assert rep["model_to_ucx_max_m"] == 0.0 and rep["within_D134"] is True and rep["D134_not_worse"] is True
    assert rep["D134_unmeasured"] == {"before": [], "after": []}


# ---- the D134 report helper without Blender: generated and fail-closed probes ----------------------------------
TOP = ([1, 5, 7], [1, 7, 3])  # the z1 face of test_ucx_resolve_1540.box


def _open(b):
    return b[0], [t for t in b[1] if t not in TOP]


@pytest.mark.parametrize("seed", range(60))
def test_probe_any_unsupported_piece_means_no_whole_set_number(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(1, 6))
    rows, bad = [], set()
    for i in range(n):
        x = 3.0 * i
        b = box(x, x + 1, 0, 1, 0, float(rng.uniform(0.5, 2)))
        kind = rng.choice(["closed", "closed", "open", "empty", "nan"])
        if kind == "open":
            b = _open(b)
        elif kind == "empty":
            b = (b[0], [])
        elif kind == "nan":
            b = ([[float("nan"), 0, 0]] + b[0][1:], b[1])
        rows.append(row(i, f"UCX_Box_{i + 1:02d}", b))
        if kind != "closed":
            bad.add(rows[-1]["name"])
    pts = rng.uniform(-1, 3 * n, size=(40, 3))
    rep = driver.d134_report(pts, rows, rows, 1.0, ub, core)
    for side in ("before", "after"):
        assert {u["item"] for u in rep["D134_unmeasured"][side]} == bad and all(
            u["reason"] for u in rep["D134_unmeasured"][side])
    if bad:
        assert rep["model_to_ucx_max_m"] is rep["within_D134"] is rep["D134_not_worse"] is None
        assert rep["model_to_ucx_before_max_m"] is None
    else:
        d = float(ub.hull_deviation(pts, [(r["verts"], r["tris"]) for r in rows]).max())
        assert rep["model_to_ucx_max_m"] == round(d, 4) and rep["within_D134"] is (d <= 1.0)
        assert rep["D134_not_worse"] is True


def test_after_only_unsupported_keeps_before_number_but_no_verdict():
    good = [row(0, "UCX_Box_01", box(-1, 1, -1, 1, -1, 1))]
    bad = [row(0, "UCX_Box_01", _open(box(-1, 1, -1, 1, -1, 1)))]
    rep = driver.d134_report(np.array([[0.0, 0.0, 2.25]]), good, bad, 1.0, ub, core)
    assert rep["model_to_ucx_before_max_m"] == 1.25 and rep["D134_unmeasured"]["before"] == []
    assert rep["model_to_ucx_max_m"] is rep["within_D134"] is rep["D134_not_worse"] is None
    assert [u["item"] for u in rep["D134_unmeasured"]["after"]] == ["UCX_Box_01"]


@pytest.mark.parametrize("z,within", [(2.0, True), (2.0001, False)])
def test_exactly_at_limit_is_within_and_just_over_is_not(z, within):
    rows = [row(0, "UCX_Box_01", box(-1, 1, -1, 1, -1, 1))]
    rep = driver.d134_report(np.array([[0.0, 0.0, z]]), rows, rows, 1.0, ub, core)
    assert rep["within_D134"] is within and rep["D134_unmeasured"] == {"before": [], "after": []}
