"""new-case: first pieces on a rotated wall and an isolated, hash-bound Gate 1 job."""
from collections import Counter
import json

import numpy as np
import pytest

from dt_ai.geometry import components
from dt_ai.intake import component_review
from dt_ai.parts import gate1
from test_measured_elevation import ROOT, build_band, rotated, sha, study, write


def inputs(report):
    standard = json.loads((ROOT / "library/windows/standard.json").read_bytes())
    spec = dict(side=report["openings"][0]["side"],
                layouts={r["window"]: dict(columns=2 if r["width_m"] < 2 else 3, rows=2, inset_m=.12)
                         for r in report["openings"]}, cornice=[.13, .09, .105, .32],
                attachments=[
                    *[dict(kind="basket", rect_m=[x, 1.05, x+.82, 1.82], depth_m=.48, material=6,
                           slats=8, thickness_m=.035) for x in (2.64, 5.24, 7.84)],
                    *[dict(kind="balcony_slab", rect_m=[x, .52, x+1.92, .68], depth_m=1.08, material=7)
                      for x in (.79, 3.39, 5.99)],
                    *[dict(kind="decor", rect_m=[x, .2, x+.18, 3.33], depth_m=.09, material=5)
                      for x in (.28, 11.54)]])
    return spec, standard


def test_repeated_types_and_placement_match_previous_study(rotated):
    spec, standard = inputs(rotated)
    plan = components.classify(rotated, spec, standard)
    assert len(plan["samples"]) == 7 and len(plan["targets"]) == 16
    assert sorted(Counter(x["type_id"] for x in plan["targets"]).values()) == [1, 1, 2, 3, 3, 3, 3]
    all_meshes = components._place(plan, representatives=False)
    for expected, actual in zip(study(rotated, 2, spec["cornice"])["meshes"], all_meshes[:8], strict=True):
        assert np.allclose(expected["vertices"], actual["vertices"], rtol=0, atol=1e-7)
        assert actual["material_ids"] == expected["material_ids"]
        assert actual["triangles"] == expected["triangles"]
    assert len(all_meshes) == 46
    assert len({m["target"] for m in components._place(plan, representatives=True)}) == 7
    assert len({m["target"] for m in all_meshes}) == 16
    old = dict(schema="agr-component-library/1", entries=plan["samples"])
    name = next(iter(spec["layouts"]))
    spec["layouts"][name] = components.layout_from_type(old, plan["targets"][0]["type_id"])
    assert len(components.classify(rotated, spec, standard, old)["reused"]) == 7
    spec["layouts"][name]["rows"] = 1
    changed = components.classify(rotated, spec, standard, old)
    assert len(changed["reused"]) == 7 and len(changed["samples"]) == 8


@pytest.mark.parametrize("fault", ["clash", "mouth", "overhang", "thick", "slats", "bad_material", "library"])
def test_invalid_or_colliding_parts(rotated, fault):
    spec, standard = inputs(rotated)
    basket = spec["attachments"][0]
    if fault == "library":
        base = components.classify(rotated, spec, standard)
        next(iter(base["samples"].values()))["parts"][0]["verts"][0][0] += 1
        with pytest.raises(ValueError, match="damaged"):
            components.classify(rotated, spec, standard, dict(schema="agr-component-library/1", entries=base["samples"]))
        return
    basket.update({"clash": dict(rect_m=[5.24, 1.05, 6, 1.82]), "mouth": dict(rect_m=[1, 1, 2, 2]),
                   "overhang": dict(rect_m=[-1, 1, .2, 1.5]), "thick": dict(thickness_m=.25),
                   "slats": dict(slats=False), "bad_material": dict(material=36)}[fault])
    with pytest.raises(ValueError):
        components.classify(rotated, spec, standard)


@pytest.mark.parametrize("fault", ["none", "skip", "extra", "reject", "defer", "revise", "local", "job",
                                   "stage", "version", "actor", "ref"])
def test_refuse_partial_stale_or_unverified_decisions(fault):
    choices = dict(a="accept", b="accept")
    d = dict(job="a", stage="components", version_sha256="123", actor="test", reply_ref="fixture",
             status="project", choices=choices)
    if fault in ("reject", "defer", "revise"):
        choices["b"] = fault
    else:
        d.update({"none": {}, "skip": dict(choices=dict(a="accept")), "extra": dict(choices=dict(choices, c="accept")),
                  "local": dict(status="local"), "job": dict(job="b"), "stage": dict(stage="body"),
                  "version": dict(version_sha256="other"), "actor": dict(actor=""), "ref": dict(reply_ref=" ")}[fault])
    with pytest.raises(ValueError, match="approval"):
        component_review._authorize(lambda *_: None if fault == "none" else d, "a", "components", "123", ["a", "b"])


def test_native_two_decisions_and_library_roundtrip(tmp_path, monkeypatch):
    build_band(tmp_path)
    monkeypatch.setenv("AGR_JOB", "integration")
    monkeypatch.setattr(gate1, "ROOT", tmp_path / "wt")
    measured = tmp_path / "plan/measurements.json"
    spec, _ = inputs(json.loads(measured.read_bytes()))
    config = write(tmp_path / "spec.json", spec)
    review = tmp_path / "review"
    replies = {}

    def lookup(job, stage, key):
        return replies.get((job, stage, key))

    def accept(stage, key, ids):
        replies["integration", stage, key] = dict(job="integration", stage=stage, version_sha256=key,
                status="project", actor="test", reply_ref="fixture/" + stage, choices=dict.fromkeys(ids, "accept"))

    pending, out = tmp_path / "pending", tmp_path / "copy2"

    def run(dst, **kwargs):
        return component_review.run(review, config, dst, lookup=lookup, **kwargs)

    with pytest.raises(ValueError, match="body:"):
        run(pending)
    assert not pending.exists()
    accept("body", sha(review / "receipt.json"), ["body"])
    receipt = run(pending)
    assert receipt["status"] == "awaiting_decision" and not (pending / "placements.json").exists()
    ids = json.loads((pending / "request.json").read_bytes())["plan"]["samples"]
    assert len(ids) == 7
    with pytest.raises(ValueError, match="components:"):
        run(out, proposal=pending)
    accept("components", receipt["version_sha256"], ids)
    for path in (measured, tmp_path / "body/body.blend", pending / "samples.png",
                 pending / "request.json", pending / "representatives.json", config):
        data = path.read_bytes()
        path.write_bytes((data + b" ") if path in (config, measured) else b"{}")
        with pytest.raises(ValueError):
            run(out, proposal=pending)
        path.write_bytes(data)
        assert not out.exists()

    calls = 0

    def revoke(job, stage, key):
        nonlocal calls
        if stage == "components":
            calls += 1
            if calls > 1:
                return None
        return lookup(job, stage, key)

    with pytest.raises(ValueError, match="approval"):
        component_review.run(review, config, out, lookup=revoke, proposal=pending)
    assert not out.exists()
    assert run(out, proposal=pending)["status"] == "review_copy"
    check = json.loads((out / "readback.json").read_bytes())
    assert check["body_unchanged"] and check["meshes"] == 46
    assert check["max_coordinate_error_m"] < .001 and check["version_sha256"] == receipt["version_sha256"]
    assert (out / "components.blend").is_file()
    with pytest.raises(ValueError, match="new unaliased"):
        run(out, proposal=pending)
    library = out / "library.json"
    old = sha(library)
    reuse = run(tmp_path / "reuse", previous=library)
    assert reuse["reused"] == 7 and reuse["version_sha256"] != receipt["version_sha256"]
    with pytest.raises(ValueError, match="components:"):
        run(tmp_path / "unapproved", proposal=tmp_path / "reuse", previous=library)
    assert old == sha(library)

    # Native survey must produce its own version. Prior acceptance cannot authorize it.
    model = out / "components.blend"
    native_out = tmp_path / "survey"
    args = dict(lookup=lookup, previous=library)
    result = component_review.run(review, model, native_out, **args)
    assert result["reused"] == 7 and result["occurrences"] == 16
    assert result["version_sha256"] not in (receipt["version_sha256"], reuse["version_sha256"])
    request = json.loads((native_out / "request.json").read_bytes())
    assert set(request["recognition"]["matches"]) == set(ids)
    assert request["spec_sha256"] == sha(model)
    expansion = tmp_path / "native-copy"
    with pytest.raises(ValueError, match="components:"):
        component_review.run(review, model, expansion, proposal=native_out, **args)
    assert not expansion.exists()
    accept("components", result["version_sha256"], ids)
    component_review.run(review, model, expansion, proposal=native_out, **args)
    report = json.loads((expansion / "readback.json").read_bytes())
    assert report["meshes"] == 46 and report["body_unchanged"]
    assert report["version_sha256"] == result["version_sha256"]
    assert old == sha(library) and request["spec_sha256"] == sha(model)
