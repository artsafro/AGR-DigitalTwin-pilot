"""new-case: isolated whole-scope working material ID review witnesses (#2375)."""
import copy
import hashlib
import json
import os

import pytest
from PIL import Image


ROLES = ("scene", "inventory", "table", "sheet", "library")


def put(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def bundle(tmp_path):
    scope = dict(job_id="isolated", run_id="run-2", object_id="fixture", selection="floor-A", version="v002")
    paths = dict(zip(ROLES, (tmp_path / name for name in (
        "floor.blend", "faces.json", "ids.json", "shown.png", "materials_v901.json"))))
    paths["scene"].write_bytes(b"isolated scene snapshot")
    Image.new("RGB", (4, 4)).save(paths["sheet"])
    scene_hash = hashlib.sha256(paths["scene"].read_bytes()).hexdigest()
    native = dict(schema="agr-material-id-inventory/1", scope=scope, scene_sha256=scene_hash, status="complete",
                  faces=[dict(face_id=f"shell:{i}", mesh="shell", index=i, role="main", working_id=21)
                         for i in (0, 1)])
    table = dict(schema="agr-material-id-table/1", scope=scope, scene_sha256=scene_hash,
                 faces=[dict(face_id=f"shell:{i}", disposition="matched", working_id=21, library_id=71,
                             source=f"fixture drawing, legend {i}") for i in (0, 1)])
    library = dict(schema=1, version="v901", materials=[dict(
        library_id=71, key="fixture_paint", name_ru="Fixture", **{"class": "paint"}, ral=None,
        rgb_srgb=[10, 20, 30], rgb_note="fixture", roughness=200, metallic=0, emissive=0,
        recipe={"kind": "solid"}, base_map=None, status="approved", source={"decision": "fixture"},
        maf_v005_id=None)])
    put(paths["inventory"], native)
    put(paths["table"], table)
    put(paths["library"], library)
    return scope, paths, native, table


def request(scope, paths):
    from dt_ai.intake.material_ids import MaterialIDsRequest

    return MaterialIDsRequest(scope=scope, **{key: str(path) for key, path in paths.items()})


def witnessed(scope, paths, /, **overrides):
    from dt_ai.intake.material_ids import ProjectReview

    record = dict(schema="agr-material-id-project-review/1", scope=scope, status="project",
                  decision="accept", coverage="whole", approval_ref="https://example.invalid/isolated-fixture",
                  hashes={key: hashlib.sha256(path.read_bytes()).hexdigest() for key, path in paths.items()})
    return ProjectReview.model_validate(record | overrides)


def check(scope, paths, review):
    from dt_ai.intake.material_ids import review_material_ids

    return review_material_ids(request(scope, paths), resolve_review=lambda _: review)


def test_exact_current_review(bundle, tmp_path):
    scope, paths, _, _ = bundle
    (tmp_path / "report.partial").write_bytes(b"foreign sentinel")
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    approval = witnessed(scope, paths)
    result = check(scope, paths, approval)
    assert result["status"] == "pass", result
    assert result["schema"] == "agr-material-ids-result/1"
    assert result["scope"] == scope
    assert result["hashes"] == approval.hashes.model_dump()
    assert result["material_table"] == [dict(library_id=71, delivery_id=1, mesh="shell", udim=1001,
                                              npm_region=None)]
    assert [(row["face_id"], row["working_id"], row["library_id"], row["source"], row["disposition"])
            for row in result["faces"]] == [(f"shell:{i}", 21, 71, f"fixture drawing, legend {i}", "matched")
                                             for i in (0, 1)]
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize("change,problem", [
    ("unresolved", "unresolved"), ("missing", "missing"), ("orphan", "unexpected"),
    ("duplicate", "duplicate"), ("relabel", "working ID"), ("locator_alias", "locator"),
    ("inventory_duplicate", "duplicate"), ("swapped", "unexpected"), ("no_mapping", "library ID"),
    ("conflicting_mapping", "conflicting"),
])
def test_face_accounting(bundle, change, problem):
    scope, paths, native, table = bundle
    face = table["faces"][1]
    if change == "unresolved":
        native["faces"][1]["working_id"] = 0
        face.update(disposition="unresolved", working_id=None, library_id=None, reason="unmatched source", source=None)
    elif change in ("missing", "swapped"):
        table["faces"].pop()
        if change == "swapped":
            table["faces"].append(dict(face, face_id="other:1"))
    elif change == "orphan":
        table["faces"].append(dict(face, face_id="other:1"))
    elif change == "duplicate":
        table["faces"].append(copy.deepcopy(face))
    elif change == "relabel":
        face["working_id"] = 72
    elif change == "locator_alias":
        native["faces"][1]["index"] = 0
    elif change == "inventory_duplicate":
        native["faces"].append(copy.deepcopy(native["faces"][1]))
    elif change == "no_mapping":
        face["library_id"] = None
    elif change == "conflicting_mapping":
        face["library_id"] = 72
    put(paths["inventory"], native)
    put(paths["table"], table)
    result = check(scope, paths, witnessed(scope, paths))
    assert result["status"] == "fail" and not result["material_table"]
    expected_face = "other:1" if change in ("orphan", "swapped") else "shell:1"
    assert any(expected_face in error and problem in error for error in result["errors"]), result
    assert "shell:0" in {row["face_id"] for row in result["faces"]}
    if change == "unresolved":
        assert next(row for row in result["faces"] if row["face_id"] == "shell:1")["working_id"] is None


@pytest.mark.parametrize("role", ROLES)
def test_stale_evidence(bundle, role):
    scope, paths, _, _ = bundle
    approval = witnessed(scope, paths)
    before = paths[role].read_bytes()
    paths[role].write_bytes(before + b"\n")
    assert check(scope, paths, approval)["status"] == "fail"
    paths[role].write_bytes(before)
    assert check(scope, paths, approval)["status"] == "pass"


@pytest.mark.parametrize("change", ["missing", "local", "partial", "rejected", "pending", "other_floor", "other_version"])
def test_untrusted_review(bundle, change):
    scope, paths, _, _ = bundle
    overrides = {
        "local": {"status": "local"}, "partial": {"coverage": "partial"},
        "rejected": {"decision": "reject"}, "pending": {"status": "pending"},
        "other_floor": {"scope": dict(scope, selection="floor-B")},
        "other_version": {"scope": dict(scope, version="v001")},
    }
    review = None if change == "missing" else witnessed(scope, paths, **overrides[change])
    result = check(scope, paths, review)
    assert result["status"] == "fail", result
    assert not result["material_table"]
    assert len(result["faces"]) == 2


@pytest.mark.parametrize("bad", ["empty", "not_run", "missing", "NaN", "Infinity", "duplicate_key", "unsupported"])
def test_invalid_evidence(bundle, bad):
    scope, paths, native, _ = bundle
    path = paths["inventory"]
    approval = witnessed(scope, paths)
    if bad == "missing":
        path.unlink()
    else:
        if bad == "empty":
            put(path, dict(native, faces=[]))
        elif bad == "unsupported":
            put(path, dict(native, schema="agr-material-id-inventory/2"))
        elif bad == "not_run":
            put(path, dict(native, status="not_run"))
        elif bad == "duplicate_key":
            path.write_text(path.read_text().replace('"complete"', '"not_run", "status": "complete"'), encoding="utf-8")
        else:
            path.write_text(path.read_text().replace('21', bad, 1), encoding="utf-8")
        approval = witnessed(scope, paths)
    result = check(scope, paths, approval)
    assert result["status"] == "fail" and not result["material_table"], result


@pytest.mark.parametrize("value,code", [(72, "id_not_in_library"), (1001, "udim_id_on_geometry")])
def test_table_findings(bundle, value, code):
    scope, paths, native, table = bundle
    if value == 1001:
        native["faces"][1]["working_id"] = table["faces"][1]["working_id"] = value
    else:
        native["faces"][1]["working_id"] = table["faces"][1]["working_id"] = 22
        table["faces"][1]["library_id"] = value
    put(paths["inventory"], native)
    put(paths["table"], table)
    result = check(scope, paths, witnessed(scope, paths))
    assert result["status"] == "fail" and not result["material_table"]
    assert any(f"shell:1" in e and str(value) in e and code in e for e in result["errors"]), result
    assert result["faces"][1]["disposition"] == "unresolved"


def test_input_changed_during_review(bundle):
    from dt_ai.intake.material_ids import review_material_ids

    scope, paths, _, _ = bundle
    approval = witnessed(scope, paths)

    def replace_scene(_):
        paths["scene"].write_bytes(b"changed by an external writer")
        return approval

    result = review_material_ids(request(scope, paths), resolve_review=replace_scene)
    assert result["status"] == "fail" and not result["material_table"]
    assert any("scene" in e and "changed" in e for e in result["errors"])
    assert paths["scene"].read_bytes() == b"changed by an external writer"


@pytest.mark.parametrize("hardlink", [False, True])
def test_aliased_inputs(bundle, hardlink):
    scope, paths, _, _ = bundle
    if hardlink:
        paths["sheet"].unlink()
        os.link(paths["scene"], paths["sheet"])
    else:
        paths["sheet"] = paths["scene"]
    before = {p: p.read_bytes() for p in paths.values()}
    result = check(scope, paths, witnessed(scope, paths))
    assert result["status"] == "fail" and any("alias" in e for e in result["errors"]), result
    assert {p: p.read_bytes() for p in paths.values()} == before


@pytest.mark.parametrize("record", [None, 4, "malformed_material"])
def test_library_malformed_row_fails_closed(bundle, record):
    scope, paths, _, _ = bundle
    path = paths["library"]
    library = json.loads(path.read_bytes())
    library["materials"].append(record)
    put(path, library)
    result = check(scope, paths, witnessed(scope, paths))
    assert result["status"] == "fail" and not result["material_table"]
    assert any("library" in error for error in result["errors"])


def test_unmapped_face_is_named_even_with_another_unresolved_face(bundle):
    scope, paths, native, table = bundle
    native["faces"][0]["working_id"] = 0
    table["faces"][0].update(disposition="unresolved", working_id=None, library_id=None, reason="truncated source")
    table["faces"][1]["library_id"] = 72
    put(paths["inventory"], native)
    put(paths["table"], table)
    result = check(scope, paths, witnessed(scope, paths))
    assert result["status"] == "fail" and not result["material_table"]
    assert any("shell:0" in e and "truncated" in e for e in result["errors"])
    assert any("shell:1" in e and "id_not_in_library" in e and "72" in e for e in result["errors"])
