"""Pattern: new-case. Three-way revision and facade evidence through the public CLI."""
from copy import deepcopy
from math import cos, sin

import pytest

from test_staged_study import lab, plate, scene  # noqa: F401


def revision(pin, a, b, c, **options):
    return dict(frame="site", tolerance_mm=10, reference=scene(pin, "old.json", *a),
                candidate=scene(pin, "new.json", *b), working=scene(pin, "local.json", *c), **options)


def actions(result):
    return {r["id"]: r["action"] for r in result["components"]}


def test_three_way_and_repeated_run(lab, tmp_path):
    pin, run = lab
    a = [plate(k) for k in ("stay", "hand", "manual", "conflict", "moved", "done", "lock", "deleted")]
    b = [plate(k, 0 if k in ("stay", "hand") else .15)
         for k in ("stay", "hand", "manual", "conflict", "moved", "done", "lock", "new")]
    c = [plate("stay"), plate("hand", .01), dict(plate("manual"), materials=["hand-painted"]),
         plate("conflict", .00001), plate("moved"), plate("done", .15), dict(plate("lock"), locked=True),
         plate("deleted"), plate("<custom>")]
    req = revision(pin, a, b, c)
    html = tmp_path / "previews/report.html"
    result = run(req, 1, html)
    assert actions(result) == {"stay": "unchanged", "hand": "preserve", "manual": "translate",
                               "conflict": "conflict", "moved": "translate", "done": "already_current",
                               "lock": "locked", "deleted": "removed", "new": "added", "<custom>": "preserve"}
    assert result["unresolved"] == 4
    assert "&lt;custom&gt;" in html.read_text()
    c[2] = dict(plate("manual", .15), materials=["hand-painted"])
    c[4] = plate("moved", .15)
    again = run(revision(pin, a, b, c), 1)
    assert "translate" not in again["counts"] and actions(again)["manual"] == "already_current"


@pytest.mark.parametrize("delta,expected", [(0, "unchanged"), (.00001, "within_tolerance"),
                                            (.01, "within_tolerance"), (.010001, "translate")])
def test_tolerance_does_not_erase_changes(lab, delta, expected):
    pin, run = lab
    old = [plate("p"), plate("stay", 5)]
    req = revision(pin, old, [plate("p", delta), old[1]], old)
    d = run(req, int(expected == "translate"))
    if not delta:
        assert run(req, mcp=True) == d
    assert actions(d)["p"] == expected


@pytest.mark.parametrize("mod,expected", [
    (plate("x", width=1.5), "deformation"),
    (dict(plate("x"), kind="glass"), "review"),
    (dict(plate("x"), materials=["stone"]), "review"),
    (dict(plate("x"), faces=[[0, 3, 2, 1]]), "review")])
def test_no_rebuild_or_overwrite(lab, mod, expected):
    pin, run = lab
    a = [plate("x")]
    assert actions(run(revision(pin, a, [mod], a), 1)) == {"x": expected}


@pytest.mark.parametrize("key,value", [("matching", "spatial"), ("alignment", "auto"),
                                        ("assemblies", True), ("facade_depth_mm", True)])
def test_no_implicit_identity(lab, key, value):
    pin, run = lab
    a = [plate("x")]
    run(revision(pin, a, a, a, **{key: value}), 2)


def facade(angle=0, gap=0):
    a = [plate("host", width=3)]
    b = [dict(plate("left", y=.1, width=1-gap), kind="glass"),
         dict(plate("right", x=1, y=.1, width=2), kind="glass"),
         dict(plate("rail", x=1.5, y=-.05, width=.1), kind="frame")]
    for row in a+b:
        for p in row["vertices"]:
            x, y, _ = p
            p[:2] = [x*cos(angle) - y*sin(angle), x*sin(angle) + y*cos(angle)]
    return a, b


@pytest.mark.parametrize("angle", [0, .42, 1.8])
@pytest.mark.parametrize("gap", [0, .2])
def test_elevation_is_local_and_advisory(lab, angle, gap):
    pin, run = lab
    a, b = facade(angle, gap)
    req = dict(frame="site", matching="spatial", tolerance_mm=10, assemblies=True,
               reference=scene(pin, "a.json", *a), candidate=scene(pin, "b.json", *b))
    assert not run(req, 1)["assemblies"]
    assert not run(dict(req, facade_depth_mm=99), 1)["assemblies"]
    result = run(dict(req, facade_depth_mm=110), 1)
    row, = result["components"]
    assert row["match"]["status"] == "unverified"
    assert row["correspondence"]["candidate_ids"] == ["left", "rail", "right"]
    assert row["elevation"] == pytest.approx(dict(missing_m2=gap, reference_m2=3, extra_m2=0,
                                                overlap_m2=.1, covered_m2=3-gap, max_offset_mm=100))
    assert "assembly_review" in row["flags"]


def test_detailed_facade_is_protected_in_revision(lab):
    pin, run = lab
    a, b = facade(.52)
    updated = deepcopy(a)
    for p in updated[0]["vertices"]:
        p[2] += .125
    result = run(revision(pin, a, updated, b, facade_depth_mm=150), 1)
    host = next(r for r in result["components"] if r["id"] == "host")
    assert host["assembly"]["elevation"]["covered_m2"] == pytest.approx(3)
    assert host["action"] == "locked" and "translate" not in result["counts"]


def test_no_competing_ownership(lab):
    pin, run = lab
    a, b = facade()
    a.append(dict(a[0], id="second"))
    req = dict(frame="site", matching="spatial", tolerance_mm=10, assemblies=True,
               reference=scene(pin, "a.json", *a), candidate=scene(pin, "b.json", *b))
    assert not run(dict(req, facade_depth_mm=120), 1)["assemblies"]
    run(dict(req, facade_depth_mm=251), 2)
    run(dict(req, facade_depth_mm=150, assemblies=False), 2)


def test_unanchored_movement_requires_confirmation(lab):
    pin, run = lab
    a = [plate("a"), plate("b", 4)]
    b = [plate("a", .15), plate("b", 4.15)]
    assert run(revision(pin, a, b, a), 1)["counts"] == {"check_frame": 2}


def test_do_not_tear_full_host_away_from_detail(lab):
    pin, run = lab
    a = [plate("host"), plate("static", 5)]
    b = [plate("host", .125), a[1]]
    c = a + [plate("trim", .2, .02, .2)]
    report = run(revision(pin, a, b, c, facade_depth_mm=100), 1)
    assert actions(report)["host"] == "locked"
    assert report["components"][0]["possible_attachment"]


def test_small_inversion_is_not_a_translation(lab):
    pin, run = lab
    a = [plate("sliver", width=.004)]
    b = deepcopy(a)
    for p in b[0]["vertices"]:
        p[0] = .004 - p[0]
    assert actions(run(revision(pin, a, b, a), 1))["sliver"] == "deformation"


def test_uncertain_facade_not_cleared_by_unchanged_source(lab):
    pin, run = lab
    a, b = facade(gap=.2)
    assert run(revision(pin, a, a, b, facade_depth_mm=150), 1)["unresolved"] == 1
