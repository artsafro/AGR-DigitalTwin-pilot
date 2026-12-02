"""Pattern: new-case: benchmark-scoped UCX exceptions and V016 handoff evidence."""
import json
import subprocess
import sys

import pytest

from twinqa.profiles import load_profiles
from twinqa.report import Finding

from tests.methods.test_methods_catalog import BOX_T, TOOLS, _load, mm, scene


def test_ucx_benchmark_names_unmeasured_coverage():
    rb, _ = scene()
    profile = load_profiles().profile("vpm")
    clean = mm.ucx_check(rb, profile)
    assert clean["status"] == "pass"
    assert clean["checks"]["UCX coverage and offsets"] == "not_run"
    assert clean["coverage_and_offsets"]["reason"] == "V016 needs facade grade and a target/clearance overlay"

    hull = rb["meshes"][1]
    hull.pop("materials")
    assert mm.ucx_check(rb, profile)["status"] == "open"
    hull["materials"] = []
    hull["hull"]["tris"].pop()
    assert mm.ucx_check(rb, profile)["status"] == "fail"
    hull["hull"]["tris"].append(list(BOX_T[-1]))
    hull["triangles"] = 15_001
    assert mm.ucx_check(rb, profile)["status"] == "fail"
    rb["meshes"].pop()
    assert mm.ucx_check(rb, profile)["status"] == "fail"


def test_r09_exception_is_delivery_bound(monkeypatch):
    digest = "52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd"

    def names(a, b):
        return [f"UCX_SM_MashiPoryvaevoj_34_001_Main_{i:03d}" for i in (a, b)]

    pairs = [names(a, b) for a, b in [(2, 16), (4, 8), (4, 17), (4, 138), (6, 16), (6, 17), (21, 138), (106, 110)]]
    rb, _ = scene()
    rb["source_sha256"] = digest
    raw = Finding("UCX intersections", "fail", "eight overlaps", "none", [36], data={"overlap_pairs": pairs})
    pair_coverage = Finding("UCX intersections coverage", "pass", "measured", "all", [36])
    findings = [raw, pair_coverage]
    monkeypatch.setattr(mm, "scene_findings", lambda *_: {"V010": findings})

    def score(etalon: str | None = "mashi", sha: str | None = digest):
        return mm.ucx_check(rb, {}, etalon_id=etalon, fbx_sha256=sha)

    for order in (pairs, [p[::-1] for p in pairs[::-1]]):
        raw.data["overlap_pairs"] = order
        got = score()
        assert got["status"] == "pass" and got["checks"][raw.name] == "fail"
        assert got["accepted_exceptions"][0]["decision"] == "D446"
    for key, sha in ((None, digest), ("skolkovo", digest), ("mashi", None), ("mashi", "9" * 64)):
        assert score(key, sha)["status"] == "fail"
    rb["source_sha256"] = "8" * 64
    assert score()["status"] == "fail"
    rb["source_sha256"] = digest
    for bad in ([], pairs[:-1], pairs + [pairs[0]], pairs[:-1] + [pairs[0]], pairs[:-1] + [names(105, 110)],
                pairs[:-1] + ["invalid"]):
        raw.data["overlap_pairs"] = bad
        assert score()["status"] == "fail"
    raw.data["overlap_pairs"] = pairs
    rb["meshes"].append(rb["meshes"][-1])
    assert score()["status"] == "fail"
    rb["meshes"].pop()
    findings.append(raw)
    assert score()["status"] == "fail"
    findings.pop()
    for status in ("fail", "not_run"):
        pair_coverage.status = status
        assert score()["status"] == "fail"
    pair_coverage.status = "pass"
    findings.append(Finding("UCX shape", "fail", "open", "closed", [36]))
    assert score()["status"] == "fail"
    findings.pop()
    assert score()["status"] == "pass"
    assert raw.status == "fail" and raw.data["overlap_pairs"] == pairs


def test_untagged_or_failing_coverage_is_not_exempt(monkeypatch):
    rb, _ = scene()
    positive = Finding("UCX present", "pass", "one", "one", [36])
    finding = Finding("UCX coverage and offsets", "not_run", "legacy", "overlay", [36])
    monkeypatch.setattr(mm, "scene_findings", lambda *_: {"V010": [positive, finding]})
    assert mm.ucx_check(rb, {})["status"] == "open"
    finding.data["manual_stage"] = "V016"
    finding.status = "fail"
    assert mm.ucx_check(rb, {})["status"] == "fail"


def test_replay_fresh_process_refuses_input_output_alias_and_stale_bundle(tmp_path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    baseline = bundle / "receipt.json"
    baseline.write_bytes(b'{"runs": {}, "inputs": {}}')
    alias = tmp_path / "alias.json"
    alias.hardlink_to(baseline)
    before = baseline.read_bytes()
    new = tmp_path / "new.json"
    for path, reason in ((baseline, "new path"), (alias, "new path"), (new, "case inventory")):
        proc = subprocess.run([sys.executable, str(TOOLS / "ucx/replay_etalons.py"), str(bundle), str(path)],
                              capture_output=True, text=True, timeout=30)
        assert proc.returncode == 2 and reason in proc.stderr
        assert baseline.read_bytes() == alias.read_bytes() == before and not new.exists()


@pytest.mark.parametrize("fault", ["none", "duplicate", "stale", "mutated", "writer"])
def test_replay_refuses_stale_and_mutating_inputs_and_racing_writer(tmp_path, monkeypatch, fault):
    replay = _load("ucx_replay_etalons", TOOLS / "ucx/replay_etalons.py")
    bundle = tmp_path / "bundle"
    paths = {case: bundle / "in" / case / "x.fbx" for case in ("a", "b")}
    for path in paths.values():
        path.parent.mkdir(parents=True)
        path.write_bytes(path.parent.name.encode())
    if fault == "duplicate":
        paths["b"].unlink()
        paths["b"].hardlink_to(paths["a"])
    pins = {cid: replay.sha(path) for cid, path in paths.items()}
    monkeypatch.setattr(replay, "CASES", tuple(pins))
    monkeypatch.setattr(replay, "FIXED", pins)
    monkeypatch.setattr(replay, "ETALONS", pins)
    monkeypatch.setattr(replay, "find_blender", lambda: "synthetic")
    baseline = {"head": "synthetic", "runs": {cid: [{"as_is": "open"}] * 3 for cid in pins},
                "inputs": {cid: dict.fromkeys(("sha256", "copy_sha256", "source_sha256_after"), digest)
                           for cid, digest in pins.items()}}
    (bundle / "receipt.json").write_text(json.dumps(baseline), encoding="utf-8")
    out = tmp_path / "new.json"

    def readback(path, _):
        rb, _ = scene()
        rb.pop("source_sha256")  # structural Blender readback has no digest field
        if fault == "stale":
            rb["source_sha256"] = "stale"
        if fault == "mutated":
            path.write_bytes(b"changed while readback was running")
        if fault == "writer" and not out.exists():
            out.write_bytes(b"foreign writer")
        return rb

    monkeypatch.setattr(replay, "readback", readback)
    code = replay.main([str(bundle), str(out)])
    if fault == "none":
        assert code == 0 and json.loads(out.read_bytes())["non_pass"]["after"] == [0, 0, 0]
    else:
        assert code == 2
        assert out.read_bytes() == b"foreign writer" if fault == "writer" else not out.exists()
