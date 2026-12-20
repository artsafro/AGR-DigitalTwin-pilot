"""Regression witnesses for opt-in scheduling and fail-fast checks."""
import threading
import zipfile

import pytest

from test_validator import PROFILES, STEM, good_files, vp
from twinqa import png


def archive(tmp_path, files):
    path = tmp_path / (STEM + ".zip")
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def test_first_blocker(tmp_path, monkeypatch):
    files = good_files()
    del files[STEM + ".geojson"]
    path = archive(tmp_path, files)
    monkeypatch.setattr(vp, "readback", lambda *_: pytest.fail("started Blender"))
    monkeypatch.setattr(vp, "vpm_texture_findings", lambda *a, **k: pytest.fail("decoded PNG"))
    result = vp.validate(path, "vpm", PROFILES, scene=True, strategy="first-failure")
    assert result.exit_code == 1 and not result.passed
    stages = {s.id: s for s in result.stages}
    assert "GeoJSON" in [f.name for f in stages["V001"].findings]
    assert stages["V007"].status == "not_run"
    assert any("partial" in note for note in result.notes)


@pytest.mark.parametrize("strategy", ["scheduled", "first-failure"])
def test_no_shortcut_on_complete_inventory(tmp_path, strategy):
    path = archive(tmp_path, good_files())
    assert vp.validate(path, "vpm", PROFILES, strategy=strategy).to_dict() == vp.validate(path, "vpm", PROFILES).to_dict()


def test_prefetch_overlap_and_error_equivalence(tmp_path, monkeypatch):
    path = archive(tmp_path, good_files())
    started = threading.Event()
    release = threading.Event()
    original = vp.vpm_texture_findings

    def read(p):
        assert p.read_bytes() == good_files()[p.name]
        started.set()
        assert release.wait(5)
        raise RuntimeError("broken import")

    def inspect(*args, **kwargs):
        assert started.wait(5)
        release.set()
        return original(*args, **kwargs)

    monkeypatch.setattr(vp, "readback", read)
    monkeypatch.setattr(vp, "vpm_texture_findings", inspect)
    result = vp.validate(path, "vpm", PROFILES, scene=True, strategy="scheduled")
    assert started.is_set()
    assert result.to_dict() == vp.validate(path, "vpm", PROFILES, scene=True).to_dict()


def test_memo_preserves_name_scope_and_is_per_run(monkeypatch):
    files = good_files()
    names = [n for n in files if n.endswith(".png")]
    maps = {name: files[name] for name in names}
    maps.update({name.replace("1001", "1002"): files[name] for name in names})
    calls = []
    original = png.pixels

    def counted(data):
        calls.append(len(data))
        return original(data)

    monkeypatch.setattr(png, "pixels", counted)
    args = maps, PROFILES.vpm, "T_Test_K_1"
    reference = png.vpm_texture_findings(*args)
    original_count = len(calls)
    assert original_count > 0
    for _ in range(2):
        calls.clear()
        assert png.vpm_texture_findings(*args, memoize=True) == reference
        assert len(calls) * 2 == original_count


def test_identical_bytes_preserve_operation_and_error_attribution():
    from test_png_decode_continuation import filename, image

    data = image(512)
    broken = image(256, variant="bad-zlib")
    maps = {filename(kind, i): raw for kind in ["ERM", "Normal"]
            for i, raw in enumerate([data, broken], 1)}
    args = maps, PROFILES.vpm, "T_Probe"
    findings, sets = png.vpm_texture_findings(*args, memoize=True)
    assert (findings, sets) == png.vpm_texture_findings(*args)
    assert {f.evidence for f in findings if f.name == "PNG readable"} == {
        filename(kind, 2) for kind in ("ERM", "Normal")}


def test_header_blocker_and_profile_guards(tmp_path):
    files = good_files()
    files[STEM + ".fbx"] = b"invalid"
    path = archive(tmp_path, files)
    result = vp.validate(path, "vpm", PROFILES, strategy="first-failure")
    assert result.exit_code == 1 and any("partial" in note for note in result.notes)
    for kind in (None, "npm"):
        with pytest.raises(ValueError):
            vp.validate(path, kind, PROFILES, strategy="scheduled")


def test_memo_does_not_label_analysis_error_as_corrupt_png(monkeypatch):
    from test_png_decode_continuation import filename, image

    def fail(rgb):
        raise OSError("analysis failure")

    monkeypatch.setattr(png, "normal_convention", fail)
    with pytest.raises(OSError, match="analysis failure"):
        png.vpm_texture_findings({filename("Normal"): image(512)}, PROFILES.vpm, "T_Probe", memoize=True)
