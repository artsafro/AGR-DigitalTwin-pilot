"""Pattern: new-case. NPM can use a planned atlas without a VPM or bake a measured elevation."""

import json
import os

import pytest
from PIL import Image, ImageDraw
from test_facade_intake import drawing, request, run

from dt_ai.cli.agr import main
from dt_ai.core.blender_runner import blender_command

pytestmark = pytest.mark.usefixtures("admitted_writer_fixture")


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data))
    return path


@pytest.fixture
def facade(tmp_path):
    source = drawing(tmp_path / "test.dxf")
    config = request(source)
    folder = tmp_path / "npm"
    assert run(source, dict(config, variant="npm"), folder) == 0
    opening = read(folder / "building.json")["measurements"][0]["openings"][0]["id"]
    img = Image.new("RGB", (256, 256), (181, 78, 92))
    ImageDraw.Draw(img).rectangle((35, 25, 58, 48), fill="white")
    img.save(tmp_path / "d.png")
    mask = Image.new("L", (256, 256))
    ImageDraw.Draw(mask).rectangle((35, 25, 58, 48), fill=255)
    mask.save(tmp_path / "g.png")
    return dict(
        method="atlas",
        size=256,
        diffuse="d.png",
        glass="g.png",
        trim="edge",
        regions=dict(face=[104, 12, 120, 80], pane=[30, 20, 40, 40], edge=[16, 110, 8, 8]),
        panels={"south": dict(wall="face", windows={opening: "pane"})},
    )


def args(root, plan, dest="out"):
    return [
        "facade-texture",
        str(root / "npm/building.json"),
        str(root / "npm/mesh.json"),
        str(save(root / "plan.json", plan)),
        str(root / dest),
    ]


def test_existing_atlas_places_window_without_vpm(tmp_path, facade):
    out = tmp_path / "out"
    assert main(args(tmp_path, facade)) == 0
    assert (tmp_path / "d.png").read_bytes() == (out / "diffuse.png").read_bytes()
    m = read(out / "mesh.json")["meshes"][1]
    assert m["polygon_uv"][0] == [
        [30 / 256, 196 / 256],
        [70 / 256, 196 / 256],
        [70 / 256, 236 / 256],
        [30 / 256, 236 / 256],
    ]
    assert Image.open(out / "metallic.png").getpixel((42, 35)) == (255, 255, 255)
    assert Image.open(out / "roughness.png").getpixel((42, 35)) == (0, 0, 0)
    assert read(out / "layout.json")["method"] == "atlas"
    assert not (tmp_path / "vpm").exists()


def named_plan(tmp_path, facade):
    plan = facade
    with Image.open(tmp_path / "d.png") as rgb, Image.open(tmp_path / "g.png") as mask:
        for name, (x, y, w, h) in plan["regions"].items():
            rgb.crop((x, y, x + w, y + h)).save(tmp_path / (name + ".png"))
            if name == "pane":
                mask.crop((x, y, x + w, y + h)).save(tmp_path / "glass.png")
    plan.pop("diffuse")
    plan.pop("glass")
    plan["regions"] = {k: dict(image=k + ".png") for k in plan["regions"]}
    plan["regions"]["pane"]["glass"] = "glass.png"
    return plan


def test_make_atlas_from_named_images(tmp_path, facade):
    plan = named_plan(tmp_path, facade)
    assert main(args(tmp_path, plan)) == 0
    rects = read(tmp_path / "out/layout.json")["regions"]
    x, y, w, h = rects["pane"]
    assert (w, h) == (40, 40)
    assert Image.open(tmp_path / "out/diffuse.png").getpixel((x + 7, y + 7)) == (255, 255, 255)
    assert Image.open(tmp_path / "out/diffuse.png").getpixel((x - 4, y + 4)) == (181, 78, 92)
    assert all(4 <= u and u + w <= 252 and 4 <= v and v + h <= 252 for u, v, w, h in rects.values())


def bake_plan(tmp_path):
    src = tmp_path / "test.dxf"
    assert run(src, request(src), tmp_path / "vpm") == 0
    assert (
        main(
            [
                "facade-capture",
                str(tmp_path / "vpm/building.json"),
                str(tmp_path / "vpm/mesh.json"),
                str(tmp_path / "views"),
                "--px-per-m",
                "64",
            ]
        )
        == 0
    )
    return dict(
        method="bake", size=256, trim=[96, 84, 73], building="vpm/building.json", views="views/views.json"
    )


def test_bake_projects_registered_view_and_preserves_frame(tmp_path, facade):
    plan = bake_plan(tmp_path)
    tile = Image.new("RGB", (2, 1), (180, 10, 90))
    tile.putpixel((1, 0), (20, 10, 90))
    tile.save(tmp_path / "cladding.png")
    plan["finishes"] = {"south": dict(image="cladding.png", repeat_m=[0.5, 0.5])}
    assert main(args(tmp_path, plan)) == 0
    dest = tmp_path / "out"
    layout = read(dest / "layout.json")
    x, y, w, h = layout["regions"]["south"]
    assert (w, h) == (192, 128)
    diffuse = Image.open(dest / "diffuse.png")
    assert [diffuse.getpixel((x + i, y + 5))[0] for i in (0, 15, 16, 31, 32)] == [180, 180, 20, 20, 180]
    assert diffuse.getpixel((x + 80, y + 60)) == (255, 255, 255)
    assert diffuse.getpixel((x + 64, y + 60)) == (42, 63, 74)
    assert Image.open(dest / "metallic.png").getpixel((x + 80, y + 60)) == (255, 255, 255)
    assert read(dest / "mesh.json")["meshes"][1]["polygon_uv"][0][0] == [(x + 64) / 256, 1 - (y + 96) / 256]


@pytest.mark.blender
@pytest.mark.parametrize("method", ["atlas", "bake"])
def test_native_embedded_fbx_roundtrip(method, tmp_path, facade, admitted_writer_native, capsys):
    import subprocess
    import sys

    blender = os.environ.get("DT_BLENDER")
    if not blender:
        pytest.skip("set DT_BLENDER for native FBX")
    copy, env = admitted_writer_native
    root = copy("library/windows/standard.json").parents[2]
    copy("tools/export/export_mesh_blender.py")
    copy("tools/blender/facade_materials.py")
    plan = bake_plan(tmp_path) if method == "bake" else facade
    cmd = args(tmp_path, plan) + ["--blender", blender]
    run_native = subprocess.run(
        [sys.executable, "-c", "from dt_ai.cli.agr import main; raise SystemExit(main())", *cmd],
        cwd=root,
        env={**os.environ, **env, "PYTHONPATH": str(root / "src")},
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert run_native.returncode == 0, run_native.stdout + run_native.stderr
    out = tmp_path / "out"
    report = read(out / "review.json")
    assert report["status"] == "match" and not report["delivery_passed"]
    assert report["checked_meshes"] == 2 and report["embedded_maps"] == 3
    page = (out / "review.html").read_text(encoding="utf-8")
    assert "0 changed pixels" in page and page.count("data:image/png;base64,") == 3
    assert main(["facade-readback", str(out), str(out / "npm.fbx"), "--blender", blender]) == 0
    if method == "atlas":
        worker = copy("tests/fixtures/npm_texture_variants.py")
        subprocess.run(
            blender_command(worker, [out / "npm.blend"], executable=blender),
            env={**os.environ, **env},
            capture_output=True,
            check=True,
            timeout=120,
        )
        for label, issue in [
            ("mapping", "texture_mapping"),
            ("tiny", "appearance"),
            ("swatch", "embedded_maps"),
        ]:
            capsys.readouterr()
            assert main(["facade-readback", str(out), str(out / (label + ".fbx")), "--blender", blender]) == 1
            review = json.loads(capsys.readouterr().out)
            assert issue in review["issues"]
            if label == "tiny":
                assert review["views"][0]["changed_px"] > 0
            else:
                assert review["views"][0]["changed_px"] is None


@pytest.mark.parametrize(
    "error",
    [
        "unknown",
        "mixed",
        "missing",
        "extra",
        "overlap",
        "padding",
        "oversize",
        "out",
        "wrong_glass",
        "mask_value",
        "alpha",
        "stale_mesh",
        "non_uniform",
        "trim",
        "unbound",
    ],
)
def test_invalid_inputs_never_publish(tmp_path, facade, error, monkeypatch):
    p = facade
    if error == "unknown":
        p["method"] = "auto"
    if error == "mixed":
        p["views"] = "vpm.json"
    if error == "missing":
        p["panels"]["south"]["windows"].clear()
    if error == "extra":
        p["panels"]["south"]["windows"]["not-measured"] = "pane"
    if error == "overlap":
        p["regions"]["edge"] = [32, 20, 8, 8]
    if error == "padding":
        p["regions"]["face"][0] = 77
    if error == "oversize":
        p["size"] = 4096
    if error == "out":
        p["regions"]["edge"] = [250, 100, 8, 8]
    if error == "wrong_glass":
        Image.new("L", (256, 256)).save(tmp_path / "g.png")
    if error == "mask_value":
        Image.new("L", (256, 256), 10).save(tmp_path / "g.png")
    if error == "alpha":
        Image.new("RGBA", (256, 256)).save(tmp_path / "d.png")
    if error == "stale_mesh":
        m = read(tmp_path / "npm/mesh.json")
        m["meshes"][0]["vertices"][0][1] += 0.1
        save(tmp_path / "npm/mesh.json", m)
    if error == "non_uniform":
        with Image.open(tmp_path / "d.png") as img:
            img.putpixel((17, 111), (7, 7, 7))
            img.save(tmp_path / "d.png")
    if error == "trim":
        p["trim"] = "pane"
    if error == "unbound":
        monkeypatch.delenv("AGR_JOB")
    assert main(args(tmp_path, p)) == 2
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("error", ["vpm", "asset", "scale", "too_small", "mask", "source", "key"])
def test_bake_mismatch_rejected(tmp_path, facade, error):
    plan = bake_plan(tmp_path)
    path = tmp_path / "views/views.json"
    views = read(path)
    if error == "vpm":
        plan["building"] = "npm/building.json"
    if error == "asset":
        (tmp_path / "views/0.png").write_bytes(b"changed")
    if error == "scale":
        views["views"][0]["camera"]["outward"] = [1, 0]
    if error == "too_small":
        assert (
            main(
                [
                    "facade-capture",
                    str(tmp_path / "vpm/building.json"),
                    str(tmp_path / "vpm/mesh.json"),
                    str(tmp_path / "large"),
                    "--px-per-m",
                    "100",
                ]
            )
            == 0
        )
        plan["views"] = "large/views.json"
    if error == "mask":
        views["views"][0]["glass"]["sha256"] = "00" * 32
    if error == "source":
        views["building_sha256"] = "00" * 32
    if error == "key":
        plan["finishes"] = {"nonexistent": {}}
    save(path, views)
    assert main(args(tmp_path, plan)) == 2
    assert not (tmp_path / "out").exists()


def test_reject_existing_and_preserve_bytes(tmp_path, facade):
    out = tmp_path / "out"
    out.mkdir()
    old = out / "mesh.json"
    old.write_bytes(b"keep")
    assert main(args(tmp_path, facade)) == 2
    assert old.read_bytes() == b"keep"


def test_eight_px_exact_and_repeated_assignments(tmp_path, facade):
    p = facade
    p["regions"]["face"][0] = 78
    assert main(args(tmp_path, p)) == 0
    assert read(tmp_path / "out/layout.json")["regions"]["face"] == [78, 12, 120, 80]


@pytest.mark.blender
def test_detect_uv_shift_on_one_window_and_report_recovery(tmp_path, facade, admitted_writer_native, capsys):
    import subprocess

    blender = os.environ.get("DT_BLENDER")
    if not blender:
        pytest.skip("set DT_BLENDER for native FBX")
    copy, env = admitted_writer_native
    exporter = copy("tools/export/export_mesh_blender.py")
    copy("tools/blender/facade_materials.py")
    assert main(args(tmp_path, facade)) == 0
    facade["regions"]["pane"][0] += 1
    assert main(args(tmp_path, facade, "shifted")) == 0
    shifted = tmp_path / "shifted"
    fbx = shifted / "test.fbx"
    subprocess.run(
        blender_command(
            exporter, ["--facade", shifted / "mesh.json", shifted / "test.blend", fbx], executable=blender
        ),
        env={**os.environ, **env},
        capture_output=True,
        check=True,
        timeout=120,
    )
    cmd = ["facade-readback", str(tmp_path / "out"), str(fbx), "--blender", blender]
    capsys.readouterr()
    assert main(cmd) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["issues"] == ["appearance", "uv"]
    assert report["views"][0]["changed_px"] > 0
    assert [(r["name"], r["max_uv_px"]) for r in report["meshes"] if r["issues"]] == [("window_0_0", 1)]
    assert main(["facade-readback", str(shifted), str(fbx), "--blender", blender]) == 0


def test_reused_module_requires_same_size(tmp_path, facade):
    import ezdxf

    src = tmp_path / "twins.dxf"
    drawing(src)
    doc = ezdxf.readfile(src)
    doc.modelspace().add_lwpolyline(
        [(200, 1000), (900, 1000), (900, 2000), (200, 2000)], close=True, dxfattribs={"layer": "WIN"}
    )
    doc.saveas(src)
    folder = tmp_path / "twins"
    assert run(src, dict(request(src), variant="npm"), folder) == 0
    openings = read(folder / "building.json")["measurements"][0]["openings"]
    assert len(openings) == 2
    facade["panels"]["south"]["windows"] = {op["id"]: "pane" for op in openings}
    assert (
        main(
            [
                "facade-texture",
                str(folder / "building.json"),
                str(folder / "mesh.json"),
                str(save(tmp_path / "plan.json", facade)),
                str(tmp_path / "out"),
            ]
        )
        == 2
    )


@pytest.mark.parametrize("change", ["negative", "fraction", "zero", "side"])
def test_invalid_layout_cannot_hide_uv_shift(tmp_path, facade, change, capsys):
    assert main(args(tmp_path, facade)) == 0
    folder = tmp_path / "out"
    config = read(folder / "layout.json")
    config["size"] = {"negative": -256, "fraction": 0.01, "zero": 0, "side": 512}[change]
    save(folder / "layout.json", config)
    assert main(["facade-readback", str(folder), str(folder / "missing.fbx"), "--blender", "unused"]) == 2
    assert "atlas size" in capsys.readouterr().err


def test_windowless_wall_uses_flat_placeholders(tmp_path, facade):
    src = tmp_path / "test.dxf"
    cfg = request(src)
    cfg["panels"]["south"]["layers"].pop("window")
    cfg.update(variant="npm", drop_layers={"WIN": "test the blank elevation"})
    assert run(src, cfg, tmp_path / "blank") == 0
    facade["panels"]["south"]["windows"] = {}
    facade["regions"].pop("pane")
    Image.new("L", (256, 256)).save(tmp_path / "g.png")
    assert (
        main(
            [
                "facade-texture",
                str(tmp_path / "blank/building.json"),
                str(tmp_path / "blank/mesh.json"),
                str(save(tmp_path / "blank-plan.json", facade)),
                str(tmp_path / "out"),
            ]
        )
        == 0
    )
    for name, pixel in [("roughness", 160), ("metallic", 0)]:
        with Image.open(tmp_path / "out" / (name + ".png")) as img:
            assert img.size == (128, 128)
            assert img.getextrema() == ((pixel, pixel),) * 3


def test_compact_npm_rebuild_preserves_openings_and_reveals(tmp_path, facade):
    import numpy as np

    src = tmp_path / "test.dxf"
    dst = tmp_path / "compact"
    assert run(src, dict(request(src), variant="npm", compact=True), dst) == 0
    old, new = (read(folder / "mesh.json")["meshes"] for folder in (tmp_path / "npm", dst))
    assert old[1:] == new[1:]
    assert len(new[0]["triangles"]) < len(old[0]["triangles"])
    assert read(dst / "building.json")["measurements"] == read(tmp_path / "npm/building.json")["measurements"]
    for wall in (old[0], new[0]):
        a, b, c = np.asarray(wall["vertices"])[wall["triangles"]].transpose(1, 0, 2)
        areas = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
        assert areas[np.array(wall["material_ids"]) == 6].sum() == pytest.approx(1.2)
        assert areas[np.array(wall["material_ids"]) == 1].sum() == pytest.approx(13.0)
    assert run(src, dict(request(src), variant="vpm", compact=True), tmp_path / "invalid") == 2


def test_shared_regions_use_measured_repeat_and_approved_finish(tmp_path, facade):
    from pathlib import Path

    lib = tmp_path / "shared"
    lib.mkdir()
    tile = Image.new("RGB", (2, 1), (123, 64, 53))
    tile.putpixel((1, 0), (19, 18, 21))
    tile.save(lib / "brick.png")
    with Image.open(tmp_path / "d.png") as d, Image.open(tmp_path / "g.png") as g:
        d.crop((30, 20, 70, 60)).save(lib / "pane.png")
        g.crop((30, 20, 70, 60)).save(lib / "mask.png")
    entries = dict(
        face=dict(image="brick.png", repeat_m=[0.5, 0.25], size_m=[3, 2], px_per_m=40),
        edge=dict(library_id=54),
        pane=dict(image="pane.png", glass="mask.png", size_m=[1, 1]),
        unused=dict(image="not-loaded.png"),
    )
    collection = save(lib / "regions.json", entries)
    plan = dict(method="atlas", regions="shared/regions.json", size=256, trim="edge", panels=facade["panels"])
    assert main(args(tmp_path, plan)) == 0
    out = tmp_path / "out"
    layout = read(out / "layout.json")
    x, y, w, h = layout["regions"]["face"]
    assert (w, h) == (120, 80)
    with Image.open(out / "diffuse.png") as color, Image.open(out / "roughness.png") as rough:
        assert [color.getpixel((x + i, y))[0] for i in (0, 9, 10, 19, 20)] == [123, 123, 19, 19, 123]
        x, y, *_ = layout["regions"]["edge"]
        assert color.getpixel((x, y)) == (230, 210, 181)
        assert rough.getpixel((x - 4, y)) == (255, 255, 255)
    assert (
        layout["library"]["sha256"]
        == read(Path(__file__).parents[1] / "library/materials/materials.json")["sha256"]
    )
    for bad in (1, 41, False, 1001):
        save(collection, dict(entries, edge=dict(library_id=bad)))
        assert main(args(tmp_path, plan, "invalid")) == 2
    save(collection, dict(entries, pane=dict(entries["pane"], size_m=[1, 1.1])))
    assert main(args(tmp_path, plan, "wrong-size")) == 2


def hybrid_plan(root, facade):
    plan = bake_plan(root)
    return dict(
        method="atlas",
        size=256,
        trim="edge",
        panels=facade["panels"],
        bake={k: plan[k] for k in ("building", "views")},
        regions=dict(face=dict(library_id=54), edge=dict(library_id=57), pane=dict(bake=True)),
    )


def test_hybrid_uses_native_window_and_library_wall(tmp_path, facade):
    plan = hybrid_plan(tmp_path, facade)
    assert main(args(tmp_path, plan)) == 0
    dest = tmp_path / "out"
    layout = read(dest / "layout.json")
    assert layout["baked_regions"] == ["pane"]
    x, y, w, h = layout["regions"]["pane"]
    assert (w, h) == (64, 64)
    with Image.open(dest / "diffuse.png") as d, Image.open(dest / "metallic.png") as m:
        assert d.getpixel((x, y + 28)) == (42, 63, 74)
        assert d.getpixel((x + 16, y + 28)) == (255, 255, 255)
        assert m.getpixel((x, y + 28)) == (0, 0, 0)
        assert m.getpixel((x + 16, y + 28)) == (255, 255, 255)
    assert main(args(tmp_path, dict(plan, diffuse="d.png", glass="g.png"), "prebuilt")) == 2
    plan["regions"]["face"] = {"bake": True}
    assert main(args(tmp_path, plan, "both")) == 0
    x, y, w, h = read(tmp_path / "both/layout.json")["regions"]["face"]
    assert (w, h) == (192, 128)
    with Image.open(tmp_path / "both/diffuse.png") as d:
        assert [d.getpixel((x + i, y + 60)) for i in range(63, 68)] == [(237, 218, 186)] * 5
    plan.pop("bake")
    assert main(args(tmp_path, plan, "missing")) == 2


def test_hybrid_only_reuses_identical_crops(tmp_path, capsys):
    import hashlib

    import ezdxf

    src = drawing(tmp_path / "test.dxf")
    doc = ezdxf.readfile(src)
    doc.modelspace().query('LWPOLYLINE[layer=="WIN"]').first.translate(-875, 0, 0)
    doc.modelspace().add_lwpolyline(
        [(1975, 1000), (2975, 1000), (2975, 2000), (1975, 2000)], close=True, dxfattribs={"layer": "WIN"}
    )
    doc.saveas(src)
    assert run(src, dict(request(src), variant="npm", compact=True), tmp_path / "npm") == 0
    ops = read(tmp_path / "npm/building.json")["measurements"][0]["openings"]
    rules = dict(wall="face", windows={op["id"]: "pane" for op in ops})
    plan = hybrid_plan(tmp_path, {"panels": {"south": rules}})
    assert main(args(tmp_path, plan)) == 0
    path = tmp_path / "views/views.json"
    views = read(path)
    for channel, pixel in [("render", (255, 0, 0, 255)), ("glass", 255)]:
        asset = views["views"][0][channel]
        image = path.parent / asset["file"]
        original = image.read_bytes()
        with Image.open(image) as im:
            im.putpixel((8, 60), pixel)
            im.save(image)
        asset["sha256"] = hashlib.sha256(image.read_bytes()).hexdigest()
        save(path, views)
        assert main(args(tmp_path, plan, "invalid")) == 2
        assert "distinct projections" in capsys.readouterr().err
        assert not (tmp_path / "invalid").exists()
        image.write_bytes(original)
        asset["sha256"] = hashlib.sha256(original).hexdigest()


def test_shared_solid_on_unequal_walls(tmp_path):
    import ezdxf

    src = drawing(tmp_path / "blank.dxf")
    doc = ezdxf.readfile(src)
    doc.layers.add("EAST")
    doc.modelspace().add_lwpolyline(
        [(4000, 500), (8000, 500), (8000, 2500), (4000, 2500)], close=True, dxfattribs={"layer": "EAST"}
    )
    doc.saveas(src)
    cfg = dict(request(src), variant="npm", drop_layers={"WIN": "plain walls"})
    cfg["panels"]["south"]["layers"].pop("window")
    cfg["panels"]["east"] = dict(outward=[1, 0], origin_m=[3, 0, 0], depth_m=0.3, layers={"wall": "EAST"})
    assert run(src, cfg, tmp_path / "npm") == 0
    Image.new("RGB", (8, 8), (51, 40, 30)).save(tmp_path / "trim.png")
    plan = dict(
        method="atlas",
        size=256,
        trim="edge",
        regions=dict(face=dict(library_id=54), edge=dict(image="trim.png")),
        panels={key: dict(wall="face", windows={}) for key in cfg["panels"]},
    )
    assert main(args(tmp_path, plan)) == 0
    assert Image.open(tmp_path / "out/metallic.png").size == (128, 128)
    with Image.open(tmp_path / "out/roughness.png") as im:
        assert im.size == (256, 256) and im.getextrema() == ((160, 255),) * 3
    plan["regions"]["face"] = {"image": "trim.png"}
    assert main(args(tmp_path, plan, "stretched")) == 2


def test_repeat_at_exact_pixel_boundaries(tmp_path, facade):
    import numpy as np

    tile = np.zeros((20, 40, 3), np.uint8)
    tile[:, :, 0] = np.arange(40)
    tile[:, :, 1] = np.arange(20)[:, None]
    Image.fromarray(tile).save(tmp_path / "tile.png")
    plan = hybrid_plan(tmp_path, facade)
    plan["regions"]["face"] = dict(image="tile.png", size_m=[3, 2], repeat_m=[0.5, 0.25], px_per_m=40)
    assert main(args(tmp_path, plan)) == 0
    x, y, w, h = read(tmp_path / "out/layout.json")["regions"]["face"]
    with Image.open(tmp_path / "out/diffuse.png") as d:
        assert np.array_equal(np.asarray(d)[y : y + h, x : x + w], np.tile(tile[::2, 1::2], (8, 6, 1)))


def test_library_cannot_hide_missing_glass_map(tmp_path, facade, capsys):
    import hashlib

    plan = hybrid_plan(tmp_path, facade)
    assert main(args(tmp_path, plan)) == 0
    out = tmp_path / "out"
    path = out / "metallic.png"
    Image.new("RGB", (128, 128)).save(path)
    layout = read(out / "layout.json")
    layout["maps"]["metallic"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    save(out / "layout.json", layout)
    assert main(["facade-readback", str(out), str(out / "missing.fbx"), "--blender", "unused"]) == 2
    assert "placeholder" in capsys.readouterr().err


def test_texture_cache_is_bound_to_pixels_and_never_skips_mesh_checks(tmp_path, facade):
    facade = named_plan(tmp_path, facade)
    cache = ["--cache-dir", str(tmp_path / "cache")]
    assert main([*args(tmp_path, facade, "initial"), *cache]) == 0
    # A mask-only change at the same path must rebuild metal and roughness.
    path = tmp_path / "glass.png"
    with Image.open(path) as image:
        mask = image.copy()
    mask.putpixel((12, 15), 0)
    mask.save(path)
    assert main([*args(tmp_path, facade, "updated"), *cache]) == 0
    assert main(args(tmp_path, facade, "clean")) == 0
    profile = read(tmp_path / "updated/build-profile.json")
    assert {s["item"]: s["state"] for s in profile["stages"] if s["stage"] == "texture"} == {
        "diffuse": "hit", "roughness": "miss", "metallic": "miss"}
    for f in (tmp_path / "clean").iterdir():
        assert (tmp_path / "updated" / f.name).read_bytes() == f.read_bytes()
    mesh = tmp_path / "npm/mesh.json"
    data = read(mesh)
    data["meshes"][0]["vertices"][0][0] += 0.001
    save(mesh, data)
    assert main([*args(tmp_path, facade, "rejected"), *cache]) == 2
    assert not (tmp_path / "rejected").exists()


def test_bake_cache_tracks_finish_bytes(tmp_path, facade):
    plan = bake_plan(tmp_path)
    plan["finishes"] = {"south": dict(image="tile.png", repeat_m=[0.5, 0.5])}
    for name, red, state in (("cold", 50, "miss"), ("warm", 50, "hit"), ("edit", 180, "miss")):
        Image.new("RGB", (2, 1), (red, 10, 90)).save(tmp_path / "tile.png")
        assert main([*args(tmp_path, plan, name), "--cache-dir", str(tmp_path / "cache")]) == 0
        rows = read(tmp_path / name / "build-profile.json")["stages"]
        assert [s["state"] for s in rows if s["stage"] == "bake-panel"] == [state]
    assert main(args(tmp_path, plan, "clean")) == 0
    assert (tmp_path / "edit/diffuse.png").read_bytes() == (tmp_path / "clean/diffuse.png").read_bytes()
    assert (tmp_path / "warm/diffuse.png").read_bytes() != (tmp_path / "edit/diffuse.png").read_bytes()


@pytest.mark.parametrize("other", [(240, 0), (0, 240), (240, 240)])
def test_wrap_padding_covers_opposite_edges_and_corners(other):
    from dt_ai.intake.facade_maps import _layout
    with pytest.raises(ValueError, match="padding"):
        _layout({"wall": [0, 0, 16, 16], "edge": [*other, 16, 16]}, 256)
    _layout({"wall": [0, 0, 16, 16], "edge": [232, 0, 16, 16]}, 256)
