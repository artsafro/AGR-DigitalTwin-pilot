"""ucx_fit applies the welded-hull measurability contract before inside/volume figures (#2210).

Synthetic readbacks (the shared ``scene()`` fixture of test_methods_catalog): an open, non-convex,
degenerate or non-finite UCX hull yields a named ``not measured`` result with every rejected hull and
its reason; no inside share, distance or volume is published. Closed controls keep their numbers.
The catalogue renders the reason and serialises without NaN. Diagnostics only, never a delivery verdict.

Pattern: new-case: ucx_fit welded-hull contract sentinels and catalogue rendering (#2210).
"""
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def _load(name, path):
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cat = _load("methods_catalog_fixtures_2210", HERE / "test_methods_catalog.py")
mm, rmd, rv = cat.mm, cat.rmd, cat.rv
UCX = "UCX_SM_Test_Main_001"
SOLID_KEYS = ("model_to_ucx_p95_m", "share_over_m", "ucx_volume_m3", "model_envelope_m3", "ucx_outside_model_m3",
              "ucx_outside_share", "envelope_uncovered_m3", "envelope_uncovered_share")


def ucx_mesh(name, verts, tris):
    return cat.mesh(name, verts, tris, uv=False, materials=())


def with_ucx(rb, extra, meshes):
    """Replace the UCX meshes of a scene() by `meshes` in both readbacks."""
    rb["meshes"] = [m for m in rb["meshes"] if not m["name"].startswith("UCX_")] + meshes
    for m in list(extra["meshes"]):
        if m.startswith("UCX_"):
            del extra["meshes"][m]
    for m in meshes:
        extra["meshes"][m["name"]] = {"slots": [], "polygons_by_material_index": {"0": m["polygons"]},
                                      "vertices": m["face_geometry"]["vertices"], "tris": m["face_geometry"]["polygons"]}
    return rb, extra


CLOSED = cat.box((-0.01, -0.01, -0.01), (1.01, 1.01, 1.01))
OPEN_T = cat.BOX_T[:2] + cat.BOX_T[4:]  # bottom kept, top (4, 5, 6), (4, 6, 7) removed
FAR = cat.box((5, 0, 0), (6, 1, 1))


def dented():
    v = [list(p) for p in CLOSED]
    v.append([0.5, 0.5, 0.9])  # top pushed inwards: closed, non-convex
    t = [list(x) for x in cat.BOX_T if sorted(x) not in ([4, 5, 6], [4, 6, 7])]
    t += [[4, 5, 8], [5, 6, 8], [6, 7, 8], [7, 4, 8]]
    return v, t


def flat():
    v = [list(p) for p in cat.box((0, 0, 0), (0.001, 0.001, 0.0005))]  # 5e-10 m3 <= DEGENERATE_VOLUME_M3
    return v, [list(x) for x in cat.BOX_T]


def bad_index():
    return [list(p) for p in CLOSED], [list(x) for x in cat.BOX_T[:-1]] + [[3, 4, 99]]


def nan_hull():
    v = [list(p) for p in CLOSED]
    v[0][0] = math.nan
    return v, [list(x) for x in cat.BOX_T]


CASES = {
    "open": ([(UCX, CLOSED, OPEN_T)], {UCX: "open"}),
    "non_convex": ([(UCX, *dented())], {UCX: "non-convex"}),
    "degenerate": ([(UCX, *flat())], {UCX: "degenerate"}),
    "nan": ([(UCX, *nan_hull())], {UCX: "non-finite coordinates"}),
    "bad_index": ([(UCX, *bad_index())], {UCX: "invalid topology"}),
    "mixed": ([(UCX, CLOSED, cat.BOX_T), ("UCX_SM_Test_Main_002", FAR, OPEN_T)],
              {"UCX_SM_Test_Main_002": "open"}),
    "both": ([(UCX, CLOSED, OPEN_T), ("UCX_SM_Test_Main_002", *dented())],
             {UCX: "open", "UCX_SM_Test_Main_002": "non-convex"}),
}


def make(case):
    rb, extra = cat.scene()
    hulls, rejected = CASES[case]
    return (*with_ucx(rb, extra, [ucx_mesh(n, v, t) for n, v, t in hulls]), rejected)


@pytest.mark.parametrize("case", sorted(CASES))
def test_rejected_hulls_give_named_unmeasured_fit(case):
    rb, extra, rejected = make(case)
    fit = mm.ucx_fit(rb, extra)
    assert fit["reason"].startswith("not measured:")
    assert fit["rejected_hulls"] == rejected
    for name, why in rejected.items():
        assert f"{name}: {why}" in fit["reason"]
    assert fit["model_to_ucx_max_m"] is None
    assert all(k not in fit for k in SOLID_KEYS)  # no 100 % / 0 m / full volume sentinel
    json.dumps(fit, allow_nan=False)


def test_closed_control_unchanged():
    rb, extra = cat.scene()
    fit = mm.ucx_fit(rb, extra)
    assert fit["reason"] is None and "rejected_hulls" not in fit
    assert fit["model_to_ucx_max_m"] == 0 and fit["ucx_volume_m3"] > 0
    far_rb, far_extra = with_ucx(*cat.scene(), [ucx_mesh(UCX, FAR, cat.BOX_T)])
    far = mm.ucx_fit(far_rb, far_extra)
    assert far["reason"] is None and far["model_to_ucx_max_m"] > 3.9


def test_closed_split_vertices_are_welded_not_rejected():
    """FBX import splits vertices per face; the contract runs on the welded hull."""
    v = [list(CLOSED[i]) for tri in cat.BOX_T for i in tri]
    t = [[3 * k, 3 * k + 1, 3 * k + 2] for k in range(len(cat.BOX_T))]
    rb, extra = with_ucx(*cat.scene(), [ucx_mesh(UCX, v, t)])
    assert mm.ucx_fit(rb, extra)["reason"] is None


def test_runner_row_and_catalogue_render(tmp_path):
    rb, extra, rejected = make("mixed")
    code = rv.main(cat.cli_args(tmp_path, rb, extra))
    assert code == 0
    row = cat.last_row(tmp_path / "results.jsonl")
    fit = row["class_metrics"]["ucx_fit"]
    assert fit["rejected_hulls"] == rejected and fit["reason"].startswith("not measured:")
    table = rmd.render([row], "ucx-collisions")
    assert f"ucx_fit: {fit['reason']}" in table
    line = next(ln for ln in table.splitlines() if ln.startswith("| R1 |"))
    assert "| - / - |" in line  # max / p95 cells, not 0


def test_catalogue_without_fit_reason_adds_no_footnote():
    rb, extra = cat.scene()
    row = {"row": "R1", "benchmark": "synth", "variant": "v1", "class_metrics": {"ucx_fit": mm.ucx_fit(rb, extra)}}
    assert "ucx_fit:" not in rmd.render([row], "ucx-collisions")
