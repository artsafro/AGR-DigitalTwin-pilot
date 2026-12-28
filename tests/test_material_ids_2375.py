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


# --- Public entry points: `agr material-ids` and MCP `agr_oks_material_ids` (one core) ---

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def entry(scope, paths, tmp_path, /, review=None, **receipt_overrides):
    """Write a request (paths relative to it) and, unless review is False, an accepted ID receipt."""
    req = tmp_path / "material-ids-request.json"
    put(req, dict(scope=scope, **{k: os.path.relpath(p, tmp_path) for k, p in paths.items()}))
    args = {"request": str(req)}
    if review is not False:
        record = witnessed(scope, paths, **receipt_overrides).model_dump(by_alias=True)
        receipt = tmp_path / "accepted-ids-receipt.json"
        put(receipt, record)
        args["receipt"] = str(receipt)
    return args


def run_cli(args, capsys):
    from dt_ai.cli.agr import main

    argv = ["material-ids", args["request"]] + (["--receipt", args["receipt"]] if "receipt" in args else [])
    rc = main(argv)
    out = capsys.readouterr().out
    assert len(out.strip().splitlines()) == 1, out  # exactly one JSON document
    return rc, json.loads(out)


def run_mcp(args, tmp_path, monkeypatch):
    import anyio
    from mcp.shared.memory import create_connected_server_and_client_session as connect

    from agr_mcp.server import build_server

    for key in ("LOCK_DIR", "DATA_DIR", "AUDIT"):
        monkeypatch.setenv(f"AGR_MCP_{key}", str(tmp_path.parent / f"mcp-{key}"))
    monkeypatch.setenv("AGR_JOURNAL_DIR", str(tmp_path.parent / "mcp-journal"))
    monkeypatch.setenv("AGR_MCP_INLINE_MAX", "100000")

    async def call():
        async with connect(build_server()) as client:
            listed = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert listed["agr_oks_material_ids"].annotations.readOnlyHint is True
            return await client.call_tool("agr_oks_material_ids", args)

    result = anyio.run(call)
    assert not result.isError, result.content
    envelope = result.structuredContent
    assert envelope["status"] == envelope["result"]["status"]
    return envelope["result"]


def test_cli_and_mcp_share_one_passing_core(bundle, tmp_path, capsys, monkeypatch):
    scope, paths, _, _ = bundle
    args = entry(scope, paths, tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    rc, cli = run_cli(args, capsys)
    assert rc == 0 and cli["status"] == "pass", cli
    assert cli["approval_ref"] == "https://example.invalid/isolated-fixture"
    assert cli["material_table"][0]["library_id"] == 71
    assert run_mcp(args, tmp_path, monkeypatch) == cli
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before  # nothing written, nothing deleted


@pytest.mark.parametrize("case", [
    "no_receipt", "local", "pending", "partial", "rejected", "other_version", "stale_sheet",
    "missing_inventory", "unresolved_face", "receipt_aliases_table", "receipt_is_request", "receipt_missing",
    "receipt_truncated", "receipt_extra_field", "receipt_nan",
])
def test_entry_points_fail_closed(bundle, tmp_path, capsys, monkeypatch, case):
    scope, paths, native, table = bundle
    overrides = {"local": {"status": "local"}, "pending": {"status": "pending", "decision": "pending"},
                 "partial": {"coverage": "partial"}, "rejected": {"decision": "reject"},
                 "other_version": {"scope": dict(scope, version="v003")}}.get(case, {})
    if case == "unresolved_face":
        native["faces"][1]["working_id"] = 0
        table["faces"][1].update(disposition="unresolved", working_id=None, library_id=None,
                                 reason="finish not in drawing", source=None)
        put(paths["inventory"], native)
        put(paths["table"], table)
    args = entry(scope, paths, tmp_path, review=False if case == "no_receipt" else None, **overrides)
    if case == "stale_sheet":
        Image.new("RGB", (5, 4)).save(paths["sheet"])
    elif case == "missing_inventory":
        paths["inventory"].unlink()
    elif case == "receipt_aliases_table":
        args["receipt"] = str(paths["table"])
    elif case == "receipt_is_request":
        args["receipt"] = args["request"]
    elif case == "receipt_missing":
        args["receipt"] = str(tmp_path / "absent.json")
    elif case == "receipt_truncated":
        Path(args["receipt"]).write_bytes(Path(args["receipt"]).read_bytes()[:40])
    elif case == "receipt_extra_field":
        data = json.loads(Path(args["receipt"]).read_bytes())
        put(Path(args["receipt"]), dict(data, fill_missing=True))
    elif case == "receipt_nan":
        path = Path(args["receipt"])
        path.write_text(path.read_text().replace('"whole"', "NaN"), encoding="utf-8")
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    rc, cli = run_cli(args, capsys)
    assert rc != 0 and cli["status"] == "fail" and cli["errors"], cli
    assert cli["material_table"] == [] and cli["approval_ref"] is None
    mcp = run_mcp(args, tmp_path, monkeypatch)
    assert mcp == cli
    if case == "unresolved_face":
        row = next(r for r in cli["faces"] if r["face_id"] == "shell:1")
        assert row["disposition"] == "unresolved" and row["working_id"] is None and row["library_id"] is None
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize("problem", ["unknown_field", "missing_scope", "not_json", "absent"])
def test_bad_request_is_one_json_error(bundle, tmp_path, capsys, monkeypatch, problem):
    scope, paths, _, _ = bundle
    args = entry(scope, paths, tmp_path)
    req = Path(args["request"])
    data = json.loads(req.read_bytes())
    if problem == "unknown_field":
        put(req, dict(data, default_library_id=71))
    elif problem == "missing_scope":
        data.pop("scope")
        put(req, data)
    elif problem == "not_json":
        req.write_bytes(b"{")
    else:
        req.unlink()
    rc, cli = run_cli(args, capsys)
    assert rc == 2 and cli["status"] == "fail" and cli["errors"] and cli["material_table"] == []
    assert run_mcp(args, tmp_path, monkeypatch) == cli


def test_fresh_process_cli(bundle, tmp_path):
    scope, paths, _, _ = bundle
    args = entry(scope, paths, tmp_path)
    cmd = [sys.executable, "-m", "dt_ai.cli.agr", "material-ids", args["request"], "--receipt", args["receipt"]]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["status"] == "pass"
    Path(args["receipt"]).write_text(json.dumps(dict(json.loads(Path(args["receipt"]).read_bytes()),
                                                     status="local")), encoding="utf-8")
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 1 and json.loads(proc.stdout)["status"] == "fail"


def test_receipt_state_grid_passes_only_project_accept_whole(bundle, tmp_path, capsys):
    """Generated probe: 3 statuses x 3 decisions x 2 coverages; exactly one combination passes."""
    import itertools

    scope, paths, _, _ = bundle
    outcomes = {}
    for status, decision, coverage in itertools.product(("project", "local", "pending"),
                                                        ("accept", "reject", "pending"), ("whole", "partial")):
        args = entry(scope, paths, tmp_path, status=status, decision=decision, coverage=coverage)
        rc, result = run_cli(args, capsys)
        assert (rc == 0) == (result["status"] == "pass")
        outcomes[status, decision, coverage] = result["status"]
    assert [key for key, value in outcomes.items() if value == "pass"] == [("project", "accept", "whole")]
    assert len(outcomes) == 18


def test_receipt_changed_during_review_fails(bundle, tmp_path, capsys, monkeypatch):
    from dt_ai.intake import material_ids

    scope, paths, _, _ = bundle
    args = entry(scope, paths, tmp_path)
    core = material_ids.review_material_ids

    def racing(request, *, resolve_review=None):
        result = core(request, resolve_review=resolve_review)
        Path(args["receipt"]).write_text(Path(args["receipt"]).read_text() + "\n", encoding="utf-8")
        return result

    monkeypatch.setattr(material_ids, "review_material_ids", racing)
    rc, result = run_cli(args, capsys)
    assert rc == 1 and result["status"] == "fail" and result["material_table"] == []
    assert any("receipt" in e and "changed" in e for e in result["errors"]), result


def test_snapshot_inputs_streams_selected_files_and_rejects_aliases(tmp_path):
    from dt_ai.core.io import snapshot_inputs

    scene, note = tmp_path / "big", tmp_path / "note"
    scene.write_bytes(b"abc")
    note.write_bytes(b"xyz")
    paths = {"large": scene, "note": note}
    sums, payloads, ids = snapshot_inputs(paths, load=True, stream_only={"large"})
    assert sums["large"] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert payloads == {"note": b"xyz"}
    assert snapshot_inputs(paths) == (sums, {}, ids)
    with pytest.raises(ValueError, match="aliases large"):
        snapshot_inputs({**paths, "duplicate": scene})
