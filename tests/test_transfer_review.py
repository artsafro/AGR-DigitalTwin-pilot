"""Pattern: new-case. Paired facade transfer evidence in a common orthographic view."""

import hashlib
import json

import pytest
from PIL import Image, ImageDraw

from dt_ai.cli.agr import main


def write(path, data):
    path.write_text(json.dumps(data))
    return path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def png(path, image):
    image.save(path)
    return {"file": path.name, "sha256": sha(path)}


def elevations(tmp_path):
    panels, reference, target = [], [], []
    for i, normal in enumerate(([0, -1], [1, 0])):
        origin = [4 * i, 0, 0]
        openings = [dict(kind="window", id=str(k), rect_m=[k + 0.1, 0.5, k + 0.9, 1.5]) for k in range(3 - i)]
        panels.append(dict(id=str(i), outward=normal, origin_m=origin, size_m=[4, 0.2, 2], openings=openings))
        rgb = Image.new("RGBA", (40, 20), "white")
        glass = Image.new("L", (40, 20))
        for x in [2, 12, 22] if i == 0 else [2, 12]:
            ImageDraw.Draw(glass).rectangle((x, 6, x + 5, 13), 255)
        rgb.paste((0, 100, 150, 255), mask=glass)
        for label, rows in (("ref", reference), ("out", target)):
            rows.append(
                dict(
                    panel=str(i),
                    camera=dict(projection="orthographic", origin_m=origin, outward=normal, px_per_m=10),
                    render=png(tmp_path / f"{label}{i}.png", rgb),
                    glass=png(tmp_path / f"{label}{i}-mask.png", glass),
                )
            )
        target[-1]["source_render_sha256"] = reference[-1]["render"]["sha256"]
    building = write(
        tmp_path / "building.json", dict(schema="agr-building/1", units="m", measurements=panels)
    )

    def bundle(views):
        return dict(schema="agr-elevations/1", building_sha256=sha(building), views=views)

    ref = write(tmp_path / "ref.json", bundle(reference))
    return building, ref, dict(bundle(target), reference_sha256=sha(ref))


def check(tmp_path, capsys, building, ref, target, code):
    result = main(["facade-check", str(building), str(ref), str(write(tmp_path / "out.json", target))])
    captured = capsys.readouterr()
    assert result == code, captured
    return json.loads(captured.out)


def test_two_views_match_in_any_order(tmp_path, capsys):
    building, ref, target = elevations(tmp_path)
    target["views"].reverse()
    result = check(tmp_path, capsys, building, ref, target, 0)
    assert result["status"] == "match" and result["delivery_passed"] is False
    assert [len(r["windows"]) for r in result["panels"]] == [3, 2]
    assert all(w["iou"] == 1 for p in result["panels"] for w in p["windows"])


@pytest.mark.parametrize(
    "case,expected",
    [
        ("camera", "camera"),
        ("scale", "scale"),
        ("view", "view_set"),
        ("source", "source_render"),
        ("mask", "window_mask"),
        ("white", "extra_glass"),
        ("gap", "coverage"),
        ("shift", "window_mask"),
        ("color", "appearance"),
    ],
)
def test_transfer_defects_are_localized(tmp_path, capsys, case, expected):
    building, ref, target = elevations(tmp_path)
    view, other = target["views"]
    if case == "camera":
        view["camera"]["outward"] = [1, 0]
    elif case == "scale":
        view["camera"]["px_per_m"] = 10.1
    elif case == "view":
        target["views"].pop()
    elif case == "source":
        view["source_render_sha256"] = other["render"]["sha256"]
    elif case == "mask":
        view["glass"] = other["glass"]
    else:
        field = "glass" if case in ("shift", "white") else "render"
        with Image.open(tmp_path / view[field]["file"]) as im:
            im.load()
            if case == "white":
                im.putpixel((36, 9), 255)
            elif case == "gap":
                im.putpixel((36, 9), (0, 0, 0, 0))
            elif case == "color":
                im.putpixel((36, 9), (0, 0, 0, 255))
            else:
                im.paste(0, (22, 6, 28, 14))
                im.paste(255, (23, 6, 29, 14))
            view[field] = png(tmp_path / "mutation.png", im)
    result = check(tmp_path, capsys, building, ref, target, 1)
    assert expected in result["issues"]
    if case == "shift":
        windows = result["panels"][0]["windows"]
        assert windows[-1]["shift_m"] == pytest.approx([0.1, 0])
        assert windows[-1]["iou"] == pytest.approx(5 / 7)
        assert [w["id"] for w in windows if w["iou"] < 1] == ["2"]


@pytest.mark.parametrize("case", ["stale", "unbound", "profile", "duplicate", "foreign", "gray"])
def test_incomplete_transfer_cannot_pass(tmp_path, capsys, case):
    building, ref, target = elevations(tmp_path)
    view, other = target["views"]
    if case == "stale":
        building.write_text(building.read_text() + " ")
    elif case == "unbound":
        view["glass"]["sha256"] = "0" * 64
    elif case == "profile":
        view["glass"] = view["render"]
    elif case == "duplicate":
        other["panel"] = view["panel"]
    elif case == "foreign":
        view["render"]["file"] = "../foreign.png"
    else:
        view["glass"] = png(tmp_path / "gray.png", Image.new("L", (40, 20), 128))
    assert main(["facade-check", str(building), str(ref), str(write(tmp_path / "out.json", target))]) == 2


def test_phase_from_blender_readback(tmp_path, capsys):
    geometry = dict(
        vertices=[[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]],
        polygons=[[0, 1, 2], [0, 2, 3]],
        polygon_uv=[[[0, 0], [0.5, 0], [0.5, 0.5]], [[0.02, 0], [0.52, 0.5], [0.02, 0.5]]],
        polygon_material=["brick", "brick"],
    )
    mesh = dict(name="wall", face_geometry=geometry, uv_channels=1)
    src = write(tmp_path / "readback.json", dict(readback_ok=True, meshes=[mesh]))
    args = ["uv-phase", str(src), "wall", "4096"]
    assert main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["max_gap_px"] == pytest.approx(81.92)
    assert report["defects"][0]["edge"] == [0, 2]
    assert main([*args, "--seam", "0", "2"]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "not_run"
    assert main([*args, "--period", "0.02", "1"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "pass"
    geometry["polygons"][1][1] = 42
    write(src, dict(readback_ok=True, meshes=[mesh]))
    assert main(args) == 2


@pytest.mark.parametrize("ppm", [200, 201])
def test_capture_projects_geometry_and_checks_readback(tmp_path, capsys, admitted_writer_fixture, ppm):
    import ezdxf
    from PIL import Image

    doc = ezdxf.new("R2018", units=4)
    for layer, left, bottom, right, top in [("wall", 0, 0, 4000, 2000), ("win", 1000, 500, 3000, 1500)]:
        doc.layers.add(layer)
        doc.modelspace().add_lwpolyline(
            [(left, bottom), (right, bottom), (right, top), (left, top)],
            close=True,
            dxfattribs={"layer": layer},
        )
    src = tmp_path / "side.dxf"
    doc.saveas(src)
    cfg = dict(
        sha256=sha(src),
        materials=dict(wall=1, reveal=6),
        windows=dict(columns=2, rows=1, inset_m=0.05),
        panels={
            "side": dict(
                origin_m=[8400, 1200, 100],
                outward=[0.6, -0.8],
                depth_m=0.3,
                layers=dict(wall="wall", window="win"),
            )
        },
        mesh_origin_m=[8400, 1200, 100],
    )
    out = tmp_path / "built"
    assert main(["facade", str(src), str(out), "--request", str(write(tmp_path / "request.json", cfg))]) == 0
    building = out / "building.json"
    folder = tmp_path / "ref"
    args = ["facade-capture", str(building), str(out / "mesh.json"), str(folder), "--px-per-m", str(ppm)]
    assert main(args) == 0
    capsys.readouterr()
    manifest = folder / "views.json"
    data = json.loads(manifest.read_bytes())
    view = data["views"][0]
    with Image.open(folder / view["glass"]["file"]) as img:
        assert img.size == (4 * ppm, 2 * ppm)
        assert img.getpixel((300, 200)) == 255
        assert img.getpixel((2 * ppm, ppm)) == 0
        assert img.getpixel((50, 200)) == 0
    view["source_render_sha256"] = view["render"]["sha256"]
    data["reference_sha256"] = sha(manifest)
    dest = write(folder / "target.json", data)
    assert main(["facade-check", str(building), str(manifest), str(dest)]) == 0
    assert main(args) == 2
    # Same outer wall dimensions, different window subdivision.
    revised = json.loads(building.read_bytes())
    revised["parameters"]["windows"]["columns"] = 3
    write(building, revised)
    args[3] = str(tmp_path / "stale")
    assert main(args) == 2
    assert not (tmp_path / "stale").exists()


def test_capture_requires_gate_before_creating_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("AGR_JOB", raising=False)
    dest = tmp_path / "capture"
    assert main(["facade-capture", "missing.json", "mesh.json", str(dest), "--px-per-m", "90"]) == 2
    assert "Gate 1" in capsys.readouterr().err
    assert not dest.exists()


def test_replaced_reference_cannot_be_compared_silently(tmp_path, capsys):
    building, ref, target = elevations(tmp_path)
    ref.write_text(ref.read_text() + " ")
    assert main(["facade-check", str(building), str(ref), str(write(tmp_path / "out.json", target))]) == 2
    assert "reference" in capsys.readouterr().err


def test_invalid_opening_is_not_silently_treated_as_a_void(tmp_path, capsys):
    building, ref, target = elevations(tmp_path)
    model = json.loads(building.read_bytes())
    model["measurements"][0]["openings"][0]["kind"] = "windwo"
    write(building, model)
    reference = json.loads(ref.read_bytes())
    reference["building_sha256"] = target["building_sha256"] = sha(building)
    target["reference_sha256"] = sha(write(ref, reference))
    assert main(["facade-check", str(building), str(ref), str(write(tmp_path / "out.json", target))]) == 2
    assert "kind" in capsys.readouterr().err


def test_step_boundary_at_pixel_centre(tmp_path, admitted_writer_fixture):
    from dt_ai.geometry.facade import build
    from dt_ai.intake.facade import ROOT

    step = [[0, 0], [4, 0], [4, 1.5], [2, 1.5], [2, 3], [0, 3]]
    panel = dict(
        id="step",
        origin_m=[0, 0, 0],
        outward=[0, -1],
        size_m=[4, 0.2, 3],
        openings=[],
        profiles_m=[step, step],
    )
    params = dict(
        variant="vpm", materials=dict(wall=1, reveal=6), windows=dict(columns=2, rows=1, inset_m=0.05)
    )
    mesh, _ = build([panel], params, json.loads((ROOT / "library/windows/standard.json").read_bytes()))
    model = write(
        tmp_path / "building.json",
        dict(schema="agr-building/1", units="m", parameters=params, measurements=[panel]),
    )
    source = write(tmp_path / "mesh.json", mesh)
    dest = tmp_path / "ref"
    assert main(["facade-capture", str(model), str(source), str(dest), "--px-per-m", "51"]) == 0
    with Image.open(dest / "0.png") as image:
        assert image.getpixel((120, 76))[-1] == 0
        assert image.getpixel((120, 77))[-1] == 255


def test_high_depth_render_cannot_pass_by_truncation(tmp_path):
    import struct
    import zlib
    from dt_ai.intake.transfer_review import compare

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    building, ref, candidate = elevations(tmp_path)
    render = candidate["views"][0]["render"]
    path = tmp_path / render["file"]
    with Image.open(path) as image:
        width, height = image.size
        raw = image.tobytes()
    # Preserve every upper byte. The lower byte changes both colour and alpha.
    rows = b"".join(b"\0" + b"".join(bytes([v, 1]) for v in raw[i:i+4*width])
                    for i in range(0, len(raw), 4*width))
    header = struct.pack(">IIBBBBB", width, height, 16, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    render["sha256"] = sha(path)
    with pytest.raises(ValueError, match="8-bit"):
        compare(building, ref, write(tmp_path / "candidate.json", candidate))
