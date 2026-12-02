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

import pytest

import validate_package as vp
from test_validator import PROFILES, STEM, fbx, good_files
from test_zip_member_escape_controls import HEX
from twinqa.bundle import BundleError, read_bundle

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
        with pytest.warns(UserWarning, match="Duplicate name"):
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


def _corpus() -> dict[str, bytes]:
    """Valid and refused archives: every kind the ZIP branch distinguishes (no 4 GB limit witness: too large)."""
    rev_a, _ = _revisions()
    nul = _zip_bytes({"SM_Test_K_1.fbxQ../escape": FBX_A}).replace(b".fbxQ../", b".fbx\x00../")
    raw = {
        "valid": rev_a,
        "empty": b"",
        "truncated": rev_a[: len(rev_a) // 2],
        "garbage": b"PK\x05\x06" + b"\xff" * 40,
        "nul-name": nul,
        "unsafe-path": _zip_bytes({"../SM_Test_K_1.fbx": FBX_A}),
        "drive-path": _zip_bytes({"C:SM_Test_K_1.fbx": FBX_A}),
        "bad-crc": rev_a.replace(FBX_A, FBX_A[:-1] + b"\x01", 1),
    }
    raw.update({name: bytes.fromhex(text) for name, text in HEX.items()})
    raw["declared-over-limit"] = _declared_size(rev_a, 4 * 10**9 + 1)  # reader limit refusal
    raw["declared-at-limit"] = _declared_size(rev_a, 4 * 10**9)  # limit passes, member read then refuses
    return raw


def _declared_size(archive: bytes, total: int) -> bytes:
    """Rewrite the central-directory uncompressed sizes so they sum to `total` (no data is inflated)."""
    out, at, first = bytearray(archive), 0, True
    while (at := archive.find(b"PK\x01\x02", at)) >= 0:
        out[at + 24:at + 28] = (total if first else 0).to_bytes(4, "little")
        first, at = False, at + 4
    return bytes(out)


def _path_diagnostic(path):
    """The pre-#2208 path-based diagnostic: preflight, then bundle reader, both opening the path."""
    early = vp.zip_precheck(path)
    if early is not None:
        return early
    try:
        return sorted(read_bundle(path, 4 * 10**9))
    except BundleError as exc:
        return vp.bundle_code(exc), str(exc)


@pytest.mark.parametrize("case", sorted(_corpus()))
def test_probe_one_read_and_unchanged_diagnostics(tmp_path, monkeypatch, case):
    """Probe: per corpus entry, exactly one open of the target, the report SHA is that of those bytes, the
    archive is unchanged, and the V001 ZIP finding equals the path-based (pre-fix) preflight/reader verdict."""
    data = _corpus()[case]
    target = tmp_path / f"{STEM}.zip"
    target.write_bytes(data)
    expected = _path_diagnostic(target)
    opens = _swap_on_reopen(monkeypatch, target, _revisions()[1])
    report = vp.validate(target, "vpm", PROFILES)
    monkeypatch.undo()
    assert opens == ["rb"]
    assert report.target_sha256 == hashlib.sha256(data).hexdigest()
    assert target.read_bytes() == data
    zip_rows = [f for s in report.stages for f in s.findings if f.name == "ZIP"]
    if isinstance(expected, list):  # readable: no ZIP refusal, the members were checked
        assert zip_rows == [], case
    else:
        assert len(zip_rows) == 1 and zip_rows[0].status == "fail", case
        assert zip_rows[0].data["code"] == expected[0]
        assert expected[1] in zip_rows[0].observed


def test_single_fbx_branch_unchanged(tmp_path, monkeypatch):
    target = tmp_path / f"{STEM}.fbx"
    target.write_bytes(FBX_A)
    seen = _scene_double(monkeypatch)
    opens = _swap_on_reopen(monkeypatch, target, FBX_B)
    report = vp.validate(target, "vpm", PROFILES, scene=True)
    monkeypatch.undo()
    assert opens == ["rb"] and seen == {FBX_NAME: FBX_A}
    assert report.target_sha256 == hashlib.sha256(FBX_A).hexdigest()
