"""Validator checks for decided rules that had no automatic check before ([D160], [D021], [D198], [D221]).

V009 texel density per UDIM tile with the archive Diffuse side [D160], PNG count 3..2100 per VPM ZIP
(TEX-04, reg p.26 §1.2), quad master <= 4 m (DER-03, [D021], twinqa.master) and the VPM OKS MainGlass
object and glass material names (#1029, DER-18/19, reg 2.8-2.8.2).
All readbacks, meshes and packages below are SYNTHETIC fixtures, not data of a real object.
"""
import copy
import json
import zipfile
from io import BytesIO

import pytest
from PIL import Image

import validate_package as vp
from test_scene import mesh, rb, statuses
from test_validator import PROFILES, STEM, fbx, good_files, png
from twinqa.master import master_findings
from twinqa.look import edge_loop_findings
from twinqa.scene import main_glass_findings, scene_findings

# --- SYNTHETIC geometry helpers --------------------------------------------------------------------------------


def _quad(x0, side, z=0.0):
    return [[x0, 0.0, z], [x0 + side, 0.0, z], [x0 + side, side, z], [x0, side, z]]


def textured(name="SM_Test_K_1_Main", side_m=1.0, uv_side=0.25, tile=1001, material="M_Test_K_1_Main_1"):
    """SYNTHETIC one-quad mesh: side_m metres mapped to uv_side UV units inside `tile`."""
    u0, v0 = (tile - 1001) % 10, (tile - 1001) // 10
    uv = [[u0 + 0.1, v0 + 0.1], [u0 + 0.1 + uv_side, v0 + 0.1], [u0 + 0.1 + uv_side, v0 + 0.1 + uv_side],
          [u0 + 0.1, v0 + 0.1 + uv_side]]
    m = mesh(name=name, tris=2, materials=(material,))
    m["face_geometry"] = {"vertices": _quad(0.0, side_m), "polygons": [[0, 1, 2, 3]], "polygon_uv": [uv],
                          "uv": uv, "polygon_material": [material]}
    return m


def v009(*meshes, diffuse_px):
    found = scene_findings(rb(*meshes), "vpm", "oks", PROFILES.vpm, diffuse_px=diffuse_px)
    return found["V009"]


# --- V009 texel density [D160] ---------------------------------------------------------------------------------

def test_v009_density_inside_band_passes():
    # 0.25 UV x 4096 px over 1 m = 1024 px/m
    got = {f.name: f for f in v009(textured(), diffuse_px={(1, 1001): 4096})}
    assert got["texel density"].status == "pass" and got["texel density"].measured == pytest.approx(1024)
    assert got["texel density upper"].status == "pass"


@pytest.mark.parametrize("uv_side, name", [(0.12, "texel density"), (0.42, "texel density upper")])
def test_v009_density_outside_band_fails(uv_side, name):
    # 0.12 x 4096 = 491.5 px/m < 512; 0.42 x 4096 = 1720.3 px/m > 1706
    got = {f.name: f.status for f in v009(textured(uv_side=uv_side), diffuse_px={(1, 1001): 4096})}
    assert got[name] == "fail"


def test_v009_uses_the_side_of_each_tile():
    # same UV scale: 1024 px/m on a 4096 tile, 512 px/m (exactly the bound) on a 2048 tile
    meshes = [textured(tile=1001), textured(name="SM_Test_K_1_Main_b", tile=1002)]
    got = {f.name: f for f in v009(*meshes, diffuse_px={(1, 1001): 4096, (1, 1002): 2048})}
    assert got["texel density"].measured == pytest.approx(512)
    assert got["texel density upper"].measured == pytest.approx(1024)


def test_v009_slot_from_material_when_slots_differ_on_a_tile():
    meshes = [textured(material="M_Test_K_1_Main_2")]
    got = {f.name: f for f in v009(*meshes, diffuse_px={(1, 1001): 2048, (2, 1001): 4096})}
    assert got["texel density"].measured == pytest.approx(1024)


def test_v009_placeholder_tile_is_exempt():
    got = {f.name: f.status for f in v009(textured(uv_side=0.01), diffuse_px={(1, 1001): 256})}
    assert got == {"texel density": "pass", "texel density upper": "pass", "texel density per polygon": "pass"}


def test_v009_glass_mesh_is_exempt():
    glass = textured(name="SM_Test_K_1_MainGlass", uv_side=0.01, material="M_Test_K_1_MainGlass_1")
    got = {f.name: f.status for f in v009(textured(), glass, diffuse_px={(1, 1001): 4096})}
    assert got["texel density"] == "pass"


def test_v009_tile_without_diffuse_is_not_run_never_pass():
    got = {f.name: f.status for f in v009(textured(tile=1003), diffuse_px={(1, 1001): 4096})}
    assert got["texel density coverage"] == "not_run"
    assert "pass" not in {got["texel density"], got["texel density upper"]}


def test_v009_density_is_no_longer_reported_in_v008():
    found = scene_findings(rb(textured()), "vpm", "oks", PROFILES.vpm, diffuse_px={(1, 1001): 4096})
    assert not any(f.name.startswith("texel density") for f in found["V008"])


def test_package_without_scene_leaves_v009_not_run(tmp_path):
    report = vp.validate(_zip(tmp_path, good_files()), None, PROFILES)
    st = {s.id: s for s in report.stages}
    assert statuses({"V009": st["V009"].findings}, "V009") == {"texel density": "not_run"}


def test_package_scene_passes_archive_diffuse_sides(monkeypatch, tmp_path):
    seen = {}

    def fake_scene_findings(rb_, kind, role, profile, **kwargs):
        seen.update(kwargs)
        return {}

    monkeypatch.setattr(vp, "readback", lambda path, blender=None, timeout=600: rb(mesh()))
    monkeypatch.setattr(vp, "scene_findings", fake_scene_findings)
    vp.validate(_zip(tmp_path, good_files()), None, PROFILES, scene=True)
    assert seen["diffuse_px"] == {(1, 1001): 256}


def _solid_diffuse(side):
    buf = BytesIO()
    Image.new('RGB', (side, side), (120, 110, 100)).save(buf, 'PNG')
    return buf.getvalue()


def _ground_density_files(inventory):
    files = {f"{STEM}_Ground.fbx": fbx()}
    for slot, tile, side in inventory:
        for kind, data in (("Diffuse", _solid_diffuse(side)), ("ERM", png((0, 170, 0))),
                           ("Normal", png((128, 128, 255)))):
            files[f"T_Test_K_1_Ground_{kind}_{slot}.{tile}.png"] = data
    return files


def _ground_density_cli(tmp_path, monkeypatch, capsys, files, facts):
    monkeypatch.setattr(vp, "readback", lambda path: dict(facts, source=str(path)))
    archive = _zip(tmp_path, files, f"{STEM}_Ground")
    original_bytes = archive.read_bytes()
    code = vp.main([str(archive), "--profile", "vpm", "--scene", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert code == report["exit_code"]
    assert archive.read_bytes() == original_bytes
    return {s["id"]: s for s in report["stages"]}


@pytest.mark.parametrize("inventory, faces, link, bounds, polygon_status, counts", [
    pytest.param(((1, 1001, 4096),), (("Ground_1", 1001),), None,
                 ("pass", 655.36, "pass", 655.36), "pass", (1, 0), id="slot-1"),
    pytest.param(((1, 1001, 4096), (2, 1001, 2048)), (("Ground_2", 1001),), None,
                 ("fail", 327.68, "pass", 327.68), "fail", (1, 0), id="slot-2"),
    pytest.param(((1, 1001, 4096),), (("Ground_2", 1001),), None,
                 ("not_run", None, "not_run", None), "not_run", (0, 1), id="missing-slot"),
    pytest.param(((1, 1001, 4096), (2, 1001, 2048)), (("M_Library_Plant_1", 1001),), None,
                 ("not_run", None, "not_run", None), "not_run", (0, 1), id="suffix-only"),
    pytest.param(((1, 1001, 4096), (2, 1001, 2048)), (("M_Library_Plant_1", 1001),), 2,
                 ("fail", 327.68, "pass", 327.68), "fail", (1, 0), id="explicit-link"),
    pytest.param(((1, 1001, 4096), (2, 1001, 2048)), (("Ground_1", 1001),), 2,
                 ("not_run", None, "not_run", None), "not_run", (0, 1), id="conflicting-link"),
    pytest.param(((1, 1001, 4096), (2, 1001, 2048)), (("M_Foreign_Ground_1", 1001),), None,
                 ("not_run", None, "not_run", None), "not_run", (0, 1), id="wrong-address"),
    pytest.param(((1, 1001, 4096),), (("Ground_1", 1001), ("Ground_2", 1001)), None,
                 ("not_run", 655.36, "not_run", 655.36), "not_run", (1, 1), id="partial-coverage"),
    pytest.param(((1, 1001, 4096), (2, 1001, 2048)), (("Ground_2", 1001), ("Ground_3", 1001)), None,
                 ("fail", 327.68, "not_run", 327.68), "fail", (1, 1), id="partial-with-violation"),
    pytest.param(((1, 1001, 4096), (1, 1002, 4096), (2, 1001, 2048)), (("Ground_2", 1002),), None,
                 ("not_run", None, "not_run", None), "not_run", (0, 1), id="wrong-udim"),
    pytest.param(((1, 1001, 4096),), (("Ground_1", 1002),), None,
                 ("not_run", None, "not_run", None), "not_run", (0, 1), id="missing-tile"),
    pytest.param(((1, 1001, 256),), (("Ground_1", 1001), ("GroundGlass_2", 1001)), None,
                 ("pass", None, "pass", None), "pass", (0, 0), id="bound-placeholder-and-glass"),
    pytest.param(((1, 1001, 256),), (("Ground_2", 1001),), None,
                 ("not_run", None, "not_run", None), "not_run", (0, 1), id="no-borrowed-exemption"),
])
def test_ground_zip_v009_binds_polygon_diffuse(tmp_path, monkeypatch, capsys, inventory, faces, link,
                                              bounds, polygon_status, counts):
    stem = f"{STEM}_Ground"
    meshes = []
    for name, tile in faces:
        material = name if name.startswith("M_") else f"M_Test_K_1_{name}"
        mesh_name = f"{STEM}_GroundGlass" if name.startswith("GroundGlass") else stem
        m = textured(name=mesh_name, tile=tile, material=material, uv_side=0.16)
        if meshes and mesh_name == stem:
            geom = meshes[0]["face_geometry"]
            offset = len(geom["vertices"])
            geom["vertices"].extend(_quad(float(offset), 1.0))
            geom["polygons"].append(list(range(offset, offset + 4)))
            geom["polygon_uv"].extend(m["face_geometry"]["polygon_uv"])
            geom["polygon_material"].append(material)
            meshes[0]["materials"].insert(0, material)  # deliberately opposite face order
        else:
            meshes.append(m)
    facts = rb(*meshes)
    if link is not None:
        material, = meshes[0]["materials"]
        facts["materials"] = [{"name": material, "maps": [{"socket": "Base Color", "image": "linked"}]}]
        facts["images"] = [{"name": "linked", "packed": False,
                            "filepath": f"//T_Test_K_1_Ground_Diffuse_{link}.<UDIM>.png"}]
    stages = _ground_density_cli(tmp_path, monkeypatch, capsys, _ground_density_files(inventory), facts)
    assert stages["V007"]["status"] == "pass"
    assert [(f["name"], f["status"], f["observed"]) for f in stages["V007"]["findings"]] == [
        ("VPM maps", "pass", f"{3 * len(inventory)} PNG: names, 8-bit, sizes, alpha rules, sets, ERM order, DirectX green")]
    assert stages["V009"]["status"] == polygon_status
    density = {f["name"]: f for f in stages["V009"]["findings"]}
    poly = density["texel density per polygon"]
    assert poly["status"] == polygon_status, poly
    assert (poly["data"]["measured_polygons"], poly["data"].get("unmeasured_polygons", 0)) == counts
    if polygon_status == "fail":
        assert "min 327.68" in poly["observed"]
    for name, status, value in zip(("texel density", "texel density upper"), bounds[::2], bounds[1::2]):
        row = density[name]
        assert row["status"] == status, row
        assert row.get("measured") == (None if value is None else pytest.approx(value))
    coverage = density.get("texel density coverage")
    if counts[1]:
        name, tile = faces[-1]
        assert coverage is not None and coverage["status"] == "not_run"
        assert coverage["data"]["unmeasured_polygons"] == counts[1]
        assert name in coverage["observed"] and str(tile) in coverage["observed"]
    else:
        assert coverage is None
    uv = next(f for f in stages["V008"]["findings"] if f["name"] == "UV outside UDIM tile")
    assert uv["status"] == ("fail" if faces[-1][1] not in {t for _, t, _ in inventory} else "pass")


@pytest.mark.parametrize("case, v007", [("empty", "pass"), ("missing-diffuse", "fail"),
                                       ("duplicate", "fail"), ("truncated", "pass"), ("stale", "pass")])
def test_ground_zip_v009_rejects_unusable_binding(tmp_path, monkeypatch, capsys, case, v007):
    name = "T_Test_K_1_Ground_Diffuse_1.1001.png"
    files = _ground_density_files([] if case == "empty" else [(1, 1001, 2048), (2, 1001, 2048)])
    material = "M_Test_K_1_Ground_1"
    if case == "missing-diffuse":
        del files[name]
    elif case == "duplicate":
        files[name.replace("_1.1001", "_01.1001")] = files[name]
    elif case == "truncated":
        files[name] = files[name][:-12]  # remove IEND, retaining legacy V007 header/dimension evidence
    elif case == "stale":
        material += ".001"
    facts = rb(textured(name=f"{STEM}_Ground", material=material))
    stages = _ground_density_cli(tmp_path, monkeypatch, capsys, files, facts)
    assert stages["V007"]["status"] == v007
    assert stages["V009"]["status"] == "not_run"
    rows = {r["name"]: r for r in stages["V009"]["findings"]}
    assert rows["texel density per polygon"]["data"]["unmeasured_polygons"] == 1
    assert all(r["measured"] is None for r in rows.values())
    assert material in rows["texel density coverage"]["observed"]


@pytest.mark.parametrize("case, v008, v009", [("empty", "pass", "fail"), ("partial", "fail", "fail"),
                                            ("nan", "fail", "fail"), ("inf", "fail", "fail"),
                                            ("unsupported", "fail", "fail"), ("crossing", "fail", "not_run"),
                                            ("udim-alias", "fail", "not_run"), ("inclusive-min", "pass", "pass")])
def test_ground_zip_v009_does_not_mask_uv_evidence(tmp_path, monkeypatch, capsys, case, v008, v009):
    m = textured(name=f"{STEM}_Ground", material="M_Test_K_1_Ground_1")
    geom = m["face_geometry"]
    uv = [[0.25, 0.25], [0.5, 0.25], [0.5, 0.5], [0.25, 0.5]]  # exactly 512 px/m
    geom["polygon_uv"] = [uv]
    if case == "empty":
        geom["polygons"], geom["polygon_uv"], geom["vertices"] = [], [], []
    elif case == "partial":
        uv.pop()
    elif case in {"nan", "inf"}:
        uv[0][0] = float(case)
    elif case == "unsupported":
        uv[0] = [0.25, 0.25, 0.0]
    elif case == "crossing":
        uv[0][0] = 1.25
    elif case == "udim-alias":
        geom["polygon_uv"] = [[[u + 10, v - 1] for u, v in uv]]  # SINTEZ integer tile formula aliases 1001
    stages = _ground_density_cli(tmp_path, monkeypatch, capsys, _ground_density_files([(1, 1001, 2048)]), rb(m))
    assert stages["V007"]["status"] == "pass"
    assert stages["V009"]["status"] == v009
    assert next(r for r in stages["V008"]["findings"] if r["name"] == "UV outside UDIM tile")["status"] == v008
    if case == "inclusive-min":
        density = next(r for r in stages["V009"]["findings"] if r["name"] == "texel density")
        assert (density["measured"], density["threshold"], density["margin"]) == (512.0, 512, 0.0)


def _texture_archive_witness(tmp_path, monkeypatch, files, tile):
    monkeypatch.setattr(vp, 'readback', lambda *args, **kwargs: rb(textured(tile=tile, uv_side=0.375)))
    archive = _zip(tmp_path, files)
    report = vp.validate(archive, None, PROFILES, scene=True)
    st = {s.id: s for s in report.stages}
    with zipfile.ZipFile(archive) as z:
        print(f'validator members: {z.namelist()}')
    for stage, names in {'V007': {'texture address', 'duplicate map'}, 'V008': {'UDIM sequence'},
                         'V009': {'texel density', 'texel density coverage'}}.items():
        print(stage, [(f.name, f.status, f.observed) for f in st[stage].findings if f.name in names])
    return report, st


def test_package_foreign_triplet_cannot_fill_local_udim_gap(tmp_path, monkeypatch):
    files = good_files()
    names = []
    for kind in ('Diffuse', 'ERM', 'Normal'):
        local = files[f'T_Test_K_1_{kind}_1.1001.png']
        files[f'T_Test_K_1_{kind}_1.1003.png'] = local
        foreign = f'T_Test_K_1_Annex_{kind}_1.1002.png'
        files[foreign] = _solid_diffuse(2048) if kind == 'Diffuse' else local
        names.append(foreign)
    report, st = _texture_archive_witness(tmp_path, monkeypatch, files, 1002)
    assert report.exit_code == 1
    assert {f.evidence for f in st['V007'].findings if f.name == 'texture address' and f.status == 'fail'} == set(names)
    assert [(f.status, f.observed) for f in st['V008'].findings if f.name == 'UDIM sequence'] == [
        ('fail', 'slot 1: [1001, 1003]'),
    ]
    assert st['V009'].status == 'not_run'
    assert any(f.name == 'texel density coverage' and f.status == 'not_run' and '1002' in f.observed
               for f in st['V009'].findings)


@pytest.mark.parametrize('foreign_address', ['A_Foreign', 'Z_Foreign', 'Test_K_1_Annex'])
@pytest.mark.parametrize('foreign_slot', ['1', '01'])
def test_package_foreign_diffuse_never_shadows_local_diffuse(tmp_path, monkeypatch, foreign_address, foreign_slot):
    files = good_files()
    files['T_Test_K_1_Diffuse_1.1001.png'] = _solid_diffuse(2048)
    foreign = f'T_{foreign_address}_Diffuse_{foreign_slot}.1001.png'
    files[foreign] = _solid_diffuse(4096)
    report, st = _texture_archive_witness(tmp_path, monkeypatch, files, 1001)
    assert report.exit_code == 1
    assert [(f.name, f.status, f.evidence) for f in st['V007'].findings] == [
        ('texture address', 'fail', foreign),
        ('map set', 'fail', f'T_{foreign_address}: slot 1'),
    ]
    assert [(f.status, f.observed) for f in st['V008'].findings if f.name == 'UDIM sequence'] == [
        ('pass', 'slot 1: [1001]'),
    ]
    density = next(f for f in st['V009'].findings if f.name == 'texel density' and f.measured is not None)
    assert density.status == 'pass' and density.measured == pytest.approx(768)


# --- V001 PNG count 3..2100 (TEX-04, reg p.26 §1.2) ------------------------------------------------------------

def _zip(tmp_path, files, stem=STEM):
    package = tmp_path / f"{stem}.zip"
    with zipfile.ZipFile(package, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return package


def _png_count(tmp_path, files):
    report = vp.validate(_zip(tmp_path, files), None, PROFILES)
    st = {s.id: s for s in report.stages}
    return next((f.status for f in st["V001"].findings if f.name == "PNG count"), "pass")


def test_png_count_three_passes(tmp_path):
    assert _png_count(tmp_path, good_files()) == "pass"


def test_png_count_two_fails(tmp_path):
    files = good_files()
    del files["T_Test_K_1_Normal_1.1001.png"]
    assert _png_count(tmp_path, files) == "fail"


def test_png_count_2101_fails(tmp_path):
    files = good_files()
    tiny = png()
    for i in range(2098):  # 3 + 2098 = 2101 SYNTHETIC PNG members
        files[f"X_{i}.png"] = tiny
    assert _png_count(tmp_path, files) == "fail"


# --- DER-03 quad master (twinqa.master; [D021]) ----------------------------------------------------------------

def master_rb(*meshes, ok=True):
    return {"source": "C:/x/SM_Test_K_1_work.fbx", "readback_ok": ok, "meshes": list(meshes)}


def poly_mesh(name, polys, verts):
    degrees = {}
    for p in polys:
        degrees[str(len(p))] = degrees.get(str(len(p)), 0) + 1
    return {"name": name, "polygon_degrees": degrees, "face_geometry": {"vertices": verts, "polygons": polys}}


def quads(*sides):
    verts, polys, x = [], [], 0.0
    for side in sides:
        base = len(verts)
        verts += _quad(x, side)
        polys.append([base, base + 1, base + 2, base + 3])
        x += side + 1.0
    return verts, polys


def master_status(kind, *meshes):
    return {f.name: f.status for f in master_findings(master_rb(*meshes), kind)}


def test_master_all_quads_under_4m_pass():
    verts, polys = quads(3.9, 1.0)
    got = master_status("vpm", poly_mesh("SM_Test_K_1_Main", polys, verts))
    assert got["master quads"] == "pass" and got["master quad size"] == "pass"


def test_master_triangle_passes_and_reports_d312():
    verts = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    got = master_findings(master_rb(poly_mesh("SM_Test_K_1_Main", [[0, 1, 2]], verts)), "npm")[0]
    assert got.status == "pass"
    assert got.data["objects"] == [{
        "name": "SM_Test_K_1_Main", "status": "pass", "faces": 1,
        "triangles": 1, "triangle_share": 1.0, "quads": 0,
        "ngons": 0, "ngon_face_ids": [],
    }]
    assert "SM_Test_K_1_Main" in got.observed and "triangle_share" in got.observed


def test_master_ngon_fails_with_object_local_face_id():
    verts, polys = quads(1.0)
    verts.append([0, 0.5, 0])
    polys += [[0, 1, 2], [0, 1, 2, 3, 4]]
    got = master_findings(master_rb(poly_mesh("A", polys, verts)), "npm")[0]
    assert got.status == "fail"
    assert got.data["objects"][0]["triangles"] == 1
    assert got.data["objects"][0]["triangle_share"] == 1 / 3
    assert got.data["objects"][0]["ngon_face_ids"] == [3]


def test_master_generated_histograms_match_shared_core():
    from adapters.max.agr_tools.master_topology_core import check
    from itertools import product

    for triangles, quads_count, ngons in product(range(4), repeat=3):
        if triangles + quads_count + ngons == 0:
            continue
        degrees = [3] * triangles + [4] * quads_count + [5] * ngons
        meshes = [{"name": "Original.Name", "polygon_degrees": {
            str(d): degrees.count(d) for d in set(degrees)}}]
        finding = master_findings(master_rb(*meshes), "npm")[0]
        expected = check([{"name": "Original.Name", "face_degrees": degrees}])
        expected["objects"][0].pop("ngon_face_ids")  # histograms have no face order
        assert finding.status == expected["status"]
        assert finding.data["objects"] == expected["objects"]
        if triangles == ngons == 0:
            assert "all quads" in finding.observed


def test_master_empty_and_malformed_inventories_fail_closed():
    for histogram in ({}, {"4": 0}, {"3": -1}, {"3": float("nan")},
                      {"4": float("inf")}, {"2": 1}, {"unsupported": 1}, {"4": True},
                      {3.5: 1}, {True: 1}):
        got = master_findings(master_rb({"name": "A", "polygon_degrees": histogram}), "npm")[0]
        assert got.status == "fail", histogram
    assert master_findings(master_rb(), "npm")[0].status == "fail"
    assert master_findings(master_rb({"name": "A"}), "npm")[0].status == "fail"
    mesh = {"name": "A", "polygon_degrees": {"4": 1}}
    assert master_findings(master_rb(mesh, mesh), "npm")[0].status == "fail"
    mesh["face_geometry"] = {"polygons": [[0, 1, 2]]}
    assert master_findings(master_rb(mesh), "npm")[0].status == "fail"


def test_master_fresh_process_outside_repository(tmp_path):
    import subprocess
    import sys

    code = ('from twinqa.master import master_findings; '
            'r = master_findings({"readback_ok": True, "meshes": '
            '[{"name": "A", "polygon_degrees": {"3": 1}}]}, "npm")[0]; '
            'assert r.status == "pass"; assert r.data["objects"][0]["triangles"] == 1')
    result = subprocess.run([sys.executable, "-c", code], cwd=tmp_path,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_master_triangle_size_uses_unchanged_side_boundaries():
    from dt_ai.ops.inv_texel import VPM

    for side, status in ((1.0, "pass"), (VPM.review_side_m, "pass"),
                         (3.95, "review"), (VPM.hard_side_m, "review"), (4.01, "fail")):
        verts = [[0, 0, 0], [side, 0, 0], [side / 2, side / 2, 0]]
        got = master_status("vpm", poly_mesh("A", [[0, 1, 2]], verts))
        assert got["master quads"] == "pass"
        assert got["master quad size"] == status


def test_master_quad_over_4m_fails_and_padded_band_is_review():
    verts, polys = quads(4.5)
    assert master_status("vpm", poly_mesh("A", polys, verts))["master quad size"] == "fail"
    verts, polys = quads(3.95)  # between the padded side 3.9375 m and one tile 4.0 m
    assert master_status("vpm", poly_mesh("A", polys, verts))["master quad size"] == "review"


def test_master_npm_has_no_size_gate():
    verts, polys = quads(10.0)
    assert master_status("npm", poly_mesh("A", polys, verts))["master quads"] == "pass"


def test_master_ucx_ignored_and_degenerate_fails():
    ucx = poly_mesh("UCX_SM_Test_K_1_Main_001", [[0, 1, 2]], [[0, 0, 0], [9, 0, 0], [0, 9, 0]])
    flat = poly_mesh("A", [[0, 1, 2, 3]], [[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]])
    got = master_status("vpm", flat, ucx)
    assert got["master quads"] == "pass" and got["master quad size"] == "fail"


def test_master_unreadable_fails():
    assert {f.status for f in master_findings(master_rb(ok=False), "vpm")} == {"fail"}


def test_package_scene_without_master_leaves_master_not_run(monkeypatch, tmp_path):
    monkeypatch.setattr(vp, "readback", lambda path, blender=None, timeout=600: rb(mesh()))
    report = vp.validate(_zip(tmp_path, good_files()), None, PROFILES, scene=True)
    st = {s.id: s for s in report.stages}
    assert statuses({"V003": st["V003"].findings}, "V003")["master quads"] == "not_run"
    assert report.exit_code != 0


def test_package_scene_with_master_reads_it_back(monkeypatch, tmp_path):
    verts, polys = quads(4.5)
    work = tmp_path / "SM_Test_K_1_work.fbx"
    work.write_bytes(b"SYNTHETIC")

    def fake(path, blender=None, timeout=600):
        return master_rb(poly_mesh("SM_Test_K_1_Main", polys, verts)) if path == work else rb(mesh())

    monkeypatch.setattr(vp, "readback", fake)
    report = vp.validate(_zip(tmp_path, good_files()), None, PROFILES, scene=True, master=work)
    st = {s.id: s for s in report.stages}
    got = statuses({"V003": st["V003"].findings}, "V003")
    assert got["master quads"] == "pass" and got["master quad size"] == "fail"
    assert any("master readback" in n for n in report.notes)


def test_master_without_scene_is_noted_unused(tmp_path):
    work = tmp_path / "w.fbx"
    work.write_bytes(b"SYNTHETIC")
    report = vp.validate(_zip(tmp_path, good_files()), None, PROFILES, master=work)
    assert any("unused" in n for n in report.notes)


# --- MainGlass object and materials (#1029; DER-18/19; reg 2.8-2.8.2) ------------------------------------------

def glass_status(*meshes, stem="SM_Test_K_1"):
    return {f.name: f.status for f in main_glass_findings(list(meshes), stem, f"{stem}.fbx")}


def test_main_and_glass_with_glass_material_pass():
    got = glass_status(mesh(), mesh(name="SM_Test_K_1_MainGlass", materials=("M_Test_K_1_MainGlass_1",)))
    assert got == {"MainGlass object": "pass", "MainGlass materials": "pass"}


def test_main_without_glass_is_review_never_pass():
    # reg 2.8: glass is mandatory where the building has glazing; a building without glazing is valid
    assert glass_status(mesh()) == {"MainGlass object": "review"}


def test_glass_with_wrong_material_fails():
    got = glass_status(mesh(), mesh(name="SM_Test_K_1_MainGlass", materials=("M_Test_K_1_Main_1",)))
    assert got["MainGlass materials"] == "fail"


def test_glass_with_eighth_material_fails():
    mats = tuple(f"M_Test_K_1_MainGlass_{i}" for i in range(1, 9))
    assert glass_status(mesh(), mesh(name="SM_Test_K_1_MainGlass", materials=mats))["MainGlass materials"] == "fail"


def test_glass_materials_missing_from_readback_is_review():
    glass = mesh(name="SM_Test_K_1_MainGlass")
    del glass["materials"]
    assert glass_status(mesh(), glass)["MainGlass materials"] == "review"


def test_glass_check_reaches_v012_for_vpm_oks_only():
    oks = scene_findings(rb(mesh()), "vpm", "oks", PROFILES.vpm)
    assert statuses(oks, "V012")["MainGlass object"] == "review"
    ground = scene_findings(rb(mesh(name="SM_Test_K_1_Ground")), "vpm", "ground", PROFILES.vpm)
    assert "MainGlass object" not in statuses(ground, "V012")


# --- V008 glass tile [D221]: all glass UVs in 1001 whatever the number of glass materials (conflict #47) ---------

def test_glass_with_two_materials_on_1002_fails_v008():
    glass = mesh(name="SM_Test_K_1_MainGlass", tiles=(1001, 1002),
                 materials=("M_Test_K_1_MainGlass_1", "M_Test_K_1_MainGlass_2"))
    found = scene_findings(rb(mesh(), glass), "vpm", "oks", PROFILES.vpm)
    assert statuses(found, "V008")["glass tile"] == "fail"


# --- Look-finished checks: decor embed [D199] and edge-loop continuity [D200] (report-only) -------------------

def _face_mesh(name, verts, polys):
    degrees = {}
    for p in polys:
        degrees[str(len(p))] = degrees.get(str(len(p)), 0) + 1
    return {"name": name, "polygon_degrees": degrees, "face_geometry": {"vertices": verts, "polygons": polys}}


def look_status(*meshes, kind="vpm"):
    return {f.name: f.status for f in master_findings(master_rb(*meshes), kind)}


FACADE = [[0, 0, 0], [4, 0, 0], [4, 4, 0], [0, 4, 0]]


def test_decor_touching_facade_passes_d199():
    main = _face_mesh("SM_Test_K_1_Main", FACADE, [[0, 1, 2, 3]])
    arch = _face_mesh("SM_Test_K_1_Arch", [[1, 1, 0], [2, 1, 0], [2, 2, 0], [1, 2, 0]], [[0, 1, 2, 3]])
    assert look_status(main, arch)["decor embed"] == "pass"


def test_decor_floating_standoff_is_review_never_fail_d199():
    main = _face_mesh("SM_Test_K_1_Main", FACADE, [[0, 1, 2, 3]])
    arch = _face_mesh("SM_Test_K_1_Arch", [[1, 1, 0.006], [2, 1, 0.006], [2, 2, 0.006], [1, 2, 0.006]],
                      [[0, 1, 2, 3]])
    assert look_status(main, arch)["decor embed"] == "review"


def test_decor_without_face_geometry_is_not_run_never_pass_d199():
    main = _face_mesh("SM_Test_K_1_Main", FACADE, [[0, 1, 2, 3]])
    bare = {"name": "SM_Test_K_1_Arch", "polygon_degrees": {"4": 1}}
    assert look_status(main, bare)["decor embed"] == "not_run"


def test_edge_loop_clean_grid_passes_d200():
    verts = [[x, y, 0.0] for y in range(3) for x in range(3)]
    polys = [[0, 1, 4, 3], [1, 2, 5, 4], [3, 4, 7, 6], [4, 5, 8, 7]]
    assert look_status(_face_mesh("SM_Test_K_1_Main", verts, polys))["edge loop continuity"] == "pass"


def test_edge_loop_t_junction_is_review_never_fail_d200():
    verts = [[0, 0, 0], [4, 0, 0], [4, 4, 0], [0, 4, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]]
    polys = [[0, 1, 2, 3], [0, 4, 5, 6]]
    assert look_status(_face_mesh("SM_Test_K_1_Main", verts, polys))["edge loop continuity"] == "review"


# --- Ground skirt >= 1 m [GND-03] (blocking) ----------------------------------------------------------------

def _ground_face_mesh(name, verts, polys, materials=None):
    m = mesh(name=name, tris=len(polys), degrees={"3": len(polys)})
    fg = {"vertices": verts, "polygons": polys}
    if materials is not None:
        fg["polygon_material"] = materials
    m["face_geometry"] = fg
    return m


def _skirt_finding(verts, polys, kind="npm", materials=None):
    found = scene_findings(rb(_ground_face_mesh("SM_Test_Ground", verts, polys, materials)), kind, "ground",
                           PROFILES.npm if kind == "npm" else PROFILES.vpm)
    return next(f for f in found["V003"] if f.name == "ground skirt depth")


FLAT = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]]
FLAT_POLYS = [[0, 1, 2], [0, 2, 3]]
SKIRT = FLAT + [[0, 0, -1], [1, 0, -1], [1, 1, -1], [0, 1, -1]]
SKIRT_POLYS = [[0, 1, 2], [0, 2, 3], [0, 4, 5], [0, 5, 1], [1, 5, 6], [1, 6, 2],
               [2, 6, 7], [2, 7, 3], [3, 7, 4], [3, 4, 0]]


def test_ground_skirt_flat_no_skirt_fails_gnd03():
    assert _skirt_finding(FLAT, FLAT_POLYS).status == "fail"


def test_ground_skirt_exactly_one_metre_passes_gnd03():
    f = _skirt_finding(SKIRT, SKIRT_POLYS)
    assert f.status == "pass" and f.measured == pytest.approx(1.0)


def test_ground_skirt_just_under_one_metre_fails_gnd03():
    verts = FLAT + [[0, 0, -0.999], [1, 0, -0.999], [1, 1, -0.999], [0, 1, -0.999]]
    assert _skirt_finding(verts, SKIRT_POLYS).status == "fail"


def test_ground_skirt_non_finite_coord_fails_gnd03():
    verts = [v[:] for v in SKIRT]
    verts[4][2] = float("nan")
    assert _skirt_finding(verts, SKIRT_POLYS).status == "fail"


def test_ground_skirt_without_face_data_is_not_run_gnd03():
    found = scene_findings(rb(mesh(name="SM_Test_Ground")), "npm", "ground", PROFILES.npm)
    assert next(f for f in found["V003"] if f.name == "ground skirt depth").status == "not_run"


def test_ground_skirt_vpm_ground_also_checked():
    found = scene_findings(rb(_ground_face_mesh("SM_Test_Ground", SKIRT, SKIRT_POLYS)), "vpm", "ground",
                           PROFILES.vpm)
    assert next(f for f in found["V003"] if f.name == "ground skirt depth").status == "pass"


def test_ground_skirt_absent_for_oks():
    found = scene_findings(rb(_ground_face_mesh("SM_Test_K_1_Main", FLAT, FLAT_POLYS)), "npm", "oks",
                           PROFILES.npm)
    assert "ground skirt depth" not in {f.name for f in found["V003"]}


# --- UCX vs MAF/Flora intersection [FLO-15, MAF-22] (blocking) --------------------------------------------

BOX_TRIS = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
            (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]


def _box_verts(lo, hi):
    return [[hi[0] if i & 4 else lo[0], hi[1] if i & 2 else lo[1], hi[2] if i & 1 else lo[2]] for i in range(8)]


def _ucx_box(name, lo, hi):
    m = mesh(name=name, tris=12)
    m["hull"] = {"verts": _box_verts(lo, hi), "tris": [list(t) for t in BOX_TRIS]}
    return m


def _maf_mesh(name, lo, hi):
    m = mesh(name=name, tris=12)
    m["face_geometry"] = {"vertices": _box_verts(lo, hi), "polygons": [list(t) for t in BOX_TRIS]}
    return m


def _ucx_maf_status(ucx_lo, ucx_hi, maf_lo, maf_hi, name="SM_Test_GroundEl"):
    ground = mesh(name="SM_Test_Ground", materials=["M_Ground"])
    found = scene_findings(rb(ground, _ucx_box("UCX_SM_Test_Ground_001", ucx_lo, ucx_hi),
                              _maf_mesh(name, maf_lo, maf_hi)), "vpm", "ground", PROFILES.vpm)
    return next(f.status for f in found["V010"] if f.name == "UCX vs MAF/Flora intersection")


@pytest.mark.parametrize("suffix", ["GroundEl", "GroundElGlass", "Flora"])
def test_ucx_wholly_inside_element_fails_1129(suffix):
    assert _ucx_maf_status((0.3, 0.3, 0.3), (0.7, 0.7, 0.7),
                           (0, 0, 0), (1, 1, 1), name=f"SM_Test_{suffix}") == "fail"


def test_ucx_open_element_cannot_certify_no_containment_1129():
    from twinqa.scene import _ucx_maf_flora_finding

    maf = _maf_mesh("SM_Test_GroundEl", (0, 0, 0), (1, 1, 1))
    maf["face_geometry"]["polygons"].pop()
    ucx = _ucx_box("UCX_SM_Test_Ground_001", (0.3, 0.3, 0.3), (0.7, 0.7, 0.7))
    finding = _ucx_maf_flora_finding([ucx], [maf], "synthetic")[0]
    assert finding.status == "not_run"
    assert "SM_Test_GroundEl" in finding.observed


@pytest.mark.parametrize("offset", [0.0, -7.0, 1234.0])
@pytest.mark.parametrize("zlo,zhi,expected", [(0.02, 0.08, "pass"), (0.02, 0.1, "pass"),
                                               (0.05, 0.15, "fail"), (0.3, 0.7, "fail")])
def test_ucx_containment_band_generated_1129(offset, zlo, zhi, expected):
    for x in (0.15, 0.4, 0.65):
        assert _ucx_maf_status((offset + x, 0.3, zlo), (offset + x + 0.1, 0.6, zhi),
                               (offset, 0, 0), (offset + 1, 1, 1)) == expected


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("split", [False, True])
def test_ucx_containment_winding_and_fbx_split_vertices_1129(reverse, split):
    from twinqa.scene import _ucx_maf_flora_finding

    maf = _maf_mesh("SM_Test_Flora", (0, 0, 0), (1, 1, 1))
    shape = maf["face_geometry"]
    if reverse:
        shape["polygons"] = [p[::-1] if i % 2 else p for i, p in enumerate(shape["polygons"])]
    if split:
        shape["vertices"] = [shape["vertices"][i] for p in shape["polygons"] for i in p]
        shape["polygons"] = [list(range(i, i + 3)) for i in range(0, 36, 3)]
    ucx = _ucx_box("UCX_SM_Test_Ground_001", (0.3, 0.3, 0.3), (0.7, 0.7, 0.7))
    before = copy.deepcopy((ucx, maf))
    for _ in range(2):
        finding = _ucx_maf_flora_finding([ucx, ucx], [maf, maf], "synthetic")[0]
        assert finding.status == "fail"
    assert (ucx, maf) == before


@pytest.mark.parametrize("lo,hi,expected", [((-1, -1, -1), (2, 2, 2), "fail"),
                                           ((1, 0.3, 0.3), (1.4, 0.7, 0.7), "pass"),
                                           ((1.01, 0.3, 0.3), (1.4, 0.7, 0.7), "pass")])
def test_ucx_containment_reverse_and_touch_controls_1129(lo, hi, expected):
    assert _ucx_maf_status(lo, hi, (0, 0, 0), (1, 1, 1)) == expected


def test_ucx_open_coverage_does_not_hide_proven_containment_1129():
    from twinqa.scene import _ucx_maf_flora_finding

    closed = _maf_mesh("closed_Flora", (0, 0, 0), (1, 1, 1))
    opened = _maf_mesh("open_GroundEl", (0, 0, 0), (1, 1, 1))
    opened["face_geometry"]["polygons"].pop()
    ucx = _ucx_box("UCX_SM_Test_Ground_001", (0.3, 0.3, 0.3), (0.7, 0.7, 0.7))
    finding = _ucx_maf_flora_finding([ucx, mesh(name="UCX_unsupported")], [opened, closed], "synthetic")[0]
    assert finding.status == "fail"
    assert "closed_Flora" in finding.observed


def test_ucx_inside_cavity_is_not_inside_element_volume_1129():
    from twinqa.scene import _ucx_maf_flora_finding

    maf = _maf_mesh("hollow_GroundEl", (0, 0, 0), (3, 3, 3))
    inner = _maf_mesh("inner", (0.5, 0.5, 0.5), (2.5, 2.5, 2.5))["face_geometry"]
    maf["face_geometry"]["vertices"] += inner["vertices"]
    maf["face_geometry"]["polygons"] += [[i + 8 for i in p[::-1]] for p in inner["polygons"]]
    ucx = _ucx_box("UCX_SM_Test_Ground_001", (1, 1, 1), (2, 2, 2))
    assert _ucx_maf_flora_finding([ucx], [maf], "synthetic")[0].status == "pass"


def _open_quad(name, corners):
    m = mesh(name=name, tris=2)
    m["face_geometry"] = {"vertices": [list(c) for c in corners], "polygons": [[0, 1, 2], [0, 2, 3]]}
    return m


# Tilted open card z == y over x, y in [0, 2]: its AABB is a 3D box, its surface encloses nothing.
_TILTED = ((0, 0, 0), (2, 0, 0), (2, 2, 2), (0, 2, 2))


def test_ucx_far_open_flora_passes_1192():
    from twinqa.scene import _ucx_maf_flora_finding

    far = _open_quad("SM_Far_Flora", ((50, 0, 0.5), (51, 0, 0.5), (51, 1, 0.5), (50, 1, 0.5)))
    ucx = _ucx_box("UCX_SM_Test_Ground_001", (0, 0, 0), (1, 1, 1))
    assert _ucx_maf_flora_finding([ucx], [far], "synthetic")[0].status == "pass"


def test_ucx_vertex_inside_open_mesh_aabb_is_not_run_1192():
    from twinqa.scene import _ucx_maf_flora_finding

    card = _open_quad("SM_Card_Flora", _TILTED)
    ucx = _ucx_box("UCX_SM_Test_Ground_001", (1.5, 0.5, 0.2), (1.7, 0.7, 0.4))  # below the card, inside AABB
    finding = _ucx_maf_flora_finding([ucx], [card], "synthetic")[0]
    assert finding.status == "not_run"
    assert "SM_Card_Flora" in finding.observed and "open" in finding.observed
    assert "without measurable geometry" not in finding.observed


def test_ucx_open_mesh_named_once_for_many_pieces_1192():
    from twinqa.scene import _ucx_maf_flora_finding

    card = _open_quad("SM_Card_Flora", _TILTED)
    other = _open_quad("SM_Other_GroundEl", tuple((x + 10, y, z) for x, y, z in _TILTED))
    ucx = [_ucx_box(f"UCX_SM_Test_Ground_00{i}", (0.2 + 0.5 * i, 0.5, 0.2), (0.4 + 0.5 * i, 0.7, 0.4))
           for i in range(3)]
    ucx.append(_ucx_box("UCX_SM_Test_Ground_009", (11.5, 0.5, 0.2), (11.7, 0.7, 0.4)))
    observed = _ucx_maf_flora_finding(ucx, [card, other], "synthetic")[0].observed
    assert observed.count("SM_Card_Flora") == 1
    assert observed.count("SM_Other_GroundEl") == 1
    assert observed.count("2 MAF/Flora") == 1


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_ucx_nonfinite_far_open_flora_never_passes_1192(bad):
    from twinqa.scene import _ucx_maf_flora_finding

    far = _open_quad("SM_Far_Flora", ((50, 0, 0.5), (51, 0, bad), (51, 1, 0.5), (50, 1, 0.5)))
    ucx = _ucx_box("UCX_SM_Test_Ground_001", (0, 0, 0), (1, 1, 1))
    finding = _ucx_maf_flora_finding([ucx], [far], "synthetic")[0]
    assert finding.status == "not_run" and "SM_Far_Flora" in finding.observed


def test_ucx_vertex_on_open_mesh_aabb_face_cannot_be_contained_1192():
    """Exactly at the AABB face: a boundary point is never strictly inside the volume (touch exempt)."""
    from twinqa.scene import _ucx_maf_flora_finding

    card = _open_quad("SM_Card_Flora", _TILTED)
    ucx = _ucx_box("UCX_SM_Test_Ground_001", (2, 0.5, 0.2), (2.2, 0.7, 0.4))  # x == AABB max
    assert _ucx_maf_flora_finding([ucx], [card], "synthetic")[0].status == "pass"
    inside = _ucx_box("UCX_SM_Test_Ground_001", (1.999, 0.5, 0.2), (2.2, 0.7, 0.4))
    assert _ucx_maf_flora_finding([inside], [card], "synthetic")[0].status == "not_run"


@pytest.mark.parametrize("seed", range(40))
def test_ucx_aabb_prefilter_matches_full_containment_1192(seed):
    """Probe: the AABB prefilter never changes a closed-mesh verdict (fail stays fail, pass stays pass)."""
    import random

    from twinqa.scene import _ucx_maf_flora_finding

    rnd = random.Random(seed)
    lo = [rnd.uniform(-3, 3) for _ in range(3)]
    hi = [c + rnd.uniform(0.3, 2) for c in lo]
    a = [rnd.uniform(-4, 4) for _ in range(3)]
    b = [c + rnd.uniform(0.05, 1) for c in a]
    inside = all(l < x and y < h for l, x, y, h in zip(lo, a, b, hi)) and a[2] > lo[2] + 0.1
    status = _ucx_maf_flora_finding([_ucx_box("UCX_SM_T_Ground_001", a, b)],
                                    [_maf_mesh("SM_T_GroundEl", lo, hi)], "synthetic")[0].status
    disjoint = any(x > h or y < l for l, x, y, h in zip(lo, a, b, hi))
    if inside:
        assert status == "fail"
    elif disjoint:
        assert status == "pass"
    else:
        assert status in ("pass", "fail")


def test_ucx_covering_maf_fails_flo15():
    assert _ucx_maf_status((0, 0, 0), (1, 1, 1), (0.2, 0.2, 0.5), (0.8, 0.8, 1.5)) == "fail"


def test_ucx_below_maf_passes_flo15():
    assert _ucx_maf_status((0, 0, -1), (1, 1, -0.001), (0, 0, 0), (1, 1, 1)) == "pass"


def test_ucx_covering_flora_fails_flo15():
    assert _ucx_maf_status((0, 0, 0), (1, 1, 1), (0.2, 0.2, 0.5), (0.8, 0.8, 1.5),
                           name="SM_Test_Flora") == "fail"


def test_ucx_maf_flora_absent_for_oks():
    found = scene_findings(rb(mesh(), _ucx_box("UCX_SM_Test_K_1_Main_001", (0, 0, 0), (1, 1, 1))),
                           "vpm", "oks", PROFILES.vpm)
    assert "UCX vs MAF/Flora intersection" not in {f.name for f in found["V010"]}


def test_ucx_maf_flora_unsupported_hull_is_not_run_never_pass():
    ground = mesh(name="SM_Test_Ground", materials=["M_Ground"])
    bare_ucx = mesh(name="UCX_SM_Test_Ground_001")  # no hull -> not_run, never pass
    found = scene_findings(rb(ground, bare_ucx, _maf_mesh("SM_Test_GroundEl", (0, 0, 0), (1, 1, 1))),
                           "vpm", "ground", PROFILES.vpm)
    assert next(f for f in found["V010"] if f.name == "UCX vs MAF/Flora intersection").status == "not_run"


def test_ucx_maf_flora_never_fails_when_ucx_strictly_below():
    """Invariant probe: a UCX piece strictly below the MAF/Flora bbox never fails the check."""
    cases = 0
    for dz in (0.001, 0.01, 0.1, 0.5, 1.0):
        assert _ucx_maf_status((0, 0, -1 - dz), (1, 1, -dz), (0, 0, 0), (1, 1, 1)) == "pass"
        cases += 1
    assert cases == 5


# --- Reviewer round-1 P1 regressions ---------------------------------------------------------------


def test_ucx_seated_maf_sunk_10cm_passes_flo15():
    # UCX top flush with the ground surface; _GroundEl sunk 10 cm per [D095] -> the sunk band is
    # exempt from coverage, so this must not fail.
    assert _ucx_maf_status((0, 0, -1), (1, 1, 0), (0.2, 0.2, -0.1), (0.8, 0.8, 1)) == "pass"


def test_ucx_seated_flora_sunk_10cm_passes_flo15():
    # Same seating, _Flora sunk 10 cm per [D100].
    assert _ucx_maf_status((0, 0, -1), (1, 1, 0), (0.2, 0.2, -0.1), (0.8, 0.8, 1),
                           name="SM_Test_Flora") == "pass"


def test_ucx_thin_slab_through_maf_fails_flo15():
    # A thin UCX slab crossing the MAF interior has no MAF vertex inside it, but it intersects the
    # MAF mesh; the hull-triangle SAT test must catch it.
    assert _ucx_maf_status((0.4, -1, 0.4), (0.6, 2, 0.6), (0, 0, 0), (1, 1, 1)) == "fail"


def test_ucx_maf_without_face_geometry_is_not_run_names_mesh_flo15():
    ground = mesh(name="SM_Test_Ground", materials=["M_Ground"])
    bare = mesh(name="SM_Test_GroundEl")  # no face_geometry
    found = scene_findings(rb(ground, _ucx_box("UCX_SM_Test_Ground_001", (0, 0, 0), (1, 1, 1)), bare),
                           "vpm", "ground", PROFILES.vpm)
    f = next(f for f in found["V010"] if f.name == "UCX vs MAF/Flora intersection")
    assert f.status == "not_run"
    assert "SM_Test_GroundEl" in f.observed


def test_ucx_maf_empty_vertices_is_not_run_flo15():
    ground = mesh(name="SM_Test_Ground", materials=["M_Ground"])
    empty = mesh(name="SM_Test_GroundEl")
    empty["face_geometry"] = {"vertices": [], "polygons": [[0, 1, 2]]}
    found = scene_findings(rb(ground, _ucx_box("UCX_SM_Test_Ground_001", (0, 0, 0), (1, 1, 1)), empty),
                           "vpm", "ground", PROFILES.vpm)
    f = next(f for f in found["V010"] if f.name == "UCX vs MAF/Flora intersection")
    assert f.status == "not_run"


def test_ucx_maf_non_finite_vertices_is_not_run_flo15():
    ground = mesh(name="SM_Test_Ground", materials=["M_Ground"])
    bad = mesh(name="SM_Test_GroundEl")
    bad["face_geometry"] = {"vertices": [[0, 0, float("nan")], [1, 0, 0], [1, 1, 0]], "polygons": [[0, 1, 2]]}
    found = scene_findings(rb(ground, _ucx_box("UCX_SM_Test_Ground_001", (0, 0, 0), (1, 1, 1)), bad),
                           "vpm", "ground", PROFILES.vpm)
    f = next(f for f in found["V010"] if f.name == "UCX vs MAF/Flora intersection")
    assert f.status == "not_run"


def test_ground_skirt_sloped_quad_without_skirt_fails_gnd03():
    # 2 m of relief but no perimeter extrusion: the old total-Z-extent measure passed this; the
    # perimeter-drop measure must fail it (GND-03).
    verts = [[0, 0, 0], [10, 0, 0], [10, 10, 2], [0, 10, 2]]
    polys = [[0, 1, 2], [0, 2, 3]]
    assert _skirt_finding(verts, polys).status == "fail"


def test_ground_skirt_sloped_surface_with_skirt_passes_gnd03():
    # A sloped surface WITH a 1 m vertical skirt passes: the drop is measured at the perimeter
    # corners, not the whole Z-extent (surface z 2..4 -> skirt bottom z 1..3 -> drop 1 m).
    verts = [[0, 0, 2], [10, 0, 2], [10, 10, 4], [0, 10, 4],
             [0, 0, 1], [10, 0, 1], [10, 10, 3], [0, 10, 3]]
    f = _skirt_finding(verts, SKIRT_POLYS)
    assert f.status == "pass" and f.measured == pytest.approx(1.0)


def test_ground_skirt_partial_skirt_fails_gnd03():
    # Round-2 P1: a skirt on two sides (y=0, y=10) leaves the x=0 and x=10 perimeter edges
    # uncovered, yet every convex-hull corner still carries a 1 m drop. The per-edge measure
    # must see the two bare perimeter edges and fail.
    verts = [[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0],
             [0, 0, -1], [10, 0, -1], [10, 10, -1], [0, 10, -1]]
    polys = [[0, 1, 2], [0, 2, 3],            # top surface
             [0, 4, 5], [0, 5, 1],            # y=0 skirt
             [2, 6, 7], [2, 7, 3]]            # y=10 skirt
    f = _skirt_finding(verts, polys)
    assert f.status == "fail" and f.measured == pytest.approx(0.0)


def test_ground_skirt_judges_every_ground_mesh_names_worst():
    # Round-2 P1: S_Ground has a full 1 m skirt, T_Ground is a bare flat quad. The check must
    # judge BOTH Ground meshes and fail naming T_Ground (the worst), never stop at the first.
    s = _ground_face_mesh("SM_Test_S_Ground", SKIRT, SKIRT_POLYS)
    t = _ground_face_mesh("SM_Test_T_Ground", [[20, 0, 0], [30, 0, 0], [30, 10, 0], [20, 10, 0]],
                          [[0, 1, 2], [0, 2, 3]])
    found = scene_findings(rb(s, t), "npm", "ground", PROFILES.npm)
    f = next(f for f in found["V003"] if f.name == "ground skirt depth")
    assert f.status == "fail"
    assert "T_Ground" in f.observed


# #1133 case 1: a skirt whose ONE bottom edge spans several collinear perimeter edges of a
# subdivided surface. Grid (0,0,0)-(10,10,0), 4x4 quads; perimeter walked corner to corner.

def _grid_4x4():
    n, step = 4, 2.5
    verts = [[x * step, y * step, 0.0] for y in range(n + 1) for x in range(n + 1)]
    polys = [[y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x]
             for y in range(n) for x in range(n)]
    idx = lambda x, y: y * (n + 1) + x  # noqa: E731
    sides = [[idx(k, 0) for k in range(n + 1)], [idx(n, k) for k in range(n + 1)],
             [idx(n - k, n) for k in range(n + 1)], [idx(0, n - k) for k in range(n + 1)]]
    return verts, polys, sides


def _fan_skirt(depth, last_span=1.0):
    """One bottom edge per side, fanned to the side's top vertices (``last_span`` < 1: the last
    side's bottom edge covers only that fraction of the side, from its first corner)."""
    verts, polys, sides = _grid_4x4()
    for i, side in enumerate(sides):
        span = last_span if i == len(sides) - 1 else 1.0
        a, b = verts[side[0]], verts[side[-1]]
        end = [a[0] + (b[0] - a[0]) * span, a[1] + (b[1] - a[1]) * span]
        b0, b1 = len(verts), len(verts) + 1
        verts += [[a[0], a[1], -depth], [end[0], end[1], -depth]]
        polys.append([b0, b1, side[-1]])
        for k in range(len(side) - 1, 0, -1):
            polys.append([b0, side[k], side[k - 1]])
    return verts, polys


def test_ground_skirt_one_bottom_edge_spans_collinear_perimeter_edges_passes_1133():
    verts, polys = _fan_skirt(1.0)
    f = _skirt_finding(verts, polys)
    assert f.status == "pass" and f.measured == pytest.approx(1.0)


def test_ground_skirt_per_edge_skirt_on_subdivided_surface_passes_1133():
    verts, polys, sides = _grid_4x4()
    for side in sides:
        base = len(verts)
        verts += [[verts[v][0], verts[v][1], -1.0] for v in side]
        for k in range(len(side) - 1):
            polys.append([side[k + 1], side[k], base + k, base + k + 1])
    f = _skirt_finding(verts, polys)
    assert f.status == "pass" and f.measured == pytest.approx(1.0)


def test_ground_skirt_subdivided_surface_without_skirt_fails_1133():
    verts, polys, _ = _grid_4x4()
    f = _skirt_finding(verts, polys)
    assert f.status == "fail" and f.measured == pytest.approx(0.0)


def test_ground_skirt_spanning_half_metre_fails_1133():
    verts, polys = _fan_skirt(0.5)
    f = _skirt_finding(verts, polys)
    assert f.status == "fail" and f.measured == pytest.approx(0.5)


def test_ground_skirt_spanning_bottom_edge_covering_half_a_side_fails_1133():
    # fail-closed: the bottom edge of one side stops half way; the rest of that side has no skirt
    verts, polys = _fan_skirt(1.0, last_span=0.5)
    f = _skirt_finding(verts, polys)
    assert f.status == "fail" and f.measured == pytest.approx(0.0)


def _hole_ground_1133(depth=1.0, skirt_sides=4):
    """Synthetic 9x9 surface, 3x3 building cut, one spanning bottom edge per side."""
    n = 9
    verts = [[x, y, 0.0] for y in range(n + 1) for x in range(n + 1)]
    idx = lambda x, y: y * (n + 1) + x  # noqa: E731
    polys = [[idx(x, y), idx(x + 1, y), idx(x + 1, y + 1), idx(x, y + 1)]
             for y in range(n) for x in range(n) if not (3 <= x < 6 and 3 <= y < 6)]
    sides = [[idx(k, 0) for k in range(n + 1)], [idx(n, k) for k in range(n + 1)],
             [idx(n - k, n) for k in range(n + 1)], [idx(0, n - k) for k in range(n + 1)]]
    for side in sides[:skirt_sides]:
        a, b = verts[side[0]], verts[side[-1]]
        b0, b1 = len(verts), len(verts) + 1
        verts += [[a[0], a[1], -depth], [b[0], b[1], -depth]]
        polys.append([b0, b1, side[-1]])
        for k in range(len(side) - 1, 0, -1):
            polys.append([b0, side[k], side[k - 1]])
    return verts, polys


def test_ground_skirt_outer_only_with_building_hole_passes_1133():
    # Combines case 2 (unskirted hole) with case 1 (spanning skirt-bottom edges).
    verts, polys = _hole_ground_1133()
    finding = _skirt_finding(verts, polys)
    assert finding.status == "pass"
    assert finding.measured == pytest.approx(1.0)


@pytest.mark.parametrize("depth,expected", [(0.0, "fail"), (0.5, "fail"), (0.999, "fail"),
                                            (1.0, "pass"), (1.25, "pass")])
@pytest.mark.parametrize("offset,rotate", [(0.0, False), (0.0, True), (1_000_000.0, False),
                                           (1_000_000.0, True)])
def test_ground_skirt_hole_generated_threshold_transforms_1133(depth, expected, offset, rotate):
    verts, polys = _hole_ground_1133(depth)
    verts = [[offset + (-y if rotate else x), offset + (x if rotate else y), z]
             for x, y, z in verts]
    # Reorder faces and cyclically rotate their starting vertices; neither changes rings.
    polys = [p[1:] + p[:1] for p in reversed(polys)]
    finding = _skirt_finding(verts, polys)
    assert finding.status == expected
    assert finding.measured == pytest.approx(depth)


@pytest.mark.parametrize("skirt_sides", range(4))
def test_ground_skirt_hole_never_hides_missing_outer_side_1133(skirt_sides):
    verts, polys = _hole_ground_1133(skirt_sides=skirt_sides)
    finding = _skirt_finding(verts, polys)
    assert finding.status == "fail"
    assert finding.measured == pytest.approx(0.0)


@pytest.mark.parametrize("inside_hole", [False, True])
@pytest.mark.parametrize("depth,expected", [(0.0, "fail"), (1.0, "pass")])
def test_ground_skirt_every_disconnected_component_checked_1133(inside_hole, depth, expected):
    verts, polys = _hole_ground_1133()
    # A second independent 1x1 component, either outside the first or inside its hole.
    x = 4.0 if inside_hole else 20.0
    base = len(verts)
    verts += [[x, x, 0], [x + 1, x, 0], [x + 1, x + 1, 0], [x, x + 1, 0],
              [x, x, -depth], [x + 1, x, -depth], [x + 1, x + 1, -depth], [x, x + 1, -depth]]
    polys += [[base + i for i in p] for p in
              [[0, 1, 2, 3], [1, 0, 4, 5], [2, 1, 5, 6], [3, 2, 6, 7], [0, 3, 7, 4]]]
    finding = _skirt_finding(verts, polys)
    assert finding.status == expected
    assert finding.measured == pytest.approx(depth)


def _skirt_step_island_1693(step=0.006, depth=1.001, defect=None, side=1):
    plot = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    hole = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
    verts = [[x, y, z] for ring, z in ((plot, 0), (hole, 0), (hole, step), (plot, -depth))
             for x, y in ring]
    polys = [[8, 9, 10, 11], [15, 14, 13, 12]]
    if defect == "detached":
        verts.extend(verts[4:8])  # coincident XY and Z, but distinct vertex indices
    for a in range(4):
        b = (a + 1) % 4
        apron = [a, b, b + 4, a + 4]
        wall = [a + 4, b + 4, b + 8, a + 8]
        polys.extend([apron, [a + 12, b + 12, b, a]])
        if defect == "detached":
            wall[:2] = [a + 16, b + 16]
            if a == 0:
                polys.append([19, 18, 17, 16])  # close the detached island independently
        if a == side:
            if defect == "missing":
                continue
            if defect == "hanging":
                wall[:2] = [len(verts), len(verts) + 1]
                verts.extend([[*hole[k], step / 2] for k in (a, b)])
            if defect == "nonmanifold":
                polys.append(wall[:])
            if defect in ("split", "offset_split"):
                # Two landing edges must jointly cover one rim edge. An offset midpoint
                # preserves edge welding but invalidates collinearity of the landing.
                x, y = ((hole[a][k] + hole[b][k]) / 2 for k in range(2))
                if defect == "offset_split":
                    x += 0.01 * (hole[a][1] - hole[b][1])
                    y += 0.01 * (hole[b][0] - hole[a][0])
                apron.insert(3, len(verts))
                wall.insert(1, len(verts))
                verts.append([x, y, 0])
        polys.append(wall if step > 0 else wall[::-1])
    return verts, polys


@pytest.mark.parametrize("step,depth,defect,status,measured", [
    pytest.param(0.006, 1.001, None, "pass", 1.001, id="raised"),
    pytest.param(-0.006, 1.001, None, "pass", 1.001, id="sunken"),
    pytest.param(0.006, 0.999, None, "fail", 0.999, id="short-outer"),
    pytest.param(0.006, 1.0, None, "pass", 1.0, id="at-minimum"),
    pytest.param(0.006, 1.001, "missing", "fail", 0.006, id="missing-wall"),
    pytest.param(0.006, 1.001, "detached", "fail", 0.006, id="detached"),
    pytest.param(0.006, 1.001, "hanging", "fail", 0.006, id="hanging-wall"),
    pytest.param(0.006, 1.001, "nonmanifold", "fail", 0.006, id="duplicate-wall"),
    pytest.param(0.006, 1.001, "split", "pass", 1.001, id="split-landing"),
    pytest.param(0.006, 1.001, "offset_split", "fail", 0.0, id="offset-landing"),
])
def test_ground_skirt_step_island_1693(step, depth, defect, status, measured):
    f = _skirt_finding(*_skirt_step_island_1693(step, depth, defect))
    assert f.status == status and f.measured == pytest.approx(measured)


@pytest.mark.parametrize("low,high,status,measured", [
    (1.001, 1.001, "pass", 1.001), (0.999, 1.001, "fail", 0.999), (1.001, 0.999, "fail", 0.999),
])
def test_ground_skirt_half_plane_step_1693(low, high, status, measured):
    # Closed shell: the step and the outer skirts share the vertical end edges.
    step = 0.006
    verts = [[-1, -1, 0], [0, -1, 0], [0, 1, 0], [-1, 1, 0],
             [0, -1, step], [1, -1, step], [1, 1, step], [0, 1, step],
             [-1, -1, -low], [0, -1, -1.001], [1, -1, step - high],
             [1, 1, step - high], [0, 1, -1.001], [-1, 1, -low]]
    polys = [[0, 1, 2, 3], [4, 5, 6, 7], [1, 4, 7, 2],
             [8, 9, 1, 0], [9, 10, 5, 4, 1], [10, 11, 6, 5],
             [11, 12, 2, 7, 6], [12, 13, 3, 2], [13, 8, 0, 3],
             [8, 13, 12, 11, 10, 9]]
    f = _skirt_finding(verts, polys)
    assert f.status == status and f.measured == pytest.approx(measured)


@pytest.mark.parametrize("side", range(4))
@pytest.mark.parametrize("defect", ["split", "missing", "hanging", "nonmanifold", "offset_split"])
def test_ground_skirt_step_transformed_and_reordered_1693(side, defect):
    verts, polys = _skirt_step_island_1693(defect=defect, side=side)
    verts = [[1_000_000 - y, -1_000_000 + x, z] for x, y, z in verts]
    polys = [p[1:] + p[:1] for p in reversed(polys)]
    f = _skirt_finding(verts, polys)
    status, depth = {"split": ("pass", 1.001), "offset_split": ("fail", 0.0)}.get(defect, ("fail", 0.006))
    assert f.status == status and f.measured == pytest.approx(depth)


def test_ground_skirt_multiple_holes_excluded_1133():
    verts, polys = _hole_ground_1133()
    # Remove a second, separate inner cell without altering outer skirts.
    polys.remove([11, 12, 22, 21])
    finding = _skirt_finding(verts, polys)
    assert finding.status == "pass"
    assert finding.measured == pytest.approx(1.0)


def test_ground_skirt_boundary_connected_cut_is_not_inner_hole_1133():
    verts, polys = _hole_ground_1133()
    # Connect the building cut to the exterior; the bare channel edges are now outer.
    for y in range(3):
        polys.remove([10 * y + 3, 10 * y + 4, 10 * (y + 1) + 4, 10 * (y + 1) + 3])
    finding = _skirt_finding(verts, polys)
    assert finding.status == "fail"
    assert finding.measured == pytest.approx(0.0)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_ground_skirt_hole_nonfinite_input_fails_1133(bad):
    verts, polys = _hole_ground_1133()
    verts[44][2] = bad  # even an unused vertex inside the hole must not bypass validation
    assert _skirt_finding(verts, polys).status == "fail"


def test_ground_skirt_branched_boundary_not_exempted_as_hole_1133():
    verts, polys = _hole_ground_1133()
    # A triangle touching the hole at a vertex makes its ring ambiguous.
    base = len(verts)
    verts += [[3.5, 3, 0], [3, 3.5, 0]]
    polys.append([33, base, base + 1])
    assert _skirt_finding(verts, polys).status == "fail"


def _add_skirt_1224(verts, polys, ring, depth, n_edges=None):
    n = len(ring)
    for k in range(n if n_edges is None else n_edges):
        a, b = ring[k], ring[(k + 1) % n]
        a_, b_ = len(verts), len(verts) + 1
        verts += [[verts[a][0], verts[a][1], -depth], [verts[b][0], verts[b][1], -depth]]
        polys.append([b, a, a_, b_])


def _pinch_squares_1224(depth=1.0, welded=True, skirt_edges=None):
    """Two unit squares (0,0)-(1,1) and (1,1)-(2,2) sharing the corner (1,1), each with a skirt."""
    verts = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [2, 1, 0], [2, 2, 0], [1, 2, 0]]
    corner = 2
    if not welded:
        verts.append([1, 1, 0])
        corner = 7
    a, b = [0, 1, 2, 3], [corner, 4, 5, 6]
    polys = [a[:], b[:]]
    _add_skirt_1224(verts, polys, a, depth)
    _add_skirt_1224(verts, polys, b, depth, skirt_edges)
    return verts, polys


@pytest.mark.parametrize("welded", [True, False])
@pytest.mark.parametrize("depth,expected", [(0.0, "fail"), (0.999, "fail"), (1.0, "pass"), (1.5, "pass")])
@pytest.mark.parametrize("offset,rotate", [(0.0, False), (0.0, True), (1_000_000.0, False),
                                           (1_000_000.0, True)])
def test_ground_skirt_pinch_vertex_shared_by_two_rings_1224(welded, depth, expected, offset, rotate):
    verts, polys = _pinch_squares_1224(depth, welded)
    verts = [[offset + (-y if rotate else x), offset + (x if rotate else y), z] for x, y, z in verts]
    polys = [p[1:] + p[:1] for p in reversed(polys)]
    finding = _skirt_finding(verts, polys)
    assert finding.status == expected
    assert finding.measured == pytest.approx(depth)


@pytest.mark.parametrize("skirt_edges", range(4))
def test_ground_skirt_pinch_partial_skirt_still_fails_1224(skirt_edges):
    verts, polys = _pinch_squares_1224(1.0, True, skirt_edges)
    finding = _skirt_finding(verts, polys)
    assert finding.status == "fail"
    assert finding.measured == pytest.approx(0.0)


def _hole_touching_outer_1224(depth=1.0, skirt_hole=False, outer_edges=None):
    """A 4x4 square with a triangular hole (2,0)-(3,1)-(1,1) touching the outer ring at (2,0)."""
    verts = [[0, 0, 0], [2, 0, 0], [4, 0, 0], [4, 4, 0], [0, 4, 0], [3, 1, 0], [1, 1, 0]]
    polys = [[0, 1, 6], [1, 2, 5], [2, 3, 5], [5, 3, 4, 6], [0, 6, 4]]
    _add_skirt_1224(verts, polys, [0, 1, 2, 3, 4], depth, outer_edges)
    if skirt_hole:
        _add_skirt_1224(verts, polys, [1, 6, 5], depth)
    return verts, polys


@pytest.mark.parametrize("skirt_hole", [False, True])
@pytest.mark.parametrize("depth,expected", [(0.0, "fail"), (0.999, "fail"), (1.0, "pass")])
@pytest.mark.parametrize("offset,rotate", [(0.0, False), (1_000_000.0, True)])
def test_ground_skirt_hole_touching_outer_at_vertex_excluded_1224(skirt_hole, depth, expected,
                                                                   offset, rotate):
    verts, polys = _hole_touching_outer_1224(depth, skirt_hole)
    verts = [[offset + (-y if rotate else x), offset + (x if rotate else y), z] for x, y, z in verts]
    polys = [p[1:] + p[:1] for p in reversed(polys)]
    finding = _skirt_finding(verts, polys)
    assert finding.status == expected
    assert finding.measured == pytest.approx(depth)


@pytest.mark.parametrize("outer_edges", range(5))
def test_ground_skirt_hole_touching_outer_never_hides_missing_side_1224(outer_edges):
    verts, polys = _hole_touching_outer_1224(1.0, False, outer_edges)
    finding = _skirt_finding(verts, polys)
    assert finding.status == "fail"
    assert finding.measured == pytest.approx(0.0)


def test_ground_skirt_unbalanced_boundary_vertex_fails_closed_1224():
    # Edge (0,1) is shared by three faces, so vertex 0 has two incoming and one outgoing
    # boundary edge: real non-manifold input stays fail-closed.
    verts = [[0, 0, 0], [1, 0, 0], [0.5, 1, 0], [0.5, -1, 0], [0.5, 0.5, 0]]
    polys = [[0, 1, 2], [1, 0, 3], [0, 1, 4]]
    assert _skirt_finding(verts, polys).status == "fail"


def test_ground_skirt_pinch_overlapping_outgoing_directions_fail_closed_1224():
    # Two outgoing boundary edges leave the shared vertex in the same XY direction (overlapping
    # faces): the next edge is ambiguous, so the check fails closed even with full skirts.
    verts, polys = _pinch_squares_1224(1.0)
    base = len(verts)
    verts += [[0.5, 1, 0], [0.75, 0.5, 0]]
    tri = [2, base, base + 1]
    polys.append(tri)
    _add_skirt_1224(verts, polys, tri, 1.0)
    assert _skirt_finding(verts, polys).status == "fail"


def _step_band_ground(skirt_sides=4):
    """A 10x10 quad Ground with a closed ~76 deg interior step band (a raised 4x4 plateau) and a
    1 m skirt on the outer boundary. ``skirt_sides`` < 4 removes one side of the skirt."""
    verts = []

    def V(x, y, z):
        verts.append([x, y, z])
        return len(verts) - 1

    a = V(0, 0, 0); b = V(10, 0, 0); c = V(10, 10, 0); d = V(0, 10, 0)
    a_ = V(0, 0, -1); b_ = V(10, 0, -1); c_ = V(10, 10, -1); d_ = V(0, 10, -1)
    e = V(4, 4, 0); f = V(6, 4, 0); g = V(6, 6, 0); h = V(4, 6, 0)
    i = V(4.5, 4.5, 2); j = V(5.5, 4.5, 2); k = V(5.5, 5.5, 2); l = V(4.5, 5.5, 2)
    polys, mats = [], []

    def add(p, m):
        polys.append(p)
        mats.append(m)

    tile = "M_Ground_Tile"
    for q in ([a, b, f, e], [b, c, g, f], [c, d, h, g], [d, a, e, h]):
        add([q[0], q[1], q[2]], tile)
        add([q[0], q[2], q[3]], tile)
    for q in ([e, f, j, i], [f, g, k, j], [g, h, l, k], [h, e, i, l]):
        add([q[0], q[1], q[2]], tile)
        add([q[0], q[2], q[3]], tile)
    add([i, j, k], tile)
    add([i, k, l], tile)
    for q in ([a, b, b_, a_], [b, c, c_, b_], [c, d, d_, c_], [d, a, a_, d_])[:skirt_sides]:
        add([q[0], q[1], q[2]], "M_Ground_Skirt")
        add([q[0], q[2], q[3]], "M_Ground_Skirt")
    return verts, polys, mats


def _tilted_skirt_ground(lean):
    """A flat 10x10 quad with a full skirt whose walls lean outward by ``lean`` (XY), giving each
    skirt face an upward normal ratio ~ ``lean``. ``lean`` < 1e-4 keeps the skirt-bottom XY inside
    the 0.1 mm pairing tolerance so the drop still measures 1 m."""
    verts = []

    def V(x, y, z):
        verts.append([x, y, z])
        return len(verts) - 1

    t0 = V(0, 0, 0); t1 = V(10, 0, 0); t2 = V(10, 10, 0); t3 = V(0, 10, 0)
    s0 = V(-lean, -lean, -1); s1 = V(10 + lean, -lean, -1)
    s2 = V(10 + lean, 10 + lean, -1); s3 = V(-lean, 10 + lean, -1)
    polys, mats = [], []

    def add(p, m):
        polys.append(p)
        mats.append(m)

    add([t0, t1, t2], "M_Ground_Tile")
    add([t0, t2, t3], "M_Ground_Tile")
    for q in ([t0, t1, s1, s0], [t1, t2, s2, s1], [t2, t3, s3, s2], [t3, t0, s0, s3]):
        add([q[0], q[1], q[2]], "M_Ground_Skirt")
        add([q[0], q[2], q[3]], "M_Ground_Skirt")
    return verts, polys, mats


def test_ground_skirt_steep_interior_step_band_passes_gnd03():
    # A closed ~76 deg interior step band is surface, not perimeter: its rim must not detour the
    # outer loop. The full 1 m skirt then makes every outer edge drop 1 m.
    verts, polys, mats = _step_band_ground()
    f = _skirt_finding(verts, polys, materials=mats)
    assert f.status == "pass" and f.measured == pytest.approx(1.0)


def test_ground_skirt_steep_step_band_skirt_removed_one_side_fails_gnd03():
    # Same ground with one skirt side removed: the bare outer edge still fails (unchanged behaviour).
    verts, polys, mats = _step_band_ground(skirt_sides=3)
    f = _skirt_finding(verts, polys, materials=mats)
    assert f.status == "fail" and f.measured == pytest.approx(0.0)


def test_ground_skirt_float_noise_tilted_skirt_stays_skirt_gnd03():
    # A *_Skirt wall tilted by float noise (nz/|n| ~ 1e-9) must stay a skirt, not become surface:
    # the full skirt still measures a 1 m drop.
    verts, polys, mats = _tilted_skirt_ground(lean=1e-9)
    f = _skirt_finding(verts, polys, materials=mats)
    assert f.status == "pass" and f.measured == pytest.approx(1.0)


def test_ground_skirt_upward_skirt_face_excluded_by_material_gnd03():
    # Material guard: a flat upward face (nz/|n| = 1) named *_Skirt is excluded from the surface
    # even though the geometry alone (nz > eps*|n|) would admit it.
    verts = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]]
    polys = [[0, 1, 2], [0, 2, 3]]
    assert _skirt_finding(verts, polys).status == "fail"  # geometry alone: surface, no skirt
    assert _skirt_finding(verts, polys, materials=["M_Ground_Skirt"] * 2).status == "not_run"


def test_ground_skirt_partial_polygon_material_fails_gnd03():
    # fail-closed: a polygon_material list shorter than the polygons is partial input, an error,
    # never a silent pass (it must not crash and must not default the missing faces to non-skirt).
    verts, polys, _ = _step_band_ground()
    f = _skirt_finding(verts, polys, materials=["M_Ground_Tile"] * (len(polys) - 1))
    assert f.status == "fail"


def test_edge_loop_100x100_grid_runtime_bounded_d200():
    import time

    n = 100
    verts = [[x, y, 0.0] for y in range(n + 1) for x in range(n + 1)]
    polys = [[y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x]
             for y in range(n) for x in range(n)]
    mesh_ = _face_mesh("SM_Test_K_1_Main", verts, polys)
    start = time.perf_counter()
    got = edge_loop_findings([mesh_], "grid.fbx")
    elapsed = time.perf_counter() - start
    assert got[0].status == "pass"
    assert elapsed < 5.0
