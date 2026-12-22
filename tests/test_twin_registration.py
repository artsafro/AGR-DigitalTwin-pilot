"""Pattern: new-case. Offline rigid registration, assembly integrity and exact view reuse."""
from copy import deepcopy
from math import cos, radians, sin

import numpy as np
import pytest

from dt_ai.geometry import twin_alignment, twin_review
from test_staged_study import lab, plate, scene  # noqa: F401


def plates():
    return [plate(str(i), x, y, 1. + .3*i) for i, (x, y) in enumerate(((0, 0), (5, 0), (0, 5), (7, 6)))]


def move(parts, angle=31., shift=(28., -19., 3.)):
    out = deepcopy(parts)
    c, s = cos(radians(angle)), sin(radians(angle))
    for i, row in enumerate(out):
        row["id"] = "new-" + str(i)
        row["vertices"] = (np.asarray(row["vertices"]) @ [[c, s, 0], [-s, c, 0], [0, 0, 1]] + shift).tolist()
    return out[::-1]


def request(pin, a, b, **opts):
    return dict(frame="source-local", tolerance_mm=10, reference=scene(pin, "a.json", *a),
                candidate=scene(pin, "b.json", *b), matching="spatial", **opts)


@pytest.mark.parametrize("angle", [0., 31., -90., 180.])
def test_recover_frame_without_hiding_outlier(lab, angle):
    pin, run = lab
    a = plates()
    b = deepcopy(a)
    for p in b[-1]["vertices"]:
        p[0] += .125
    b = move(b, angle, (250000., -900000., 180.))
    req = request(pin, a, b, alignment="auto")
    data = run(req, 1)
    fit = data["alignment"]
    assert fit["requires_confirmation"] and fit["support"] == 3
    assert fit["max_residual_mm"] < 1e-4 and not fit["landmarks"][-1]["used"]
    assert abs(fit["yaw_deg"]) == pytest.approx(abs(angle), abs=1e-6)
    matrix = np.array(fit["candidate_to_reference"])
    assert np.linalg.det(matrix[:3, :3]) == pytest.approx(1)
    assert (matrix @ [*b[-1]["vertices"][0], 1]).tolist() == pytest.approx([0, 0, 0, 1], abs=1e-7)
    assert data["matching"]["paired"] == 4
    assert not any(r["flags"] for r in data["components"][:3])
    assert data["components"][-1]["bounds_error_mm"] == pytest.approx(125, abs=.0001)


def test_transform_always_requires_confirmation_and_preserves_mcp(lab, tmp_path):
    pin, run = lab
    a = plates()
    req = request(pin, a, move(a), alignment="auto")
    target = tmp_path / "previews/site.html"
    report = run(req, 1, output=target)
    assert not any(r["flags"] for r in report["components"])
    assert "Confirm the proposed transform" in target.read_text()
    assert run(dict(req, matching="id"), 2)["status"] == "blocked"
    run(dict(req, alignment=True), 2)
    run(dict(req, assemblies=1), 2)
    # With no transform required the same study can be read through MCP.
    identity = request(pin, a, a, alignment="auto", assemblies=True)
    assert run(identity, mcp=True) == run(identity)


@pytest.mark.parametrize("bad", ["scale", "reflection", "collinear", "repeated", "two", "split-vote"])
def test_do_not_guess_transform(lab, bad):
    pin, run = lab
    a = plates()
    if bad == "collinear":
        a = [plate(str(i), i*5, width=1+.4*i) for i in range(4)]
    elif bad == "repeated":
        a = [plate(str(i), i*4, 2*(i%2)) for i in range(4)]
    elif bad == "two":
        a = a[:2]
    b = move(a)
    for i, part in enumerate(b):
        for point in part["vertices"]:
            if bad == "reflection":
                point[0] *= -1
            elif bad == "scale":
                point[0] *= 1000
            elif bad == "split-vote" and i < 2:
                point[1] += 8
    run(request(pin, a, b, alignment="auto"), 2)


def part(row):
    return twin_review.mesh(row["kind"], row["vertices"], row["faces"], row["materials"])


def test_landmarks_require_uniqueness_in_both_directions():
    a = {"a": part(plate("a")), "b": part(plate("b", width=1.0015))}
    b = {"x": part(plate("x")), "y": part(plate("y", width=1.003))}
    assert not twin_alignment._unique(a, b)
    assert not twin_alignment._unique(b, a)


def split():
    members = [dict(plate(f"p{i}", x=3+i, y=3), kind="window") for i in range(3)]
    unit = dict(id="w", kind="window", vertices=sum([m["vertices"] for m in members], []),
                faces=[[4*i+j for j in range(4)] for i in range(3)], materials=["finish"]*3)
    return unit, members


def test_split_after_alignment_keeps_every_member(lab, tmp_path):
    pin, run = lab
    unit, members = split()
    req = request(pin, plates()+[unit], move(plates()+members), alignment="auto", assemblies=True)
    target = tmp_path / "previews/joined.html"
    data = run(req, 1, output=target)
    assert data["matching"]["paired"] == 5
    row = data["components"][-1]
    assert row["id"] == "w" and not row["flags"]
    evidence = row["correspondence"]
    assert evidence["assembly_method"] == "same-faces"
    assert evidence["candidate_ids"] == ["new-4", "new-5", "new-6"]
    assert "new-4 + new-5 + new-6" in target.read_text()
    assert run(dict(req, assemblies=False), 1)["matching"]["paired"] == 4


@pytest.mark.parametrize("issue", ["lost", "extra", "flipped", "labels", "kind", "unknown", "duplicate"])
def test_no_silent_assembly_change(lab, issue):
    pin, run = lab
    unit, members = split()
    if issue == "lost":
        members.pop(1)
    if issue == "extra":
        members.append(dict(plate("extra", 4, 3, width=.01), kind="window"))
    if issue == "flipped":
        members[1]["faces"][0].reverse()
    if issue == "labels":
        members[1]["materials"] = ["other"]
    if issue == "kind":
        for member in members:
            member["kind"] = "door"
    if issue == "unknown":
        members[1]["kind"] = "door"
    if issue == "duplicate":
        members[1]["vertices"] = members[0]["vertices"]
    data = run(request(pin, [unit], members, assemblies=True), 1)
    assert any(r["flags"] for r in data["components"])
    assert not any(r.get("match", {}).get("status") == "exact" for r in data["components"])


def test_split_aperture_is_only_an_envelope(lab):
    pin, run = lab
    wall = dict(id="wall", origin_m=[0, 3, 0], outward=[0, -1], size_m=[8, .25, 2],
                openings=[dict(kind="window", id="w", rect_m=[3, 0, 6, 1])])
    ref = dict(schema="agr-building/1", units="m", parameters={}, measurements=[wall])
    _, members = split()
    req = request(pin, [], members, assemblies=True)
    req["reference"] = dict(file=pin("a.json", ref))
    row = run(req, 1)["components"][-1]
    assert row["scope"] == "opening-envelope" and "assembly_review" in row["flags"]
    assert row["match"]["status"] == "unverified"


def test_crowded_assembly_falls_back(lab):
    pin, run = lab
    unit, _ = split()
    many = [plate(str(i), 3., 3.) for i in range(300)]
    data = run(request(pin, [unit], many, assemblies=True), 1)
    assert data["assembly_search"] == "crowded" and not data["assemblies"]
    assert len(data["components"]) == 301


def test_cache_preserves_raw_shifts_and_does_not_hide_material_change(monkeypatch):
    a = {str(i): part(plate(str(i), i*3)) for i in range(32)}
    b = {k: part(plate(k, int(k)*3 + (.125 if k=="30" else 1/512))) for k in a}
    b["0"].materials = ["other"]
    original = twin_review._project
    calls = []

    def count(p, axes):
        calls.append(axes)
        return original(p, axes)

    monkeypatch.setattr(twin_review, "_project", count)
    data, _ = twin_review.compare(a, b, a, 10, matching="spatial")
    assert len(calls) == 12  # two different shifts, three views per side
    rendered, _ = twin_review.compare(a, b, a, 10, matching="spatial", render=True)
    assert data == rendered
    assert {r["id"] for r in data["components"] if r["flags"]} == {"0", "30"}
    assert "material_labels" in data["components"][0]["flags"]


@pytest.mark.parametrize("fault", ["none", "flip", "bent", "material", "concave", "seam", "inverted"])
def test_only_one_equivalent_convex_diagonal_is_accepted(lab, fault):
    pin, run = lab
    origin = dict(plate("r"), faces=[[0, 1, 2], [2, 3, 0]], materials=["A", "A"])
    if fault == "bent":
        origin["vertices"][1][1] += .003
    elif fault == "concave":
        origin["vertices"][2] = [.25, 0, .25]
    members = []
    triangles = ([1, 2, 3], [3, 0, 1])
    if fault == "inverted":
        origin.update(vertices=[[0, 0, 0], [1, 0, 0], [2, 0, .000005], [1, 0, 1]],
                      faces=[[0, 1, 3], [1, 2, 3]])
        triangles = ([0, 1, 2], [0, 2, 3])
    for i, face in enumerate(triangles):
        points = [list(origin["vertices"][j]) for j in face]
        if fault == "seam":
            for point in points:
                point[1] += .000009 if i else -.000009
        if fault == "inverted" and i == 0:
            points[1][2] = .000008
        members.append(dict(id=str(i), kind="panel", vertices=points, faces=[[0, 1, 2]], materials=["A"]))
    if fault == "flip":
        members[0]["faces"][0].reverse()
    if fault == "material":
        members[1]["materials"] = ["B"]
    result = run(request(pin, [origin], members, assemblies=True), 0 if fault == "none" else 1)
    group, = result["assemblies"].values()
    assert group["method"] == ("planar-diagonal" if fault == "none" else "unverified-faces")


def test_projection_repair_keeps_strict_unregistered_contract():
    quad = dict(plate("q"), vertices=[[0, 0, 0], [1, 1e-8, 0], [1, 0, 1], [0, 2e-8, 1]])
    p = part(quad)
    with pytest.raises(ValueError, match="invalid projection"):
        twin_review._project(p, (0, 1))
    splits = []
    projected = twin_review._project(p, (0, 1), splits=splits)
    assert projected.is_valid and splits == [0] and projected.area > 0


def test_automatic_alignment_rotates_opening_basis():
    rows = {r["id"]: part(r) for r in plates()}
    rotated = {r["id"]: part(r) for r in move(plates(), angle=90, shift=(9, 8, 1))}
    panel = dict(id="side", origin_m=[0, 0, 0], outward=[0, -1], size_m=[3, .25, 2],
                 openings=[dict(kind="window", id="w", rect_m=[1, 0, 2, 1])])
    rows["window"] = dict(twin_review.panels([panel]))["side/w"]
    panel.update(outward=[1, 0], origin_m=[9, 8, 1])
    rotated["pane"] = dict(twin_review.panels([panel]))["side/w"]
    source_before = rotated["pane"].points.copy()
    data, _ = twin_review.compare(rows, rotated, rows, 10, matching="spatial", alignment="auto")
    assert data["matching"]["paired"] == 5 and not any(r["flags"] for r in data["components"])
    np.testing.assert_array_equal(source_before, rotated["pane"].points)


def test_exact_two_mm_alternative_is_not_a_unique_landmark():
    def part(x, y, width):
        item = plate("p", x, y, width)
        return twin_review.mesh("panel", item["vertices"], item["faces"], item["materials"])

    ref = dict(a=part(0, 0, 1), b=part(5, 0, 2), c=part(0, 5, 3))
    with pytest.raises(ValueError, match="three or more unique"):
        twin_alignment.register(ref, dict(ref, d=part(0, 3, 1.002)))
