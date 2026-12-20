import os
import shutil
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from PIL import Image
from pydantic import ValidationError

from dt_ai.core.build import build, prepare_assets
from dt_ai.core.io import digest, json_bytes, read_json, write_json
from dt_ai.core.models import ValidationReport
from dt_ai.core.profiles import load_profiles
from dt_ai.geometry.uv import tile_origin, tile_quad, validate_uv
from dt_ai.materials.textures import pack_erm, directx_normal, png
from dt_ai.publish.bundle import package, read_bundle
from dt_ai.validate.bundle import validate


def test_erm_channel_order_and_directx_are_not_interchangeable():
    channels = [Image.new("L", (2, 2), v) for v in [17, 109, 231]]
    assert pack_erm(*channels).getpixel((0, 0)) == (17, 109, 231)
    source = Image.new("RGB", (2, 2), (80, 63, 240))
    assert directx_normal(source).getpixel((0, 0)) == (80, 192, 240)
    assert source.getpixel((0, 0)) == (80, 63, 240)
    with pytest.raises(ValueError):
        pack_erm(channels[0], Image.new("L", (3, 3)), channels[2])


def test_udim_row_transition_and_mirroring():
    assert tile_origin(1010) == (9, 0)
    assert tile_origin(1011) == (0, 1)
    assert tile_origin(1100) == (9, 9)
    uv = tile_quad(1011, 2048, 16)
    assert validate_uv(uv, 1011, 2048, 16)
    assert not validate_uv(list(reversed(uv)), 1011, 2048, 16)
    uv[0][0] = -0.1
    assert not validate_uv(uv, 1011, 2048, 16)
    with pytest.raises(ValueError):
        tile_origin(1101)


@pytest.fixture(scope="session")
def _bundle_template(tmp_path_factory):
    root = Path(__file__).resolve().parents[2]
    output_dir = tmp_path_factory.mktemp("bundle_template") / "build"
    path = build(root, root / "jobs/SYNTH-001/project.json", output_dir)
    return output_dir, path


@pytest.fixture
def bundle(tmp_path, _bundle_template):
    output_dir, path = _bundle_template
    dest = tmp_path / "build"
    shutil.copytree(output_dir, dest)
    return dest / path.relative_to(output_dir)


def test_bundle_fixture_is_a_per_test_copy(root, bundle, tmp_path, _bundle_template):
    _output_dir, path = _bundle_template
    assert Path(__file__).resolve().parents[2] == root
    assert tmp_path in bundle.parents
    assert bundle.read_bytes() == path.read_bytes()
    template_bytes = path.read_bytes()
    bundle.write_bytes(b"other")
    assert path.read_bytes() == template_bytes


def rewrite(files, path):
    manifest = read_json(files["bundle-manifest.json"])
    manifest["files"] = {p: digest(data) for p, data in files.items() if p != "bundle-manifest.json"}
    files["bundle-manifest.json"] = json_bytes(manifest)
    package(files, path)


def test_roundtrip_independent_core_never_certifies_delivery(root, bundle, tmp_path):
    report = validate(root, bundle, tmp_path / "report")
    assert all(c.status == "pass" for c in report.checks if c.id in {"C001", "C002", "C003"})
    assert not report.passed
    assert next(c for c in report.checks if c.id == "C004").status == "not_run"
    data = report.model_dump()
    data["passed"] = True
    with pytest.raises(ValidationError):
        ValidationReport.model_validate(data)


@pytest.mark.parametrize("damage", ["erm_channels", "normal_green", "alpha", "udim_gap", "mirror_uv", "cross_tile", "unused_map", "missing_map", "bad_checksum", "missing_fbx"])
def test_corrupted_exports_fail(root, bundle, tmp_path, damage):
    files = read_bundle(bundle)
    if damage in {"erm_channels", "normal_green", "alpha"}:
        key = next(p for p in files if ("_ERM_" if damage != "normal_green" else "_Normal_") in p)
        im = Image.open(BytesIO(files[key])).copy()
        if damage == "alpha":
            im = im.convert("RGBA")
        elif damage == "erm_channels":
            r, g, b = im.split()
            im = Image.merge("RGB", (g, r, b))
        else:
            im = directx_normal(im)
        files[key] = png(im)
    elif damage in {"udim_gap", "mirror_uv", "cross_tile"}:
        layout = read_json(files["layout.json"])
        s = layout["surfaces"][0]
        if damage == "udim_gap":
            s["tile"] = 1010
        elif damage == "mirror_uv":
            s["vpm_uv"].reverse()
        else:
            s["vpm_uv"][0][0] = 9.0
        files["layout.json"] = json_bytes(layout)
    elif damage == "unused_map":
        files["vpm/unused.png"] = files[next(p for p in files if p.endswith(".png"))]
    elif damage == "missing_map":
        del files[next(p for p in files if "_ERM_" in p)]
    elif damage == "bad_checksum":
        files["layout.json"] += b" "
        package(files, bundle)
    else:
        # A request to verify real FBX cannot succeed on a core-only package.
        report = validate(root, bundle, tmp_path / "missing", blender="unused-because-files-missing")
        assert next(c for c in report.checks if c.id == "C004").status == "fail"
        return
    if damage != "bad_checksum":
        rewrite(files, bundle)  # Pixel/UV checks must catch damage even with updated inventory hashes.
    report = validate(root, bundle, tmp_path / "report")
    assert any(c.status == "fail" for c in report.checks)
    assert not report.development_checks_passed and not report.passed


def test_archive_traversal_and_duplicate_members_rejected(tmp_path):
    path = tmp_path / "bad.zip"
    for members in (["../escape"], ["same", "same"]):
        with ZipFile(path, "w") as z:
            for name in members:
                z.writestr(name, b"x")
        with pytest.raises(ValueError):
            read_bundle(path)


def test_empty_and_unreadable_archives_fail(root, tmp_path):
    path = tmp_path / "empty.zip"
    for content in (b"not a zip", b""):
        path.write_bytes(content)
        assert not validate(root, path, tmp_path / "report").development_checks_passed
    package({}, path)
    assert validate(root, path, tmp_path / "report").checks[0].status == "fail"


def test_repeat_build_and_material_change_preserve_unrelated_assets(root, job, tmp_path):
    output = tmp_path / "build"
    source = root / "jobs/SYNTH-001/project.json"
    first = build(root, source, output)
    a = first.read_bytes()
    build(root, source, output)
    assert first.read_bytes() == a
    assert read_json((output / "changes.json").read_bytes())["changed"] == []
    data = job.model_dump()
    data["registry"]["materials"][0]["diffuse_rgb"] = [190, 100, 50]
    source_copy = tmp_path / "project.json"
    (tmp_path / "fixture-definition.json").write_bytes((source.parent / "fixture-definition.json").read_bytes())
    write_json(source_copy, data)
    build(root, source_copy, output)
    changes = read_json((output / "changes.json").read_bytes())
    assert "vpm/T_Synthetic_001_Diffuse_1.1001.png" in changes["changed"]
    assert "vpm/T_Synthetic_001_Diffuse_1.1002.png" in changes["unchanged"]
    assert "vpm/T_Synthetic_001_ERM_1.1001.png" in changes["unchanged"]
    assert "layout.json" in changes["unchanged"]


def test_unapproved_registry_cannot_build(root, job):
    job.registry.materials[0].status = "proposed"
    with pytest.raises(ValueError, match="approved"):
        prepare_assets(job, load_profiles(root))


@pytest.mark.dcc
@pytest.mark.skipif(not os.environ.get("DT_BLENDER"), reason="Set DT_BLENDER to execute a real isolated Blender roundtrip")
def test_real_blender_export_and_reimport(root, tmp_path):
    path = build(root, root / "jobs/SYNTH-001/project.json", tmp_path / "build", os.environ["DT_BLENDER"])
    report = validate(root, path, tmp_path / "report", os.environ["DT_BLENDER"])
    assert report.development_checks_passed, [c.model_dump() for c in report.checks if c.status == "fail"]
    assert not report.passed


def test_incremental_material_channels_are_independent_of_publication(root, tmp_path):
    source = root / "jobs/SYNTH-001/project.json"
    copy = tmp_path / "project.json"
    shutil.copyfile(source.parent / "fixture-definition.json", tmp_path / "fixture-definition.json")
    config = read_json(source.read_bytes())
    write_json(copy, config)
    cache = tmp_path / "cache"
    first = build(root, copy, tmp_path / "cold", cache_dir=cache)
    warm = build(root, copy, tmp_path / "warm", cache_dir=cache)
    assert first.read_bytes() == warm.read_bytes()
    config["registry"]["materials"][0]["diffuse_rgb"] = [190, 100, 50]
    write_json(copy, config)
    result = build(root, copy, tmp_path / "edit", cache_dir=cache)
    profile = read_json((result.parent / "build-profile.json").read_bytes())
    changed = [s["item"] for s in profile["stages"] if s["state"] == "miss"]
    assert sorted(changed) == ["npm/T_Synthetic_001_001_Main_d_1.png", "vpm/T_Synthetic_001_Diffuse_1.1001.png"]
    assert result.read_bytes() == build(root, copy, tmp_path / "clean").read_bytes()
    config["registry"]["materials"][0]["status"] = "proposed"
    write_json(copy, config)
    with pytest.raises(ValueError, match="approved"):
        build(root, copy, tmp_path / "blocked", cache_dir=cache)


@pytest.mark.parametrize("input_kind", ["job", "source", "unrelated"])
def test_profile_never_overwrites_inputs(root, tmp_path, input_kind):
    source = root / "jobs/SYNTH-001/project.json"
    profile = tmp_path / "build-profile.json"
    profile.write_text("keep this file")
    job = profile if input_kind == "job" else tmp_path / "job.json"
    config = read_json(source.read_bytes())
    fixture = profile if input_kind == "source" else tmp_path / "fixture-definition.json"
    shutil.copyfile(source.parent / "fixture-definition.json", fixture)
    if input_kind == "source":
        config["project"]["inputs"] = {fixture.name: digest(fixture.read_bytes())}
    write_json(job, config)
    original = profile.read_bytes()
    with pytest.raises(ValueError, match="build-profile.json"):
        build(root, job, tmp_path, profile_run=True)
    assert profile.read_bytes() == original
    assert not (tmp_path / "development_bundle.zip").exists()


def test_cli_build_profiles_validation_and_reuses_output(root, tmp_path, monkeypatch):
    from dt_ai.cli.main import main

    monkeypatch.chdir(root)
    monkeypatch.delenv("DT_BLENDER", raising=False)
    args = ["build", "--job", "jobs/SYNTH-001/project.json", "--output", str(tmp_path / "output"),
            "--cache-dir", str(tmp_path / "cache")]
    for i in range(2):
        assert main(args) == 0
        data = read_json((tmp_path / "output/build-profile.json").read_bytes())
        assert data["stages"][-1]["stage"] == "validate"
        if i:
            assert data["counts"]["hit"] == 7


def test_cache_on_separate_windows_drive_is_outside_jobs(monkeypatch):
    import ntpath
    from pathlib import PureWindowsPath
    from types import SimpleNamespace
    from dt_ai.cli import main as cli

    monkeypatch.setattr(cli, "Path", PureWindowsPath)
    monkeypatch.setattr(cli, "os", SimpleNamespace(path=ntpath))
    assert cli._attempts_gate(PureWindowsPath("G:/AGR"), PureWindowsPath("C:/Temp/cache")) == 0


def test_incremental_channels_match_material_maps(root):
    from dt_ai.core.models import BuildJob
    from dt_ai.materials.textures import material_maps, padded_content

    job = BuildJob.model_validate_json((root / "jobs/SYNTH-001/project.json").read_bytes())
    assets, layout = prepare_assets(job, load_profiles(root))
    for material in job.registry.materials:
        spec = layout["materials"][material.id]
        for kind, image in material_maps(material, spec["vpm_size"]).items():
            assert png(padded_content(image, spec["vpm_padding"])) == assets[spec["textures"][kind]]


def _site_model(folder):
    def leaf(name, x):
        write_json(folder / (name + ".json"), dict(units="m", meshes=[
            dict(name="part", vertices=[[x, 0, 0], [x + 1, 0, 0], [x, 1, 0]],
                 triangles=[[0, 1, 2]], material_ids=[1])]))
        return dict(kind=name, source=name + ".json")

    return dict(schema="agr-model/1", root="site", nodes={
        "site": dict(kind="site", children=["A", "B", "ground", "bench"]),
        "A": dict(kind="building", children=["storey", "roof"]),
        "B": dict(kind="building", offset_m=[20, 0, 0], children=["storey"]),
        "storey": dict(kind="floor", children=["wall"]),
        "wall": leaf("facade", 0),
        "roof": leaf("floor", 3),
        "ground": leaf("ground", 0),
        "bench": dict(leaf("maf", 10), depends_on=["ground"]),
    })


def test_model_graph_rebuilds_only_affected_assemblies(tmp_path, admitted_writer_fixture, monkeypatch):
    from dt_ai.cli.main import main

    model = _site_model(tmp_path)
    manifest = tmp_path / "model.json"
    flags = ["--cache-dir", str(tmp_path / "cache")]
    write_json(manifest, model)

    def assemble(name, options=flags):
        out = tmp_path / name
        assert main(["build", "--model", str(manifest), "--output", str(out), *options]) == 0
        graph = read_json((out / "model-graph.json").read_bytes())
        assert graph["delivery_passed"] is False
        states = read_json((out / "build-profile.json").read_bytes())["stages"]
        return {s["item"] for s in states if s["stage"] == "component" and s["state"] == "miss"}

    assert assemble("first") == set(model["nodes"])
    assert assemble("warm") == set()
    scene = read_json((tmp_path / "warm/mesh.json").read_bytes())
    assert len(scene["meshes"]) == 5
    assert scene["meshes"][2]["vertices"][0] == [20, 0, 0]
    for name, expected in [("floor", {"roof", "A", "site"}),
                           ("facade", {"wall", "storey", "A", "B", "site"}),
                           ("ground", {"ground", "bench", "site"})]:
        src = tmp_path / (name + ".json")
        mesh = read_json(src.read_bytes())
        mesh["meshes"][0]["vertices"][0][2] = 0.1
        write_json(src, mesh)
        assert assemble(name) == expected
        assemble(name + "-clean", ["--profile-run"])
        for filename in ("mesh.json", "model-graph.json"):
            assert (tmp_path / name / filename).read_bytes() == (tmp_path / (name + "-clean") / filename).read_bytes()
    monkeypatch.delenv("AGR_JOB")
    assert main(["build", "--model", str(manifest), "--output", str(tmp_path / "blocked"), *flags]) != 0
    assert not (tmp_path / "blocked").exists()


@pytest.mark.parametrize("defect", ["cycle", "unknown", "orphan", "duplicate", "invalid_mesh", "cache_alias"])
def test_model_graph_refuses_invalid_inputs_without_publication(tmp_path, admitted_writer_fixture, defect):
    from dt_ai.cli.main import main

    model = _site_model(tmp_path)
    nodes = model["nodes"]
    cache = tmp_path / "cache"
    out = tmp_path / "out"
    if defect == "cycle":
        nodes["ground"]["depends_on"] = ["bench"]
    elif defect == "unknown":
        nodes["A"]["children"].append("unknown")
    elif defect == "orphan":
        nodes["site"]["children"].remove("A")
    elif defect == "duplicate":
        nodes["site"]["children"].append("B")
    elif defect == "invalid_mesh":
        path = tmp_path / "floor.json"
        mesh = read_json(path.read_bytes())
        mesh["meshes"][0]["triangles"][0][1] = 42
        write_json(path, mesh)
    else:
        cache = out
    manifest = tmp_path / "model.json"
    write_json(manifest, model)
    assert main(["build", "--model", str(manifest), "--output", str(out), "--cache-dir", str(cache)]) != 0
    assert not out.exists()


def test_model_graph_does_not_cache_a_source_that_changed(tmp_path, admitted_writer_fixture, monkeypatch):
    from dt_ai.cli.main import main

    manifest = tmp_path / "model.json"
    write_json(manifest, _site_model(tmp_path))
    source = tmp_path / "maf.json"
    old = source.read_bytes()
    mesh = read_json(old)
    mesh["meshes"][0]["vertices"][0] = [15, 2, 0]
    replacement = json_bytes(mesh)
    calls = []
    read = Path.read_bytes

    def changed(path):
        if path == source:
            calls.append(path)
            if len(calls) > 1:
                return replacement
        return read(path)

    def assemble(name):
        return main(["build", "--model", str(manifest), "--cache-dir", str(tmp_path / "cache"),
                     "--output", str(tmp_path / name)])

    with monkeypatch.context() as context:
        context.setattr(Path, "read_bytes", changed)
        assert assemble("blocked") != 0
    assert not (tmp_path / "blocked").exists()
    assert assemble("retry") == 0
    assert read_json((tmp_path / "retry/mesh.json").read_bytes())["meshes"][-1]["vertices"][0] == [10, 0, 0]


def test_model_graph_refuses_an_unimplemented_export(tmp_path, admitted_writer_fixture):
    from dt_ai.cli.main import main

    manifest = tmp_path / "model.json"
    write_json(manifest, _site_model(tmp_path))
    out = tmp_path / "out"
    assert main(["build", "--model", str(manifest), "--output", str(out), "--blender", "unused"]) != 0
    assert not out.exists()


def test_model_graph_resamples_maf_height_and_rejects_missing_ground(tmp_path, admitted_writer_fixture):
    from dt_ai.cli.main import main

    model = _site_model(tmp_path)
    model["nodes"]["bench"] = dict(kind="maf", source="maf.json", ground="ground", offset_m=[4.25, 0.25, -0.1])
    model["nodes"]["ground"]["offset_m"] = [4, 0, 1]
    file = tmp_path / "model.json"
    write_json(file, model)

    def build_site(name):
        return main(["build", "--model", str(file), "--output", str(tmp_path / name),
                     "--cache-dir", str(tmp_path / "cache")])

    for i, z in enumerate([0, 0, 2]):
        ground = tmp_path / "ground.json"
        data = read_json(ground.read_bytes())
        for v in data["meshes"][0]["vertices"]:
            v[2] = z + v[0]
        write_json(ground, data)
        assert build_site(str(i)) == 0
        scene = read_json((tmp_path / str(i) / "mesh.json").read_bytes())
        assert scene["meshes"][-1]["vertices"][0][2] == pytest.approx(z + 1.15)
    model["nodes"]["ground"]["offset_m"] = [40, 0, 1]
    write_json(file, model)
    assert build_site("outside") != 0
    assert not (tmp_path / "outside").exists()
