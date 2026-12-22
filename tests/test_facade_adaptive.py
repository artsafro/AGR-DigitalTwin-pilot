"""Pattern: new-case. Opt-in measured atlas selection, locality and validation."""
from hashlib import sha256

from PIL import Image
import pytest

from dt_ai.cli.agr import main
from test_facade_texture import args, facade, hybrid_plan, named_plan, read  # noqa: F401

pytestmark = pytest.mark.usefixtures("admitted_writer_fixture")


def adaptive(tmp_path, facade):
    plan = hybrid_plan(tmp_path, facade)
    Image.new("RGB", (8, 8), (21, 185, 99)).save(tmp_path/"tile.png")
    plan.update(method="auto", px_per_m=64)
    plan["regions"]["face"] = dict(image="tile.png", repeat_m=[.5, .25])
    del plan["regions"]["pane"]
    return plan


def build(root, plan, name):
    assert main([*args(root, plan, name), "--cache-dir", str(root/"cache")]) == 0
    folder = root/name
    return read(folder/"layout.json"), {s["item"]: s["state"] for s in
                                       read(folder/"build-profile.json")["stages"]
                                       if s["stage"] == "atlas-region"}


def test_per_region_incremental_auto(tmp_path, facade):
    plan = adaptive(tmp_path, facade)
    first, states = build(tmp_path, plan, "before")
    assert states == {"face": "miss", "pane": "miss"}
    assert first["adaptive"]["strategies"] == {"face": "repeat", "edge": "solid", "pane": "bake"}
    assert first["regions"]["face"][2:] == [192, 128]
    assert first["regions"]["pane"][2:] == [64, 64]
    _, states = build(tmp_path, plan, "warm")
    assert states == {"face": "hit", "pane": "hit"}
    Image.new("RGB", (8, 8), (90, 30, 105)).save(tmp_path/"tile.png")
    changed, states = build(tmp_path, plan, "revised")
    assert states == {"face": "miss", "pane": "hit"}
    assert first["maps"]["diffuse"] != changed["maps"]["diffuse"]
    assert first["maps"]["metallic"] == changed["maps"]["metallic"]
    assert main(args(tmp_path, plan, "clean")) == 0
    for f in (tmp_path/"clean").iterdir():
        assert f.read_bytes() == (tmp_path/"revised"/f.name).read_bytes()
    # A cached bake cannot mask a stale VPM capture.
    for f in (tmp_path/"views").glob("*.png"):
        f.write_bytes(b"stale")
    assert main([*args(tmp_path, plan, "bad"), "--cache-dir", str(tmp_path/"cache")]) == 2
    assert not (tmp_path/"bad").exists()


def test_stable_layout_when_one_region_changes_size(tmp_path, facade):
    plan = adaptive(tmp_path, facade)
    first, _ = build(tmp_path, plan, "initial")
    path = tmp_path/"initial/layout.json"
    plan.update(previous_layout=dict(path="initial/layout.json", sha256=sha256(path.read_bytes()).hexdigest()),
                px_per_m=32)
    result, states = build(tmp_path, plan, "smaller")
    assert states == {"face": "miss", "pane": "hit"}
    assert result["regions"]["face"][2:] == [96, 64]
    assert result["adaptive"]["retained"] == ["edge", "pane"]
    for key in ["pane", "edge"]:
        assert first["regions"][key] == result["regions"][key]
    path.write_bytes(path.read_bytes()+b" ")
    assert main(args(tmp_path, plan, "stale")) == 2


def test_auto_preserves_measured_images_and_rejects_stretch(tmp_path, facade):
    plan = named_plan(tmp_path, facade)
    plan.update(method="auto", px_per_m=40)
    plan["regions"]["face"]["size_m"] = [3, 2]
    plan["regions"]["pane"]["size_m"] = [1, 1]
    layout, _ = build(tmp_path, plan, "authored")
    assert layout["adaptive"]["strategies"]["pane"] == "image"
    plan["regions"]["pane"]["size_m"] = [1.5, 1]
    assert main(args(tmp_path, plan, "wrong")) == 2
    del plan["regions"]["pane"]["size_m"]
    assert main(args(tmp_path, plan, "unknown")) == 2


@pytest.mark.parametrize("fault", ["missing", "oversize", "invalid-density", "wrong-kind"])
def test_no_automatic_loss_of_scale(tmp_path, facade, fault):
    plan = adaptive(tmp_path, facade)
    if fault == "missing":
        del plan["bake"]
    if fault == "oversize":
        plan["px_per_m"] = 512
    if fault == "invalid-density":
        plan["px_per_m"] = False
    if fault == "wrong-kind":
        plan["regions"]["pane"] = dict(library_id=54)
    assert main(args(tmp_path, plan, "refused")) == 2
    assert not (tmp_path/"refused").exists()


def test_wall_edit_does_not_rebake_the_window(tmp_path, facade):
    from test_facade_texture import save

    plan = hybrid_plan(tmp_path, facade)
    plan.update(method="auto", px_per_m=64)
    del plan["regions"]["face"]
    first, _ = build(tmp_path, plan, "source")
    path = tmp_path/"views/views.json"
    data = read(path)
    item = data["views"][0]["render"]
    render = path.parent/item["file"]
    with Image.open(render) as im:
        image = im.copy()
    image.putpixel((6, 8), (112, 137, 9, 255))
    image.save(render)
    item["sha256"] = sha256(render.read_bytes()).hexdigest()
    save(path, data)
    changed, states = build(tmp_path, plan, "revision")
    assert states == {"face": "miss", "pane": "hit"}
    assert first["maps"]["diffuse"] != changed["maps"]["diffuse"]
    assert main(args(tmp_path, plan, "fresh")) == 0
    for f in (tmp_path/"fresh").iterdir():
        assert f.read_bytes() == (tmp_path/"revision"/f.name).read_bytes()


def test_repeated_finish_resizes_without_stretch(tmp_path, facade):
    from test_facade_intake import request, run
    import ezdxf

    plan = named_plan(tmp_path, facade)
    plan.update(method="auto", px_per_m=40)
    plan["regions"]["pane"]["size_m"] = [1, 1]
    plan["regions"]["face"] = dict(image="brick.png", repeat_m=[.5, .25])
    tile = Image.new("RGB", (2, 1), (150, 30, 20))
    tile.putpixel((1, 0), (44, 99, 196))
    tile.save(tmp_path/"brick.png")
    first, _ = build(tmp_path, plan, "width3")
    path = tmp_path/"width3/layout.json"
    plan.update(previous_layout=dict(path="width3/layout.json", sha256=sha256(path.read_bytes()).hexdigest()))
    src = tmp_path/"extended.dxf"
    doc = ezdxf.readfile(tmp_path/"test.dxf")
    wall, = doc.modelspace().query('LWPOLYLINE[layer=="WALL"]')
    wall.set_points([(100,500), (4600,500), (4600,2500), (100,2500)])
    doc.saveas(src)
    assert run(src, dict(request(src), variant="npm"), tmp_path/"extended") == 0
    cmd = args(tmp_path, plan, "width45")
    cmd[1:3] = [str(tmp_path/"extended"/k) for k in ("building.json", "mesh.json")]
    assert main([*cmd, "--cache-dir", str(tmp_path/"cache")]) == 0
    second = read(tmp_path/"width45/layout.json")
    assert second["adaptive"]["retained"] == ["edge", "pane"]
    for folder, layout, width in [("width3", first, 120), ("width45", second, 180)]:
        assert layout["adaptive"]["density_xy"]["face"] == [40, 40]
        x, y, w, h = layout["regions"]["face"]
        assert (w, h) == (width, 80)
        with Image.open(tmp_path/folder/"diffuse.png") as img:
            row = [img.getpixel((x+i, y)) for i in range(w)]
        assert len(set(row)) == 2 and row[20:] == row[:-20]


@pytest.mark.blender
def test_adaptive_fbx_roundtrip(tmp_path, facade, admitted_writer_native):
    import os
    import subprocess
    import sys

    blender = os.environ.get("DT_BLENDER")
    if not blender:
        pytest.skip("set DT_BLENDER for native FBX")
    copy, env = admitted_writer_native
    root = copy("library/windows/standard.json").parents[2]
    copy("tools/export/export_mesh_blender.py")
    copy("tools/blender/facade_materials.py")
    plan = adaptive(tmp_path, facade)
    plan["regions"]["edge"] = dict(image="edge.png")
    Image.new("RGB", (8,8), (45,57,62)).save(tmp_path/"edge.png")
    cmd = args(tmp_path, plan) + ["--blender", blender, "--cache-dir", str(tmp_path/"cache")]
    proc = subprocess.run(
        [sys.executable, "-c", "from dt_ai.cli.agr import main; raise SystemExit(main())", *cmd],
        cwd=root, env={**os.environ, **env, "PYTHONPATH": str(root/"src")},
        capture_output=True, text=True, timeout=240)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = read(tmp_path/"out/review.json")
    assert report["status"] == "match" and not report["delivery_passed"]
    assert report["checked_meshes"] == 2 and report["embedded_maps"] == 3


def test_nonintegral_density_uses_only_the_measured_span(tmp_path, facade):
    plan = adaptive(tmp_path, facade)
    plan["px_per_m"] = 40.125
    layout, _ = build(tmp_path, plan, "fractional")
    x, y, width, height = layout["regions"]["face"]
    assert [width, height] == [121, 81]
    mesh = read(tmp_path/"fractional/mesh.json")["meshes"][0]
    found = 0
    for face, chart in zip(mesh["polygons"], mesh["polygon_uv"], strict=True):
        if all(abs(mesh["vertices"][i][1]) < 1e-8 for i in face):
            found += 1
            for i, (u, v) in zip(face, chart, strict=True):
                a, _, b = mesh["vertices"][i]
                assert (u*256-x, v*256-(256-y-height)) == pytest.approx((a*40.125, b*40.125))
    assert found > 0
