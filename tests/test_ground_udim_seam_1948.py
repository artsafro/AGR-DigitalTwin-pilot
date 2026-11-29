"""#1948: the Ground build report exposes where the two existing UDIM classifiers, or the OBJ write, disagree.

``stages.textures`` classifies the final in-memory mesh with ``ground_cake.uv_tile_report`` (closed-tile
containment); ``readback.tiles`` classifies the written OBJ with ``udimtile_core.face_tile(strict=True)`` (centroid
+ FACE_TOL). ``udim_seam_comparison`` runs BOTH existing classifiers on BOTH bases of the same surface and keeps
classifier disagreement apart from serialization change. It is a diagnostic: no verdict, no geometry failure.

All UV/OBJ data here is SYNTHETIC (hand-written triangles and the generated site of test_ground_site_1406).
"""
from __future__ import annotations

import ast
import importlib.util
import json
import math
import random
from pathlib import Path

import numpy as np
import pytest

from dt_ai.geometry import ground_cake as gc
from dt_ai.geometry import ground_site as gs
from tests.test_ground_site_1406 import SITE, build, make_spec

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "SM_SYN_Ground"
NEAR = [(0.9999995, 0.2), (1.2, 0.2), (1.2, 0.4)]     # issue #1948, exact corners
BORDER = [(1.0, 0.2), (1.2, 0.2), (1.2, 0.4)]         # exact-border control
CROSS = [(0.8, 0.2), (1.2, 0.2), (1.2, 0.4)]          # genuine crossing
ROUNDED = [(0.99999996, 0.2), (1.2, 0.2), (1.2, 0.4)]  # %.7f writes 1.0000000: serialization case


def _fbx_face_tile():
    """``_ground_face_tile`` of tools/blender/ground_json_to_fbx.py, read-only (the module needs bpy at import)."""
    tree = ast.parse((ROOT / "tools/blender/ground_json_to_fbx.py").read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_ground_face_tile")
    ns = {"math": math, "_udimtile": gc._udimtile}
    exec(compile(ast.Module([fn], []), "ground_json_to_fbx._ground_face_tile", "exec"), ns)
    return ns["_ground_face_tile"]


def _label(f, uv):
    try:
        return f(uv)
    except gc._udimtile.UdimCrossTileError:
        return "crossing"


def _mesh(faces_uv, slots):
    n = len(faces_uv)
    verts = np.array([[float(i), float(k), 0.0] for i in range(n) for k in range(3)])
    return gc.Mesh(verts, np.arange(3 * n).reshape(n, 3), list(slots), np.zeros(n, int),
                   np.array(faces_uv, float).reshape(n, 3, 2), 1.0)


def _compare(tmp_path, faces_uv, slots=None, edit=None):
    slots_per_face = slots or ["ID02_Rubber"] * len(faces_uv)
    order = sorted(set(slots_per_face))
    mesh = _mesh(faces_uv, slots_per_face)
    obj = tmp_path / f"{PREFIX}.obj"
    gs.write_obj(obj, mesh, order, PREFIX, "synthetic #1948")
    if edit:
        obj.write_text(edit(obj.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    return gs.udim_seam_comparison(mesh, order, PREFIX, obj), obj


MAT = "M_SYN_Ground_ID02_Rubber"


# ---------------------------------------------------------------- the existing classifiers, as they are on main

@pytest.mark.parametrize("uv,containment,centroid,fbx,obj_u", [
    (NEAR, (1, []), 1002, 1002, "0.9999995"),
    (BORDER, (0, [1002]), 1002, 1002, "1.0000000"),
    (CROSS, (1, []), "crossing", "crossing", "0.8000000"),
    (ROUNDED, (1, []), 1002, 1002, "1.0000000"),
])
def test_existing_classifiers_on_exact_fixtures(uv, containment, centroid, fbx, obj_u):
    rep = gc.uv_tile_report(np.array([uv]))
    assert (rep["straddling"], rep["tiles"]) == containment
    assert _label(lambda c: gc._udimtile.face_tile(c, strict=True), uv) == centroid
    assert _label(_fbx_face_tile(), uv) == fbx
    assert f"{uv[0][0]:.7f}" == obj_u  # the vt format of gs.write_obj


# ---------------------------------------------------------------- the diagnostic on each fixture

def test_near_seam_is_classifier_disagreement_not_serialization(tmp_path):
    cmp, _ = _compare(tmp_path, [NEAR])
    assert cmp["status"] == "differs"
    m = cmp["by_material"][MAT]
    for basis in ("in_memory", "obj"):
        assert m[basis]["containment"] == {"triangles": 1, "straddling": 1, "outside_udim_range": 0, "tiles": []}
        assert m[basis]["centroid_strict"] == {"triangles": 1, "crossing": 0, "outside_udim_domain": 0,
                                               "tiles": [1002]}
    assert cmp["classifier_disagreement"] == {"in_memory": 1, "obj": 1}
    assert cmp["serialization_change"]["containment"] == 0
    assert cmp["serialization_change"]["centroid_strict"] == 0
    ex = cmp["examples"][0]
    assert ex["kind"] == ["classifier_disagreement"]
    assert ex["in_memory"] == ex["obj"] == {"containment": "straddling", "centroid_strict": 1002}


def test_exact_border_control_agrees(tmp_path):
    cmp, _ = _compare(tmp_path, [BORDER])
    assert cmp["status"] == "agree"
    m = cmp["by_material"][MAT]
    assert m["in_memory"]["containment"]["tiles"] == m["obj"]["centroid_strict"]["tiles"] == [1002]
    assert cmp["classifier_disagreement"] == {"in_memory": 0, "obj": 0}
    assert cmp["serialization_change"]["containment"] == cmp["serialization_change"]["centroid_strict"] == 0
    assert cmp["examples"] == []


def test_genuine_crossing_is_rejected_by_both(tmp_path):
    cmp, obj = _compare(tmp_path, [CROSS])
    m = cmp["by_material"][MAT]
    for basis in ("in_memory", "obj"):
        assert m[basis]["containment"]["straddling"] == 1 and m[basis]["containment"]["tiles"] == []
        assert m[basis]["centroid_strict"]["crossing"] == 1 and m[basis]["centroid_strict"]["tiles"] == []
    assert cmp["classifier_disagreement"] == {"in_memory": 0, "obj": 0}
    assert cmp["status"] == "agree"  # agreement of the classifiers, not a UV pass
    with pytest.raises(gc._udimtile.UdimCrossTileError):
        gs.read_obj(obj)  # unchanged: the strict readback still refuses this OBJ


def test_rounding_case_is_serialization_change(tmp_path):
    cmp, obj = _compare(tmp_path, [ROUNDED])
    assert "vt 1.0000000 0.2000000" in obj.read_text(encoding="utf-8")
    m = cmp["by_material"][MAT]
    assert m["in_memory"]["containment"]["straddling"] == 1 and m["in_memory"]["containment"]["tiles"] == []
    assert m["obj"]["containment"]["straddling"] == 0 and m["obj"]["containment"]["tiles"] == [1002]
    assert m["in_memory"]["centroid_strict"]["tiles"] == m["obj"]["centroid_strict"]["tiles"] == [1002]
    assert cmp["classifier_disagreement"] == {"in_memory": 1, "obj": 0}
    sc = cmp["serialization_change"]
    assert sc["containment"] == 1 and sc["centroid_strict"] == 0 and sc["faces_uv_changed"] == 1
    assert 0 < sc["max_abs_uv_delta"] <= 5e-8
    assert cmp["examples"][0]["kind"] == ["classifier_disagreement", "serialization_change"]
    assert cmp["status"] == "differs"


def test_mixed_materials_totals_and_scope(tmp_path):
    faces = [NEAR, BORDER, CROSS, ROUNDED, [(0.2, 0.2), (0.4, 0.2), (0.4, 0.4)]]
    slots = ["ID02_Rubber"] * 4 + ["ID01_Lawn"]
    cmp, _ = _compare(tmp_path, faces, slots)
    assert set(cmp["by_material"]) == {MAT, "M_SYN_Ground_ID01_Lawn"}
    assert cmp["by_material"]["M_SYN_Ground_ID01_Lawn"]["obj"]["centroid_strict"]["tiles"] == [1001]
    assert cmp["classifier_disagreement"] == {"in_memory": 2, "obj": 1}
    assert cmp["serialization_change"]["containment"] == 1
    assert cmp["triangles"] == 5
    text = json.dumps(cmp)
    assert "#1921" in text and "parity" in text and "stages.textures" in text and "readback.tiles" in text
    assert "pass" not in {cmp["status"]}


# ---------------------------------------------------------------- fail closed: unavailable evidence is never agreement

def _drop_last_face(text):
    lines = text.splitlines()
    k = max(i for i, s in enumerate(lines) if s.startswith("f "))
    return "\n".join(lines[:k] + lines[k + 1:]) + "\n"


@pytest.mark.parametrize("edit,needle", [
    (_drop_last_face, "triangles"),                                                  # truncated OBJ
    (lambda t: t + "f 1/1 2/2 3/3\n", "triangles"),                                  # stale extra face
    (lambda t: t.replace("usemtl M_SYN_Ground_ID02_Rubber", "usemtl M_Other"), "M_Other"),  # alternate material
    (lambda t: t.replace("vt 1.2000000 0.4000000", "vt nan 0.4000000", 1), "non-finite"),
    (lambda t: t.replace("f 1/1 2/2 3/3", "f 1/1 3/2 2/3"), "vertex"),               # other surface
])
def test_unavailable_obj_evidence_is_not_agreement(tmp_path, edit, needle):
    cmp, _ = _compare(tmp_path, [BORDER, BORDER], edit=edit)
    assert cmp["status"] == "not_available" and needle in cmp["reason"]
    assert "by_material" not in cmp


def test_missing_obj_and_empty_mesh_not_available(tmp_path):
    mesh = _mesh([BORDER], ["ID02_Rubber"])
    cmp = gs.udim_seam_comparison(mesh, ["ID02_Rubber"], PREFIX, tmp_path / "missing.obj")
    assert cmp["status"] == "not_available" and "missing.obj" in cmp["reason"]
    empty = gc.Mesh(np.zeros((0, 3)), np.zeros((0, 3), int), [], np.zeros(0, int), np.zeros((0, 3, 2)), 1.0)
    obj = tmp_path / "empty.obj"
    gs.write_obj(obj, empty, [], PREFIX, "empty")
    assert gs.udim_seam_comparison(empty, [], PREFIX, obj)["status"] == "not_available"


def test_non_finite_in_memory_uv_not_available(tmp_path):
    mesh = _mesh([BORDER], ["ID02_Rubber"])
    obj = tmp_path / "a.obj"
    gs.write_obj(obj, mesh, ["ID02_Rubber"], PREFIX, "x")
    mesh.uv[0, 0, 0] = float("inf")
    cmp = gs.udim_seam_comparison(mesh, ["ID02_Rubber"], PREFIX, obj)
    assert cmp["status"] == "not_available" and "non-finite" in cmp["reason"]


# ---------------------------------------------------------------- generated probe: labels are the classifiers' own

def test_generated_probe_labels_equal_direct_classifier_calls(tmp_path):
    rnd = random.Random(1948)
    faces = []
    for _ in range(400):
        base = rnd.choice([1.0, 2.0])
        jit = rnd.choice([0.0, 5e-10, 1e-9, 4e-8, 6e-8, 5e-7, 1e-6, 2e-6, 1e-3, 0.2])
        u0 = base - jit if rnd.random() < 0.5 else base + jit
        faces.append([(u0, 0.3), (base + 0.3, 0.3), (base + 0.3, 0.6)])
    cmp, obj = _compare(tmp_path, faces)
    assert cmp["triangles"] == 400
    lines = [s.split()[1:] for s in obj.read_text(encoding="utf-8").splitlines() if s.startswith("vt ")]
    obj_uv = np.array(lines, float).reshape(-1, 3, 2)
    disagree = {"in_memory": 0, "obj": 0}
    for basis, arr in (("in_memory", np.array(faces)), ("obj", obj_uv)):
        rep = gc.uv_tile_report(arr)
        got = cmp["by_material"][MAT][basis]
        assert got["containment"]["straddling"] == rep["straddling"] and got["containment"]["tiles"] == rep["tiles"]
        for uv in arr:
            one = gc.uv_tile_report(uv[None])
            a = None if one["straddling"] or one["outside_udim_range"] else one["tiles"][0]
            b = _label(lambda c: gc._udimtile.face_tile(c, strict=True), [tuple(p) for p in uv.tolist()])
            disagree[basis] += a != (b if isinstance(b, int) else None)
    assert cmp["classifier_disagreement"] == disagree
    assert disagree["in_memory"] > disagree["obj"] > 0 and cmp["serialization_change"]["containment"] > 0
    assert cmp["status"] == ("differs" if sum(disagree.values()) or cmp["serialization_change"]["containment"]
                             or cmp["serialization_change"]["centroid_strict"] else "agree")


# ---------------------------------------------------------------- the build report: added, verdicts and exit unchanged

def _cli():
    spec = importlib.util.spec_from_file_location("build_ground_site_1948", SITE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _near_seam_on_rubber(monkeypatch):
    original = gs._skirt_ids_and_uv

    def near(mesh, *args):
        original(mesh, *args)
        i = next(k for k, s in enumerate(mesh.slot) if s == "ID02_Rubber" and mesh.level[k] >= 0)
        mesh.uv[i] = NEAR
    monkeypatch.setattr(gs, "_skirt_ids_and_uv", near)


def _run(cli, tmp_path, name, monkeypatch, stub):
    if stub:
        monkeypatch.setattr(cli.gs, "udim_seam_comparison", lambda *a, **k: {"stub": True})
    (tmp_path / name).mkdir()
    spec, _ = make_spec(tmp_path / name)
    code = cli.run(spec, tmp_path / name / "out")
    monkeypatch.undo()
    out = tmp_path / name / "out"
    return code, json.loads((out / "ground-report.json").read_text(encoding="utf-8")), out


@pytest.mark.parametrize("seam", [False, True])
def test_build_report_adds_diagnostic_without_changing_verdicts(tmp_path, monkeypatch, seam):
    results = {}
    for stub in (True, False):
        cli = _cli()
        if seam:
            _near_seam_on_rubber(monkeypatch)
        results[stub] = _run(cli, tmp_path, f"s{int(stub)}", monkeypatch, stub)
    (code0, rep0, out0), (code1, rep1, out1) = results[True], results[False]
    assert code0 == code1 == (1 if seam else 0)
    cmp = rep1.pop("udim_seam_comparison")
    assert rep0.pop("udim_seam_comparison") == {"stub": True}
    def drop(r):
        text = json.dumps(r)
        for d in (out0.parent, out1.parent):
            text = text.replace(json.dumps(str(d))[1:-1], "X")
        return json.loads(text)
    a, b = drop(rep0), drop(rep1)
    for r in (a, b):  # the generated synthetic DXF carries a fresh timestamp per write
        r["stages"]["sources"].pop("dxf_sha256"), r["stages"]["sources"].pop("spec_sha256")
    assert a == b  # every existing section and verdict is unchanged
    assert sorted(p.name for p in out0.iterdir()) == sorted(p.name for p in out1.iterdir())
    for name in ("SM_SYN_Ground.obj", "ground-flat.obj", "ground-udim.json", "ground-udim.md"):
        assert (out0 / name).read_bytes() == (out1 / name).read_bytes()
    assert cmp["triangles"] == rep1["readback"]["triangles"]
    tiles = {m: v["obj"]["centroid_strict"]["tiles"] for m, v in cmp["by_material"].items()}
    assert tiles == rep1["readback"]["tiles"]
    if seam:
        assert rep1["readback"]["tiles"] == {"M_SYN_Ground_ID01_Lawn": [1001], "M_SYN_Ground_ID02_Rubber": [1002]}
        assert rep1["stages"]["textures"]["tiles"]["straddling"] == 1
        assert cmp["status"] == "differs"
        assert cmp["classifier_disagreement"] == {"in_memory": 1, "obj": 1}
        assert cmp["serialization_change"]["containment"] == cmp["serialization_change"]["centroid_strict"] == 0
    else:
        assert cmp["status"] == "agree" and cmp["classifier_disagreement"] == {"in_memory": 0, "obj": 0}
