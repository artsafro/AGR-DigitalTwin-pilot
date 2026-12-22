"""Pattern: new-case. Parametric revisions and dependency closure via the existing review command."""
from copy import deepcopy

import pytest

from test_staged_study import lab, plate  # noqa: F401
from test_twin_revision import actions, revision

RULE = dict(axes=["x", "z"], uv="preserve")


def grid(name, edges):
    vertices = [[x, 0, z] for x in edges for z in (0, 1)]
    faces = [[i, i+2, i+3, i+1] for i in range(0, len(vertices)-2, 2)]
    return dict(id=name, kind="window", vertices=vertices, faces=faces, materials=["frame", "glass", "frame"])


def test_resize_fixed_width_frame_and_keep_manual_materials(lab, tmp_path):
    pin, run = lab
    a = [plate("anchor", 5), grid("w", [0, .125, .875, 1])]
    b = [a[0], grid("w", [0, .125, 1.375, 1.5])]
    c = deepcopy(a)
    c[1]["materials"][1] = "painted"
    assert actions(run(revision(pin, a, b, c), 1))["w"] == "deformation"
    report = run(revision(pin, a, b, c, parametric={"w": RULE}), 1, tmp_path/"previews/change.html")
    assert report["unresolved"] == 0 and report["counts"]["resize"] == 1
    row = report["components"][1]
    assert row["action"] == "resize" and row["local_changes"] == ["materials"]
    assert row["resize"]["axes"]["x"] == [[0, 0], [.125, .125], [.875, 1.375], [1, 1.5]]
    assert row["resize"]["edge_density_ratio"] == pytest.approx([.6, 1.])
    assert "resize" in (tmp_path/"previews/change.html").read_text()
    c[1]["vertices"] = b[1]["vertices"]
    again = revision(pin, a, b, c, parametric={"w": RULE})
    assert actions(run(again))["w"] == "already_current"
    assert run(again, mcp=True) == run(again)


@pytest.mark.parametrize("problem,expected", [
    ("mirror", "deformation"), ("shear", "deformation"), ("off_axis", "deformation"),
    ("small", "within_tolerance"), ("lock", "locked"), ("faces", "review"),
    ("paint", "review"), ("manual", "conflict"), ("resize", "resize")])
def test_resize_boundaries(lab, problem, expected):
    pin, run = lab
    a = [plate("anchor", 5), plate("w")]
    b = [a[0], plate("w", width=1.005 if problem == "small" else 1.5)]
    c = deepcopy(a)
    if problem == "mirror":
        b[1] = plate("w", width=-1.5)
    if problem == "shear":
        b[1]["vertices"][2][0] = 1.6
    if problem == "off_axis":
        b[1] = plate("w", y=.02, width=1.5)
    if problem == "lock":
        c[1]["locked"] = True
    if problem == "faces":
        b[1]["faces"][0].reverse()
    if problem == "paint":
        b[1]["materials"] = ["metal"]
    if problem == "manual":
        c[1]["vertices"][0][0] += .00001
    req = revision(pin, a, b, c, parametric={"w": RULE})
    assert actions(run(req, int(expected != "within_tolerance")))["w"] == expected


@pytest.mark.parametrize("key,value", [
    ("parametric", {"missing": RULE}), ("parametric", {"w": {"axes": ["x"]}}),
    ("parametric", {"w": dict(RULE, axes=["x", "x"])}), ("parametric", {"w": dict(RULE, uv="guess")}),
    ("parametric", False), ("parametric", None), ("dependencies", {"w": ["absent"]}),
    ("dependencies", {"w": ["w"]}), ("dependencies", {"w": "other"}), ("dependencies", [])])
def test_reject_unknown_rules_and_edges(lab, key, value):
    pin, run = lab
    a = [plate("w")]
    run(revision(pin, a, a, a, **{key: value}), 2)


def test_transitive_impact_does_not_leak_to_independent_work(lab):
    pin, run = lab
    a = [plate(k, i*4) for i, k in enumerate(["level", "w", "trim", "other", "anchor"])]
    b = [plate("level", width=2), plate("w", 5), a[2], plate("other", 13), a[4]]
    c = deepcopy(a)
    c[2]["depends_on"] = ["w"]
    opts = dict(parametric={"level": RULE}, dependencies={"w": ["level"]})
    d = run(revision(pin, a, b, c, **opts), 1)
    assert actions(d) == dict(level="dependency_review", w="dependency_review", trim="dependency_review",
                              other="translate", anchor="unchanged")
    assert d["graph"]["impacted"] == ["level", "trim", "w"]
    assert d["graph"]["edges"] == [["level", "w"], ["w", "trim"]]
    assert d["unresolved"] == 3
    b[2] = plate("trim", 9)
    coordinated = run(revision(pin, a, b, c, **opts), 1)
    assert coordinated["unresolved"] == 0
    assert coordinated["graph"]["order"] == ["level", "w", "trim"]
    assert coordinated["counts"] == {"resize": 1, "translate": 3, "unchanged": 1}
    c[2]["locked"] = True
    d = run(revision(pin, a, b, c, **opts), 1)
    assert actions(d)["trim"] == "locked" and actions(d)["level"] == "dependency_review"


def test_cycle_stops_coordinated_update(lab):
    pin, run = lab
    a = [plate("a"), plate("b", 3), plate("anchor", 6)]
    b = [plate("a", 1), plate("b", 4), a[2]]
    d = run(revision(pin, a, b, a, dependencies={"a": ["b"], "b": ["a"]}), 1)
    assert d["graph"]["cycle_blocked"] == ["a", "b"]
    assert d["counts"] == {"unchanged": 1, "dependency_review": 2}


@pytest.mark.parametrize("change", ["removed", "shifted", "locked", "painted"])
def test_local_upstream_edits_protect_descendants(lab, change):
    pin, run = lab
    a = [plate("level"), plate("wall", 4), plate("w", 7)]
    b = [a[0], a[1], plate("w", 7, width=2)]
    c = deepcopy(a)
    if change == "removed":
        c.pop(0)
    if change == "shifted":
        c[0] = plate("level", .25)
    if change == "locked":
        c[0]["locked"] = True
    if change == "painted":
        c[0]["materials"] = ["paint"]
    req = revision(pin, a, b, c, parametric={"w": RULE}, dependencies={"wall": ["level"], "w": ["wall"]})
    d = run(req, 1)
    assert actions(d)["w"] == ("resize" if change == "painted" else "dependency_review")


def test_subnanometre_face_inversion_is_not_a_resize(lab):
    pin, run = lab
    old = dict(id="w", kind="panel", materials=["finish"], faces=[[0, 1, 2]],
               vertices=[[0, 0, 0], [1, 0, 1.0000000002], [2, 0, 2]])
    new = dict(old, vertices=[[0, 0, 0], [2, 0, .9999999998], [4, 0, 2]])
    a = [old, plate("stay", 10)]
    result = run(revision(pin, a, [new, a[1]], a, parametric={"w": RULE}), 1)
    assert actions(result)["w"] == "deformation"


@pytest.mark.parametrize("case", ["removed_host", "painted_child", "small_child"])
def test_partial_chain_cannot_authorize_geometry_writes(lab, case):
    pin, run = lab
    a = [plate("host"), plate("child", 3), plate("stay", 10)]
    b, c = deepcopy(a), deepcopy(a)
    if case == "removed_host":
        b[1] = plate("child", 3.3)
        b.pop(0)
        c.pop(0)
    else:
        b[0] = plate("host", .3)
        if case == "painted_child":
            b[1]["materials"] = c[1]["materials"] = ["paint"]
        else:
            b[1] = plate("child", 3.0001)
    result = run(revision(pin, a, b, c, dependencies={"child": ["host"]}), 1)
    assert result["graph"]["held"] == ["child", "host"]
    assert result["graph"]["order"] == []
    assert "translate" not in result["counts"]


@pytest.mark.parametrize("shift", [0, .1])
def test_inverted_face_is_not_a_translation(lab, shift):
    pin, run = lab
    old = dict(id="w", kind="panel", materials=["finish"], faces=[[0, 1, 2]],
               vertices=[[0, 0, 0], [1, 0, 1.0000000002], [2, 0, 2]])
    new = dict(old, vertices=[[shift, 0, 0], [1+shift, 0, .9999999998], [2+shift, 0, 2]])
    a = [old, plate("stay", 10)]
    result = run(revision(pin, a, [new, a[1]], a), 1)
    assert actions(result)["w"] == "deformation"
