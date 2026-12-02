"""#2208: a ZIP report names the archive bytes whose size, structure and members were inspected.

new-case: Pattern n/a. validate() reads the ZIP target once; the SHA-256, the size finding, the early preflight, the
bundle reader and the FBX bytes handed to scene readback all come from that one byte source. The witness replaces the
archive on disk whenever the target path is opened again during a run (state changing during the check): before the
fix the report carried revision A's SHA-256 while the bundle and the scene boundary saw revision B.
Synthetic bytes, no Blender (readback is a test double); results never establish official compliance.
"""
import builtins
import hashlib
import io
import os
import zipfile

import validate_package as vp
from test_validator import PROFILES, STEM, fbx, good_files

FBX_NAME = f"{STEM}.fbx"
FBX_A = fbx()
FBX_B = fbx() + b"\x00revision-B"


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(zipfile.ZipInfo(name, (2026, 12, 2, 0, 0, 0)), data)
    return buf.getvalue()


def _revisions():
    a = good_files()
    a[FBX_NAME] = FBX_A
    b = dict(a)
    b[FBX_NAME] = FBX_B
    return _zip_bytes(a), _zip_bytes(b)


def _key(path) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def _swap_on_reopen(monkeypatch, target, replacement: bytes) -> list[str]:
    """Record every open of `target`; from the second one on, the file is revision B first."""
    real_open = io.open
    opens: list[str] = []

    def hooked(file, *args, **kwargs):
        if isinstance(file, (str, bytes, os.PathLike)) and _key(file) == _key(target):
            opens.append(args[0] if args else kwargs.get("mode", "r"))
            if len(opens) > 1:
                with real_open(target, "wb") as fh:
                    fh.write(replacement)
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(io, "open", hooked)
    monkeypatch.setattr(builtins, "open", hooked)
    return opens


def _scene_double(monkeypatch) -> dict[str, bytes]:
    seen: dict[str, bytes] = {}

    def readback(path, *args, **kwargs):
        with open(path, "rb") as fh:  # temp FBX written by add_scene, never the target
            seen[os.path.basename(os.fspath(path))] = fh.read()
        raise RuntimeError("test double: no Blender")

    monkeypatch.setattr(vp, "readback", readback)
    return seen


def _findings(report):
    return [(s.id, f.name, f.status, f.observed) for s in report.stages for f in s.findings]


def test_report_sha_size_and_scene_bytes_bind_to_one_read(tmp_path, monkeypatch):
    rev_a, rev_b = _revisions()
    target = tmp_path / f"{STEM}.zip"
    target.write_bytes(rev_a)
    baseline = vp.validate(target, None, PROFILES, scene=False)  # unchanged archive, no hook

    seen = _scene_double(monkeypatch)
    opens = _swap_on_reopen(monkeypatch, target, rev_b)
    report = vp.validate(target, None, PROFILES, scene=True)
    monkeypatch.undo()

    assert report.target_sha256 == hashlib.sha256(rev_a).hexdigest()
    assert seen == {FBX_NAME: FBX_A}, "scene readback received bytes of another archive revision"
    size = [f for s in report.stages for f in s.findings if f.name == "archive size"]
    assert len(size) == 1 and size[0].observed.startswith(f"{len(rev_a)} B ")
    assert opens == ["rb"], f"target opened {len(opens)} times: {opens}"
    assert report.target == str(target)  # the original path names the report
    # stable archive: the non-scene findings equal those of a hook-free run on the same bytes
    scene_free = {"V002", "V003", "V004", "V005", "V006", "V008", "V009", "V010", "V013"}
    assert [x for x in _findings(report) if x[0] not in scene_free] == \
        [x for x in _findings(baseline) if x[0] not in scene_free]


def test_unchanged_archive_reports_are_stable(tmp_path):
    rev_a, _ = _revisions()
    target = tmp_path / f"{STEM}.zip"
    target.write_bytes(rev_a)
    first, second = (vp.validate(target, None, PROFILES) for _ in range(2))
    assert first.target_sha256 == second.target_sha256 == hashlib.sha256(rev_a).hexdigest()
    assert _findings(first) == _findings(second)
    assert target.read_bytes() == rev_a


def test_malformed_archive_keeps_v001_refusal_on_the_same_bytes(tmp_path, monkeypatch):
    rev_a, rev_b = _revisions()
    broken = rev_a[: len(rev_a) // 2]  # truncated: no central directory
    target = tmp_path / f"{STEM}.zip"
    target.write_bytes(broken)
    opens = _swap_on_reopen(monkeypatch, target, rev_b)
    report = vp.validate(target, None, PROFILES)
    monkeypatch.undo()
    assert report.target_sha256 == hashlib.sha256(broken).hexdigest()
    zip_rows = [f for s in report.stages for f in s.findings if f.name == "ZIP"]
    assert len(zip_rows) == 1 and zip_rows[0].status == "fail"
    assert zip_rows[0].data["code"] == "zip_unreadable"
    assert zip_rows[0].observed.startswith(f"{target.name}: not a readable ZIP")
    assert opens == ["rb"]


def test_bundle_refusal_keeps_its_diagnostic_on_the_same_bytes(tmp_path, monkeypatch):
    rev_a, rev_b = _revisions()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(FBX_NAME, FBX_A)
        z.writestr(FBX_NAME, FBX_B)  # duplicate member name (zipfile warns, writes both)
    dup = buf.getvalue()
    target = tmp_path / f"{STEM}.zip"
    target.write_bytes(dup)
    opens = _swap_on_reopen(monkeypatch, target, rev_b)
    report = vp.validate(target, None, PROFILES)
    monkeypatch.undo()
    assert report.target_sha256 == hashlib.sha256(dup).hexdigest()
    zip_rows = [f for s in report.stages for f in s.findings if f.name == "ZIP"]
    assert [(f.status, f.observed) for f in zip_rows] == [("fail", "Duplicate ZIP members")]
    assert opens == ["rb"]
