"""Validator CLI on generated packages: one good VPM package and one change per negative case.

Cases from the AGR review (2026-10-06): VPM ZIP without GeoJSON must exit 1, FBX 7500 fails,
Glasses=42 and string coordinates fail. Mutations ported from AGR tests/integration/test_pipeline.py
(missing map, UDIM gap, unsafe ZIP path, empty ZIP) where they apply to this validator.
"""
import base64
import json
import struct
import subprocess
import sys
import zipfile
from io import BytesIO

import pytest
from PIL import Image

import validate_package as vp
from twinqa.profiles import load_profiles

PROFILES = load_profiles()
STEM = "SM_Test_K_1"
KEYS = PROFILES.vpm["geojson"]["properties_keys"]


def fbx(version=7400):
    return b"Kaydara FBX Binary  \x00\x1a\x00" + struct.pack("<I", version) + b"\x00" * 64


DEFAULT_PROFILE_NOTE = "profile NPM by default (name gives no profile); pass --profile npm|vpm"


def test_npm_zip_customer_addendum_only_requires_ucx_and_geojson_when_selected(tmp_path):
    stem = "0000_Test"
    target = tmp_path / f"{stem}.zip"
    with zipfile.ZipFile(target, "w") as archive:
        for suffix in ("01", "Ground"):
            archive.writestr(f"{stem}_{suffix}.fbx", fbx())

    args = [sys.executable, "-m", "dt_ai.cli.agr", "validate", str(target), "--json"]
    base = subprocess.run(args, capture_output=True, encoding="utf-8")
    assert base.returncode == 2, base.stderr  # scene and manual checks are still open
    stages = {row["id"]: row for row in json.loads(base.stdout)["stages"]}
    assert not any(row["status"] == "fail" for row in stages["V001"]["findings"])
    assert not {"V010", "V011"} & stages.keys()

    customer = subprocess.run([*args, "--npm-require-ucx-geojson"], capture_output=True, encoding="utf-8")
    assert customer.returncode == 1, customer.stderr
    checks = {row["name"]: row["status"] for stage in json.loads(customer.stdout)["stages"]
              for row in stage["findings"]}
    assert checks["customer GeoJSON presence"] == "fail"
    assert checks["customer UCX presence"] == "not_run"


@pytest.mark.parametrize("name, override, kind, note", [
    pytest.param("model.fbx", None, "npm", DEFAULT_PROFILE_NOTE, id="default"),
    pytest.param("model.fbx", "vpm", "vpm", None, id="explicit"),
    pytest.param("SM_Test_K_1.fbx", None, "vpm",
                 "profile VPM from the name grammar of SM_Test_K_1.fbx", id="grammar"),
])
def test_single_fbx_profile(tmp_path, name, override, kind, note):
    path = tmp_path / name
    path.write_bytes(fbx())
    args = [sys.executable, "-m", "dt_ai.cli.agr", "validate", str(path)]
    if override:
        args += ["--profile", override]
    result = subprocess.run([*args, "--json"], capture_output=True, encoding="utf-8")
    assert result.returncode == 2, result.stderr
    report = json.loads(result.stdout)
    assert report["profile"] == kind
    ids = {stage["id"] for stage in report["stages"]}
    assert ("V006" in ids, "V010" in ids) == (kind == "npm", kind == "vpm")
    expected = [note] if note else []
    assert [n for n in report["notes"] if n.startswith("profile ")] == expected
    text = subprocess.run(args, capture_output=True, encoding="utf-8")
    assert text.returncode == result.returncode, text.stderr
    assert [line for line in text.stdout.splitlines() if line.startswith("Note: profile ")] == [
        f"Note: {n}" for n in expected
    ]


@pytest.mark.parametrize("suffix", [".fbx", ".FbX"])
@pytest.mark.parametrize("data", [b"", fbx()[:24], fbx(7500)], ids=["empty", "partial", "version-7500"])
def test_default_profile_note_does_not_change_failures(tmp_path, suffix, data):
    path = tmp_path / f"scratch export{suffix}"
    path.write_bytes(data)
    alias = tmp_path / "alias"
    alias.mkdir()
    for target, override in ((path, None), (alias / ".." / path.name, "npm"), (path, None)):
        report = vp.validate(target, override, PROFILES)
        assert report.profile == "npm"
        assert report.exit_code == 1
        assert report.notes.count(DEFAULT_PROFILE_NOTE) == (0 if override else 1)
        assert path.read_bytes() == data


def png(color=(128, 128, 128)):
    buf = BytesIO()
    Image.new("RGB", (256, 256), color).save(buf, "PNG")  # flat 256 placeholder (reg p.22, p.31)
    return buf.getvalue()


def jpg256():
    buf = BytesIO()
    Image.new("RGB", (256, 256), (200, 200, 200)).save(buf, "JPEG")
    return base64.b64encode(buf.getvalue()).decode()


def geojson(**over):
    props = {k: "value" for k in KEYS}
    props.update(imageBase64=jpg256(), other="", FNO_code="010 004", FNO_name="Общежитие")
    feature = {"type": "ObjectFeature", "properties": props,
               "geometry": {"type": "Point", "coordinates": [12345.678, 6789.012]}, "Glasses": []}
    for key, value in over.items():
        if key in props:
            props[key] = value
        else:
            feature[key] = value if key != "coordinates" else None
            if key == "coordinates":
                feature["geometry"]["coordinates"] = value
                del feature[key]
    return json.dumps({"type": "FeatureCollection", "features": [feature]}).encode()


def good_files():
    files = {f"{STEM}.fbx": fbx(), f"{STEM}.geojson": geojson()}
    for m, colour in (("Diffuse", (120, 110, 100)), ("ERM", (0, 170, 0)), ("Normal", (128, 128, 255))):
        files[f"T_Test_K_1_{m}_1.1001.png"] = png(colour)
    return files


def run(tmp_path, files, name=f"{STEM}.zip", profile=None):
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    report = vp.validate(path, profile, PROFILES)
    return report, {s.id: s for s in report.stages}


def v001_without_manifest_ok(stage):
    """#1423: a package without `<stem>.build.json` is not_run in V001 (never pass); everything else in V001 passes."""
    other = [f for f in stage.findings if f.name != "build manifest"]
    manifest = [f for f in stage.findings if f.name == "build manifest"]
    return (stage.status == "not_run" and all(f.status == "pass" for f in other)
            and [(f.status, f.data.get("code")) for f in manifest] == [("not_run", "manifest_missing")])


@pytest.mark.parametrize(("members", "ground_failure", "bad_names"), [
    pytest.param(("01.fbx", "21.fbx"), True, True, id="missing"),
    pytest.param(("01.fbx", "Ground.fbx"), False, False, id="one"),
    pytest.param(("01.fbx", "Ground.fbx", "Other_Ground.fbx"), True, True, id="two"),
    pytest.param((), True, True, id="empty"),
    pytest.param(("01.fbx", "Ground.FBX"), True, True, id="alternate-case"),
    pytest.param(("01.fbx", "sub/0000_Kpp_1_Ground.fbx"), True, True, id="nested"),
])
def test_npm_malformed_archive_still_checks_fbx(tmp_path, members, ground_failure, bad_names):
    files = {n if "/" in n else f"0000_Kpp_1_{n}": fbx() for n in members}
    report, st = run(tmp_path, files, "0000_Kpp_1-X.zip", "npm")
    assert report.exit_code == 1
    assert [f.status for f in st["V012"].findings if f.name == "archive name"] == ["fail"]
    assert [f.status for f in st["V001"].findings if f.name == "Ground FBX"] == [
        "fail" if ground_failure else "pass"
    ]
    assert [f.status for f in st["V012"].findings if f.name == "FBX names"] == [
        "fail" if bad_names else "pass"
    ]


def test_vpm_archive_rename_retains_incomplete_map_set(tmp_path):
    stem = "SM_Vatutino_Ground"
    prefix = "T_Vatutino_Ground"
    files = {f"{stem}.fbx": fbx(), f"{stem}.geojson": geojson()}
    files.update({f"{prefix}_{kind}_1.1001.png": png() for kind in ("ERM", "Normal")})
    _, canonical = run(tmp_path, files, f"{stem}.zip", "vpm")
    report, renamed = run(tmp_path, files, f"{stem}-X.zip", "vpm")
    assert report.exit_code == 1
    assert [f.status for f in renamed["V012"].findings if f.name == "archive name"] == ["fail"]
    assert {f.evidence for f in renamed["V007"].findings if f.name == "texture address" and f.status == "fail"} == {
        f"{prefix}_{kind}_1.1001.png" for kind in ("ERM", "Normal")
    }
    for stages in (canonical, renamed):
        assert [f.status for f in stages["V007"].findings
                if f.name == "map set" and "missing ['Diffuse']" in f.observed] == ["fail"]
    assert not any(f.name == "UDIM sequence" for f in renamed["V008"].findings)


def test_good_vpm_package_has_no_fail_but_is_not_passed(tmp_path):
    report, st = run(tmp_path, good_files())
    assert {k: st[k].status for k in ("V007", "V011")} == {"V007": "pass", "V011": "pass"}
    assert [(f.status, f.observed) for f in st["V008"].findings if f.name == "UDIM sequence"] == [
        ("pass", "slot 1: [1001]"),
    ]
    assert st["V009"].status == "not_run"
    assert v001_without_manifest_ok(st["V001"])
    assert st["V002"].status == "not_run"  # header passes, units need the scene
    assert st["V012"].status == "review"  # _001 index for free-standing buildings: conflict #20
    assert st["V010"].status == "not_run"  # UCX not checked here: never a silent pass
    assert not report.passed and report.exit_code == 2


def test_missing_geojson_fails_with_exit_1(tmp_path):
    files = good_files()
    del files[f"{STEM}.geojson"]
    report, st = run(tmp_path, files)
    assert st["V001"].status == "fail" and report.exit_code == 1


def test_fbx_7500_fails(tmp_path):
    files = good_files()
    files[f"{STEM}.fbx"] = fbx(7500)
    report, st = run(tmp_path, files)
    assert st["V002"].status == "fail" and report.exit_code == 1


@pytest.mark.parametrize("over", [{"Glasses": 42}, {"coordinates": "x"}, {"coordinates": [1, None]},
                                  {"Glasses": {"M_Test_K_1_MainGlass_1": {"color_RGB": {"Red": 300, "Green": 0, "Blue": 0},
                                                                          "transparency": 0.5, "refraction": 1.5,
                                                                          "roughness": 0, "metallicity": 0}}}])
def test_geojson_type_errors_fail(tmp_path, over):
    files = good_files()
    files[f"{STEM}.geojson"] = geojson(**over)
    _, st = run(tmp_path, files)
    assert st["V011"].status == "fail"


@pytest.mark.parametrize("over, status", [
    ({"FNO_code": ""}, "fail"),          # mandatory for OKS (conflict #2 decided as the checker)
    ({"FNO_code": "12345"}, "fail"),     # XXX, XXX XXX or XXX XXX XXX
    ({"FNO_code": "001002001", "FNO_name": "Суд"}, "pass"),  # 9 digits, a real FNO classifier pair
    ({"act_AGR": ""}, "pass"),           # may be empty
])
def test_oks_empty_fields_follow_checker_conflict_2(tmp_path, over, status):
    files = good_files()
    files[f"{STEM}.geojson"] = geojson(**over)
    _, st = run(tmp_path, files)
    assert st["V011"].status == status


def test_missing_map_fails(tmp_path):
    files = good_files()
    del files["T_Test_K_1_ERM_1.1001.png"]
    files["T_Test_K_1_Diffuse_1.1002.png"] = png()  # keep the PNG count in range
    _, st = run(tmp_path, files)
    assert st["V007"].status == "fail"


def test_udim_gap_fails(tmp_path):
    files = good_files()
    for m in ("Diffuse", "ERM", "Normal"):
        files[f"T_Test_K_1_{m}_1.1003.png"] = png()
    _, st = run(tmp_path, files)
    assert st["V008"].status == "fail"


@pytest.mark.parametrize("second, expected", [(1003, "fail"), (1002, "pass")])
def test_ground_archive_udim_sequence(tmp_path, second, expected):
    stem = f"{STEM}_Ground"
    files = {f"{stem}.fbx": fbx()}
    for tile in (1001, second):
        for role, colour in (("Diffuse", (120, 110, 100)), ("ERM", (0, 170, 0)), ("Normal", (128, 128, 255))):
            files[f"T_Test_K_1_Ground_{role}_1.{tile}.png"] = png(colour)
    _, st = run(tmp_path, files, name=f"{stem}.zip", profile="vpm")
    assert [f.status for f in st["V008"].findings if f.name == "UDIM sequence"] == [expected]


def test_unsafe_zip_path_fails(tmp_path):
    files = good_files()
    files["../evil.txt"] = b"x"
    report, st = run(tmp_path, files)
    assert st["V001"].status == "fail" and report.exit_code == 1


def test_npm_names_and_ground(tmp_path):
    files = {"0313_Test_K_1_01.fbx": fbx(), "0313_Test_K_1_Ground.fbx": fbx()}
    _, st = run(tmp_path, files, name="0313_Test_K_1.zip", profile="npm")
    assert st["V012"].status == "pass" and v001_without_manifest_ok(st["V001"])
    assert st["V006"].status == "not_run"
    del files["0313_Test_K_1_Ground.fbx"]
    files["0313_Test_K_1_02.fbx"] = fbx()
    _, st = run(tmp_path, files, name="0313_Test_K_1.zip", profile="npm")
    assert st["V001"].status == "fail"


def test_cli_exit_codes(tmp_path, capsys):
    files = good_files()
    del files[f"{STEM}.geojson"]
    run(tmp_path, files)
    assert vp.main([str(tmp_path / f"{STEM}.zip"), "--json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is False and out["exit_code"] == 1


GLASS = {"color_RGB": {"Red": 200, "Green": 220, "Blue": 230}, "transparency": 0.5, "refraction": 1.5,
         "roughness": 0.1, "metallicity": 0.84}


@pytest.mark.parametrize("glasses, status", [
    ([{"M_Test_K_1_MainGlass_1": GLASS}], "pass"),                                          # checker format
    ({"M_Test_K_1_MainGlass_1": GLASS}, "fail"),                                            # object without list
    ([{"M_Test_K_1_MainGlass_1": GLASS}, {"M_Test_K_1_MainGlass_2": GLASS}], "fail"),       # two objects
    ([{"M_Test_K_1_MainGlass_1": GLASS, "M_Test_K_1_MainGlass_2": dict(GLASS)}], "fail"),   # identical glass
])
def test_glasses_follow_checker_conflict_13(glasses, status):
    from twinqa.geojson import _glasses
    worst = {f.status for f in _glasses(glasses, None)}
    assert ("fail" in worst) == (status == "fail")


def npm_png(size, colours=1, mode="RGB"):
    img = Image.new(mode, (size, size), (90, 90, 90) if mode == "RGB" else (90, 90, 90, 255))
    if colours > 1:
        img.putpixel((0, 0), (10, 10, 10) if mode == "RGB" else (10, 10, 10, 255))
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


@pytest.mark.parametrize("data, status", [(npm_png(128), "pass"), (npm_png(128, colours=2), "fail"),
                                          (npm_png(512), "pass"), (npm_png(512, mode="RGBA"), "fail")])
def test_npm_placeholder_128_and_no_alpha_conflicts_5_21(data, status):
    from twinqa.png import npm_texture_findings
    found = npm_texture_findings({"T_x.png": data}, PROFILES.npm)
    assert ("fail" in {f.status for f in found}) == (status == "fail")
