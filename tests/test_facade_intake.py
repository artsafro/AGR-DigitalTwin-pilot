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
    assert {p.name for p in out.iterdir()} == {"report.json", "panels.json"}
    assert json.loads((out / "report.json").read_bytes())["status"] == "measured"


@pytest.mark.blender
@pytest.mark.parametrize("family", ["drawing", "revit"])
def test_facade_fbx_material_and_vertex_readback(tmp_path, admitted_writer_native, family):
    """Read every exported mesh through the same Blender importer used by the benchmark."""
    from collections import Counter
    import numpy as np

    blender = os.getenv("DT_BLENDER")
    if not blender:
        pytest.skip("requires DT_BLENDER")
    copy, env = admitted_writer_native
    if family == "revit":
        folder, _ = _public_rvt_pair(tmp_path)
    else:
        src = drawing(tmp_path / "elevation.dxf")
        folder = tmp_path / "cad"
        assert run(src, request(src), folder) == 0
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
    from dt_ai.intake.facade_ifc import _check_skins
    from dt_ai.geometry.facade import _wall

    panel = request(Path(__file__))["panels"]["south"]
    panel.update(size_m=[3, 0.3, 2], openings=[dict(id="a", rect_m=[1, 0.5, 2, 1.5])])
    points, faces, _, _ = _wall(panel, dict(wall=1, reveal=6))
    triangles = np.array([tri for a, b, c, d in faces for tri in ([a, b, c], [a, c, d])])
    _check_skins(np.array(points), triangles, panel["size_m"], panel["openings"])
    panel["openings"][0]["rect_m"] = [0.9, 0.5, 1.9, 1.5]
    with pytest.raises(ValueError, match="skin"):
        _check_skins(np.array(points), triangles, panel["size_m"], panel["openings"])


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
