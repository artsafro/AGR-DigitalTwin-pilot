"""Pattern: new-case. Staged studies must remain advisory, reproducible and copy-only."""
import json

from PIL import Image
import pytest

from dt_ai.cli import agr, core_mcp
from dt_ai.core.io import file_sha256, write_json
from dt_ai.intake.stage_study import STUDIES


@pytest.fixture
def lab(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AGR_INTAKE_ROOT", str(tmp_path))
    (tmp_path / "previews").mkdir()

    def pin(name, data):
        path = tmp_path / "inputs" / name
        path.parent.mkdir(exist_ok=True)
        if isinstance(data, Image.Image):
            data.save(path)
        else:
            write_json(path, data)
        return dict(path="inputs/" + name, sha256=file_sha256(path))

    def run(req, code=0, output=None, mcp=False):
        f = pin("request.json", req)
        key = "stage-study" if "scenario" in req else "twin-review"
        if mcp:
            command = core_mcp.load_commands(core_mcp.CATALOG)[key.replace("-", "_")]
            payload, error = core_mcp.execute(command, dict(source=f["path"], sha256=f["sha256"]))
            assert not error and payload["exit_code"] == code, payload
            return payload["result"]
        args = [key, f["path"], "--sha256", f["sha256"]]
        if output:
            args += ["--out", str(output)]
        actual = agr.main(args)
        result = json.loads(capsys.readouterr().out)
        assert actual == code, result
        assert result.get("advisory") is True if code != 2 else result["status"] == "blocked"
        assert "passed" not in result
        return result

    return pin, run


def plate(name, x=0, y=0, width=1):
    return dict(id=name, vertices=[[x, y, 0], [x + width, y, 0], [x + width, y, 1], [x, y, 1]],
                faces=[[0, 1, 2, 3]], kind="panel", materials=["finish"])


def scene(pin, name, *parts):
    return dict(file=pin(name, dict(schema="agr-review-mesh/1", units="m", parts=parts)))


def test_missing_occluded_extra_and_html(lab, tmp_path):
    pin, run = lab
    req = dict(frame="site", tolerance_mm=10,
               reference=scene(pin, "a.json", plate("a"), plate("<hidden>", y=.2)),
               candidate=scene(pin, "b.json", plate("a"), plate("extra", 3)))
    target = tmp_path / "previews" / "map.html"
    result = run(req, 1, target)
    rows = {r["id"]: r for r in result["components"]}
    assert "missing" in rows["<hidden>"]["flags"] and "extra" in rows["extra"]["flags"]
    assert rows["<hidden>"]["views"]["XZ"]["missing_m2"] == 1
    assert rows["extra"]["match"]["status"] == "exact"
    assert sorted(next(iter(result["prototypes"].values()))) == ["<hidden>", "a"]
    assert "&lt;hidden&gt;" in target.read_text() and "<hidden>" not in target.read_text()
    original = file_sha256(target)
    run(req, 2, target)
    assert file_sha256(target) == original
    run(req, 2, tmp_path / "leak.html")
    assert not (tmp_path / "leak.html").exists()


@pytest.mark.parametrize("shift,code", [(0.00001, 0), (.01, 0), (.0101, 1)])
def test_tolerance_and_depth(lab, shift, code):
    pin, run = lab
    req = dict(frame="site", tolerance_mm=10, reference=scene(pin, "a.json", plate("a")),
               candidate=scene(pin, "b.json", plate("a", y=shift)))
    row, = run(req, code)["components"]
    assert row["views"]["XZ"]["extra_m2"] == 0
    assert row["bounds_error_mm"] == pytest.approx(shift * 1000)
    assert bool(row["flags"]) == bool(code)


def test_library_ambiguity_and_exact_identity(lab):
    pin, run = lab
    req = dict(frame="site", tolerance_mm=10, reference=scene(pin, "a.json", plate("a")),
               candidate=scene(pin, "b.json", plate("a", width=1.005)),
               library=scene(pin, "c.json", plate("a"), plate("b", width=1.01)))
    data = run(req)
    assert data["components"][0]["match"]["status"] == "ambiguous"
    assert run(req, mcp=True) == data
    req["library"] = req["reference"]
    assert run(req)["components"][0]["match"]["status"] == "review"


def test_opening_depth_and_missing_cut(lab):
    pin, run = lab
    panel = dict(id="south", origin_m=[0, 0, 0], outward=[0, -1], size_m=[3, .3, 2],
                 openings=[dict(kind="window", id="w", rect_m=[1, .5, 2, 1.5])])
    building = dict(schema="agr-building/1", parameters={"materials": {"wall": 1, "reveal": 6}},
                    units="m", measurements=[panel])
    req = dict(frame="site", tolerance_mm=10, reference=dict(file=pin("a.json", building)))
    panel["openings"] = []
    req["candidate"] = dict(file=pin("b.json", building))
    wall, window = run(req, 1)["components"]
    assert wall["views"]["XZ"]["extra_m2"] == 1 and "XZ" in wall["flags"]
    assert "missing" in window["flags"]
    assert wall["recipe"]["material"] == ["ID_01"]
    w = dict(plate("south/w", x=1, y=.35), kind="window")
    for point in w["vertices"]:
        point[2] += .5
    req["candidate"] = scene(pin, "c.json", w)
    window = run(req, 1)["components"][1]
    assert window["flags"] == ["outside_host"] and window["outside_host_mm"] == pytest.approx(50)


@pytest.mark.parametrize("fault", ["pin", "escape", "duplicate", "id", "units", "tolerance", "face", "link"])
def test_refuses_bad_evidence(lab, tmp_path, fault):
    pin, run = lab
    req = dict(frame="site", tolerance_mm=10, reference=scene(pin, "a.json", plate("a")),
               candidate=scene(pin, "b.json", plate("a"), plate("b")))
    candidate = req["candidate"]
    if fault == "pin":
        candidate["file"]["sha256"] = "0" * 64
    if fault == "escape":
        candidate["file"]["path"] = "inputs/../b.json"
    if fault == "duplicate":
        candidate["ids"] = {"a": "b"}
    if fault == "id":
        candidate["ids"] = {"absent": "b"}
    if fault == "units":
        candidate["file"] = pin("c.json", dict(schema="agr-review-mesh/1", units="cm", parts=[plate("c")]))
    if fault == "tolerance":
        req["tolerance_mm"] = True
    if fault == "face":
        req["candidate"] = scene(pin, "c.json", dict(plate("c"), faces=[[0, 1, 2, True]]))
    if fault == "link":
        (tmp_path / "inputs/link.json").symlink_to(tmp_path / "inputs/b.json")
        candidate["file"]["path"] = "inputs/link.json"
    run(req, 2)


def stage(stage, data, scenario="maf-npm-to-vpm"):
    return dict(scenario=scenario, stage=stage, data=data)


def test_catalog_all_eleven_gaps_have_manual_studies():
    doc = json.loads(core_mcp.CATALOG.read_bytes())
    gaps = {(s["id"], row["id"]) for s in doc["scenarios"] for row in s["stages"]
            if row["status"] == "blocked" and not row["commands"] and "stage-study" in row.get("advisories", [])}
    assert len(gaps) == 11
    assert gaps == {(s, key) for s in STUDIES for key in STUDIES[s]}


@pytest.mark.parametrize("route", ["ground-npm", "ground-vpm"])
def test_quads_preserve_seams_and_levels(lab, route):
    pin, run = lab
    spec = dict(verts=[[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], faces=[[0, 1, 2], [0, 2, 3]],
                level=[0, 0], mat=[0, 0], slots=["floor", "edge"],
                uv=[[[0, 0], [1, 0], [1, 1]], [[0, 0], [1, 1], [0, 1]]])

    def pairs(payload):
        req = stage("quads", dict(mesh=pin("mesh.json", payload), cell_m=1), route)
        return run(req)["evidence"]["pairs"]

    assert pairs(spec) == [[0, 1]]
    assert not pairs(dict(spec, level=[0, 1]))
    assert not pairs(dict(spec, mat=[1, 0]))
    spec["uv"][1][0][0] = .1
    assert not pairs(spec)


def test_ground_controls_and_budget(lab):
    pin, run = lab
    data = dict(datum="project-zero", units="m", boundary_xy=[[0, 0], [2, 0], [2, 2], [0, 2]],
                absolute_m=150, citation="PZU 1")
    req = stage("zero", dict(plan=pin("p.json", data), points=[[1, 1, 1, 151]], fbx_zero_m=0, tolerance_mm=10),
                "ground-vpm")
    assert run(req)["evidence"]["controls"]["residual_m"] == [0, 0]
    req["data"]["points"][0][0] = 3
    run(req, 2)
    counts = dict(ground=30, flora=10, maf=60)
    options = dict(a=dict(counts, maf=55), b=dict(counts, flora=8))
    req = stage("optimise", dict(current=counts, limit=96, options=options), "ground-npm")
    assert [r["over_by"] for r in run(req)["evidence"]["options"]] == [0, 2]


def test_maf_studies(lab):
    pin, run = lab
    data = dict(radius_mm=100, deviation_mm=1, current=8, triangles_per_segment=2, copies=3)
    req = stage("maf-segments", data)
    assert run(req, mcp=True)["evidence"]["delta_triangles"] == (23 - 8) * 6
    run(stage("maf-segments", dict(data, current=True)), 2)
    rec = dict(citation="record 12", tile="A", flat_normal=True, emissive=0, roughness=45, metallic=83)
    req = stage("maf-stubs", dict(record=pin("record.json", rec), tile="A"))
    assert run(req)["evidence"]["rgb"]["erm"] == [0, 45, 83]
    req["data"]["tile"] = "B"
    run(req, 2)
    rect = dict(id="1", group="g", maf="a", width_m=4, height_m=4, width_px=3000, height_px=3000,
                seam=False, repeat=True)
    req = stage("maf-atlas-strategy", dict(padding_px=16, regions=[rect, dict(rect, id="2", maf="b")]))
    options = run(req)["evidence"]["options"]
    assert not options["shared"]["in_band"]
    assert options["per_maf"]["in_band"] and options["per_maf"]["count"] == 2


def checker(pin, failed):
    row = dict(req_num="2.2.6", name="fields", auto=True, state="failed" if failed else "verified",
               errors_count=int(failed), errors="missing FNO_name" if failed else "", recommendations_count=0)
    return pin(f"checker{int(failed)}.json", dict(blender="5.1.2", extension_version="1.6.1",
                                               has_hp=True, hp=[row], lp=[]))


def test_maf_diffuse_and_sheet(lab):
    pin, run = lab
    a = Image.new("RGB", (16, 16), "red")
    before = pin("before.png", a)
    assert run(stage("maf-texture-class", dict(diffuse=before)))["evidence"]["proposal"].startswith("solid")
    alpha = pin("alpha.png", a.convert("RGBA"))
    assert run(stage("maf-texture-class", dict(diffuse=alpha)))["evidence"]["preserve_alpha"]
    a.putpixel((0, 1), (255, 1, 0))
    after = pin("after.png", a)
    assert run(stage("maf-texture-class", dict(diffuse=after)))["evidence"]["proposal"] == "retain-full-size"
    data = dict(before=12, after=16, views={"front": [before, after]}, min_px_m=512, max_px_m=1706,
                checker=checker(pin, True))
    sheet = run(stage("maf-sheet", data))["evidence"]
    assert sheet["views"]["front"]["changed_pixels"] == 1 and sheet["in_band"]
    assert sheet["checker"]["checker_verdict"] == "fail"


def test_sintez_requires_real_measured_rule_and_detects_drift(lab):
    pin, run = lab
    first, second = checker(pin, True), checker(pin, False)
    data = dict(checker=first, side="hp", req="2.2.6", message="missing FNO_name")
    req = stage("sintez-recipe", data, "sintez-fix")
    assert "FNO_name" in run(req)["evidence"]["suggestion"]
    run(stage("sintez-recipe", dict(data, checker=second), "sintez-fix"), 2)
    run(stage("sintez-recipe", dict(data, message="other FNO_name"), "sintez-fix"), 2)
    g = dict(vertices=[[0, 0, 0], [1, 0, 0], [1, 1, 0]], polygons=[[0, 1, 2]],
             polygon_uv=[[[0, 0], [1, 0], [1, 1]]], polygon_material=["wall"])
    capture = dict(readback_ok=True, meshes=[dict(name="a", face_geometry=g)])
    before = pin("ref.json", capture)
    g["polygon_uv"][0][0][0] = 1e-7
    after = pin("cand.json", capture)
    report = run(stage("sintez-sheet", dict(before=first, after=second, side="hp",
                                            before_readback=before, after_readback=after), "sintez-fix"))["evidence"]
    assert not report["unchanged"] and report["transitions"] == {"2.2.6": ["fail", "pass"]}


@pytest.mark.parametrize("fault", ["missing", "swap"])
def test_closed_cube_unchanged_silhouettes(lab, fault):
    pin, run = lab
    cube = dict(id="cube", kind="solid",
                vertices=[[x, y, z] for z in (0, 1) for x, y in [(0, 0), (1, 0), (1, 1), (0, 1)]],
                faces=[[0, 1, 2, 3], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]],
                materials=list("ABAAAA"))
    ref = scene(pin, "a.json", cube)
    if fault == "missing":
        cube["faces"].pop()
        cube["materials"].pop()
    else:
        cube["materials"][:2] = ["B", "A"]
    req = dict(reference=ref, candidate=scene(pin, "b.json", cube), frame="site", tolerance_mm=10)
    row, = run(req, 1)["components"]
    assert all(v["missing_m2"] == v["extra_m2"] == 0 for v in row["views"].values())
    assert ("closure" if fault == "missing" else "surface:B") in row["flags"]


def test_near_edge_on_under_tolerance(lab):
    pin, run = lab
    tilted = plate("a")
    for point in tilted["vertices"][2:]:
        point[1] = 1e-7
    req = dict(reference=scene(pin, "a.json", plate("a")), candidate=scene(pin, "b.json", tilted),
               frame="site", tolerance_mm=10)
    row, = run(req)["components"]
    assert row["views"]["XY"]["boundary_mm"] == pytest.approx(.0001)


def test_no_lossy_solid_inference(lab, tmp_path):
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    _, run = lab
    path = tmp_path / "inputs" / "rgb16.png"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 16, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(struct.pack(">B6H", 0, 1280, 0, 0, 1300, 0, 0)))
                     + chunk(b"IEND", b""))
    req = stage("maf-texture-class", dict(diffuse=dict(path="inputs/rgb16.png", sha256=file_sha256(path))))
    assert "RGB8" in run(req, 2)["reason"]


def test_unclassified_only_inherits_a_unique_library_kind(lab):
    pin, run = lab
    ref = scene(pin, "a.json", plate("a"))
    untyped = dict(plate("a"), kind="unclassified")
    req = dict(frame="site", tolerance_mm=10, reference=ref, candidate=scene(pin, "b.json", untyped))
    row, = run(req)["components"]
    assert row["kind_source"] == "unique_library_shape" and row["match"]["status"] == "exact"
    req["library"] = scene(pin, "c.json", plate("panel"), dict(plate("other", 10), kind="door"))
    row, = run(req, 1)["components"]
    assert "ambiguous_kind" in row["flags"] and row["candidate_kind"] == "unclassified"


def test_real_dxf_measurement_vs_snapshot_before_gate(lab, tmp_path, monkeypatch):
    from test_facade_intake import drawing, request

    monkeypatch.delenv("AGR_JOB", raising=False)
    pin, run = lab
    folder = tmp_path / "inputs"
    folder.mkdir()
    src = drawing(folder / "south.dxf")
    spec = request(src)
    ref = dict(file=dict(path="inputs/south.dxf", sha256=file_sha256(src)), selection=pin("sel.json", spec))
    panel = dict(id="south", origin_m=[0, 0, 0], outward=[0, -1], size_m=[3, .3, 2],
                 openings=[dict(kind="window", id="w", rect_m=[1, .5, 2, 1.5])])
    doc = dict(schema="agr-building/1", units="m", parameters=spec, measurements=[panel])
    req = dict(reference=ref, candidate=dict(file=pin("building.json", doc)), frame="local", tolerance_mm=1)
    first = run(dict(req, candidate=ref))
    names = [r["id"] for r in first["components"] if r["source_kind"] == "window"]
    req["candidate"]["ids"] = {"south/w": names[0]}
    result = run(req)
    assert result["sources"]["reference"]["components"] == len(result["components"]) == 2
    assert not list((tmp_path / "previews").iterdir())
    spec["sha256"] = "0" * 64
    ref["selection"] = pin("sel.json", spec)
    run(req, 2)
