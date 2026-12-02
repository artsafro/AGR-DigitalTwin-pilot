"""Pattern: new-case: benchmark-scoped UCX exceptions and V016 handoff evidence."""
from twinqa.profiles import load_profiles
from twinqa.report import Finding

from tests.methods.test_methods_catalog import BOX_T, mm, scene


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

    def score(etalon="mashi", sha=digest):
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
    for status in ("fail", "not_run"):
        pair_coverage.status = status
        assert score()["status"] == "fail"
    pair_coverage.status = "pass"
    findings.append(Finding("UCX shape", "fail", "open", "closed", [36]))
    assert score()["status"] == "fail"
    findings.pop()
    assert score()["status"] == "pass"
    assert raw.status == "fail" and raw.data["overlap_pairs"] == pairs
