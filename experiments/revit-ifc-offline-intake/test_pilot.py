"""Round-trip, mutation and comparator tests for the synthetic IFC pilot."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import ifcopenshell
import pytest

_loaded = importlib.util.spec_from_file_location("pilot", Path(__file__).with_name("pilot.py"))
pilot = importlib.util.module_from_spec(_loaded)
_loaded.loader.exec_module(pilot)
Spec = pilot.Spec
TOL = {
    "spec_compare": {"level_elev_m": 0.03, "contour_area_rel": 0.02,
                     "contour_hausdorff_m": 0.05, "opening_bbox_m": 0.05},
    "verdict": {"enabled": True},
}

def _generate(tmp_path, prefix, name):
    spec = Spec.model_validate(pilot.mini_spec())
    path = tmp_path / name
    pilot.generate(spec, prefix, path)
    return spec, path

def _save(path, edit):
    handle = ifcopenshell.open(str(path))
    edit(handle)
    handle.write(str(path))
    return path

def _shift(point, dx=0.0, dz=0.0):
    x, y, z = (float(c) for c in point.Coordinates)
    point.Coordinates = (x + dx, y, z + dz)

def _compared(spec, extracted):
    payload = extracted.model_dump(mode="json")
    return pilot.compare_specs(spec.model_dump(mode="json"), payload, {}, {}, TOL)

@pytest.mark.parametrize("prefix", [None, "MILLI"], ids=["m", "mm"])
def test_roundtrip_counts_contour_openings_and_origin(tmp_path, prefix):
    spec, path = _generate(tmp_path, prefix, "round.ifc")
    extracted, report = pilot.extract(path)
    assert report["counts"] == pilot.expect_counts(spec)
    left, right = spec.model_dump(mode="json"), extracted.model_dump(mode="json")
    assert _compared(spec, extracted)["failing"] == []
    keys = ("wall", "x_m", "sill_m", "w_m", "h_m")
    for got, exp in zip(right["floors"], left["floors"], strict=True):
        assert pilot.np.allclose(got["contour"], exp["contour"], rtol=0.0, atol=1e-10)
        for actual, expected in zip(got["openings"], exp["openings"], strict=True):
            assert tuple(actual[k] for k in keys) == pytest.approx(tuple(expected[k] for k in keys), abs=1e-10)
    scale = 1000.0 if prefix == "MILLI" else 1.0
    raw = [c * scale for c in pilot.SHIFT_M] + [1.0]
    mapped = pilot.np.asarray(extracted.frame.to_object, dtype=float) @ pilot.np.array(raw, dtype=float)
    assert pilot.np.allclose(mapped[:3], 0.0, atol=1e-6)

def test_raw_storey_elevation_ignored(tmp_path):
    spec, path = _generate(tmp_path, None, "elev.ifc")
    _save(path, lambda handle: [setattr(row, "Elevation", 9999.0) for row in handle.by_type("IfcBuildingStorey")])
    extracted, _report = pilot.extract(path)
    assert _compared(spec, extracted)["failing"] == []
    assert [level.elev_m for level in extracted.levels] == pytest.approx([0.0, 3.0, 6.0])

def test_storey_placement_z_fails_level(tmp_path):
    spec, path = _generate(tmp_path, None, "storey-z.ifc")

    def edit(handle):
        storey = next(row for row in handle.by_type("IfcBuildingStorey") if row.Name == "L1")
        _shift(storey.ObjectPlacement.RelativePlacement.Location, dz=0.031)

    result = _compared(spec, pilot.extract(_save(path, edit))[0])
    assert pilot.row_of(result, "level elevation, m", "L1")["within"] is False

def test_opening_relative_x_fails_bbox(tmp_path):
    spec, path = _generate(tmp_path, None, "opening-x.ifc")

    def edit(handle):
        opening = handle.by_type("IfcOpeningElement")[0]
        _shift(opening.ObjectPlacement.RelativePlacement.Location, dx=0.051)

    result = _compared(spec, pilot.extract(_save(path, edit))[0])
    row = pilot.row_of(result, "opening pairs within bbox tolerance, m (worst pair)", "L0")
    assert row["within"] is False

def _slab_solid(handle):
    return handle.by_type("IfcSlab")[0].Representation.Representations[0].Items[0]

@pytest.mark.parametrize("kind", ["units", "slab", "voids", "names", "direction", "tilt"])
def test_broken_ifc_raises_intake_error(tmp_path, kind):
    _spec, path = _generate(tmp_path, None, f"{kind}.ifc")
    handle = ifcopenshell.open(str(path))
    if kind == "units":
        for unit in list(handle.by_type("IfcSIUnit")):
            if unit.UnitType == "LENGTHUNIT":
                handle.remove(unit)
        handle.by_type("IfcProject")[0].UnitsInContext = None
    elif kind == "slab":
        handle.by_type("IfcSlab")[0].Representation = None
    elif kind == "voids":
        for rel in list(handle.by_type("IfcRelVoidsElement")):
            handle.remove(rel)
    elif kind == "names":
        named = [w for w in handle.by_type("IfcWall") if w.Name in ("W0000", "W0001")]
        named[0].Name, named[1].Name = named[1].Name, named[0].Name
    elif kind == "direction":
        _slab_solid(handle).ExtrudedDirection.DirectionRatios = (1.0, 0.0, 0.0)
    else:
        _slab_solid(handle).Position.Axis.DirectionRatios = (0.0, 1.0, 0.0)
    handle.write(str(path))
    with pytest.raises(pilot.IntakeError):
        pilot.extract(path)

def _moved(index, axis, delta, also=None):
    base, other = pilot.mini_spec(), pilot.mini_spec()
    ring = [list(point) for point in other["floors"][0]["contour"]]
    ring[index][axis] += delta
    if also is not None:
        ring[also][axis] += delta
    other["floors"][0]["contour"] = ring
    return pilot.compare_specs(base, Spec.model_validate(other).model_dump(mode="json"), {}, {}, TOL)

def test_contour_area_and_hausdorff_margins():
    inside = _moved(2, 1, 8.0 * (0.02 - 1e-6), also=3)
    outside = _moved(2, 1, 8.0 * (0.02 + 1e-4), also=3)
    assert pilot.row_of(inside, "contour area, m2 (relative)", "L0")["within"] is True
    assert pilot.row_of(outside, "contour area, m2 (relative)", "L0")["within"] is False
    near = _moved(2, 0, 0.05 - 1e-6)
    far = _moved(2, 0, 0.05 + 1e-4)
    assert pilot.row_of(near, "contour Hausdorff, m", "L0")["within"] is True
    assert pilot.row_of(far, "contour Hausdorff, m", "L0")["within"] is False

def test_negative_returns_nine_booleans(tmp_path):
    flags = [value for value in pilot.negative(tmp_path, TOL).values() if isinstance(value, bool)]
    assert len(flags) == 9 and all(flags)


@pytest.mark.parametrize("copies", [0, 2])
def test_requires_one_host_per_opening(tmp_path, copies):
    _, path = _generate(tmp_path, None, "hosts.ifc")

    def edit(handle):
        rel = handle.by_type("IfcRelVoidsElement")[0]
        if not copies:
            handle.remove(rel)
        else:
            handle.create_entity("IfcRelVoidsElement", GlobalId=ifcopenshell.guid.new(),
                                 RelatingBuildingElement=rel.RelatingBuildingElement,
                                 RelatedOpeningElement=rel.RelatedOpeningElement)

    with pytest.raises(pilot.IntakeError, match="orphan opening host"):
        pilot.extract(_save(path, edit))


def test_one_relationship_scan_for_all_openings(tmp_path, monkeypatch):
    data = pilot.mini_spec()
    openings = data["floors"][0]["openings"]
    openings.append({**openings[0], "x_m": 5.0})
    path = tmp_path / "indexed.ifc"
    pilot.generate(Spec.model_validate(data), None, path)

    def reuse_guid(handle):
        a, b = handle.by_type("IfcOpeningElement")
        b.GlobalId = a.GlobalId

    _save(path, reuse_guid)
    real = ifcopenshell.file.by_type
    calls = []

    def tracked(self, name, *args, **kwargs):
        if name == "IfcRelVoidsElement":
            calls.append(name)
        return real(self, name, *args, **kwargs)

    monkeypatch.setattr(ifcopenshell.file, "by_type", tracked)
    _, report = pilot.extract(path)
    assert report["counts"]["openings"] == 2
    assert len(calls) == 1


def _config():
    return {"id": "bench-mini-ctrl", "build": {
        "parapet_thickness_m": 0.3, "ids": {"facade": 1, "reveal": 6, "roof": 21, "opening": 11}}}


@pytest.mark.parametrize("prefix", [None, "MILLI"])
def test_reconstruct_reads_generated_mesh_in_local_metres(tmp_path, prefix):
    _, path = _generate(tmp_path, prefix, "building.ifc")
    source = path.read_bytes()
    spec, mesh, report = pilot.reconstruct(path, _config())
    assert path.read_bytes() == source
    assert spec.id == "bench-mini-ctrl" and mesh["meshes"]
    assert report["delivery_passed"] is False
    assert report["readback"]["counts"] == {"storeys": 3, "slabs": 2, "walls": 8, "openings": 1}
    assert max(report["readback"]["errors_m"].values()) < 1e-6


def test_reconstruct_distinct_openings_on_one_storey(tmp_path):
    data = pilot.mini_spec()
    items = data["floors"][0]["openings"]
    items.append(dict(items[0], x_m=6.0))
    path = tmp_path / "two.ifc"
    pilot.generate(Spec.model_validate(data), "MILLI", path)
    _, _, report = pilot.reconstruct(path, _config())
    assert report["readback"]["errors_m"]["opening"] < 1e-6


@pytest.mark.parametrize("prefix", [None, "MILLI"], ids=["m", "mm"])
@pytest.mark.parametrize("slope,offset_m,excess", [
    (9e-5, 0.0, "wall"),         # 3.6 mm drift at the far end of a 40 m wall
    (2e-5, 0.00065, "opening"),  # 0.7 mm drift at the jamb plus 0.65 mm seating error
    (2e-5, 0.0, None),          # 0.8 mm at the far end is within tolerance
])
def test_reconstruction_checks_placement_in_building_metres(tmp_path, prefix, slope, offset_m, excess):
    data = pilot.mini_spec()
    for floor in data["floors"]:
        floor["contour"] = [[0, 0], [40, 0], [40, 8], [0, 8]]
    data["floors"][0]["openings"][0]["x_m"] = 35
    path = tmp_path / "long-wall.ifc"
    pilot.generate(Spec.model_validate(data), prefix, path)

    def change(model):
        opening = model.by_type("IfcOpeningElement")[0]
        wall = opening.VoidsElements[0].RelatingBuildingElement
        wall.ObjectPlacement.RelativePlacement.RefDirection.DirectionRatios = (1.0, slope, 0.0)
        point = opening.ObjectPlacement.RelativePlacement.Location
        x, _, z = point.Coordinates
        point.Coordinates = (x, offset_m / pilot.length_scale(model), z)

    _save(path, change)
    if excess:
        with pytest.raises(pilot.IntakeError, match=excess):
            pilot.reconstruct(path, _config())
    else:
        pilot.reconstruct(path, _config())


@pytest.mark.parametrize("fault", ["short", "detached", "duplicate", "lowered", "missing"])
def test_reconstruction_refuses_unsupported_source(tmp_path, fault):
    _, path = _generate(tmp_path, None, "bad.ifc")

    def change(model):
        wall = model.by_type("IfcWall")[0]
        if fault == "short":
            pilot.body_solid(wall).Depth = 2.7
        elif fault == "lowered":
            wall.ObjectPlacement.RelativePlacement.Location.Coordinates = (0., 0., -0.5)
        elif fault == "detached":
            opening = model.by_type("IfcOpeningElement")[0]
            opening.ObjectPlacement.RelativePlacement.Location.Coordinates = (1., 2., 0.9)
        elif fault == "duplicate":
            model.by_type("IfcWall")[-1].GlobalId = wall.GlobalId
        else:
            for row in list(model.by_type("IfcWall"))[4:]:
                model.remove(row)

    with pytest.raises(pilot.IntakeError):
        pilot.reconstruct(_save(path, change), _config())


IDS = Path(__file__).resolve().parents[2] / "tests/evals/identity.ids"


def test_ids_checks_required_coverage_and_whitespace(tmp_path):
    pytest.importorskip("ifctester")
    _, path = _generate(tmp_path, None, "ids.ifc")
    _, _, report = pilot.reconstruct(path, _config(), ids_path=IDS)
    assert [row["matched"] for row in report["ids"]["checks"]] == [8, 1]
    other = tmp_path / "other.ids"
    other.write_text(IDS.read_text().replace("IFCWALL", "IFCDOOR"))
    with pytest.raises(pilot.IntakeError, match="no_match"):
        pilot.reconstruct(path, _config(), ids_path=other)
    _save(path, lambda m: setattr(m.by_type("IfcOpeningElement")[0], "Name", "  "))
    with pytest.raises(pilot.IntakeError, match="blank"):
        pilot.reconstruct(path, _config(), ids_path=IDS)


def test_cli_requires_build_inputs_and_fresh_output(tmp_path):
    import json

    _, path = _generate(tmp_path, "MILLI", "box.ifc")
    cfg, out = tmp_path / "object.json", tmp_path / "result"
    cfg.write_text(json.dumps(dict(_config(), id="unrelated")))
    argv = ["--ifc", str(path), "--object", str(cfg), "--out", str(out)]
    with pytest.raises(SystemExit):
        pilot.main(argv)
    assert not out.exists()
    cfg.write_text(json.dumps(_config()))
    assert pilot.main(argv) == 0
    assert {x.name for x in out.iterdir()} == {"spec.json", "mesh.json", "report.json"}
    assert json.loads((out / "report.json").read_text())["delivery_passed"] is False
    with pytest.raises(SystemExit):
        pilot.main(argv)


def test_reconstruction_does_not_flatten_displaced_slabs(tmp_path):
    _, path = _generate(tmp_path, "MILLI", "displaced.ifc")
    _save(path, lambda model: setattr(model.by_type("IfcSlab")[0].ObjectPlacement.RelativePlacement.Location,
                                      "Coordinates", (0., 0., 150.)))
    with pytest.raises(pilot.IntakeError, match="slab"):
        pilot.reconstruct(path, _config())


@pytest.mark.parametrize("bad", ["<ids/>", "not an IDS"])
def test_invalid_rules_are_an_intake_failure(tmp_path, bad):
    pytest.importorskip("ifctester")
    _, path = _generate(tmp_path, None, "ids.ifc")
    other = tmp_path / "bad.ids"
    other.write_text(bad)
    with pytest.raises(pilot.IntakeError, match="invalid IDS"):
        pilot.reconstruct(path, _config(), ids_path=other)


def test_opening_measurement_is_independent_of_reconstruction_limit():
    before, after = pilot.mini_spec(), pilot.mini_spec()
    for data in (before, after):
        ops = data["floors"][0]["openings"]
        ops.append(dict(ops[0], x_m=6.0))
    ops.reverse()
    ops[1]["x_m"] += 0.002
    assert pilot.independent_devs(before, after)[2] == pytest.approx(0.002)


@pytest.mark.parametrize("case", pilot.CASES)
def test_meshoptimizer_derivative_preserves_envelope(tmp_path, case):
    """Use the checked-in adapter and optional scratch installation of meshoptimizer."""
    import json
    import os
    import shutil
    import subprocess

    modules = os.getenv("AGR_MESHOPT_MODULES")
    if not modules:
        pytest.skip("set AGR_MESHOPT_MODULES to the npm ci node_modules directory")
    root = Path(__file__).resolve().parents[2]
    bench = root / "benchmark" / case
    spec = Spec.model_validate_json((bench / "spec.json").read_bytes())
    cfg = json.loads((bench / "object.json").read_bytes())
    path = tmp_path / "input.ifc"
    pilot.generate(spec, "MILLI", path)
    extracted, mesh, _ = pilot.reconstruct(path, cfg)
    for name in ("lod.mjs", "simplify.mjs"):
        shutil.copyfile(root / "tests/evals/meshoptimizer" / name, tmp_path / name)
    shutil.copytree(Path(modules) / "meshoptimizer", tmp_path / "node_modules/meshoptimizer")
    (tmp_path / "mesh.json").write_text(json.dumps(mesh))
    cmd = ["node", "lod.mjs", "mesh.json", "lod.json", "0.1"]
    subprocess.run(cmd, cwd=tmp_path, check=True)
    lod = json.loads((tmp_path / "lod.json").read_bytes())
    readback = pilot.verify_mesh(extracted, lod)
    assert readback["body_triangles"] < pilot.verify_mesh(extracted, mesh)["body_triangles"]
    assert subprocess.run(cmd, cwd=tmp_path, capture_output=True).returncode != 0
