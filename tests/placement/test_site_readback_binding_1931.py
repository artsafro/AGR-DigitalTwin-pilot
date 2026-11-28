"""#1931: `dt place site` binds a Ground readback to the chosen FBX bytes before any DCC call.

Pattern: n/a | new-case: tests of the readback-to-FBX binding of the site placement command (synthetic inputs,
fake DCC; no user files, no live DCC).

A readback is the report of ``tools/blender/ground_json_to_fbx.py readback`` (#1921): ``fbx_sha256`` of the bytes it
imported, ``placement`` {status, path, offset, reason} and ``placement_offset``. Only a report whose ``fbx_sha256``
equals the chosen FBX bytes AND whose placement record is ``recorded`` gives the offset, and only when the #1922
receipt beside the chosen FBX re-verifies (review r1 P1: three finite numbers alone, a receipt naming another FBX, an
unknown CRS or a false relation are refused); results.json keeps the
offset source and the readback path / hash. Explicit offsets and the synthetic mesh path are unchanged.
"""
import copy
import hashlib
import importlib.util
import json
import random
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
from dt_ai.placement import site  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cmd = _load("site_command_fixtures_1931", "tests/placement/test_site_command_1407.py")
tj = cmd.tj
OFFSET = tj.OFFSET


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def readback_spec(tmp, reports=None):
    """make_spec with ground[var] = {master, readback, fbx}; reports[var] overrides the bound readback."""
    path = cmd.make_spec(tmp)
    spec = json.loads(path.read_text(encoding="utf-8"))
    for var in site.VARIANTS:
        fbx = tmp / "ground" / var / "ground.fbx"
        rb = (reports or {}).get(var, tj.bound_readback(fbx, OFFSET))
        (tmp / "ground" / var / "readback.json").write_text(json.dumps(rb), encoding="utf-8")
        g = spec["ground"][var]
        g.pop("offset")
        g["readback"] = f"ground/{var}/readback.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def refused(path, tmp_path, needle):
    dcc = tj.FakeDCC()
    with pytest.raises(site.SpecError) as exc:
        site.run_file(path, tmp_path / "out", 1, dcc=dcc)
    assert needle in str(exc.value), str(exc.value)
    assert dcc.calls == [] and not (tmp_path / "out").exists()   # refused before DCC, nothing written
    return str(exc.value)


# ---------------------------------------------------------------- accepted pair
def test_bound_readback_is_accepted_and_results_keep_its_identity(tmp_path):
    path = readback_spec(tmp_path / "in")
    out = tmp_path / "out"
    assert site.run_file(path, out, 1, dcc=tj.FakeDCC()) == 0
    res = cmd.res(out)
    for var in site.VARIANTS:
        gin = res["inputs"][f"ground_{var}"]
        rb = tmp_path / "in" / "ground" / var / "readback.json"
        fbx = tmp_path / "in" / "ground" / var / "ground.fbx"
        assert gin["offset_source"] == "readback" and gin["offset"] == OFFSET
        assert gin["fbx_sha256"] == sha(fbx)
        assert gin["readback"] == {"path": str(rb), "sha256": sha(rb), "fbx_sha256": sha(fbx),
                                   "placement_status": "recorded",
                                   "placement_path": str(fbx) + ".placement.json",
                                   "placement_sha256": sha(str(fbx) + ".placement.json"),
                                   "placement_receipt": "byte_bound"}
        assert site.ground_offset_evidence(gin) == "readback_verified"


def test_recorded_zero_is_a_verified_offset(tmp_path):
    tmp = tmp_path / "in"
    path = cmd.make_spec(tmp)                    # make_spec writes the FBX; bind after it exists
    spec = json.loads(path.read_text(encoding="utf-8"))
    for v in site.VARIANTS:
        fbx = tmp / "ground" / v / "ground.fbx"
        (tmp / "ground" / v / "readback.json").write_text(json.dumps(tj.bound_readback(fbx, [0, 0, 0])), "utf-8")
        spec["ground"][v] = {"master": f"ground/{v}/master.json", "readback": f"ground/{v}/readback.json",
                             "fbx": f"ground/{v}/ground.fbx"}
    order = site.normalize(spec, tmp)
    for v in site.VARIANTS:
        g = order["variants"][v]["ground"]
        assert g["offset"] == [0.0, 0.0, 0.0] and g["offset_source"] == "readback"
        assert g["readback"]["placement_status"] == "recorded"


def test_readback_fbx_path_field_is_not_the_binding_bytes_are(tmp_path):
    """Path alias: the report names another path for the same bytes -> accepted (the hash binds, not the name)."""
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    for v in site.VARIANTS:
        p = tmp / "ground" / v / "readback.json"
        rb = json.loads(p.read_text(encoding="utf-8"))
        rb["fbx"] = "C:/elsewhere/ALIAS.fbx"
        p.write_text(json.dumps(rb), encoding="utf-8")
    order = site.normalize(json.loads(path.read_text(encoding="utf-8")), tmp)
    assert order["variants"]["npm"]["ground"]["offset_source"] == "readback"


# ---------------------------------------------------------------- refused before DCC
def test_readback_of_a_different_fbx_is_refused_although_both_offsets_are_finite(tmp_path):
    tmp = tmp_path / "in"
    other = tmp_path / "other.fbx"
    other.write_bytes(b"synthetic ground of another export")
    path = readback_spec(tmp, {"vpm": tj.bound_readback(other, [1.0, 2.0, 3.0])})
    msg = refused(path, tmp_path, "ground[vpm].readback")
    assert "stale" in msg and sha(other) in msg and sha(tmp / "ground/vpm/ground.fbx") in msg


def _mut(fn):
    def apply(rb):
        rb = copy.deepcopy(rb)
        fn(rb)
        return rb
    return apply


@pytest.mark.parametrize("mutate,needle", [
    (_mut(lambda rb: rb.pop("fbx_sha256")), "fbx_sha256"),                                # historical report
    (_mut(lambda rb: rb.update(fbx_sha256="ABC")), "fbx_sha256"),                          # unsupported digest
    (_mut(lambda rb: rb.update(fbx_sha256=rb["fbx_sha256"].upper())), "fbx_sha256"),       # alternate form
    (_mut(lambda rb: rb.pop("placement")), "placement"),                                   # digest only, no record
    (_mut(lambda rb: rb.update(placement={"status": "missing", "path": "x", "offset": None,
                                          "reason": "no placement record beside the FBX"},
                               placement_offset=None)), "missing"),                         # missing sidecar
    (_mut(lambda rb: rb.update(placement={"status": "invalid", "path": "x", "offset": None,
                                          "reason": "origin_msk77_xyz must be three"},
                               placement_offset=None)), "invalid"),
    (_mut(lambda rb: rb["placement"].update(status="guessed")), "guessed"),                 # unknown status
    (_mut(lambda rb: rb.update(placement_offset=[9.0, 9.0, 9.0])), "differs"),              # two offsets
    (_mut(lambda rb: rb.pop("placement_offset")), "differs"),
    (_mut(lambda rb: rb["placement"].update(offset=[0.0, float("nan"), 0.0])), "offset"),  # NaN
    (_mut(lambda rb: rb["placement"].update(offset=[0.0, float("inf"), 0.0])), "offset"),
    (_mut(lambda rb: rb["placement"].update(offset=[0.0, 0.0])), "offset"),                 # partial
    (_mut(lambda rb: rb["placement"].update(offset=[True, 0.0, 0.0])), "offset"),            # bool is not a number
    (_mut(lambda rb: rb.update(placement="recorded")), "placement"),
])
def test_unbound_or_unverified_readback_is_refused_before_dcc(tmp_path, mutate, needle):
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    p = tmp / "ground/npm/readback.json"
    p.write_text(json.dumps(mutate(json.loads(p.read_text(encoding="utf-8")))), encoding="utf-8")
    refused(path, tmp_path, needle)


def test_historical_offset_only_readback_is_refused_even_with_a_matching_digest(tmp_path):
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    p = tmp / "ground/npm/readback.json"
    p.write_text(json.dumps({"placement_offset": OFFSET, "fbx_sha256": sha(tmp / "ground/npm/ground.fbx")}), "utf-8")
    refused(path, tmp_path, "placement")


# ---------------------------------------------------------------- the receipt beside the FBX (review r1 P1)
def _receipt_case(tmp, case):
    """Rewrite the npm placement receipt beside the chosen FBX; the report keeps status 'recorded' (a pre-r1 report
    that trusted any three finite numbers)."""
    fbx = tmp / "ground/npm/ground.fbx"
    pl = Path(str(fbx) + ".placement.json")
    good = tj.placement_receipt(fbx, OFFSET)
    body = {
        "a-legacy-other-fbx": {**tj.placement_receipt(fbx, OFFSET, fbx_sha256=None), "fbx": "C:/elsewhere/SM_X_Ground.fbx"},
        "b-origin-only": {"origin_msk77_xyz": [1000, 2000, 150]},
        "c-wgs84-relation-false": {**good, "crs": "WGS84", "mesh_xyz = msk77_xyz - origin_msk77_xyz": False},
        "crs-wgs84": {**good, "crs": "WGS84"},
        "relation-false": {**good, "mesh_xyz = msk77_xyz - origin_msk77_xyz": False},
        "extra-key": {**good, "datum": "guess"},
        "missing-crs": {k: v for k, v in good.items() if k != "crs"},
        "other-fbx-path": {**good, "fbx": "C:/elsewhere/SM_X_Ground.fbx"},
        "legacy-no-derivation": tj.placement_receipt(fbx, OFFSET, fbx_sha256=None),
        "nan-location": {**good, "object_location": [0.0, float("nan"), 0.0]},
        "crs-list": {**good, "crs": ["MSK-77"]},
    }[case]
    if case == "b-origin-only":
        rb = json.loads((tmp / "ground/npm/readback.json").read_text(encoding="utf-8"))
        rb["placement"]["offset"] = rb["placement_offset"] = [1000.0, 2000.0, 150.0]
        (tmp / "ground/npm/readback.json").write_text(json.dumps(rb), encoding="utf-8")
    pl.write_text(json.dumps(body), encoding="utf-8")
    return pl


@pytest.mark.parametrize("case,reason", [
    ("a-legacy-other-fbx", "names another FBX"), ("b-origin-only", "unsupported placement fields"),
    ("c-wgs84-relation-false", "unsupported or non-finite"), ("crs-wgs84", "unsupported or non-finite"),
    ("relation-false", "unsupported or non-finite"), ("extra-key", "unsupported placement fields"),
    ("missing-crs", "unsupported placement fields"), ("other-fbx-path", "names another FBX"),
    ("legacy-no-derivation", "legacy placement derivation"), ("nan-location", "unsupported or non-finite"),
    ("crs-list", "unsupported or non-finite"),
])
def test_unsupported_placement_receipt_is_not_recorded_and_refused_before_dcc(tmp_path, case, reason):
    """A digest-matched readback whose receipt fails the #1922 receipt checks gives no verified offset."""
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    pl = _receipt_case(tmp, case)
    fbx = tmp / "ground/npm/ground.fbx"
    got = match.load_placement(str(pl), sha(fbx), str(fbx))
    assert got["status"] == "invalid" and got["offset"] is None and reason in got["reason"], got
    msg = refused(path, tmp_path, "ground[npm].readback.placement")
    assert "not verified" in msg and reason in msg, msg


def test_receipt_offset_must_equal_the_report_offset(tmp_path):
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    fbx = tmp / "ground/npm/ground.fbx"
    Path(str(fbx) + ".placement.json").write_text(json.dumps(tj.placement_receipt(fbx, [1.0, 2.0, 0.0])), "utf-8")
    refused(path, tmp_path, "differs from the receipt")


def test_missing_receipt_beside_the_fbx_is_refused(tmp_path):
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    Path(str(tmp / "ground/npm/ground.fbx") + ".placement.json").unlink()
    assert "'missing'" in refused(path, tmp_path, "ground[npm].readback.placement")


def _legacy(tmp, origin):
    """A legacy (path-bound) receipt with the hash-bound Ground master and derivation record (#1922)."""
    from adapters.max.agr_tools.build_manifest import write_export_derivation
    fbx = tmp / "ground/npm/ground.fbx"
    cx, cy = OFFSET[0], OFFSET[1]
    master = tmp / "ground/npm/mesh.json"
    master.write_text(json.dumps({"verts": [[cx - 1, cy - 2, 3.0], [cx + 1, cy + 2, 4.0], [cx, cy, 5.0]]}), "utf-8")
    write_export_derivation([fbx], master, fbx.parent, role="ground")
    Path(str(fbx) + ".placement.json").write_text(
        json.dumps(tj.placement_receipt(fbx, origin, fbx_sha256=None)), "utf-8")
    return fbx, master


def test_verified_legacy_receipt_is_accepted(tmp_path):
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    _legacy(tmp, OFFSET)
    g = site.normalize(json.loads(path.read_text(encoding="utf-8")), tmp)["variants"]["npm"]["ground"]
    assert g["offset"] == OFFSET and g["readback"]["placement_receipt"] == "legacy_verified"


@pytest.mark.parametrize("bad", ["stale-origin", "stale-master"])
def test_unverified_legacy_receipt_is_refused(tmp_path, bad):
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    _, master = _legacy(tmp, [OFFSET[0] + 0.5, OFFSET[1], 0.0] if bad == "stale-origin" else OFFSET)
    if bad == "stale-master":
        master.write_text(json.dumps({"verts": [[2, 3, 4]]}), "utf-8")
    else:
        rb = json.loads((tmp / "ground/npm/readback.json").read_text(encoding="utf-8"))
        rb["placement"]["offset"] = rb["placement_offset"] = [OFFSET[0] + 0.5, OFFSET[1], 0.0]
        (tmp / "ground/npm/readback.json").write_text(json.dumps(rb), encoding="utf-8")
    refused(path, tmp_path, "legacy")


@pytest.mark.parametrize("offset", [[0.0, 0.0, 0.0], [1254.25, -362.5, 17.0]])
def test_complete_byte_bound_receipt_zero_and_nonzero_are_accepted(tmp_path, offset):
    tmp = tmp_path / "in"
    path = cmd.make_spec(tmp)
    spec = json.loads(path.read_text(encoding="utf-8"))
    for v in site.VARIANTS:
        fbx = tmp / "ground" / v / "ground.fbx"
        (tmp / "ground" / v / "readback.json").write_text(json.dumps(tj.bound_readback(fbx, offset)), "utf-8")
        spec["ground"][v] = {"master": f"ground/{v}/master.json", "readback": f"ground/{v}/readback.json",
                             "fbx": f"ground/{v}/ground.fbx"}
    for v, g in ((v, site.normalize(spec, tmp)["variants"][v]["ground"]) for v in site.VARIANTS):
        assert g["offset"] == offset and g["readback"]["placement_receipt"] == "byte_bound", v


@pytest.mark.parametrize("body", ["", "[1, 2, 3]", "{not json"])
def test_empty_or_non_object_readback_is_refused(tmp_path, body):
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    (tmp / "ground/npm/readback.json").write_text(body, encoding="utf-8")
    refused(path, tmp_path, "ground[npm].readback")


def test_offset_and_readback_together_are_two_offset_owners(tmp_path):
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec["ground"]["npm"]["offset"] = OFFSET
    path.write_text(json.dumps(spec), encoding="utf-8")
    refused(path, tmp_path, "both")


def test_readback_with_a_mesh_has_no_fbx_to_bind(tmp_path):
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec["ground"]["npm"].pop("fbx")
    spec["ground"]["npm"]["mesh"] = {"vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]], "faces": [[0, 1, 2]]}
    path.write_text(json.dumps(spec), encoding="utf-8")
    refused(path, tmp_path, "fbx")


@pytest.mark.parametrize("changed", ["fbx", "readback", "placement"])
def test_input_changed_after_the_spec_check_stops_before_dcc(tmp_path, changed):
    """State changing during the run: the bound bytes are re-hashed in phase A; a change stops before any DCC."""
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    order = site.normalize(json.loads(path.read_text(encoding="utf-8")), tmp)
    target = tmp / "ground/vpm" / {"fbx": "ground.fbx", "readback": "readback.json",
                                   "placement": "ground.fbx.placement.json"}[changed]
    target.write_bytes(target.read_bytes() + b" ")
    dcc = tj.FakeDCC()
    assert site.run(order, tmp_path / "out", 1, dcc) == 1
    res = cmd.res(tmp_path / "out")
    assert dcc.calls == [] and res["status"] == "stopped"
    assert any("ground[vpm]" in r and "changed" in r for r in res["stopped"]), res["stopped"]


# ---------------------------------------------------------------- unchanged controls
def test_explicit_offset_contract_is_unchanged(tmp_path):
    path = cmd.make_spec(tmp_path / "in")
    out = tmp_path / "out"
    assert site.run_file(path, out, 1, dcc=tj.FakeDCC()) == 0
    for var in site.VARIANTS:
        gin = cmd.res(out)["inputs"][f"ground_{var}"]
        assert gin["offset"] == OFFSET and gin["offset_source"] == "explicit" and "readback" not in gin
        assert set(gin) == {"master", "master_sha256", "offset", "offset_source", "fbx", "fbx_sha256"}
        assert site.ground_offset_evidence(gin) == "explicit"


def test_mesh_path_with_explicit_offset_is_unchanged(tmp_path):
    path = cmd.make_spec(tmp_path / "in")
    spec = json.loads(path.read_text(encoding="utf-8"))
    mesh = {"vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]], "faces": [[0, 1, 2]]}
    for v in site.VARIANTS:
        spec["ground"][v] = {"master": f"ground/{v}/master.json", "offset": OFFSET, "mesh": mesh}
    order = site.normalize(spec, tmp_path / "in")
    for v in site.VARIANTS:
        g = order["variants"][v]["ground"]
        assert g["mesh"] == mesh and g["offset"] == OFFSET and g["offset_source"] == "explicit"
        assert "fbx" not in g and "readback" not in g


@pytest.mark.parametrize("gin,verdict", [
    ({"master": "m", "master_sha256": "0" * 64, "offset": OFFSET, "fbx": "f", "fbx_sha256": "1" * 64},
     "historical_unverified"),                                   # results.json before #1931
    ({"offset": OFFSET, "offset_source": "readback"}, "historical_unverified"),   # source without identity
    ({"offset": OFFSET, "offset_source": "explicit"}, "explicit"),
    ({"offset": OFFSET, "offset_source": "other"}, "historical_unverified"),
])
def test_old_reports_stay_readable_but_are_not_verified(gin, verdict):
    assert site.ground_offset_evidence(gin) == verdict


# ---------------------------------------------------------------- producer: placement record digest (#1922 receipts)
match = _load("ground_readback_match_1931", "tools/blender/ground_readback_match.py")


@pytest.mark.parametrize("record,status,why", [
    ({"fbx_sha256": None}, "invalid", "legacy placement derivation"),     # legacy receipt, origin not replayable
    ({"origin_msk77_xyz": [0, 0, 0]}, "recorded", None),                   # #1922 byte-bound receipt, recorded 0
    ({"fbx_sha256": "0" * 64}, "invalid", "fbx_sha256"),                   # receipt of other FBX bytes
    ({"fbx_sha256": "SELF", "datum": 1}, "invalid", "unsupported placement fields"),
    (None, "missing", "no placement record"),
])
def test_placement_record_digest_must_match_the_imported_fbx(tmp_path, record, status, why):
    fbx = tmp_path / "SM_X_Ground.fbx"
    fbx.write_bytes(b"synthetic ground bytes")
    pl = tmp_path / "SM_X_Ground.fbx.placement.json"
    if record is not None:
        rec = tj.placement_receipt(fbx, [1.0, 2.0, 0.0])
        rec.update({k: (sha(fbx) if v == "SELF" else v) for k, v in record.items()})
        pl.write_text(json.dumps({k: v for k, v in rec.items() if v is not None}), encoding="utf-8")
    got = match.load_placement(str(pl), sha(fbx), str(fbx))
    assert got["status"] == status, got
    assert (got["offset"] is None) == (status != "recorded")
    assert why is None or why in got["reason"], got
    if status == "recorded":
        assert got["receipt"] == "byte_bound" and got["sha256"] == sha(pl) and got["offset"] == [0.0, 0.0, 0.0]


def test_placement_without_the_imported_fbx_is_not_verified(tmp_path):
    fbx = tmp_path / "SM_X_Ground.fbx"
    fbx.write_bytes(b"synthetic ground bytes")
    pl = tmp_path / "SM_X_Ground.fbx.placement.json"
    pl.write_text(json.dumps(tj.placement_receipt(fbx, [1.0, 2.0, 0.0])), encoding="utf-8")
    got = match.load_placement(str(pl), sha(fbx))
    assert got["status"] == "invalid" and "no imported FBX" in got["reason"]


def test_pre_r1_result_without_a_verified_receipt_is_historical():
    gin = {"offset": OFFSET, "offset_source": "readback", "fbx_sha256": "1" * 64,
           "readback": {"path": "r", "sha256": "2" * 64, "fbx_sha256": "1" * 64, "placement_status": "recorded",
                        "placement_path": "p"}}
    assert site.ground_offset_evidence(gin) == "historical_unverified"
    gin["readback"].update(placement_sha256="3" * 64, placement_receipt="byte_bound")
    assert site.ground_offset_evidence(gin) == "readback_verified"
    gin["readback"]["placement_receipt"] = "path_bound"
    assert site.ground_offset_evidence(gin) == "historical_unverified"


def test_probe_receipt_is_recorded_exactly_when_complete(tmp_path):
    """Probe (seed 19311, 200 cases): load_placement is 'recorded' <=> no mutation was applied to a complete
    byte-bound receipt; every mutation (drop / extra key, other path, other digest, unknown CRS, relation not True,
    non-finite or partial xyz) gives 'invalid' with a reason."""
    rnd = random.Random(19311)
    fbx = tmp_path / "SM_X_Ground.fbx"
    fbx.write_bytes(b"synthetic ground bytes")
    pl = Path(str(fbx) + ".placement.json")
    rel = "mesh_xyz = msk77_xyz - origin_msk77_xyz"
    mutations = [
        lambda r: r.pop(rnd.choice(sorted(r))), lambda r: r.update(extra=1),
        lambda r: r.update(fbx=str(tmp_path / "other.fbx")), lambda r: r.update(fbx_sha256="f" * 64),
        lambda r: r.update(crs=rnd.choice(["WGS84", "", None, "msk-77"])),
        lambda r: r.update({rel: rnd.choice([False, 1, "true", None])}),
        lambda r: r.update(origin_msk77_xyz=rnd.choice([[1.0, 2.0], [1.0, float("inf"), 0.0], [True, 0, 0]])),
        lambda r: r.update(object_location=[0.0, float("nan"), 0.0]),
    ]
    passed = 0
    for _ in range(200):
        off = [rnd.choice([0.0, rnd.uniform(-1e6, 1e6)]) for _ in range(3)]
        rec = tj.placement_receipt(fbx, off)
        k = rnd.choice([0, 0, 1, 2])
        for m in rnd.sample(mutations, k):
            m(rec)
        pl.write_text(json.dumps(rec), encoding="utf-8")
        got = match.load_placement(str(pl), sha(fbx), str(fbx))
        ok = (got["status"] == "recorded" and got["offset"] == off) if k == 0 else (
            got["status"] == "invalid" and got["offset"] is None and bool(got["reason"]))
        passed += ok
    assert passed == 200


# ---------------------------------------------------------------- generated probe
def test_probe_binding_accepts_exactly_the_matching_recorded_pairs(tmp_path):
    """Probe (seed 1931, 120 cases): accepted <=> report digest == chosen FBX bytes AND placement recorded."""
    rnd = random.Random(1931)
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    spec = json.loads(path.read_text(encoding="utf-8"))
    fbx = tmp / "ground/npm/ground.fbx"
    passed = 0
    for i in range(120):
        payload = bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 64)))
        fbx.write_bytes(payload)
        src = fbx if rnd.random() < 0.5 else tmp_path / f"other{i}.fbx"
        if src != fbx:
            src.write_bytes(payload + b"x")
        status = rnd.choice(["recorded", "recorded", "missing", "invalid"])
        off = [rnd.choice([0.0, rnd.uniform(-1e6, 1e6)]) for _ in range(3)]
        (tmp / "ground/npm/readback.json").write_text(json.dumps(tj.bound_readback(src, off, status)), "utf-8")
        expect = src == fbx and status == "recorded"
        try:
            got = site.normalize(spec, tmp)["variants"]["npm"]["ground"]
            ok = got["offset"] == off and got["readback"]["fbx_sha256"] == sha(fbx)
        except site.SpecError:
            ok = False
        passed += ok == expect
    assert passed == 120
