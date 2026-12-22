"""Pattern: new-case. Compare renamed parts without assuming labels or accepting arbitrary ties."""
import os
from pathlib import Path
import random
import shutil

import pytest

from dt_ai.core.io import file_sha256
from dt_ai.geometry import spatial_match
from dt_ai.geometry.twin_review import compare, mesh
from test_staged_study import lab, plate, scene  # noqa: F401


def request(pin, left, right):
    return dict(frame="site", tolerance_mm=10, matching="spatial",
                reference=scene(pin, "left.json", *left), candidate=scene(pin, "right.json", *right))


def test_names_are_not_seeds_even_if_reused(lab, tmp_path):
    pin, run = lab
    left = [plate("a"), plate("b", 2), plate("c", 4)]
    right = [plate("b", .01), plate("c", 2.15), plate("a", 8)]
    doc = request(pin, left, right)
    result = run(doc, 1)
    out = tmp_path / "previews/map.html"
    assert run(doc, 1, output=out) == result
    assert "a → b" in out.read_text()
    assert result["matching"]["paired"] == 2
    a, b, c, other = result["components"]
    assert a["correspondence"]["candidate_id"] == "b" and not a["flags"]
    assert b["correspondence"]["candidate_id"] == "c" and "bounds" in b["flags"]
    assert c["flags"] == ["missing"] and other["flags"] == ["extra"]
    assert other["correspondence"]["candidate_id"] == "a"
    assert len({r["id"] for r in result["components"]}) == 4
    assert run(request(pin, left[::-1], right[::-1]), 1)["components"] == result["components"]


def test_cli_and_mcp_preserve_id_mode(lab):
    pin, run = lab
    doc = request(pin, [plate("a")], [plate("z")])
    assert run(doc) == run(doc, mcp=True)
    old = dict(doc)
    old.pop("matching")
    implicit, explicit = run(old, 1), run(dict(doc, matching="id"), 1)
    path = "inputs/request.json"
    assert implicit["inputs"].pop(path) != explicit["inputs"].pop(path)
    assert implicit == explicit and "matching" not in implicit
    run(dict(doc, matching=True), 2)
    doc["candidate"]["ids"] = {"z": "a"}
    run(doc, 2)
    assert run(dict(doc, matching="id"))["status"] == "within_limits"


@pytest.mark.parametrize("offset", [0, .0019, .002])
def test_near_ties_are_not_broken_by_name(lab, offset):
    pin, run = lab
    data = run(request(pin, [plate("a")], [plate("a", -.1), plate("x", .1 + offset)]), 1)
    assert not data["matching"]["paired"]
    assert data["components"][0]["flags"] == ["ambiguous"]
    assert len(data["components"]) == 3
    assert not any("missing" in r["flags"] or "extra" in r["flags"] for r in data["components"])


def test_one_candidate_cannot_be_consumed_twice(lab):
    pin, run = lab
    doc = request(pin, [plate("A", 0), plate("B", .25)], [plate("A", .26)])
    data = run(doc, 1)
    assert data["components"][0]["flags"] == ["conflict"]
    assert data["components"][1]["correspondence"]["candidate_id"] == "A"
    assert data["matching"]["paired"] == 1


@pytest.mark.parametrize("offset,expected", [(.5, 1), (.5001, 0)])
def test_search_radius_is_not_a_pass_threshold(lab, offset, expected):
    pin, run = lab
    doc = request(pin, [plate("p", -1)], [plate("q", -1 + offset)])
    assert run(doc, 1)["matching"]["paired"] == expected


def test_unknown_fbx_like_type_does_not_silently_pass(lab):
    pin, run = lab
    ref = plate("p")
    candidate = dict(plate("q"), kind="unclassified", materials=["unassigned"])
    doc = request(pin, [ref], [candidate])
    one, = run(doc, 1)["components"]
    assert "unknown_kind" in one["flags"] and "material_labels" in one["flags"]
    candidate["kind"] = "door"
    assert not run(request(pin, [ref], [candidate]), 1)["matching"]["paired"]


def test_ambiguous_orientation_and_envelope(lab):
    pin, run = lab
    panel = dict(id="south", origin_m=[0, 0, 0], outward=[0, -1], size_m=[3, .3, 2],
                 openings=[dict(kind="window", id="w", rect_m=[1, .5, 2, 1.5])])
    doc = dict(schema="agr-building/1", parameters={}, units="m", measurements=[panel])
    w = dict(plate("pane", x=1, y=.05), kind="window")
    for point in w["vertices"]:
        point[2] += .5
    req = dict(frame="site", matching="spatial", tolerance_mm=10,
               reference=dict(file=pin("building.json", doc)), candidate=scene(pin, "candidate.json", w))
    wall, window = run(req, 1)["components"]
    assert wall["flags"] == ["missing"]
    assert window["scope"] == "opening-envelope" and not window["flags"]
    assert window["correspondence"]["candidate_id"] == "pane"


def test_invalid_projected_quad_with_and_without_render(lab, tmp_path):
    pin, run = lab
    row = dict(plate("p"), vertices=[[0, 0, 0], [1, 1e-8, 0], [1, 0, 1], [0, 2e-8, 1]])
    doc = request(pin, [row], [row])
    out = tmp_path / "previews/invalid.html"
    assert run(doc, 2) == run(doc, 2, output=out)
    assert not out.exists()


def _part(x, width=1.):
    item = plate("item", x, width=width)
    return mesh("panel", item["vertices"], item["faces"], item["materials"])


def test_sparse_search_and_collision_budget():
    order = list(range(1000))
    random.Random(80).shuffle(order)
    ref = {str(i): _part(i * 2) for i in order}
    target = {"r" + k: v for k, v in reversed(ref.items())}
    pairs, stats = spatial_match.pair(ref, target)
    assert stats["examined"] == stats["paired"] == len(order)
    assert all("r" + key == value for key, value, _ in pairs)
    stack = {key: target["r0"] for key in target}
    rows, stats = spatial_match.pair({"a": _part(0)}, stack)
    assert stats["examined"] == stats["paired"] == 0
    assert len(rows) == len(stack) + 1 and all(e["status"] == "crowded" for _, _, e in rows)


def test_spatial_search_protects_overlap_with_crowded_zone():
    ref = {"a": _part(-.25), "b": _part(.25)}
    target = {str(i): _part(.8) for i in range(300)}
    target["shared"] = _part(-.2)
    rows, stats = spatial_match.pair(ref, target)
    assert not stats["paired"] and rows[0][2]["status"] == "conflict"
    assert rows[1][2]["status"] == "crowded"


def test_local_recipe_search_preserves_ambiguity_and_excludes_distant():
    data = {"a": _part(0)}
    library = {"n": _part(0, .995), "p": _part(0, 1.005), "far": _part(0, 1.1)}
    result, _ = compare(data, data, library, 10, matching="spatial")
    hit = result["components"][0]["match"]
    assert hit["status"] == "ambiguous" and len(hit["candidates"]) == 2
    assert not result["components"][0]["flags"]


def test_unrounded_world_shift_kept_on_cache_hit():
    ref = {"a": _part(0), "b": _part(2)}
    target = {"x": _part(.00001), "y": _part(2.00001)}
    result, _ = compare(ref, target, ref, 0, matching="spatial")
    assert all("bounds" in row["flags"] and row["bounds_error_mm"] == pytest.approx(.01)
               for row in result["components"])


@pytest.mark.parametrize("sample", ["01_Walls", "18_WallJoins"])
def test_public_auto_selection(lab, tmp_path, sample):
    if not os.getenv("AGR_RVT_PLANS"):
        pytest.skip("optional public Revit plans")
    _, run = lab
    doc = dict(frame="local", matching="spatial", tolerance_mm=10)
    (tmp_path / "inputs").mkdir()
    for name, ext in [("reference", "rvt"), ("candidate", "ifc")]:
        src = Path(os.environ["AGR_RVT_PLANS"]) / (sample + "." + ext)
        dest = tmp_path / "inputs" / src.name
        shutil.copyfile(src, dest)
        doc[name] = dict(file=dict(path="inputs/" + src.name, sha256=file_sha256(dest)), selection="auto")
    if sample == "18_WallJoins":
        assert "no closed-plan exterior" in run(doc, 2)["reason"]
    else:
        result = run(doc)
        assert result["matching"]["paired"] == 4
        assert all(s["proposal"]["method"] == "closed plan exterior" for s in result["sources"].values())


@pytest.mark.parametrize("workload", ["pair", "repeated", "unique", "noise", "crowded"])
def test_bench_checks_the_expected_correspondences(workload):
    from tools.qa.twin_bench import measure

    n = 300 if workload == "crowded" else 5
    report = measure(workload, n)
    assert report["paired"] == (0 if workload == "crowded" else n)
    assert report["n"] == n and report["cpu_s"] >= 0


@pytest.mark.parametrize("start,end,paired", [(.16, .66, 1), (.16, .66000001, 0), (-.5000000000000001, 0, 1)])
def test_inclusive_search_radius_with_roundoff(start, end, paired):
    _, stats = spatial_match.pair({"a": _part(start)}, {"b": _part(end)})
    assert stats["paired"] == paired


def test_reject_coincident_corners_with_distinct_indices():
    with pytest.raises(ValueError, match="degenerate"):
        mesh("panel", [[0,0,0], [1,0,0], [1,0,1], [1,0,1]], [[0,1,2,3]], ["finish"])


def test_radius_at_index_cell_boundary():
    _, stats = spatial_match.pair({"a": _part(.35, .3)}, {"b": _part(.85, .3)})
    assert stats["paired"] == 1
