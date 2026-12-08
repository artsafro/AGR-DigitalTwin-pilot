"""Flora checks (#191) through the scene findings seam: fixed readbacks (RED / GREEN) plus a real
background-Blender roundtrip for the material map facts (skipped without Blender)."""
import hashlib
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib
from itertools import product
from pathlib import Path

import pytest

from test_validator import PROFILES
from twinqa.flora import dimension_findings
from twinqa.report import Stage
from twinqa.scene import find_blender, readback, scene_findings

SRC = "C:/x/SM_Test_Ground.fbx"


def mesh(name, tris=100, lo=(0, 0, 0), hi=(1, 1, 1), materials=()):
    return {"name": name, "triangles": tris, "polygon_degrees": {"3": tris}, "rotation_euler_deg": [0, 0, 0],
            "scale": [1, 1, 1], "uv_channels": 1, "mirrored_uv_triangles": 0, "udim_tiles": [1001],
            "location": [0, 0, 0], "bounds_m": [list(lo), list(hi)], "materials": list(materials)}


def plant(name, height, crown, tris=100, materials=("M_Test_Flora_1",)):
    """A plant whose bbox height includes the 10 cm sunk into the Ground."""
    return mesh(name, tris, lo=(-crown / 2, -crown / 2, -0.10), hi=(crown / 2, crown / 2, height),
                materials=materials)


def mat(name="M_Test_Flora_1", **sockets):
    return {"name": name, "maps": [{"image": img, "output": "Color", "socket": s.replace("_", " ")}
                                   for s, img in sockets.items()]}


GOOD_MAT = mat(Base_Color="T_Test_Flora_d_1", Alpha="T_Test_Flora_o_1")


def rb(*meshes, materials=(GOOD_MAT,)):
    images = [_packed_rgb(name) for name in ("T_Test_Flora_d_1", "T_Test_Flora_o_1")]
    return {"source": SRC, "readback_ok": True, "meshes": list(meshes), "other_objects": [], "images": images,
            "materials": list(materials)}


def _packed_rgb(name, payload=None):
    return {"name": name, "packed": True, "packed_sha256": hashlib.sha256(payload or name.encode()).hexdigest(),
            "packed_png": {"has_alpha": False, "color_type": 2, "bit_depth": 8}}


def named(found, stage, prefix):
    return {f.name: f.status for f in found.get(stage, []) if f.name.startswith(prefix)}


SCHEDULE = {"SM_Test_Flora_Acer_01": {"height_m": 5.0, "crown_m": 3.0}}


# --- Dimensions vs schedule (V015) ---

@pytest.mark.parametrize("has_flora", [True, False])
def test_1702_empty_flora_schedule(has_flora):
    meshes = [mesh("SM_Synth1702_Ground")]
    if has_flora:
        meshes.append(plant("SM_Synth1702_Flora", 5, 3))
    rows = dimension_findings(meshes, {}, "s")
    assert [(f.name, f.status, f.observed) for f in rows] == ([
        ("Flora dimensions", "not_run",
         "s: dimension check did not run: supplied Flora schedule has no rows for SM_Synth1702_Flora"),
    ] if has_flora else [])


def test_1702_partial_flora_schedule():
    scheduled = plant("SM_Test_Flora_Acer_01", 5, 3)
    uncovered = plant("SM_X_Flora", 5, 3)
    clean = scene_findings(rb(scheduled), "vpm", "ground", PROFILES.vpm, flora_schedule=SCHEDULE)["V015"]
    rows = scene_findings(rb(scheduled, uncovered), "vpm", "ground", PROFILES.vpm,
                          flora_schedule=SCHEDULE)["V015"]
    assert rows[:1] == clean and clean[0].status == "pass"
    assert [(f.name, f.status) for f in rows[1:]] == [("Flora dimensions: SM_X_Flora", "not_run")]
    assert "no planting schedule entry" in rows[1].observed
    assert Stage("V015", "dimensions", "manual_review", [4, 24], rows).status == "not_run"


def test_1702_schedule_coverage_probe():
    a, b, c, other = names = ("SM_A_Flora", "SM_B_Flora", "SM_C_Flora.001", "SM_FloraLike_Ground")
    checked = 0
    for count in range(4):
        for picked in product(names, repeat=count):
            meshes = [plant(name, 5, 3) for name in picked]
            flora = sorted(name for name in picked if name != other)
            for mask in range(8):
                schedule = {name: {"height_m": 5, "crown_m": 3} for bit, name in enumerate((a, b, c))
                            if mask & (1 << bit)}
                rows = dimension_findings(meshes, schedule, "s")
                if not schedule:
                    assert [f.status for f in rows] == (["not_run"] if flora else [])
                    if flora:
                        assert rows[0].observed.endswith(", ".join(flora))
                else:
                    unmatched = flora.copy()
                    expected = []
                    for name in schedule:
                        expected.append((f"Flora dimensions: {name}", "pass" if name in picked else "review"))
                        if name in unmatched:
                            unmatched.remove(name)
                    expected.extend((f"Flora dimensions: {name}", "not_run") for name in unmatched)
                    assert [(f.name, f.status) for f in rows] == expected, (picked, mask)
                assert dimension_findings(meshes, schedule, "s") == rows
                assert [f.status for f in dimension_findings(meshes, None, "s")] == (["not_run"] if flora else [])
                checked += 1
    assert checked == 680


def test_dimensions_green_inside_20_percent_after_sinking():
    found = scene_findings(rb(plant("SM_Test_Flora_Acer_01", 5.9, 2.5)), "vpm", "ground", PROFILES.vpm,
                           flora_schedule=SCHEDULE)
    assert named(found, "V015", "Flora dimensions") == {"Flora dimensions: SM_Test_Flora_Acer_01": "pass"}


@pytest.mark.parametrize("height,crown", [(6.1, 3.0), (3.9, 3.0), (5.0, 3.7), (5.0, 2.3)])
def test_dimensions_red_beyond_20_percent(height, crown):
    found = scene_findings(rb(plant("SM_Test_Flora_Acer_01", height, crown)), "npm", "ground", PROFILES.npm,
                           flora_schedule=SCHEDULE)
    assert named(found, "V015", "Flora dimensions")["Flora dimensions: SM_Test_Flora_Acer_01"] == "fail"


def test_dimensions_sinking_is_subtracted():
    # bbox 6.05 m tall: 5.95 m above the Ground passes (+19 %); without the 10 cm it would be +21 %.
    m = mesh("SM_Test_Flora_Acer_01", lo=(-1.5, -1.5, -0.10), hi=(1.5, 1.5, 5.95))
    found = scene_findings(rb(m), "vpm", "ground", PROFILES.vpm, flora_schedule=SCHEDULE)
    assert named(found, "V015", "Flora")["Flora dimensions: SM_Test_Flora_Acer_01"] == "pass"
    m = mesh("SM_Test_Flora_Acer_01", lo=(-1.5, -1.5, -0.10), hi=(1.5, 1.5, 4.0 - 0.10 - 0.01))
    found = scene_findings(rb(m), "vpm", "ground", PROFILES.vpm, flora_schedule=SCHEDULE)
    assert named(found, "V015", "Flora")["Flora dimensions: SM_Test_Flora_Acer_01"] == "fail"


def test_dimensions_blender_duplicate_suffix_and_missing_plant():
    schedule = {**SCHEDULE, "SM_Test_Flora_Tilia_02": {"height_m": 8, "crown_m": 4}}
    found = scene_findings(rb(plant("SM_Test_Flora_Acer_01.001", 5, 3)), "vpm", "ground", PROFILES.vpm,
                           flora_schedule=schedule)
    assert named(found, "V015", "Flora") == {"Flora dimensions: SM_Test_Flora_Acer_01": "pass",
                                             "Flora dimensions: SM_Test_Flora_Tilia_02": "review"}


@pytest.mark.parametrize("alias_first", [True, False])
def test_dimensions_exact_name_wins_over_suffix_alias(alias_first):
    # review round 1, P1: alias height 5 must not mask the exact scheduled mesh at height 9 (+80 %)
    alias, exact = plant("SM_Test_Flora_Acer_01.001", 5, 3), plant("SM_Test_Flora_Acer_01", 9, 3)
    meshes = (alias, exact) if alias_first else (exact, alias)
    found = scene_findings(rb(*meshes), "vpm", "ground", PROFILES.vpm, flora_schedule=SCHEDULE)
    assert named(found, "V015", "Flora") == {"Flora dimensions: SM_Test_Flora_Acer_01": "fail",
                                             "Flora dimensions: SM_Test_Flora_Acer_01.001": "not_run"}
    f = next(x for x in found["V015"] if x.name == "Flora dimensions: SM_Test_Flora_Acer_01")
    assert "+80.0 %" in f.observed


def test_dimensions_ambiguous_suffix_aliases_are_review():
    found = scene_findings(rb(plant("SM_Test_Flora_Acer_01.001", 5, 3), plant("SM_Test_Flora_Acer_01.002", 9, 3)),
                           "vpm", "ground", PROFILES.vpm, flora_schedule=SCHEDULE)
    assert named(found, "V015", "Flora") == {"Flora dimensions: SM_Test_Flora_Acer_01": "review",
                                             "Flora dimensions: SM_Test_Flora_Acer_01.001": "not_run",
                                             "Flora dimensions: SM_Test_Flora_Acer_01.002": "not_run"}
    f = next(x for x in found["V015"] if x.name == "Flora dimensions: SM_Test_Flora_Acer_01")
    assert ".001" in f.observed and ".002" in f.observed


@pytest.mark.parametrize("entry", [{"height_m": 0, "crown_m": 3}, {"height_m": 5}, {"height_m": "5", "crown_m": 3}])
def test_dimensions_invalid_schedule_entry_is_review(entry):
    found = scene_findings(rb(plant("SM_Test_Flora_Acer_01", 5, 3)), "vpm", "ground", PROFILES.vpm,
                           flora_schedule={"SM_Test_Flora_Acer_01": entry})
    assert named(found, "V015", "Flora")["Flora dimensions: SM_Test_Flora_Acer_01"] == "review"


def test_dimensions_without_schedule_not_run_only_when_flora_present():
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3)), "vpm", "ground", PROFILES.vpm)
    assert named(found, "V015", "Flora") == {"Flora dimensions": "not_run"}
    found = scene_findings(rb(mesh("SM_Test_Ground")), "vpm", "ground", PROFILES.vpm)
    assert "V015" not in found


def test_flora_checks_skip_oks_and_light():
    for role in ("oks", "light"):
        found = scene_findings(rb(plant("SM_Test_Flora_Acer_01", 9, 9)), "npm", role, PROFILES.npm,
                               flora_schedule=SCHEDULE)
        assert not any(f.name.startswith("Flora") for fs in found.values() for f in fs)


def test_probe_dimension_boundary_brute_force():
    """Invariant: fail iff |measured / expected - 1| > 20 % for height (minus 10 cm) or crown."""
    rng, checked = random.Random(191), 0
    for _ in range(500):
        eh, ed = rng.uniform(0.3, 25), rng.uniform(0.3, 15)
        fh, fd = rng.choice([rng.uniform(0.5, 1.5), 0.8, 1.2, 0.8001, 1.1999, 0.7999, 1.2001]), rng.uniform(0.6, 1.4)
        m = plant("SM_Test_Flora_P", eh * fh, ed * fd)
        got = scene_findings(rb(m), "vpm", "ground", PROFILES.vpm,
                             flora_schedule={"SM_Test_Flora_P": {"height_m": eh, "crown_m": ed}})
        expect = "fail" if abs(fh - 1) > 0.2 + 1e-12 or abs(fd - 1) > 0.2 + 1e-12 else "pass"  # exact 20 % is inside
        assert named(got, "V015", "Flora")["Flora dimensions: SM_Test_Flora_P"] == expect, (eh, ed, fh, fd)
        checked += 1
    assert checked == 500


@pytest.mark.parametrize("factor,status", [(0.8, "pass"), (1.2, "pass"), (0.79, "fail"), (1.21, "fail")])
def test_dimensions_exact_20_percent_is_inside(factor, status):
    found = scene_findings(rb(plant("SM_Test_Flora_Acer_01", 5 * factor, 3)), "vpm", "ground", PROFILES.vpm,
                           flora_schedule=SCHEDULE)
    assert named(found, "V015", "Flora")["Flora dimensions: SM_Test_Flora_Acer_01"] == status


# --- Maps: diffuse + opacity only (V005, NPM) ---

def test_maps_green_diffuse_plus_opacity():
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3)), "npm", "ground", PROFILES.npm)
    assert named(found, "V005", "Flora maps") == {"Flora maps: M_Test_Flora_1": "pass"}


@pytest.mark.parametrize("alias", ["diffuse.png.001", "unrelated-name.png", "opacity.png"])
@pytest.mark.parametrize("reverse", [False, True])
def test_maps_packed_alias_across_names_and_order(alias, reverse):
    suspect = mat(Base_Color="diffuse.png", Alpha=alias)
    suspect["maps"].append({"socket": "Alpha", "image": "other.png", "output": "Color"})
    neighbour = mat("M_Test_Flora_2", Base_Color="diffuse.png", Alpha="other.png")
    records = [suspect, neighbour]
    images = [_packed_rgb(name, payload) for name, payload in
              [("diffuse.png", b"diffuse"), (alias, b"diffuse"), ("other.png", b"other")]]
    if reverse:
        images.reverse()
        records.reverse()
        suspect["maps"].reverse()
    data = rb(plant("SM_Test_Flora", 5, 3), materials=records)
    data["images"] = images
    for _ in range(2):
        found = scene_findings(data, "npm", "ground", PROFILES.npm)
        assert named(found, "V005", "Flora maps") == {
            "Flora maps: M_Test_Flora_1": "fail", "Flora maps: M_Test_Flora_2": "pass",
        }
        failure = next(f for f in found["V005"] if f.name == "Flora maps: M_Test_Flora_1")
        assert failure.observed.endswith("diffuse alpha channel wired to Alpha")
        assert not failure.conflicts  # the second, genuinely distinct Alpha map is still present


@pytest.mark.parametrize("identity", [None, "", "truncated", float("nan"), float("inf")])
def test_maps_unavailable_packed_identity(identity):
    # Legacy/partial identity facts don't prove a match; same-datablock wiring still fails.
    data = rb(plant("SM_Test_Flora", 5, 3), materials=[
        mat(Base_Color="d.png", Alpha="d.png.001"),
        mat("M_Test_Flora_2", Base_Color="d.png", Alpha="d.png"),
    ])
    data["images"] = [{"name": name, "packed": True, "packed_sha256": identity}
                      for name in ["d.png", "d.png.001"]]
    found = scene_findings(data, "npm", "ground", PROFILES.npm)
    assert named(found, "V005", "Flora maps") == {
        "Flora maps: M_Test_Flora_1": "review", "Flora maps: M_Test_Flora_2": "fail",
    }


def test_maps_missing_opacity_fails_under_d406():
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3), materials=[mat(Base_Color="T_Test_Flora_d_1")]),
                           "npm", "ground", PROFILES.npm)
    f = next(f for f in found["V005"] if f.name == "Flora maps: M_Test_Flora_1")
    assert (f.status, "no separate opacity map" in f.observed) == ("fail", True)


@pytest.mark.parametrize("material", [
    mat(Base_Color="T_Test_Flora_d_1", Alpha="T_Test_Flora_d_1"),                        # diffuse alpha channel
    mat(Base_Color="T_Test_Flora_d_1", Alpha="T_Test_Flora_o_1", Normal="T_Test_Flora_n_1"),  # extra map
    mat(Alpha="T_Test_Flora_o_1"),                                                       # no diffuse
    mat(Base_Color="T_Test_Flora_d_1", Alpha="T_Test_Flora_o_1", Roughness="T_r"),
])
def test_maps_red(material):
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3), materials=[material]), "npm", "ground", PROFILES.npm)
    assert named(found, "V005", "Flora maps") == {"Flora maps: M_Test_Flora_1": "fail"}


def test_maps_material_found_by_mesh_slot_and_ground_material_ignored():
    ground_mat = mat("M_Test_Ground_1", Base_Color="T_g", Normal="T_n")
    leaf = mat("M_Leaves", Base_Color="T_d", Alpha="T_o", Specular_IOR_Level="T_s")  # Flora mesh, no token
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3, materials=["M_Leaves"]),
                              mesh("SM_Test_Ground", materials=["M_Test_Ground_1"]),
                              materials=[ground_mat, leaf]), "npm", "ground", PROFILES.npm)
    assert named(found, "V005", "Flora maps") == {"Flora maps: M_Leaves": "fail"}


def test_maps_not_run_on_old_readback_and_vpm_unmeasured_without_binding():
    old = rb(plant("SM_Test_Flora", 5, 3))
    del old["materials"]
    assert named(scene_findings(old, "npm", "ground", PROFILES.npm), "V005", "Flora") == {"Flora maps": "not_run"}
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3), materials=[mat(Base_Color="d")]), "vpm", "ground",
                           PROFILES.vpm)
    assert named(found, "V005", "Flora diffuse alpha:") == {
        "Flora diffuse alpha: SM_Test_Flora / M_Test_Flora_1": "review",
    }


def test_maps_flora_mesh_without_material_fails():
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3, materials=()), materials=[]), "npm", "ground",
                           PROFILES.npm)
    assert named(found, "V005", "Flora maps") == {"Flora maps: SM_Test_Flora": "fail"}


@pytest.mark.parametrize("bare_slots", [[], [None], [""], ["M_Test_Flora_1", None]])
@pytest.mark.parametrize("bare_first", [False, True])
def test_maps_good_neighbour_does_not_hide_unmaterialed_flora_mesh(bare_slots, bare_first):
    # review round 1, P1: coverage is per Flora mesh, not "any Flora material exists"
    good = plant("SM_Test_Flora_Good", 5, 3)
    bare = plant("SM_Test_Flora_Bare", 5, 3, materials=bare_slots)
    meshes = (bare, good) if bare_first else (good, bare)
    found = scene_findings(rb(*meshes), "npm", "ground", PROFILES.npm)
    assert named(found, "V005", "Flora maps") == {"Flora maps: M_Test_Flora_1": "pass",
                                                  "Flora maps: SM_Test_Flora_Bare": "fail"}
    bare_f = next(f for f in found["V005"] if f.name == "Flora maps: SM_Test_Flora_Bare")
    assert "SM_Test_Flora_Bare" in bare_f.observed and "no material" in bare_f.observed


@pytest.mark.parametrize("order", [0, 1, 2])
def test_mixed_scene_bare_mesh_alias_and_exact_any_order(order):
    # combined: bare Flora mesh + good neighbour + .001 alias of a scheduled exact mesh, permuted
    items = [plant("SM_Test_Flora_Acer_01.001", 5, 3), plant("SM_Test_Flora_Acer_01", 9, 3),
             plant("SM_Test_Flora_Bare", 5, 3, materials=[])]
    items = items[order:] + items[:order]
    found = scene_findings(rb(*items), "npm", "ground", PROFILES.npm, flora_schedule=SCHEDULE)
    assert named(found, "V015", "Flora") == {"Flora dimensions: SM_Test_Flora_Acer_01": "fail",
                                             "Flora dimensions: SM_Test_Flora_Acer_01.001": "not_run",
                                             "Flora dimensions: SM_Test_Flora_Bare": "not_run"}
    assert named(found, "V005", "Flora maps") == {"Flora maps: M_Test_Flora_1": "pass",
                                                  "Flora maps: SM_Test_Flora_Bare": "fail"}


def test_probe_coverage_and_exact_name_any_order_brute_force():
    """Invariants: every bare Flora mesh gets its own fail, whatever the neighbours/order; the exact
    scheduled mesh is always the one measured when present; a sole alias is used otherwise."""
    rng, cases = random.Random(191), 0
    for _ in range(400):
        meshes, bare = [], set()
        plant_count = rng.randint(1, 5)
        for i in range(plant_count):
            nm = f"SM_Test_Flora_P{i}"
            slots = rng.choice([["M_Test_Flora_1"], [], [None], ["M_Test_Flora_1", None]])
            if not all(slots) or not slots:
                bare.add(nm)
            meshes.append(plant(nm, 5, 3, materials=slots))
        exact_h, alias_h = rng.choice([None, 5.0, 9.0]), rng.choice([None, 5.0, 9.0])
        if exact_h:
            meshes.append(plant("SM_Test_Flora_Acer_01", exact_h, 3))
        if alias_h:
            meshes.append(plant("SM_Test_Flora_Acer_01.001", alias_h, 3))
        rng.shuffle(meshes)
        found = scene_findings(rb(*meshes), "npm", "ground", PROFILES.npm, flora_schedule=SCHEDULE)
        maps = named(found, "V005", "Flora maps")
        assert {k for k, v in maps.items() if v == "fail"} == {f"Flora maps: {b}" for b in bare}
        measured = exact_h or alias_h
        want = "review" if measured is None else "pass" if measured == 5.0 else "fail"
        expected = {"Flora dimensions: SM_Test_Flora_Acer_01": want}
        expected.update({f"Flora dimensions: SM_Test_Flora_P{i}": "not_run" for i in range(plant_count)})
        if exact_h and alias_h:
            expected["Flora dimensions: SM_Test_Flora_Acer_01.001"] = "not_run"
        assert named(found, "V015", "Flora") == expected
        cases += 1
    assert cases == 400


# --- Budget: Flora share 70 000, Ground total 180 000 (V003, NPM) ---

def test_budget_green_and_report_numbers():
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3, tris=70_000), mesh("SM_Test_Ground", tris=110_000)),
                           "npm", "ground", PROFILES.npm)
    share = next(f for f in found["V003"] if f.name == "Flora triangle share")
    assert share.status == "pass"
    assert "Flora 70000 of share 70000" in share.observed and "Ground total 180000 of 180000" in share.observed
    assert {f.name: f.status for f in found["V003"]}["triangle count"] == "pass"


def test_budget_red_over_share_is_review_ground_over_limit_fails_triangle_count():
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3, tris=70_001), mesh("SM_Test_Ground", tris=110_000),
                              mesh("UCX_SM_Test_Ground_001", tris=9_999)), "npm", "ground", PROFILES.npm)
    st = {f.name: f for f in found["V003"]}
    assert st["Flora triangle share"].status == "review"
    assert "Ground total 180001 of 180000 (over)" in st["Flora triangle share"].observed  # UCX excluded
    assert st["triangle count"].status == "fail"


def test_budget_custom_share_and_vpm_not_reported():
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3, tris=50_000)), "npm", "ground", PROFILES.npm,
                           flora_share=40_000)
    assert {f.name: f.status for f in found["V003"]}["Flora triangle share"] == "review"
    found = scene_findings(rb(plant("SM_Test_Flora", 5, 3, tris=900_000)), "vpm", "ground", PROFILES.vpm)
    assert "Flora triangle share" not in {f.name for f in found["V003"]}


def test_probe_budget_share_brute_force():
    """Invariant: share finding is review iff Flora triangles > share; Ground total = all non-UCX meshes."""
    rng = random.Random(1910)
    for _ in range(300):
        share = rng.randint(1, 100_000)
        flora = [rng.randint(0, 40_000) for _ in range(rng.randint(0, 4))]
        other = [rng.randint(0, 60_000) for _ in range(rng.randint(1, 3))]
        meshes = [plant(f"SM_Test_Flora_{i}", 5, 3, tris=t) for i, t in enumerate(flora)]
        meshes += [mesh(f"SM_Test_Ground_{i}", tris=t) for i, t in enumerate(other)]
        found = scene_findings(rb(*meshes), "npm", "ground", PROFILES.npm, flora_share=share)
        f = next(f for f in found["V003"] if f.name == "Flora triangle share")
        assert f.status == ("review" if sum(flora) > share else "pass")
        assert f"Flora {sum(flora)} of share {share}; Ground total {sum(flora) + sum(other)} of 180000" in f.observed


# --- Real Blender roundtrip: material map facts through tools/blender/fbx_readback.py ---

BLENDER = find_blender()
MAKE_FLORA = """
import bpy, sys
out, variant = sys.argv[sys.argv.index('--') + 1], sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add(size=3, location=(0, 0, 0), rotation=(1.5707963, 0, 0))
o = bpy.context.object; o.name = 'SM_Test_Flora'
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
o.data.transform(__import__('mathutils').Matrix.Translation((0, 0, 1.4)))
bpy.ops.object.modifier_add(type='TRIANGULATE'); bpy.ops.object.modifier_apply(modifier='Triangulate')
def img(name, color=(0.0, 0.0, 0.0, 1.0)):
    i = bpy.data.images.new(name, 8, 8, alpha=False)
    i.pixels = color * 64
    i.filepath_raw = out[:-4] + '_' + name + '.png'; i.file_format = 'PNG'; i.save(); i.pack(); return i
m = bpy.data.materials.new('M_Test_Flora_1'); m.use_nodes = True
nt = m.node_tree; bsdf = nt.nodes['Principled BSDF']
d = nt.nodes.new('ShaderNodeTexImage'); d.image = img('T_Test_Flora_d_1')
nt.links.new(d.outputs['Color'], bsdf.inputs['Base Color'])
if variant == 'good':
    a = nt.nodes.new('ShaderNodeTexImage'); a.image = img('T_Test_Flora_o_1', (1.0, 1.0, 1.0, 1.0))
    nt.links.new(a.outputs['Color'], bsdf.inputs['Alpha'])
else:
    n = nt.nodes.new('ShaderNodeTexImage'); n.image = img('T_Test_Flora_n_1')
    nm = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(n.outputs['Color'], nm.inputs['Color'])
    nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
o.data.materials.append(m)
bpy.ops.export_scene.fbx(filepath=out, path_mode='COPY', embed_textures=True)
"""


@pytest.mark.blender
@pytest.mark.skipif(BLENDER is None, reason="Blender not installed")
@pytest.mark.parametrize("variant", ["good", "bad"])
def test_blender_roundtrip_flora_maps_and_dimensions(tmp_path, variant):
    fbx_path = tmp_path / "SM_Test_Ground.fbx"
    subprocess.run([BLENDER, "--background", "--factory-startup", "--python-exit-code", "1",
                    "--python-expr", MAKE_FLORA, "--", str(fbx_path), variant], check=True, capture_output=True,
                   timeout=300)
    data = readback(fbx_path)
    maps = {m["socket"] for x in data["materials"] if x["name"] == "M_Test_Flora_1" for m in x["maps"]}
    # A 3 m plane standing from -0.10 to 2.90 m: 2.9 m above the Ground after the 10 cm sinking.
    schedule = {"SM_Test_Flora": {"height_m": 2.9 if variant == "good" else 2.0, "crown_m": 3.0}}
    found = scene_findings(data, "npm", "ground", PROFILES.npm, flora_schedule=schedule)
    if variant == "good":
        assert maps == {"Base Color", "Alpha"}
        assert named(found, "V005", "Flora") == {"Flora maps: M_Test_Flora_1": "pass"}
        assert named(found, "V015", "Flora") == {"Flora dimensions: SM_Test_Flora": "pass"}
    else:
        assert maps == {"Base Color", "Normal"}
        assert named(found, "V005", "Flora") == {"Flora maps: M_Test_Flora_1": "fail"}  # Normal map
        assert named(found, "V015", "Flora") == {"Flora dimensions: SM_Test_Flora": "fail"}
    assert named(found, "V003", "Flora triangle share") == {"Flora triangle share": "pass"}


@pytest.mark.blender
@pytest.mark.skipif(BLENDER is None, reason="Blender not installed")
@pytest.mark.parametrize("site,variant", [
    ("moskovsky", "clean"), ("moskovsky", "aliased"), ("moskovsky", "restored"),
    ("star", "clean"), ("star", "aliased"), ("star", "restored"), ("star", "distinct_wrong"),
], ids=lambda value: value)
def test_archive_2162(tmp_path, site, variant):
    """Replay #214's actual NPM ZIPs, never a saved V005 verdict or an edited readback."""
    root = os.environ.get("AGR_FLORA_2162_STAGED")
    receipt_path = os.environ.get("AGR_FLORA_2162_RECEIPT")
    if not root and not receipt_path:
        pytest.skip("set AGR_FLORA_2162_STAGED and AGR_FLORA_2162_RECEIPT for the #214 assets")
    assert root and receipt_path, "both #214 asset paths are required"
    receipt = Path(receipt_path).read_bytes()
    assert hashlib.sha256(receipt).hexdigest() == "c4d733a4ccb7ec436d6adf2393e02a0ba1ea027176773b54bf5040ecfafd37b6"
    facts = json.loads(receipt)["facts"][site]
    archive = facts["member"].removesuffix("_Ground.fbx") + ".zip"
    source = Path(root) / site / variant / archive
    target = tmp_path / archive  # exact package name, independent sidecar-free copy
    shutil.copyfile(source, target)
    expected_hash = facts["versions"][variant]["zip_sha256"]
    assert hashlib.sha256(target.read_bytes()).hexdigest() == expected_hash
    proc = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "validate", str(target),
                           "--scene", "--profile", "npm", "--json"], capture_output=True, timeout=360)
    assert proc.returncode in (0, 1), proc.stderr.decode("utf-8", errors="replace")
    report = json.loads(proc.stdout)
    assert report["target_sha256"] == expected_hash == hashlib.sha256(target.read_bytes()).hexdigest()
    assert proc.returncode == report["exit_code"]
    stage, = (s for s in report["stages"] if s["id"] == "V005")
    flora, = (f for f in stage["findings"] if f["name"] == "Flora maps: " + facts["material"])
    if variant == "aliased":
        assert flora["status"] == "fail", flora
        assert "diffuse alpha channel wired to Alpha" in flora["observed"]
    else:
        assert (flora["status"], flora["observed"].split(": ", 1)[-1]) == ("pass", "diffuse + opacity")


def _png(mode, depth=8, value=0x56):
    """Generate independently known channel layouts, including true RGBA16 (not Pillow's 8-bit RGBA)."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rgba = mode == "rgba"
    pixel = (bytes((0x12, value)) if depth == 16 else bytes((value,))) * (3 + rgba)
    trns = chunk(b"tRNS", struct.pack(">3H", 86, 86, 86)) if mode == "trns" else b""
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, depth, 6 if rgba else 2, 0, 0, 0))
            + trns + chunk(b"IDAT", zlib.compress((b"\0" + pixel * 8) * 8)) + chunk(b"IEND", b""))


MAKE_D406 = """
import bpy, sys
from pathlib import Path
out, variant = sys.argv[-2:]
root = Path(out).parent
bpy.ops.wm.read_factory_settings(use_empty=True)

def plane(name, tile, material, diffuse=None, opacity=None):
    bpy.ops.mesh.primitive_plane_add(size=2)
    obj = bpy.context.object
    obj.name = name
    mat = bpy.data.materials.get(material) or bpy.data.materials.new(material)
    obj.data.materials.append(mat)
    for loop in obj.data.uv_layers.active.data:
        loop.uv = (0.2 + loop.uv.x * 0.6 + tile - 1001, 0.2 + loop.uv.y * 0.6)
    if diffuse:
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        for socket, name in [('Base Color', diffuse), ('Alpha', opacity)]:
            if name:
                node = nodes.new('ShaderNodeTexImage')
                node.image = bpy.data.images.load(str(root / name), check_existing=True)
                mat.node_tree.links.new(node.outputs['Color'], nodes['Principled BSDF'].inputs[socket])
    return obj

if variant == 'vpm-merged':
    main = plane('SM_Test_Ground', 1002, 'M_Test_Ground_2')
    second = plane('Second', 1001, 'M_Test_Ground_1')
    second.location.x = 3
    main.select_set(True)
    bpy.context.view_layer.objects.active = main
    bpy.ops.object.join()
elif variant.startswith('vpm'):
    if variant == 'vpm-linked':
        plane('SM_Test_Ground', 1002, 'M_Test_Flora_2', 'T_Test_Ground_Diffuse_2.1002.png')
    else:
        plane('SM_Test_Flora', 1002, 'M_Test_Ground_2')
    plane('SM_Test_Ground_OtherTile', 1001, 'M_Test_Ground_2')
    plane('SM_Test_Ground_Other', 1002, 'M_Test_Ground_1')
else:
    plane('SM_Test_Flora', 1001, 'M_Test_Flora_1', 'T_Test_Flora_d_1.png',
          None if variant == 'missing' else 'T_Test_Flora_o_1.png')
bpy.ops.export_scene.fbx(filepath=out, path_mode='COPY', embed_textures=not variant.startswith('vpm'))
"""


def _d406_fbx(path, variant):
    assert BLENDER is not None
    subprocess.run([BLENDER, "--background", "--factory-startup", "--python-exit-code", "1",
                    "--python-expr", MAKE_D406, "--", str(path), variant], check=True,
                   capture_output=True, timeout=90)


def _validate_d406(path, profile, *, scene=True):
    args = [sys.executable, "-m", "dt_ai.cli.agr", "validate", str(path), "--profile", profile, "--json"]
    proc = subprocess.run(args + (["--scene"] if scene else []), capture_output=True, timeout=90)
    assert proc.returncode in (0, 1), proc.stderr.decode(errors="replace")
    report = json.loads(proc.stdout)
    assert report["target_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert proc.returncode == report["exit_code"]
    return report["stages"]


@pytest.mark.blender
@pytest.mark.skipif(BLENDER is None, reason="Blender not installed")
@pytest.mark.parametrize("variant,mode,depth,status", [
    ("control", "rgb", 8, "pass"), ("missing", "rgb", 8, "fail"),
    ("rgba16", "rgba", 16, "fail"), ("rgba8", "rgba", 8, "fail"), ("trns", "trns", 8, "fail"),
    ("alias", "rgb", 8, "fail"),
], ids=["control", "missing", "rgba16", "rgba8", "trns", "alias"])
def test_d406_npm_generated_fbx(tmp_path, variant, mode, depth, status):
    diffuse = tmp_path / "T_Test_Flora_d_1.png"
    diffuse.write_bytes(_png(mode, depth))
    # Same dimensions and real Alpha link, with either distinct bytes or a packed alias (#2162).
    opacity = tmp_path / "T_Test_Flora_o_1.png"
    opacity.write_bytes(_png("rgb", value=0x56 if variant == "alias" else 0xe0))
    path = tmp_path / "SM_Test_Ground.fbx"
    _d406_fbx(path, variant)
    data = readback(path)
    material, = [m for m in data["materials"] if m["name"] == "M_Test_Flora_1"]
    diffuse_link, = [m for m in material["maps"] if m["socket"] == "Base Color"]
    images = {img["name"]: img["packed_sha256"] for img in data["images"]}
    digest = hashlib.sha256(diffuse.read_bytes()).hexdigest()
    assert images[diffuse_link["image"]] == digest
    alpha_images = {m["image"] for m in material["maps"] if m["socket"] == "Alpha"}
    alpha_hashes = {images[name] for name in alpha_images}
    if variant in {"control", "rgba16", "alias"}:
        assert alpha_hashes == {hashlib.sha256(opacity.read_bytes()).hexdigest()}
        assert diffuse_link["image"] not in alpha_images
    elif variant == "missing":
        assert not alpha_hashes
    standalone = _validate_d406(diffuse, "npm", scene=False)
    assert any(f["name"] == "no alpha" and f["status"] == "fail" for s in standalone for f in s["findings"]) == (mode != "rgb")
    found = scene_findings(data, "npm", "ground", PROFILES.npm)
    assert named(found, "V005", "Flora maps:") == {"Flora maps: M_Test_Flora_1": status}
    target = tmp_path / "1234_Test.zip"
    with zipfile.ZipFile(target, "w") as archive:
        archive.write(path, path.name)
    stages = _validate_d406(target, "npm")
    flora, = [f for s in stages if s["id"] == "V005" for f in s["findings"] if f["name"].startswith("Flora maps:")]
    assert flora["status"] == status, flora
    assert flora["data"]["diffuse"][0]["packed_sha256"] == digest
    assert flora["data"]["diffuse"][0]["has_alpha"] is (mode != "rgb")
    if variant == "alias":
        assert "diffuse alpha channel wired to Alpha" in flora["observed"]


@pytest.mark.blender
@pytest.mark.skipif(BLENDER is None, reason="Blender not installed")
@pytest.mark.parametrize("variant", ["vpm", "vpm-linked"])
@pytest.mark.parametrize("mode,status", [("rgb", "fail"), ("rgba", "pass")])
def test_d406_vpm_generated_zip(tmp_path, variant, mode, status):
    path = tmp_path / "SM_Test_Ground.fbx"
    flora_png = "T_Test_Ground_Diffuse_2.1002.png"
    pngs = {flora_png: _png(mode), "T_Test_Ground_Diffuse_2.1001.png": _png("rgba"),
            "T_Test_Ground_Diffuse_1.1002.png": _png("rgb" if mode == "rgba" else "rgba")}
    (tmp_path / flora_png).write_bytes(pngs[flora_png])
    _d406_fbx(path, variant)
    data = readback(path)
    mesh_name, mat_name = (("SM_Test_Ground", "M_Test_Flora_2") if variant == "vpm-linked"
                           else ("SM_Test_Flora", "M_Test_Ground_2"))
    plant_mesh, = [m for m in data["meshes"] if m["name"] == mesh_name]
    assert plant_mesh["face_geometry"]["polygon_material"] == [mat_name]
    assert plant_mesh["udim_tiles"] == [1002]
    material, = [m for m in data["materials"] if m["name"] == mat_name]
    if variant == "vpm-linked":
        link, = [m for m in material["maps"] if m["socket"] == "Base Color"]
        image, = [i for i in data["images"] if i["name"] == link["image"]]
        assert not image["packed"] and Path(image["filepath"].replace("\\", "/")).name == flora_png
    else:
        assert material["maps"] == []
    target = path.with_suffix(".zip")
    with zipfile.ZipFile(target, "w") as archive:
        archive.write(path, path.name)
        for name, payload in pngs.items():
            archive.writestr(name, payload)
    stages = _validate_d406(target, "vpm")
    flora, = [f for s in stages if s["id"] == "V005" for f in s["findings"] if f["name"].startswith("Flora diffuse alpha:")]
    assert (flora["status"], flora["data"]["material"], flora["data"]["udim"], flora["data"]["png"]) == (
        status, mat_name, 1002, flora_png)
    assert flora["data"]["binding"] == ("fbx_diffuse_link" if variant == "vpm-linked" else "ground_material_slot")
    assert not any(f["status"] == "fail" and f["name"].startswith("Flora diffuse alpha:")
                   for s in stages for f in s["findings"] if f is not flora)


@pytest.mark.blender
@pytest.mark.skipif(BLENDER is None, reason="Blender not installed")
def test_d406_vpm_merged_ground_role_unmeasured(tmp_path):
    path = tmp_path / "SM_Test_Ground.fbx"
    _d406_fbx(path, "vpm-merged")
    data = readback(path)
    merged, = data["meshes"]
    assert merged["name"] == "SM_Test_Ground"
    assert set(merged["face_geometry"]["polygon_material"]) == {"M_Test_Ground_1", "M_Test_Ground_2"}
    assert merged["udim_tiles"] == [1001, 1002]
    target = path.with_suffix(".zip")
    with zipfile.ZipFile(target, "w") as archive:
        archive.write(path, path.name)
        archive.writestr("T_Test_Ground_Diffuse_1.1001.png", _png("rgb"))
        archive.writestr("T_Test_Ground_Diffuse_2.1002.png", _png("rgba"))
    stages = _validate_d406(target, "vpm")
    flora = [f for s in stages if s["id"] == "V005" for f in s["findings"] if f["name"].startswith("Flora ")]
    assert [(f["name"], f["status"]) for f in flora] == [("Flora role coverage", "not_run")]
    assert merged["name"] in flora[0]["observed"]


@pytest.mark.parametrize("measurement", [None, "false", float("nan"), float("inf")])
def test_d406_npm_partial_readback(measurement):
    good = mat("M_Test_Flora_2", Base_Color="rgb", Alpha="mask")
    bad = mat(Base_Color="unknown", Alpha="mask")
    data = rb(plant("SM_Test_Flora", 5, 3), materials=[good, bad])
    data["images"] = [
        {"name": name, "packed": True, "packed_sha256": hashlib.sha256(name.encode()).hexdigest(),
         "packed_png": {"has_alpha": alpha, "color_type": 2, "bit_depth": 8}}
        for name, alpha in [("rgb", False), ("unknown", measurement), ("mask", False)]
    ]
    rows = scene_findings(data, "npm", "ground", PROFILES.npm)
    assert named(rows, "V005", "Flora maps") == {
        "Flora maps: M_Test_Flora_1": "review", "Flora maps: M_Test_Flora_2": "pass",
    }


@pytest.mark.parametrize("fault", ["missing-map", "unknown-material", "no-faces", "truncated-uv", "cross-tile",
                                   "nan", "inf", "duplicate-map", "partial-png", "missing-iend", "wrong-link",
                                   "foreign-address", "empty-map", "unsupported-png"])
def test_d406_vpm_unmeasured(tmp_path, monkeypatch, fault):
    import validate_package as vp

    material = "Unknown" if fault == "unknown-material" else "M_Test_Ground_2"
    uv = [[1.2, 0.2], [1.8, 0.2], [1.8, 0.8]]
    if fault == "cross-tile":
        uv[0][0] = 0.9
    if fault in {"nan", "inf"}:
        uv[0][0] = float(fault)
    if fault == "truncated-uv":
        uv.pop()
    m = plant("SM_Test_Flora", 5, 3, materials=[material])
    if fault != "no-faces":
        m["face_geometry"] = {
            "vertices": [[0, 0, 0], [1, 0, 0], [1, 0, 1]], "polygons": [[0, 1, 2]],
            "polygon_material": [material], "polygon_uv": [uv],
        }
    data = rb(m, materials=[mat(material, **({"Base_Color": "wrong"} if fault == "wrong-link" else {}))])
    data["images"] = [{"name": "wrong", "filepath": "//T_Test_Ground_Diffuse_2.1001.png", "packed": False}]
    monkeypatch.setattr(vp, "readback", lambda path: data)
    path = tmp_path / "SM_Test_Ground.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("SM_Test_Ground.fbx", b"synthetic; readback provided by this test")
        archive.writestr("T_Test_Ground_Diffuse_2.1001.png", _png("rgba"))
        archive.writestr("T_Test_Ground_Diffuse_1.1002.png", _png("rgba"))
        if fault not in {"missing-map", "foreign-address"}:
            bad_payloads = {"partial-png": _png("rgba")[:45], "missing-iend": _png("rgba")[:-12],
                            "unsupported-png": _png("rgba", 7), "empty-map": b""}
            archive.writestr("T_Test_Ground_Diffuse_2.1002.png", bad_payloads.get(fault, _png("rgba")))
        if fault == "foreign-address":
            archive.writestr("T_Other_Ground_Diffuse_2.1002.png", _png("rgba"))
        if fault == "duplicate-map":
            archive.writestr("T_Test_Ground_Diffuse_02.1002.png", _png("rgb"))
    report = vp.validate(path, "vpm", PROFILES, scene=True)
    flora, = [f for s in report.stages if s.id == "V005" for f in s.findings if f.name.startswith("Flora diffuse alpha:")]
    assert flora.status == "review", flora
    assert material in flora.observed and "png" not in (flora.data or {})


@pytest.mark.parametrize("reverse", [False, True])
def test_d406_vpm_face_binding_is_not_mesh_wide(reverse):
    from twinqa.png import png_facts

    slots = ["M_Test_Ground_1", "M_Test_Ground_2", "M_Test_Ground_3"]
    m = plant("SM_Test_Flora", 5, 3, materials=slots)
    faces = [([0, 1, 2], slots[1], [[1, 0], [2, 0], [2, 1]]),
             ([3, 4, 5], slots[2], [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8]])]
    if reverse:
        faces.reverse()
    polys, mats, uvs = (list(rows) for rows in zip(*faces, strict=True))
    m["face_geometry"] = {
        "vertices": [[0, 0, 0], [1, 0, 0], [1, 0, 1], [2, 0, 0], [3, 0, 0], [3, 0, 1]],
        "polygons": polys, "polygon_material": mats, "polygon_uv": uvs,
    }
    pngs = {(slot, tile): png_facts(f"T_Test_Ground_Diffuse_{slot}.{tile}.png", _png(mode))
            for slot, tile, mode in [(1, 1002, "rgba"), (2, 1001, "rgba"), (2, 1002, "rgb"), (3, 1001, "rgba")]}
    found = scene_findings(rb(m, materials=[mat(name) for name in slots]), "vpm", "ground", PROFILES.vpm,
                           vpm_diffuse=pngs)
    rows = [f for f in found["V005"] if f.name.startswith("Flora diffuse alpha:")]
    assert [(f.status, f.data) for f in rows] == [
        (status, {"mesh": m["name"], "material": slots[slot - 1], "udim": tile, "slot": slot,
                  "png": f"T_Test_Ground_Diffuse_{slot}.{tile}.png", "has_alpha": status == "pass",
                  "bit_depth": 8, "color_type": color, "binding": "ground_material_slot"})
        for status, slot, tile, color in [("fail", 2, 1002, 2), ("pass", 3, 1001, 6)]
    ]
