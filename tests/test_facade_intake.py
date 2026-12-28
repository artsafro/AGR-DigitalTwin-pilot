"""Pattern: new-case. Cross-format controls for the facade diagnostic command."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

import ezdxf
import pytest

from dt_ai.cli.agr import main

pytestmark = pytest.mark.usefixtures("admitted_writer_fixture")


def drawing(path):
    doc = ezdxf.new("R2018", units=4)
    for layer, x, y, w, h in [("WALL", 100, 500, 3000, 2000), ("WIN", 1100, 1000, 1000, 1000)]:
        doc.layers.add(layer)
        doc.modelspace().add_lwpolyline(
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs={"layer": layer}
        )
    doc.saveas(path)
    return path


def request(source):
    return {
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "panels": {
            "south": {
                "outward": [0, -1],
                "origin_m": [0, 0, 0],
                "depth_m": 0.3,
                "layers": {"wall": "WALL", "window": "WIN"},
            }
        },
        "materials": {"wall": 1, "reveal": 6},
        "windows": {"inset_m": 0.05, "columns": 2, "rows": 1},
    }


def run(source, config, target):
    path = target.with_suffix(".json")
    path.write_text(json.dumps(config))
    return main(["facade", str(source), str(target), "--request", str(path)])


def test_cad_to_parameterized_wall(tmp_path):
    src = drawing(tmp_path / "elevation.dxf")
    cfg, out = request(src), tmp_path / "result"
    assert run(src, cfg, out) == 0
    assert cfg["sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()
    report = json.loads((out / "report.json").read_bytes())
    assert report["delivery_passed"] is False
    assert report["checks"][0]["net_area_m2"] == pytest.approx(5)
    assert report["checks"][0]["volume_m3"] == pytest.approx(1.5)
    assert report["checks"][0]["panes"] == 2
    mesh = json.loads((out / "mesh.json").read_bytes())
    assert len(mesh["meshes"]) == 2
    assert run(src, cfg, out) == 2


def synthetic_ifc(tmp_path, prefix=None):
    import importlib.util

    pytest.importorskip("ifcopenshell")
    path = Path(__file__).resolve().parents[1] / "experiments/revit-ifc-offline-intake/pilot.py"
    module = importlib.util.spec_from_file_location("pilot", path)
    pilot = importlib.util.module_from_spec(module)
    module.loader.exec_module(pilot)
    source = tmp_path / "rotated.ifc"
    pilot.generate(pilot.Spec.model_validate(pilot.mini_spec()), prefix, source)
    model = pilot.ifcopenshell.open(str(source))
    host = model.by_type("IfcRelVoidsElement")[0].RelatingBuildingElement
    cfg = request(source)
    cfg["panels"] = {host.GlobalId: {"outward": [0.5, -(3**0.5) / 2]}}
    return source, cfg


@pytest.mark.parametrize("prefix", [None, "MILLI"])
def test_rotated_ifc(tmp_path, prefix):
    src, cfg = synthetic_ifc(tmp_path, prefix)
    out = tmp_path / "result"
    assert run(src, cfg, out) == 0
    (panel,) = json.loads((out / "panels.json").read_bytes())
    assert panel["origin_m"] == pytest.approx([17, -11, 2])
    assert panel["size_m"] == pytest.approx([10, 0.4, 3])
    assert panel["openings"][0]["rect_m"] == pytest.approx([1, 0.9, 2.5, 2.4])
    assert panel["openings"][0]["kind"] == "void"


@pytest.mark.parametrize("fault", ["hash", "columns", "extra", "drop", "depth", "normal", "unknown", "inset"])
def test_bad_request_never_publishes(tmp_path, fault):
    src = drawing(tmp_path / "elevation.dxf")
    cfg = request(src)
    panel = cfg["panels"]["south"]
    if fault == "hash":
        cfg["sha256"] = "0" * 64
    elif fault == "columns":
        cfg["windows"]["columns"] = True
    elif fault == "extra":
        panel["layers"].pop("window")
    elif fault == "drop":
        cfg["drop_layers"] = {"WIN": "already used"}
    elif fault == "depth":
        panel["depth_m"] = 0.01
    elif fault == "normal":
        panel["outward"] = [0, 0]
    elif fault == "unknown":
        cfg["delivery_passed"] = True
    else:
        cfg["windows"]["inset_m"] = 0.5
    assert run(src, cfg, tmp_path / "out") == 2
    assert not (tmp_path / "out").exists()


def test_broken_and_overlapping_edges(tmp_path):
    src = drawing(tmp_path / "elevation.dxf")
    doc = ezdxf.readfile(src)
    doc.modelspace().add_line((1100, 1000), (2100, 1000), dxfattribs={"layer": "WIN"})
    doc.saveas(src)
    assert run(src, request(src), tmp_path / "out") == 2


def test_door_reaches_floor_and_panel_is_rotated(tmp_path):
    src = drawing(tmp_path / "door.dxf")
    doc = ezdxf.readfile(src)
    doc.layers.add("DOOR")
    ring = [(200, 500), (1000, 500), (1000, 2200), (200, 2200)]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        doc.modelspace().add_line(a, b, dxfattribs={"layer": "DOOR"})
    doc.saveas(src)
    cfg = request(src)
    panel = cfg["panels"]["south"]
    panel.update(outward=[1, 0], origin_m=[3, 2, 7])
    panel["layers"]["door"] = "DOOR"
    out = tmp_path / "generated"
    assert run(src, cfg, out) == 0
    (check,) = json.loads((out / "report.json").read_bytes())["checks"]
    assert check["net_area_m2"] == pytest.approx(5 - 0.8 * 1.7)
    assert check["panes"] == 2
    before = json.loads((out / "mesh.json").read_bytes())
    assert before["meshes"][0]["vertices"][0] == pytest.approx([3, 2, 7])
    cfg["windows"].update(columns=1, rows=3)
    other = tmp_path / "alternative"
    assert run(src, cfg, other) == 0
    after = json.loads((other / "mesh.json").read_bytes())
    assert before["meshes"][0] == after["meshes"][0]
    assert before["meshes"][1] != after["meshes"][1]


def test_inventory_never_builds_or_reuses_an_existing_target(tmp_path):
    src = drawing(tmp_path / "elevation.dxf")
    out = tmp_path / "inventory"
    cmd = ["facade", str(src), str(out)]
    assert main(cmd) == 0
    data = json.loads((out / "report.json").read_bytes())
    assert data["source_sha256"] == request(src)["sha256"]
    assert data["inventory"]["layers"] == {"WALL": 1, "WIN": 1}
    assert not (out / "mesh.json").exists()
    assert main(cmd) == 2


def test_wrong_face_normal_stops_even_for_a_valid_ifc(tmp_path):
    source, cfg = synthetic_ifc(tmp_path)
    next(iter(cfg["panels"].values()))["outward"] = [0, -1]
    assert run(source, cfg, tmp_path / "bad") == 2


@pytest.mark.acad
def test_cadcraft_dwg_equals_dxf(tmp_path):
    if not os.getenv("DT_CADCRAFT"):
        pytest.skip("CadCraft is optional")
    source = drawing(tmp_path / "original.dxf")
    dwg = tmp_path / "wall.dwg"
    root = Path(os.environ["DT_CADCRAFT"])
    (tmp_path / "cadcraft").symlink_to(root / "app", target_is_directory=True)
    converter = Path(__file__).resolve().parents[1] / "tools/source/cadcraft_convert.mjs"
    subprocess.run(
        ["node", converter, root / "tests/tools/cli/headless/cad.mjs", source, dwg, "dwg"],
        check=True,
        env=dict(os.environ, CADCRAFT_APPS=str(tmp_path)),
        timeout=120,
    )
    for file in (source, dwg):
        assert run(file, request(file), tmp_path / file.stem) == 0
    assert (tmp_path / "original/mesh.json").read_bytes() == (tmp_path / "wall/mesh.json").read_bytes()


def test_buildingsmart_reference(tmp_path):
    if not os.getenv("AGR_BSI_WALL"):
        pytest.skip("optional buildingSMART wall-with-opening-and-window.ifc")
    src = Path(os.environ["AGR_BSI_WALL"])
    cfg = request(src)
    assert cfg["sha256"] == "73b0e45d931d5dc13bfee5fdc7bd80f796526445458b2de74c4168d209097832"
    cfg["panels"] = {"3ZYW59sxj8lei475l7EhLU": {"outward": [0, -1]}}
    dxf = drawing(tmp_path / "equivalent.dxf")
    assert run(src, cfg, tmp_path / "ifc") == run(dxf, request(dxf), tmp_path / "dxf") == 0
    assert (tmp_path / "ifc/mesh.json").read_bytes() == (tmp_path / "dxf/mesh.json").read_bytes()


def _public_rvt_pair(folder):
    """Public Apache-2.0 fixture by puzzbobb, https://github.com/DrunkOnJava/rvt-rs/issues/356."""
    if not os.getenv("AGR_RVT_SAMPLE_DIR"):
        pytest.skip("optional paired Revit 2025 sample")
    for ext in ("rvt", "ifc"):
        src = Path(os.environ["AGR_RVT_SAMPLE_DIR"]) / ("12_Rooms_Door_Windows." + ext)
        cfg = request(src)
        normals = {
            "02wary0bzElhxpseKsHAAX": [0, 1],
            "02wary0bzElhxpseKsHAAc": [-1, 0],
            "02wary0bzElhxpseKsHAAd": [0, -1],
            "02wary0bzElhxpseKsHAAa": [1, 0],
        }
        cfg["panels"] = {key: {"outward": n} for key, n in normals.items()}
        assert run(src, cfg, folder / ext) == 0
    return folder / "rvt", folder / "ifc"


def test_public_revit_and_independent_export(tmp_path):
    import numpy as np

    rvt, ref = _public_rvt_pair(tmp_path)
    a, b = [json.loads((p / "mesh.json").read_bytes())["meshes"] for p in (rvt, ref)]
    assert len(a) == len(b) == 6
    for left, right in zip(a, b):
        assert left["material_ids"] == right["material_ids"]
        assert left["polygons"] == right["polygons"]
        np.testing.assert_allclose(left["vertices"], right["vertices"], rtol=0, atol=1e-6)
    assert json.loads((rvt / "report.json").read_bytes())["converter"]["support"] == "partial"


def test_before_gate_only_measurements_are_written(tmp_path, monkeypatch):
    monkeypatch.delenv("AGR_JOB", raising=False)
    src = drawing(tmp_path / "elevation.dxf")
    cfg = request(src)
    assert run(src, cfg, tmp_path / "blocked") == 2
    assert not (tmp_path / "blocked").exists()
    out = tmp_path / "measure"
    assert main(["facade", str(src), str(out), "--request", str(tmp_path / "blocked.json"), "--measure"]) == 0
    assert {p.name for p in out.iterdir()} == {"report.json", "panels.json", "building.json"}
    assert "meshes" not in json.loads((out / "building.json").read_bytes())
    assert json.loads((out / "report.json").read_bytes())["status"] == "measured"


@pytest.mark.blender
@pytest.mark.parametrize("family", ["drawing", "revit", "roof", "join", "npm"])
def test_facade_fbx_material_and_vertex_readback(tmp_path, admitted_writer_native, family):
    """Read every exported mesh through the same Blender importer used by the benchmark."""
    from collections import Counter
    import numpy as np

    blender = os.getenv("DT_BLENDER")
    if not blender:
        pytest.skip("requires DT_BLENDER")
    copy, env = admitted_writer_native
    if family in ("roof", "join"):
        folder = _public_plan(tmp_path, "08_LShapedHipRoof" if family == "roof" else "18_WallJoins", "rvt")
    elif family == "revit":
        folder, _ = _public_rvt_pair(tmp_path)
    else:
        src = drawing(tmp_path / "elevation.dxf")
        folder = tmp_path / "cad"
        params = request(src)
        if family == "npm":
            params.update(
                variant="npm",
                projections={
                    "south": [dict(kind="cornice", rect_m=[0, 1.8, 3, 2], depth_m=0.22, material=16)]
                },
            )
        assert run(src, params, folder) == 0
    export = copy("tools/export/export_mesh_blender.py")
    measure = copy("tools/source/measure_spec_blender.py")
    base = [
        blender,
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "2",
        "--python-exit-code",
        "1",
        "--python",
    ]
    fbx = folder / "facade.fbx"
    dump = folder / "readback.json"
    subprocess.run(
        base + [export, "--", folder / "mesh.json", folder / "facade.blend", fbx],
        env={**os.environ, **env},
        check=True,
        timeout=120,
    )
    subprocess.run(base + [measure, "--", fbx, dump], check=True, timeout=120)
    expected = json.loads((folder / "mesh.json").read_bytes())["meshes"]
    measured = json.loads(dump.read_bytes())["meshes"]
    assert len(expected) == len(measured)
    for part in expected:
        (actual,) = [m for m in measured if m["name"] == part["name"]]
        assert Counter(part["material_ids"]) == Counter(actual["material_ids"])
        assert len(actual["vertices"]) == len(part["vertices"])
        distance = np.linalg.norm(
            np.asarray(part["vertices"])[:, None] - np.asarray(actual["vertices"])[None, :], axis=2
        )
        assert max(distance.min(axis=0).max(), distance.min(axis=1).max()) < 1e-5


@pytest.mark.parametrize("fault", ["normal", "origin", "outside", "overlap"])
def test_measurement_rejects_invalid_geometry(tmp_path, fault):
    src = drawing(tmp_path / "wall.dxf")
    cfg = request(src)
    panel = cfg["panels"]["south"]
    if fault == "normal":
        panel["outward"] = [0, 0]
    elif fault == "origin":
        panel["origin_m"] = [1, 2]
    else:
        doc = ezdxf.readfile(src)
        x = 1700 if fault == "overlap" else 3200
        doc.modelspace().add_lwpolyline(
            [(x, 700), (x + 500, 700), (x + 500, 1700), (x, 1700)], close=True, dxfattribs={"layer": "WIN"}
        )
        doc.saveas(src)
        cfg = request(src)
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps(cfg))
    out = tmp_path / "schedule"
    assert main(["facade", str(src), str(out), "--measure", "--request", str(path)]) == 2
    assert not out.exists()


def test_wrong_cut_with_same_area():
    pytest.importorskip("ifcopenshell")
    import numpy as np
    from dt_ai.intake.facade_ifc import _profiles
    from dt_ai.geometry.facade import _wall

    panel = request(Path(__file__))["panels"]["south"]
    panel.update(size_m=[3, 0.3, 2], openings=[dict(id="a", rect_m=[1, 0.5, 2, 1.5])])
    points, faces, _, _ = _wall(panel, dict(wall=1, reveal=6))
    triangles = np.array([tri for a, b, c, d in faces for tri in ([a, b, c], [a, c, d])])
    _profiles(np.array(points), triangles, panel["size_m"], panel["openings"], 1.5)
    panel["openings"][0]["rect_m"] = [0.9, 0.5, 1.9, 1.5]
    with pytest.raises(ValueError, match="skin"):
        _profiles(np.array(points), triangles, panel["size_m"], panel["openings"], 1.5)


def test_sub_precision_edges_refuse_publication(tmp_path):
    src = drawing(tmp_path / "thin.dxf")
    doc = ezdxf.readfile(src)
    x = 1100.00000001
    doc.modelspace().add_lwpolyline(
        [(x, 2100), (2100, 2100), (2100, 2450), (x, 2450)], close=True, dxfattribs={"layer": "WIN"}
    )
    doc.saveas(src)
    cfg = request(src)
    cfg["panels"]["south"]["origin_m"] = [100, 200, 0]
    assert run(src, cfg, tmp_path / "out") == 2
    assert not (tmp_path / "out").exists()


def test_georeferenced_wall_can_be_rebased_without_losing_measurement(tmp_path):
    if not os.getenv("AGR_BSI_WALL"):
        pytest.skip("optional buildingSMART sample")
    ifc = pytest.importorskip("ifcopenshell")
    model = ifc.open(os.environ["AGR_BSI_WALL"])
    model[47].Location = model.createIfcCartesianPoint((456789012.0, 6789123012.0, 0.0))
    source = tmp_path / "large.ifc"
    model.write(str(source))
    cfg = request(source)
    cfg["panels"] = {"3ZYW59sxj8lei475l7EhLU": {"outward": [0, -1]}}
    assert run(source, cfg, tmp_path / "bad") == 2
    cfg["mesh_origin_m"] = [456789.012, 6789123.012, 0]
    out = tmp_path / "local"
    assert run(source, cfg, out) == 0
    (panel,) = json.loads((out / "panels.json").read_bytes())
    assert panel["origin_m"] == pytest.approx(cfg["mesh_origin_m"], abs=1e-7)
    wall = json.loads((out / "mesh.json").read_bytes())["meshes"][0]
    assert wall["vertices"][0] == pytest.approx([0, 0, 0], abs=1e-7)


def test_displaced_ifc_filling(tmp_path):
    if not os.getenv("AGR_BSI_WALL"):
        pytest.skip("optional buildingSMART sample")
    ifc = pytest.importorskip("ifcopenshell")
    model = ifc.open(os.environ["AGR_BSI_WALL"])
    model[105].Coordinates = (10000.0, 50.0, 0.0)
    source = tmp_path / "displaced.ifc"
    model.write(str(source))
    cfg = request(source)
    cfg["panels"] = {"3ZYW59sxj8lei475l7EhLU": {"outward": [0, -1]}}
    assert run(source, cfg, tmp_path / "bad") == 2
    assert not (tmp_path / "bad").exists()


def test_layer_array_is_not_a_mapping(tmp_path):
    src = drawing(tmp_path / "wall.dxf")
    cfg = request(src)
    cfg["panels"]["south"]["layers"] = ["wall"]
    assert run(src, cfg, tmp_path / "bad") == 2


@pytest.mark.parametrize("suffix", ["ifc", "dxf"])
def test_malformed_source_is_a_cli_error(tmp_path, suffix, capsys):
    if suffix == "ifc":
        pytest.importorskip("ifcopenshell")
    src = tmp_path / ("bad." + suffix)
    src.write_text("invalid")
    out = tmp_path / "result"
    assert main(["facade", str(src), str(out)]) == 2
    assert "facade:" in capsys.readouterr().err
    assert not out.exists()


def test_recognize_cad_and_rebuild_reviewed_model(tmp_path):
    src = drawing(tmp_path / "front.dxf")
    out = tmp_path / "auto"
    assert main(["facade", str(src), str(out), "--recognize"]) == 0
    cfg = json.loads((out / "selection.json").read_bytes())
    panel = cfg["panels"]["WALL"]
    assert panel["layers"] == {"wall": "WALL", "window": "WIN"}
    assert panel["depth_m"] is None and panel["outward"] is None
    assert not (out / "mesh.json").exists()
    panel.update(depth_m=0.3, origin_m=[0, 0, 0], outward=[0, -1])
    cfg.update(materials=request(src)["materials"], windows=request(src)["windows"])
    assert run(src, cfg, tmp_path / "one") == 0
    model = json.loads((tmp_path / "one/building.json").read_bytes())
    assert model["schema"] == "agr-building/1"
    model["parameters"]["panel_windows"] = {"WALL": {"columns": 1, "rows": 3, "inset_m": 0.05}}
    assert run(src, model, tmp_path / "two") == 0
    assert json.loads((tmp_path / "two/report.json").read_bytes())["checks"][0]["panes"] == 3
    model["measurements"][0]["size_m"][0] = 42
    assert run(src, model, tmp_path / "changed") == 2
    assert not (tmp_path / "changed").exists()


def test_gabled_cad_with_window(tmp_path):
    src = drawing(tmp_path / "gable.dxf")
    doc = ezdxf.readfile(src)
    wall = next(iter(doc.modelspace()))
    wall.set_points([(100, 500), (3100, 500), (3100, 2500), (1600, 3500), (100, 2500)])
    doc.saveas(src)
    assert run(src, request(src), tmp_path / "gable") == 0
    (check,) = json.loads((tmp_path / "gable/report.json").read_bytes())["checks"]
    assert check["net_area_m2"] == pytest.approx(6.5)
    assert check["volume_m3"] == pytest.approx(1.95)
    assert check["panes"] == 2


@pytest.mark.parametrize("ext", ["ifc", pytest.param("rvt", marks=pytest.mark.acad)])
def test_closed_plan_excludes_interior_wall(tmp_path, ext):
    if not os.getenv("AGR_RVT_SAMPLE_DIR"):
        pytest.skip("optional public Revit pair")
    src = Path(os.environ["AGR_RVT_SAMPLE_DIR"]) / ("12_Rooms_Door_Windows." + ext)
    out = tmp_path / "recognized"
    assert main(["facade", str(src), str(out), "--recognize"]) == 0
    cfg = json.loads((out / "selection.json").read_bytes())
    assert {k: v["outward"] for k, v in cfg["panels"].items()} == {
        "02wary0bzElhxpseKsHAAX": [0, 1],
        "02wary0bzElhxpseKsHAAc": [-1, 0],
        "02wary0bzElhxpseKsHAAd": [0, -1],
        "02wary0bzElhxpseKsHAAa": [1, 0],
    }
    assert len(json.loads((out / "report.json").read_bytes())["recognition"]["unselected"]) == 1
    cfg.update(materials=request(src)["materials"], windows=request(src)["windows"])
    assert run(src, cfg, tmp_path / "result") == 0
    assert len(json.loads((tmp_path / "result/building.json").read_bytes())["measurements"]) == 4


def _public_plan(tmp_path, name, ext):
    if not os.getenv("AGR_RVT_PLANS"):
        pytest.skip("optional public Revit plans")
    src = Path(os.environ["AGR_RVT_PLANS"]) / (name + "." + ext)
    inv = tmp_path / ("auto-" + ext)
    assert main(["facade", str(src), str(inv), "--recognize"]) == 0
    cfg = json.loads((inv / "selection.json").read_bytes())
    if name == "18_WallJoins":
        assert not cfg["panels"]
        normals = [[-1, 0], [0, 1], [0, 1], [-1, 0], [0, 1], [0, 1], [1, 0], [-1, 0], [0, 1]]
        ids = ["j2RN", "j2QP", "j2LT", "j2LY", "j2Kq", "j2IK", "j3j1", "j3h4", "j3gC"]
        cfg["panels"] = {"2VpzUchlvB1hGTuZt9" + k: {"outward": n} for k, n in zip(ids, normals, strict=True)}
    else:
        assert len(cfg["panels"]) == (6 if name == "08_LShapedHipRoof" else 4)
    cfg.update(materials=request(src)["materials"], windows=request(src)["windows"])
    assert run(src, cfg, tmp_path / ext) == 0
    return tmp_path / ext


@pytest.mark.acad
@pytest.mark.parametrize("name", ["01_Walls", "08_LShapedHipRoof", "13_Rooms_Stairs", "18_WallJoins"])
def test_paired_plan_volumes(tmp_path, name):
    import numpy as np

    def read(folder):
        checks = json.loads((folder / "report.json").read_bytes())["checks"]
        panels = json.loads((folder / "panels.json").read_bytes())
        return {
            p["id"]: [*p["origin_m"], *p["size_m"], c["volume_m3"], c["net_area_m2"]]
            for p, c in zip(panels, checks, strict=True)
        }

    a, b = [read(_public_plan(tmp_path, name, ext)) for ext in ["ifc", "rvt"]]
    assert a.keys() == b.keys()
    for key in a:
        np.testing.assert_allclose(a[key], b[key], rtol=0, atol=2e-6)


def test_building_variants_preserve_wall_and_verify_projections(tmp_path):
    src = drawing(tmp_path / "front.dxf")
    cfg = request(src)
    cfg["projections"] = {
        "south": [
            dict(kind="cornice", rect_m=[0, 1.8, 3, 2], depth_m=0.22, material=16),
            dict(kind="balcony_slab", rect_m=[0.5, 0.2, 2.5, 0.38], depth_m=1.2, material=1),
        ]
    }
    assert run(src, cfg, tmp_path / "vpm") == 0
    model = json.loads((tmp_path / "vpm/building.json").read_bytes())
    model["parameters"]["variant"] = "npm"
    model = json.loads(json.dumps(model, sort_keys=True))
    assert run(src, model, tmp_path / "npm") == 0
    full, simple = [json.loads((tmp_path / d / "mesh.json").read_bytes())["meshes"] for d in ("vpm", "npm")]
    assert full[0] == simple[0]
    assert len(full[1]["triangles"]) > len(simple[1]["triangles"]) == 2
    assert len(full) == 4
    assert min(y for _, y, _ in full[-1]["vertices"]) == pytest.approx(-1.2)
    cfg["projections"]["south"][0]["rect_m"] = [0, 1.3, 3, 2]
    assert run(src, cfg, tmp_path / "bad") == 2
    assert not (tmp_path / "bad").exists()


@pytest.mark.parametrize("prefix", [None, "MILLI"])
def test_rotated_storeys_are_recognized_separately(tmp_path, prefix):
    src, _ = synthetic_ifc(tmp_path, prefix)
    out = tmp_path / "recognition"
    assert main(["facade", str(src), str(out), "--recognize"]) == 0
    cfg = json.loads((out / "selection.json").read_bytes())
    assert len(cfg["panels"]) == 8, (out / "report.json").read_text()
    cfg.update(materials=request(src)["materials"], windows=request(src)["windows"])
    assert run(src, cfg, tmp_path / "generated") == 0
    model = json.loads((tmp_path / "generated/building.json").read_bytes())
    assert len({p["storey_id"] for p in model["measurements"]}) == 2
    assert run(src, model, tmp_path / "rebuilt") == 0
    assert (tmp_path / "generated/mesh.json").read_bytes() == (tmp_path / "rebuilt/mesh.json").read_bytes()


def test_ambiguous_layer_is_not_silently_dropped(tmp_path):
    src = drawing(tmp_path / "ambiguous.dxf")
    doc = ezdxf.readfile(src)
    doc.modelspace().add_line((0, 0), (1, 1), dxfattribs={"layer": "annotations"})
    doc.saveas(src)
    out = tmp_path / "suggestions"
    assert main(["facade", str(src), str(out), "--recognize"]) == 0
    assert "annotations" in json.loads((out / "report.json").read_bytes())["recognition"]["unselected"]
    assert run(src, request(src), tmp_path / "unsafe") == 2


def paired_drawing(tmp_path):
    doc = ezdxf.new("R2018", units=4)
    cfg = {}
    for name, offset in [("south", 0), ("east", 16000)]:

        def outline(role, points):
            layer = f"{name}_{role}"
            if layer not in doc.layers:
                doc.layers.add(layer)
            doc.modelspace().add_lwpolyline(
                [(offset + x, z) for x, z in points], close=True, dxfattribs={"layer": layer}
            )

        width = 12000 if name == "south" else 8400
        top = [(width, 6200), (0, 6200)] if name == "south" else [(width, 6200), (4200, 8200), (0, 6200)]
        outline("wall", [(0, 0), (width, 0), *top])
        for x in [900, 3600, 6600, 9300] if name == "south" else [900, 3300, 5700]:
            for z in [800, 3900]:
                outline("win", [(x, z), (x + 1800, z), (x + 1800, z + 1600), (x, z + 1600)])
    src = tmp_path / "paired.dxf"
    doc.saveas(src)
    out = tmp_path / "selection"
    assert main(["facade", str(src), str(out), "--recognize"]) == 0
    cfg = json.loads((out / "selection.json").read_bytes())
    assert len(cfg["panels"]) == 2
    cfg["panels"]["south_wall"].update(origin_m=[0, 0, 0], outward=[0, -1], depth_m=0.3)
    cfg["panels"]["east_wall"].update(origin_m=[12, 0.3, 0], outward=[1, 0], depth_m=0.3)
    cfg.update(materials=request(src)["materials"], windows=request(src)["windows"])
    cfg["panel_windows"] = {"east_wall": dict(columns=3, rows=2, inset_m=0.08)}
    cfg["projections"] = {
        "south_wall": [
            dict(kind="cornice", rect_m=[0, 5.9, 12, 6.2], depth_m=0.38, material=16),
            *[
                dict(kind="balcony_slab", rect_m=[x, 2.9, x + 2.5, 3.1], depth_m=1.2, material=1)
                for x in [0.55, 8.95]
            ],
        ]
    }
    return src, cfg


def test_two_elevations_share_types_without_sharing_subdivisions(tmp_path):
    src, cfg = paired_drawing(tmp_path)
    assert run(src, cfg, tmp_path / "vpm") == 0
    data = json.loads((tmp_path / "vpm/report.json").read_bytes())
    assert {item["id"]: item["panes"] for item in data["checks"]} == {"south_wall": 16, "east_wall": 36}
    model = json.loads((tmp_path / "vpm/building.json").read_bytes())
    model["parameters"]["variant"] = "npm"
    model = json.loads(json.dumps(model, sort_keys=True))
    assert run(src, model, tmp_path / "npm") == 0
    vpm, npm = [json.loads((tmp_path / d / "mesh.json").read_bytes())["meshes"] for d in ("vpm", "npm")]
    assert len(vpm) == len(npm) == 19
    assert [m for m in vpm if m["name"].startswith("wall")] == [
        m for m in npm if m["name"].startswith("wall")
    ]
    reference = tmp_path / "orthographic"
    args = [
        "facade-capture",
        str(tmp_path / "vpm/building.json"),
        str(tmp_path / "vpm/mesh.json"),
        str(reference),
    ]
    assert main([*args, "--px-per-m", "100"]) == 0
    views = json.loads((reference / "views.json").read_bytes())["views"]
    assert [v["panel"] for v in views] == ["south_wall", "east_wall"]
    assert [v["camera"]["outward"] for v in views] == [[0, -1], [1, 0]]
    assert main([*args[:-1], str(tmp_path / "sample75"), "--px-per-m", "75"]) == 0


def test_small_chamfer_on_large_wall():
    pytest.importorskip("ifcopenshell")
    import numpy as np
    from dt_ai.intake.facade_ifc import _profiles

    ring = [(0, 0), (100, 0), (100, 9.96), (99.96, 10), (0, 10)]
    points = np.array([[x, y, z] for y in (0, 0.3) for x, z in ring])
    triangles = np.array([[i, i + j, i + j + 1] for i in (0, 5) for j in (1, 2, 3)])
    profile = _profiles(points, triangles, [100, 0.3, 10], [], 299.99976)
    assert all(len(r) == 5 for r in profile["profiles_m"])


def test_one_ambiguous_window_rejects_entire_layer(tmp_path):
    src = drawing(tmp_path / "overlap.dxf")
    doc = ezdxf.readfile(src)
    for layer, x, w in [("east_wall", 2300, 3000), ("WIN", 2400, 400)]:
        doc.modelspace().add_lwpolyline(
            [(x, 800), (x + w, 800), (x + w, 2200), (x, 2200)], close=True, dxfattribs={"layer": layer}
        )
    doc.saveas(src)
    out = tmp_path / "selection"
    assert main(["facade", str(src), str(out), "--recognize"]) == 0
    assert "WIN" in json.loads((out / "report.json").read_bytes())["recognition"]["unselected"]


def test_recognition_rejects_end_opening_without_losing_other_walls(tmp_path, monkeypatch):
    pytest.importorskip("ifcopenshell")
    from dt_ai.intake import facade_ifc

    src, _ = synthetic_ifc(tmp_path)
    original = facade_ifc._panel
    rejected = []

    def end_opening(*args):
        p = original(*args)
        if not rejected:
            rejected.append(p["id"])
            p["openings"] = [dict(id="end", rect_m=[0, 0, 1, 1])]
        return p

    monkeypatch.setattr(facade_ifc, "_panel", end_opening)
    out = tmp_path / "proposals"
    assert main(["facade", str(src), str(out), "--recognize"]) == 0
    assert len(json.loads((out / "selection.json").read_bytes())["panels"]) == 7
    assert (
        "touching" in json.loads((out / "report.json").read_bytes())["recognition"]["unselected"][rejected[0]]
    )


def test_incremental_build_keeps_review_bytes_and_repairs_a_bad_entry(tmp_path, monkeypatch):
    src = drawing(tmp_path / "elevation.dxf")
    config = request(src)
    assert run(src, config, tmp_path / "clean") == 0
    cache = tmp_path / "cache"

    def generate(name):
        target = tmp_path / name
        assert main(["facade", str(src), str(target), "--request", str(tmp_path / "clean.json"),
                     "--cache-dir", str(cache)]) == 0
        for path in (tmp_path / "clean").iterdir():
            assert (target / path.name).read_bytes() == path.read_bytes()
        profile = json.loads((target / "build-profile.json").read_bytes())
        assert profile["delivery_passed"] is False and profile["wall_ms"] > 0
        return [s["state"] for s in profile["stages"] if s["stage"] == "panel"]

    assert generate("cold") == ["miss"]
    assert generate("warm") == ["hit"]
    entry, = cache.rglob("*.entry")
    raw = entry.read_bytes()
    entry.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    assert generate("corrupt") == ["invalid"]
    assert generate("repaired") == ["hit"]
    monkeypatch.delenv("AGR_JOB")
    assert main(["facade", str(src), str(tmp_path / "blocked"), "--request", str(tmp_path / "clean.json"),
                 "--cache-dir", str(cache)]) == 2
    assert not (tmp_path / "blocked").exists()


def test_incremental_panel_edit_invalidates_just_its_projection(tmp_path):
    src, cfg = paired_drawing(tmp_path)
    cache = ["--cache-dir", str(tmp_path / "cache")]
    request_path = tmp_path / "request.json"

    def render(name, flags):
        request_path.write_text(json.dumps(cfg))
        folder, views = tmp_path / name, tmp_path / (name + "-views")
        assert main(["facade", str(src), str(folder), "--request", str(request_path), *flags]) == 0
        assert main(["facade-capture", str(folder / "building.json"), str(folder / "mesh.json"),
                     str(views), "--px-per-m", "50", *flags]) == 0
        return folder, views

    render("original", cache)
    south = cfg["panels"].pop("south_wall")
    projections = cfg.pop("projections", None)
    cfg["drop_layers"] = {layer: "remove south panel" for layer in south["layers"].values()}
    reduced = render("reduced", cache)
    for stored, expected in zip(reduced, render("one-panel", [])):
        rows = json.loads((stored / "build-profile.json").read_bytes())["stages"]
        assert all(s["state"] == "hit" for s in rows if s["stage"] in ("panel", "projection"))
        for file in expected.iterdir():
            assert (stored / file.name).read_bytes() == file.read_bytes()
    del cfg["drop_layers"]
    cfg["panels"] = {"south_wall": south, **cfg["panels"]}
    if projections is not None:
        cfg["projections"] = projections
    cfg["panel_windows"]["east_wall"]["columns"] = 2
    partial = render("partial", cache)
    clean = render("clean", [])
    for stored, expected in zip(partial, clean):
        for file in expected.iterdir():
            assert (stored / file.name).read_bytes() == file.read_bytes()
    for directory, stage in zip(partial, ("panel", "projection")):
        rows = json.loads((directory / "build-profile.json").read_bytes())["stages"]
        assert {s["item"]: s["state"] for s in rows if s["stage"] == stage} == {
            "south_wall": "hit", "east_wall": "miss"}
    assert (tmp_path / "original-views/1.png").read_bytes() != (partial[1] / "1.png").read_bytes()


def test_facade_profile_only_and_cache_isolation(tmp_path):
    src = drawing(tmp_path / "elevation.dxf")
    assert run(src, request(src), tmp_path / "clean") == 0
    target = tmp_path / "output"
    args = ["facade", str(src), str(target), "--request", str(tmp_path / "clean.json")]
    for cache in (target, target / "cache", tmp_path):
        assert main([*args, "--cache-dir", str(cache)]) == 2
        assert not target.exists()
    assert main([*args, "--profile-run"]) == 0
    profile = json.loads((target / "build-profile.json").read_bytes())
    assert [s["stage"] for s in profile["stages"]] == ["convert", "measure", "panel"]
    assert profile["counts"] == {"run": 3}
    assert not list(tmp_path.rglob("*.entry"))
    assert not (tmp_path / "clean/build-profile.json").exists()
    assert (target / "mesh.json").read_bytes() == (tmp_path / "clean/mesh.json").read_bytes()


def test_model_graph_reuses_the_measured_panels_across_floors(tmp_path):
    from dt_ai.cli.main import main as dt

    src, cfg = paired_drawing(tmp_path)
    assert run(src, cfg, tmp_path / "reference") == 0
    manifest = tmp_path / "site.json"
    manifest.write_text(json.dumps(dict(schema="agr-model/1", root="block", nodes={
        "block": dict(kind="building", children=["base", "top"]),
        "base": dict(kind="floor", children=["elevation"]),
        "top": dict(kind="floor", children=["elevation"], offset_m=[0, 0, 9]),
        "elevation": dict(kind="facade", source="reference/building.json"),
    })))

    def assemble(name):
        out = tmp_path / name
        assert dt(["build", "--model", str(manifest), "--output", str(out),
                   "--cache-dir", str(tmp_path / "cache")]) == 0
        return json.loads((out / "mesh.json").read_bytes())["meshes"]

    expected = json.loads((tmp_path / "reference/mesh.json").read_bytes())["meshes"]
    meshes = assemble("first")
    assert meshes == assemble("again")
    assert len(meshes) == 2 * len(expected)
    for i, source in enumerate(expected):
        assert meshes[i] == dict(source, name="block/base/elevation/" + source["name"])
        assert meshes[i+len(expected)]["vertices"] == [[x, y, z+9] for x, y, z in source["vertices"]]
    cfg["panel_windows"]["east_wall"]["columns"] = 2
    assert run(src, cfg, tmp_path / "two") == 0
    (tmp_path / "reference/building.json").write_bytes((tmp_path / "two/building.json").read_bytes())
    assert assemble("changed") != meshes
    rows = json.loads((tmp_path / "changed/build-profile.json").read_bytes())["stages"]
    assert {s["item"]: s["state"] for s in rows if s["stage"] == "panel"} == {
        "south_wall": "hit", "east_wall": "miss"}


def test_unrelated_xline_is_reported_without_losing_the_wall(tmp_path):
    src = drawing(tmp_path / "front.dxf")
    doc = ezdxf.readfile(src)
    doc.modelspace().add_xline((0, 0), (1, 0), dxfattribs={"layer": "WINDOW-DETAIL"})
    doc.saveas(src)
    out = tmp_path / "auto"
    assert main(["facade", str(src), str(out), "--recognize"]) == 0
    assert json.loads((out / "selection.json").read_bytes())["panels"]["WALL"]["layers"]["window"] == "WIN"
    rejected = json.loads((out / "report.json").read_bytes())["recognition"]["unselected"]
    assert "unsupported XLINE" in rejected["WINDOW-DETAIL"]


def test_loft_profile_volume_and_containment_in_metres():
    import numpy as np
    import shapely
    from dt_ai.geometry.facade import check_loft_points, profile_volume

    rings = [[(0, 0), (4, 0), (4, 2), (0, 2)], [(0, 0), (2, 0), (2, 2), (0, 2)]]
    # At half depth the sloping side is at x=3. Average width 3 m, depth 1 m, height 2 m.
    assert profile_volume(profiles_m=rings, size_m=[4, 1, 2], openings=[]) == pytest.approx(6)
    args = dict(skins=[shapely.Polygon(r) for r in rings], depth_m=1, tolerance_m=1e-5)
    check_loft_points(vertices=np.array([[3., .5, 1.]]), **args)
    with pytest.raises(ValueError, match="point outside wall profile"):
        check_loft_points(vertices=np.array([[3.1, .5, 1.]]), **args)
