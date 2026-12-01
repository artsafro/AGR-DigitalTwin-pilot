"""The UCX audit never writes its JSON report over the model it reads (#165 review round 1, P1).

Pure guard (`output_alias_reason`), the script under plain Python (the guard runs before
`import bpy`) and, with `-m blender`, the real Blender 5.1.2 run: alias path / hard link /
import-failure path exit 4 with the input bytes unchanged; a distinct output still measures.
Every fixture is synthetic and lives in tmp_path.
"""
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from twinqa.geometry import ucx_audit as ua

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/blender/ucx_audit.py"
FAKE_FBX = b"Kaydara FBX Binary  \x00\x1a\x00" + bytes(range(256)) * 8  # not importable: failure path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def spellings(path, rng):
    """Random equivalent spellings of `path`: `.` / `x/..` segments, case flips on Windows."""
    parts = list(path.parts)
    out = [parts[0]]
    for part in parts[1:-1]:
        out.append(part)
        if rng.random() < 0.3:
            out.append(".")
        if rng.random() < 0.3:
            out += ["zz_missing", ".."]
    name = parts[-1]
    if os.name == "nt":
        name = "".join(c.upper() if rng.random() < 0.5 else c for c in name)
    return Path(*out, name)


# --- pure guard ---------------------------------------------------------------------------

def test_same_path_is_rejected(tmp_path):
    f = tmp_path / "m.fbx"
    f.write_bytes(FAKE_FBX)
    assert ua.output_alias_reason(f, f)
    assert ua.output_alias_reason(str(f), str(f))


@pytest.mark.parametrize("seed", range(40))
def test_equivalent_spellings_are_rejected(tmp_path, seed):
    f = tmp_path / "sub" / "Model.fbx"
    f.parent.mkdir()
    f.write_bytes(FAKE_FBX)
    rng = random.Random(seed)
    assert ua.output_alias_reason(f, spellings(f, rng))
    assert ua.output_alias_reason(spellings(f, rng), f)


def test_missing_input_same_path_is_rejected(tmp_path):
    f = tmp_path / "absent.fbx"
    assert ua.output_alias_reason(f, tmp_path / "." / "absent.fbx")


def test_hard_link_is_rejected(tmp_path):
    f = tmp_path / "m.fbx"
    f.write_bytes(FAKE_FBX)
    link = tmp_path / "report.json"
    os.link(f, link)
    assert ua.output_alias_reason(f, link)
    assert ua.output_alias_reason(link, f)


def test_symlink_is_rejected(tmp_path):
    f = tmp_path / "m.fbx"
    f.write_bytes(FAKE_FBX)
    link = tmp_path / "report.json"
    try:
        link.symlink_to(f)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symlinks not permitted here: {exc}")
    assert ua.output_alias_reason(f, link)


def test_directory_output_is_rejected(tmp_path):
    f = tmp_path / "m.fbx"
    f.write_bytes(FAKE_FBX)
    assert ua.output_alias_reason(f, tmp_path)


def test_distinct_outputs_are_allowed(tmp_path):
    f = tmp_path / "m.fbx"
    f.write_bytes(FAKE_FBX)
    copy = tmp_path / "copy.fbx"
    shutil.copyfile(f, copy)  # equal bytes, different file: allowed
    assert ua.output_alias_reason(f, tmp_path / "report.json") is None
    assert ua.output_alias_reason(f, tmp_path / "new" / "m.fbx.json") is None
    assert ua.output_alias_reason(f, copy) is None


# --- the script under plain Python: the guard runs before bpy and before any write --------

def run_plain(*args):
    return subprocess.run([sys.executable, str(SCRIPT), "--", *map(str, args)], capture_output=True,
                          text=True, timeout=120, encoding="utf-8", errors="replace")


@pytest.mark.parametrize("alias", ["same", "spelling", "hardlink"])
def test_script_refuses_alias_without_writing(tmp_path, alias):
    f = tmp_path / "m.fbx"
    f.write_bytes(FAKE_FBX)
    before = sha(f)
    if alias == "same":
        out = f
    elif alias == "spelling":
        out = spellings(f, random.Random(7))
    else:
        out = tmp_path / "report.json"
        os.link(f, out)
    r = run_plain(f, out, 10)
    assert r.returncode == 4, (r.returncode, r.stderr[-500:])
    assert "UCX_AUDIT refused" in r.stderr
    assert sha(f) == before


def test_script_refuses_missing_arguments(tmp_path):
    r = run_plain(tmp_path / "m.fbx")
    assert r.returncode == 4 and "usage" in r.stderr


def test_script_rechecks_alias_after_failed_import(tmp_path):
    source = tmp_path / "broken.fbx"
    source.write_bytes(FAKE_FBX)
    out = tmp_path / "report.json"
    # Use the real script and filesystem, injecting a late hardlink at the import boundary.
    program = """
import os, runpy, sys
from types import SimpleNamespace as NS

script, source, out = sys.argv[1:]
def import_fbx(**kwargs):
    os.link(source, out)
    raise ValueError('synthetic partial import')

sys.modules['bpy'] = NS(app=NS(version_string='test'), ops=NS(
    wm=NS(read_factory_settings=lambda **kwargs: None), import_scene=NS(fbx=import_fbx)))
sys.modules['mathutils'] = NS(Vector=object)
sys.modules['mathutils.bvhtree'] = NS(BVHTree=object)
sys.argv = [script, '--', source, out]
runpy.run_path(script, run_name='__main__')
"""
    r = subprocess.run([sys.executable, "-c", program, str(SCRIPT), str(source), str(out)],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 4 and "UCX_AUDIT refused" in r.stderr
    assert source.samefile(out) and source.read_bytes() == out.read_bytes() == FAKE_FBX


# --- the real Blender run (opt-in: -m blender) ----------------------------------------------

def blender_exe():
    exe = os.environ.get("DT_BLENDER") or r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
    return exe if Path(exe).is_file() else None


MAKE_FBX = """
import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))
bpy.context.object.name = "SM_Synth_Main"
bpy.ops.mesh.primitive_cube_add(size=2.01, location=(0, 0, 1))
bpy.context.object.name = "UCX_SM_Synth_Main_001"
bpy.ops.export_scene.fbx(filepath=sys.argv[sys.argv.index("--") + 1], use_selection=False)
"""


def run_blender(*args):
    exe = blender_exe()
    assert exe is not None
    return subprocess.run([exe, "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
                           "--python", str(SCRIPT), "--", *map(str, args)], capture_output=True,
                          text=True, timeout=600, encoding="utf-8", errors="replace")


@pytest.fixture(scope="module")
def synth_fbx(tmp_path_factory):
    exe = blender_exe()
    if not exe:
        pytest.skip("Blender 5.1 not found (DT_BLENDER)")
    path = tmp_path_factory.mktemp("ucx_guard") / "SM_Synth.fbx"
    r = subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1",
                        "--python-expr", MAKE_FBX, "--", str(path)], capture_output=True, text=True,
                       timeout=600, encoding="utf-8", errors="replace")
    assert r.returncode == 0 and path.is_file(), r.stderr[-800:]
    return path


@pytest.mark.blender
@pytest.mark.parametrize("alias", ["same", "hardlink"])
def test_blender_refuses_alias_on_valid_fbx(tmp_path, synth_fbx, alias):
    f = tmp_path / "copy.fbx"
    shutil.copyfile(synth_fbx, f)
    before = sha(f)
    out = f if alias == "same" else tmp_path / "report.json"
    if alias == "hardlink":
        os.link(f, out)
    r = run_blender(f, out, 10)
    assert r.returncode == 4, (r.returncode, r.stdout[-500:], r.stderr[-500:])
    assert sha(f) == before


@pytest.mark.blender
def test_blender_refuses_alias_on_import_failure(tmp_path):
    if not blender_exe():
        pytest.skip("Blender 5.1 not found (DT_BLENDER)")
    f = tmp_path / "broken.fbx"
    f.write_bytes(FAKE_FBX)
    before = sha(f)
    r = run_blender(f, f, 10)
    assert r.returncode == 4, (r.returncode, r.stdout[-500:], r.stderr[-500:])
    assert sha(f) == before


@pytest.mark.blender
def test_blender_distinct_output_still_measures(tmp_path, synth_fbx):
    f = tmp_path / "copy.fbx"
    shutil.copyfile(synth_fbx, f)
    before = sha(f)
    out = tmp_path / "report.json"
    r = run_blender(f, out, 10)
    assert r.returncode == 0, (r.stdout[-500:], r.stderr[-500:])
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["readback_ok"] is True and report["ucx"]["count"] == 1
    assert sha(f) == before


@pytest.mark.blender
def test_blender_import_failure_still_reports_to_distinct_output(tmp_path):
    if not blender_exe():
        pytest.skip("Blender 5.1 not found (DT_BLENDER)")
    f = tmp_path / "broken.fbx"
    f.write_bytes(FAKE_FBX)
    before = sha(f)
    out = tmp_path / "report.json"
    r = run_blender(f, out, 10)
    assert r.returncode == 2, (r.returncode, r.stderr[-500:])
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["readback_ok"] is False and report.get("error")
    assert sha(f) == before


MAKE_PAIR_FBXS = """
import bpy, sys
from pathlib import Path

folder = Path(sys.argv[sys.argv.index("--") + 1])

def box(index, x, shape="box", y=0):
    sx, sy, sz = (0.001, 0.001, 0.0005) if shape == "degenerate" else (1, 1, 1)
    corners = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
               (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    verts = [(a * sx + x, b * sy + y, c * sz) for a, b, c in corners]
    faces = [(3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    if shape in ("inward", "within_D436"):
        verts.append((x + 0.5, y + 0.5, 0.995 if shape == "inward" else 0.99975))
        faces += [(4, 5, 8), (5, 6, 8), (6, 7, 8), (7, 4, 8)]
    elif shape != "open":
        faces.append((4, 5, 6, 7))
    name = f"UCX_SM_Synth_Main_{index:03d}"
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    bpy.context.collection.objects.link(bpy.data.objects.new(name, mesh))

for shape in ("box", "inward", "degenerate", "within_D436", "mixed", "both_rejected", "bands"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if shape == "mixed":
        box(1, 0)
        box(2, 1.004)
        box(3, -1.03, "open")
    elif shape == "both_rejected":
        box(1, 0, "inward")
        box(2, 0.98, "open")
    elif shape == "bands":
        for i, gap in enumerate((0.0, 0.001, 0.004, 0.099, 0.101)):
            box(2 * i + 1, 0, y=2 * i)
            box(2 * i + 2, 1 + gap, y=2 * i)
    else:
        box(1, 0.99 if shape == "degenerate" else 0, shape)
        box(2, 0.98)
    bpy.ops.export_scene.fbx(filepath=str(folder / (shape + ".fbx")))
"""


@pytest.fixture(scope="module")
def pair_fbxs(tmp_path_factory):
    exe = blender_exe()
    if exe is None:
        pytest.skip("Blender 5.1 not found (DT_BLENDER)")
    folder = tmp_path_factory.mktemp("ucx_pairs")
    run = subprocess.run([exe, "--background", "--factory-startup", "--disable-autoexec",
                          "--python-exit-code", "1", "--python-expr", MAKE_PAIR_FBXS, "--", str(folder)],
                         capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    assert run.returncode == 0, (run.stdout[-1000:], run.stderr[-1000:])
    return folder


def audit_pairs(pair_fbxs, tmp_path, shape):
    source = pair_fbxs / f"{shape}.fbx"
    before = sha(source)
    out = tmp_path / "report.json"
    run = run_blender(source, out, 10)
    assert run.returncode == 0, (run.stdout[-1000:], run.stderr[-1000:])
    assert sha(source) == before
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["readback_ok"] is True
    assert report["scope"] == "UCX measurement only; not a delivery verdict"
    return report


@pytest.mark.blender
@pytest.mark.parametrize("shape, reason", [("box", None), ("inward", "non-convex"),
                                          ("degenerate", "degenerate"), ("within_D436", None)])
def test_blender_audit_pair_measurability(pair_fbxs, tmp_path, shape, reason):
    report = audit_pairs(pair_fbxs, tmp_path, shape)
    pairs = report["pairs"]
    assert pairs["overlap"] == int(reason is None), pairs
    assert pairs["candidate_pairs"] == 1
    assert report["pieces"][0]["pair_unmeasurable_reason"] == reason
    if shape == "degenerate":
        assert report["pieces"][0]["kind"] == "box_aabb"  # display classification is not a SAT guard
    if reason is None:
        assert pairs["overlap_examples"] == [["001", "002", 0.0, 20.0]]
        assert pairs["overlap_max_pen_mm"] == 20.0
        assert pairs["neighbour_pairs"] == 1
        assert pairs["unmeasured_pairs"] == 0 and pairs["unmeasured"] == []
    else:
        assert pairs["neighbour_pairs"] == 0
        assert pairs["overlap_examples"] == [] and pairs["overlap_max_pen_mm"] is None
        assert pairs["gap_mm_min"] is None and pairs["gap_mm_p50"] is None
        assert sum(pairs["gap_mm_hist"].values()) == 0
        assert pairs["unmeasured_pairs"] == 1
        assert pairs["unmeasured"] == [{"a": "UCX_SM_Synth_Main_001", "b": "UCX_SM_Synth_Main_002",
                                        "rejected": {"UCX_SM_Synth_Main_001": reason}}]
    assert all(pairs[k] == 0 for k in ("touch", "below_band", "in_band", "wide"))


@pytest.mark.blender
def test_blender_audit_mixed_pair_coverage(pair_fbxs, tmp_path):
    pairs = audit_pairs(pair_fbxs, tmp_path, "mixed")["pairs"]
    assert pairs["candidate_pairs"] == 2  # boxes 002/003 are outside the AABB range
    assert pairs["neighbour_pairs"] == pairs["in_band"] == 1
    assert pairs["gap_mm_min"] == pairs["gap_mm_p50"] == 4.0
    assert pairs["gap_mm_hist"] == {"0": 0, "0.2-2": 0, "2-10": 1, "10-100": 0}
    assert pairs["overlap"] == 0 and pairs["overlap_examples"] == []
    assert pairs["unmeasured_pairs"] == 1
    assert pairs["unmeasured"] == [{"a": "UCX_SM_Synth_Main_001", "b": "UCX_SM_Synth_Main_003",
                                    "rejected": {"UCX_SM_Synth_Main_003": "open"}}]


@pytest.mark.blender
def test_blender_audit_reports_both_rejected_hulls_once(pair_fbxs, tmp_path):
    pairs = audit_pairs(pair_fbxs, tmp_path, "both_rejected")["pairs"]
    assert pairs["candidate_pairs"] == pairs["unmeasured_pairs"] == 1
    assert pairs["neighbour_pairs"] == pairs["overlap"] == 0 and pairs["gap_mm_min"] is None
    assert pairs["unmeasured"] == [{"a": "UCX_SM_Synth_Main_001", "b": "UCX_SM_Synth_Main_002",
                                    "rejected": {"UCX_SM_Synth_Main_001": "non-convex",
                                                 "UCX_SM_Synth_Main_002": "open"}}]


@pytest.mark.blender
def test_blender_audit_measured_bands_and_neighbour_range(pair_fbxs, tmp_path):
    pairs = audit_pairs(pair_fbxs, tmp_path, "bands")["pairs"]
    assert pairs["candidate_pairs"] == pairs["neighbour_pairs"] == 4
    assert pairs["unmeasured_pairs"] == pairs["overlap"] == 0
    assert pairs["touch"] == pairs["below_band"] == pairs["in_band"] == pairs["wide"] == 1
    assert pairs["gap_mm_min"] == 0.0 and pairs["gap_mm_p50"] == 1.0
    assert pairs["gap_mm_hist"] == {"0": 1, "0.2-2": 1, "2-10": 1, "10-100": 1}
