"""#1931: `dt place site` binds a Ground readback to the chosen FBX bytes before any DCC call.

Pattern: n/a | new-case: tests of the readback-to-FBX binding of the site placement command (synthetic inputs,
fake DCC; no user files, no live DCC).

A readback is the report of ``tools/blender/ground_json_to_fbx.py readback`` (#1921): ``fbx_sha256`` of the bytes it
imported, ``placement`` {status, path, offset, reason} and ``placement_offset``. Only a report whose ``fbx_sha256``
equals the chosen FBX bytes AND whose placement record is ``recorded`` gives the offset; results.json keeps the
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
                                   "placement_path": str(fbx) + ".placement.json"}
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


@pytest.mark.parametrize("changed", ["fbx", "readback"])
def test_input_changed_after_the_spec_check_stops_before_dcc(tmp_path, changed):
    """State changing during the run: the bound bytes are re-hashed in phase A; a change stops before any DCC."""
    tmp = tmp_path / "in"
    path = readback_spec(tmp)
    order = site.normalize(json.loads(path.read_text(encoding="utf-8")), tmp)
    target = tmp / "ground/vpm" / ("ground.fbx" if changed == "fbx" else "readback.json")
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


@pytest.mark.parametrize("record,status", [
    ({"origin_msk77_xyz": [1.0, 2.0, 0.0]}, "recorded"),                      # legacy build receipt (path-bound)
    ({"origin_msk77_xyz": [0, 0, 0], "fbx_sha256": "SELF"}, "recorded"),      # #1922 byte-bound receipt, recorded 0
    ({"origin_msk77_xyz": [1.0, 2.0, 0.0], "fbx_sha256": "0" * 64}, "invalid"),   # receipt of other FBX bytes
    ({"origin_msk77_xyz": [1.0, 2.0, 0.0], "fbx_sha256": None}, "invalid"),       # unsupported digest
    (None, "missing"),
])
def test_placement_record_digest_must_match_the_imported_fbx(tmp_path, record, status):
    fbx = tmp_path / "SM_X_Ground.fbx"
    fbx.write_bytes(b"synthetic ground bytes")
    pl = tmp_path / "SM_X_Ground.fbx.placement.json"
    if record is not None:
        rec = {k: (sha(fbx) if v == "SELF" else v) for k, v in record.items()}
        pl.write_text(json.dumps(rec), encoding="utf-8")
    got = match.load_placement(str(pl), sha(fbx))
    assert got["status"] == status, got
    assert (got["offset"] is None) == (status != "recorded")
    if status == "invalid":
        assert "fbx_sha256" in got["reason"]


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
