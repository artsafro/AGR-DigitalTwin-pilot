"""Regression tests for source-bound OKS floor review evidence (#2285)."""
import math

import pytest


def piece(name, u0, u1, z0, z1, d0=0, d1=.2):
    return {"name": name, "hull": [[u0, d0], [u1, d0], [u1, d1], [u0, d1]], "z": [z0, z1]}


def test_evidence_distinguishes_gap_and_spandrels_without_accepting_them():
    from dt_ai.parts.floor_evidence import facade_role_evidence

    left = piece("window A", 0, 2, 1, 3)
    right = piece("window B", 4, 6, 1, 3)
    wall = piece("source wall", 0, 6, 0, 4, -.35, -.2)
    candidates = [piece("not named mullion", 2.1, 2.15, 1, 3, .1, .15),
                  piece("same name pattern 1", 0, 6, 0, 1),
                  piece("same name pattern 2", 0, 6, 3, 4)]
    result = facade_role_evidence(wall, [left, right], candidates, origin=(0, 0), tangent=(1, 0))
    assert result["window_names"] == ["window A", "window B"]
    assert result["gap_u_m"] == [2, 4]
    assert result["wall"]["projected_depth_m"] == pytest.approx(.15)
    lower, upper = result["candidates"][1:]
    post = result["candidates"][0]
    assert post["between_blocks"] and post["projected_depth_m"] == pytest.approx(.05)
    assert post["outward_offset_from_wall_m"] == pytest.approx(.35)
    assert post["projected_block_relations"] == {}
    assert lower["projected_block_relations"] == {"window A": "below", "window B": "below"}
    assert upper["projected_block_relations"] == {"window A": "above", "window B": "above"}
    assert all(r["proposed_role"] == "DISPUTED" and r["reason_ru"] for r in (post, lower, upper))
    assert all(r["face_coplanarity"] is None and r["opening_relation"] is None for r in (post, lower, upper))


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_role_evidence_rejects_mixed_nonfinite_floor_rows(bad):
    from dt_ai.parts.floor_evidence import facade_role_evidence

    with pytest.raises(ValueError, match="stale row"):
        facade_role_evidence(piece("wall", 0, 6, 0, 4),
                             [piece("left", 0, 2, 1, 3), piece("right", 4, 6, 1, 3)],
                             [piece("good", 2.1, 3, 1, 3), piece("stale row", bad, 4, 1, 3)],
                             origin=(0, 0), tangent=(1, 0))


def test_role_evidence_does_not_call_exact_jamb_threshold_between_blocks():
    from dt_ai.parts.floor_evidence import facade_role_evidence

    result = facade_role_evidence(piece("wall", 0, 6, 0, 4),
                                  [piece("left", 0, 2, 1, 3), piece("right", 4, 6, 1, 3)],
                                  [piece("touches jamb", 2, 3, 1, 3)], origin=(0, 0), tangent=(1, 0))
    assert result["candidates"][0]["between_blocks"] is False
    assert result["candidates"][0]["proposed_role"] == "DISPUTED"


@pytest.mark.parametrize("n", [2, 7, 135, 231])
def test_overview_and_crop_keep_exact_source_membership(n):
    from dt_ai.parts.floor_evidence import floor_view_evidence

    walls = [piece(f"wall {i}", i, i + .5, 0, 4) for i in range(n)]
    window = piece("window", 0, .5, 1, 3)
    rows = {r["name"]: r for r in [*walls, window]}
    result = floor_view_evidence(rows, wall_names=[r["name"] for r in walls],
                                 crop=(0, -.5, 1.75, .5), shown_names=["wall 0", "window"])
    assert set(result["overview"]["wall_names"]) == {r["name"] for r in walls}
    assert result["overview"]["locator_xy_m"] == [0, -.5, 1.75, .5]
    assert result["closeup"]["source_names"] == ["wall 0", "wall 1", "window"]
    assert result["closeup"]["shown_names"] == ["wall 0", "window"]
    assert result["closeup"]["hidden_names"] == ["wall 1"]
    assert result["closeup"]["counts"] == {"source": 3, "shown": 2, "hidden": 1}


def test_crop_rejects_unknown_and_outside_names():
    from dt_ai.parts.floor_evidence import floor_view_evidence

    rows = {r["name"]: r for r in [piece("in", 0, .5, 0, 4), piece("out", 1, 1.5, 0, 4)]}
    for bad in ["unknown", "out"]:
        with pytest.raises(ValueError, match=bad):
            floor_view_evidence(rows, wall_names=["in", "out"], crop=(-1, -1, 1, 1), shown_names=["in", bad])


def test_plan_fallback_draws_locator_and_ghosted_source_walls():
    from dt_ai.intake.scene_prepare import _plan_image

    census = {"layers": [{"id": "wall", "color": [20, 30, 40]}], "objects": [
        {"layer": "wall", "bbox": [0, 0, 0, 1, 1, 3], "hull": [[0, 0], [1, 0], [1, 1]]},
        {"layer": "wall", "bbox": [9, 0, 0, 10, 1, 3], "hull": [[9, 0], [10, 0], [10, 1], [9, 1]]},
    ]}
    image = _plan_image(census, (120, 120), box=[0, -2, 10, 8], locator=[2, 2, 4, 4], ghost=True)
    assert image.getpixel((30, 70)) == (230, 0, 0)  # crop corner on the overview
    assert image.getpixel((105, 90)) == (200, 200, 200)  # the second wall, outside the crop
    assert image.getpixel((10, 80)) == (255, 255, 255)  # no bounding box drawn over the triangular wall


def test_source_comparison_clips_to_the_same_world_crop_not_the_canvas():
    from dt_ai.intake.scene_prepare import _plan_image

    census = {"layers": [{"id": "wall", "color": [20, 30, 40]}], "objects": [
        {"layer": "wall", "bbox": [0, -10, 0, 10, 10, 3], "hull": [[0, -10], [10, -10], [10, 10], [0, 10]]},
    ]}
    image = _plan_image(census, (120, 120), box=[0, 0, 10, 2], clip=True)
    assert image.getpixel((60, 100)) == (20, 30, 40)
    assert image.getpixel((60, 70)) == (255, 255, 255)
    assert image.getpixel((60, 115)) == (255, 255, 255)


def test_proposal_preserves_operator_roles_and_exact_unresolved_names():
    from dt_ai.parts.floor_evidence import compose_role_proposal

    rows = {r["name"]: r for r in [piece("source wall", 0, 6, 0, 4), piece("frame", 0, 2, 1, 3),
                                   piece("thin source slat", 2, 2.05, 1, 3, .1, .15),
                                   piece("ambiguous", 0, 6, 3, 4)]}
    rows["frame"]["revit_category"] = "OST_Windows"
    groups = {"outer_wall": ["source wall"], "window": ["frame"], "separate_inset": ["thin source slat"],
              "DISPUTED": ["ambiguous"]}
    out = compose_role_proposal(rows, groups)
    assert out["status"] == "proposed"
    assert {group["role"]: group["object_names"] for group in out["groups"]} == groups
    window = next(group for group in out["groups"] if group["role"] == "window")
    assert window["objects"][0]["revit_category"] == "OST_Windows"
    assert window["objects"][0]["plan_min_span_m"] == pytest.approx(.2)
    assert all(group["reason_ru"] for group in out["groups"])
    with pytest.raises(ValueError, match="ambiguous"):
        compose_role_proposal(rows, {role: names for role, names in groups.items() if role != "DISPUTED"})
    with pytest.raises(ValueError, match="frame"):
        compose_role_proposal(rows, {**groups, "DISPUTED": ["ambiguous", "frame"]})


def test_floor_panel_factory_returns_identically_sized_views_and_hidden_ledger():
    from dt_ai.parts.floor_evidence import floor_plan_panels

    rows = {r["name"]: r for r in [piece("left", 0, 1, 0, 4), piece("right", 2, 3, 0, 4)]}
    facts, images = floor_plan_panels(rows, wall_names=list(rows), crop=(-1, -1, 4, 1),
                                     shown_names=["left"], size=(120, 100))
    assert facts["closeup"]["hidden_names"] == ["right"]
    assert set(images) == {"overview", "shown", "source"}
    assert {img.size for img in images.values()} == {(120, 100)}
    assert images["shown"].getpixel((78, 68)) == (255, 255, 255)
    assert images["source"].getpixel((78, 68)) != (255, 255, 255)
