"""new-case: generated OKS VPM contract projection and drift checks."""

from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/state/scenario_contracts.py"
SPEC = importlib.util.spec_from_file_location("scenario_contracts", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
contracts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(contracts)


@pytest.fixture
def repo(tmp_path):
    source = tmp_path / contracts.REGISTRY
    source.parent.mkdir(parents=True)
    stage = {"id": "scene-prepare", "title": "Step 0", "working": ["`$JOB/job.yaml`"],
             "context": {"$JOB/job.yaml": ["whole"]},
             "rules": ["docs/rule.md::Required"], "avoid": ["Old samples"],
             "steps": ["`uv run agr scene prepare SOURCE --out COPY`"], "outputs": ["copy.json"],
             "check": "Require a fresh, scoped result.", "gap": None}
    data = {"version": 1, "cells": [{"id": "oks-vpm", "fresh_fbx_prerequisite": "Confirm the product.",
                                    "stage_contracts": [stage]}]}
    source.write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "docs/rule.md").write_text("# Required\nSame bytes only.\n# Other\nNot selected.\n", encoding="utf-8")
    return tmp_path, source, data


def test_checked_in_projection():
    result = subprocess.run([sys.executable, str(SCRIPT), "--check"], cwd=ROOT,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr


def test_index_routes_every_stage():
    index = (ROOT / contracts.INDEX).read_text(encoding="utf-8")
    entries = re.findall(r"^\- \[([^\]]+)\]\(([^)]+)\)$", index, re.M)
    assert [Path(link).parent.name for _, link in entries] == [
        "scene-prepare", "sources-dwg", "inspect", "body", "mesh-quality", "window-samples",
        "floor-assembly", "material-ids", "texture-schedule", "vpm-uv", "udim", "ucx-oks",
        "master-qa", "delivery-export", "readback",
    ]
    for title, link in entries:
        stage = (ROOT / contracts.INDEX.parent / link).read_text(encoding="utf-8")
        assert f"# {title}\n" in stage
        assert stage.count("## Check (one verdict)\n") == 1
        for required in ["Working inputs", "Permanent rules", "Do not read", "Steps", "Output"]:
            assert f"## {required}" in stage
        assert "`fail: <reason>`" in stage and "stop" in stage
        assert re.search(r"`uv run agr |Shared command unavailable: `agr ", stage)


def test_index_distinguishes_source_inspection_from_parts_approval():
    index = (ROOT / contracts.INDEX).read_text(encoding="utf-8")
    assert re.search(r"Step 0[^\n]*Revit FBX[^\n]*before Gate 1[^\n]*/scene-prepare/CONTEXT\.md", index)
    assert re.search(r"Gate 1[^\n]*PartsList[^\n]*after the accepted split[^\n]*/inspect/CONTEXT\.md", index)
    assert "audit the requested gate, but report any earlier blocker" in index


@pytest.mark.parametrize("required", [
    "ask the user to confirm one delivery product (NPM or VPM)",
    "missing, ambiguous, conflicting or unsupported",
    "stop before selecting a scenario or tool",
    "Only an explicit VPM confirmation for this FBX admits OKS VPM Step 0",
    "A confirmed NPM request stays outside OKS VPM",
    "record the chosen product, user reply reference, run ID and exact FBX path and SHA-256",
    "A different FBX or run requires fresh confirmation",
])
def test_fresh_fbx_product_prerequisite(required):
    index = (ROOT / contracts.INDEX).read_text(encoding="utf-8")
    stage = (ROOT / contracts.TREE / "scene-prepare/CONTEXT.md").read_text(encoding="utf-8")
    assert required in index.split("- [Step 0", 1)[0]
    assert required in stage.split("## Steps", 1)[0]
    check = stage.split("## Check (one verdict)")[1]
    for condition in ("recorded user-confirmed VPM", "source digest", "exact in-scope inventory",
                      "fresh sheet/display bindings", "operator acceptance", "`fail: <reason>`"):
        assert condition in check


@pytest.mark.parametrize("mutation", ["edit", "missing", "orphan", "source-change", "prerequisite-change", "repeat"])
def test_drift(repo, mutation):
    root, source, data = repo
    assert contracts.project(root, check=False) == 1
    target = root / contracts.TREE / "scene-prepare/CONTEXT.md"
    if mutation == "repeat":
        first = target.stat().st_mtime_ns, target.read_bytes()
        contracts.project(root, check=False)
        assert (target.stat().st_mtime_ns, target.read_bytes()) == first
        return
    if mutation == "edit":
        target.write_bytes(target.read_bytes() + b"manual change\n")
    if mutation == "missing":
        target.unlink()
    if mutation == "orphan":
        target = target.parent.parent / "retired/CONTEXT.md"
        target.parent.mkdir()
        target.write_bytes(b"preserve me")
    if mutation == "source-change":
        data["cells"][0]["stage_contracts"][0]["check"] = "Require a new verdict."
        source.write_text(json.dumps(data), encoding="utf-8")
    if mutation == "prerequisite-change":
        updated = "Changed product prerequisite."
        data["cells"][0]["fresh_fbx_prerequisite"] = updated
        source.write_text(json.dumps(data), encoding="utf-8")
        index = root / contracts.INDEX
        with pytest.raises(ValueError, match=r"(?s)stale or missing.*(?:INDEX\.md.*CONTEXT\.md|CONTEXT\.md.*INDEX\.md)"):
            contracts.project(root, check=True)
        contracts.project(root, check=False)
        for output in (index, target):
            assert output.read_text(encoding="utf-8").count(updated) == 1
        return
    witness = target.read_bytes() if target.is_file() else None
    with pytest.raises(ValueError, match="stale or missing|unexpected contracts"):
        contracts.project(root, check=True)
    assert (target.read_bytes() if target.is_file() else None) == witness
    if mutation == "orphan":
        with pytest.raises(ValueError, match="not deleted"):
            contracts.project(root, check=False)
        assert target.read_bytes() == witness
    else:
        contracts.project(root, check=False)
        assert contracts.project(root, check=True) == 1


@pytest.mark.parametrize("mutation, message", [
    ("empty", "empty"), ("partial", "invalid stage fields"), ("unknown", "invalid stage fields"),
    ("stage-duplicate", "duplicate stage"), ("key-duplicate", "duplicate registry key"),
    ("NaN", "nonfinite"), ("Infinity", "nonfinite"), ("traversal", "invalid stage id"),
    ("duplicate-rule", "duplicated rules"), ("unknown-section", "ambiguous rule heading"),
    ("no-command", "no command or tracked command gap"), ("unknown-version", "unsupported"),
    ("no-prerequisite", "fresh_fbx_prerequisite"), ("blank-prerequisite", "fresh_fbx_prerequisite"),
    ("duplicate-prerequisite", "duplicate registry key"), ("no-step-zero", "scene-prepare"),
])
def test_invalid_registry(repo, mutation, message):
    root, source, data = repo
    stages = data["cells"][0]["stage_contracts"]
    stage = stages[0]
    if mutation == "empty":
        stages.clear()
    if mutation == "partial":
        stage.pop("check")
    if mutation == "unknown":
        stage["checks"] = ["pass"]
    if mutation == "stage-duplicate":
        stages.append(deepcopy(stage))
    if mutation == "traversal":
        stage["id"] = "../index"
    if mutation == "duplicate-rule":
        stage["rules"] *= 2
    if mutation == "unknown-section":
        stage["rules"] = ["docs/rule.md::Unknown"]
    if mutation == "no-command":
        stage["steps"] = ["manual"]
    if mutation == "unknown-version":
        data["version"] = 2
    if mutation == "no-prerequisite":
        del data["cells"][0]["fresh_fbx_prerequisite"]
    if mutation == "blank-prerequisite":
        data["cells"][0]["fresh_fbx_prerequisite"] = ""
    if mutation == "no-step-zero":
        stage["id"] = "not-step-zero"
    raw = json.dumps(data)
    if mutation == "key-duplicate":
        raw = raw.replace('"version": 1', '"version": 1, "version": 1')
    if mutation == "duplicate-prerequisite":
        raw = raw.replace('"fresh_fbx_prerequisite":', '"fresh_fbx_prerequisite": "Old rule", "fresh_fbx_prerequisite":')
    if mutation in {"NaN", "Infinity"}:
        raw = raw.replace('"version": 1', f'"version": {mutation}')
    source.write_text(raw, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        contracts.project(root, check=False)
    assert not (root / contracts.INDEX).exists()
    assert not (root / contracts.TREE).exists()


def test_output_alias(repo):
    root, source, _ = repo
    original = source.read_bytes()
    os.link(source, root / contracts.INDEX)
    with pytest.raises(ValueError, match="unaliased generated file"):
        contracts.project(root, check=False)
    assert not (root / contracts.TREE).exists()
    assert source.read_bytes() == (root / contracts.INDEX).read_bytes() == original
    assert os.path.samefile(source, root / contracts.INDEX)


def test_foreign_temp_name_is_not_used(repo):
    root, _, _ = repo
    foreign = (root / contracts.INDEX).with_suffix(".partial")
    foreign.write_bytes(b"foreign")
    contracts.project(root, check=False)
    assert foreign.read_bytes() == b"foreign"
    assert set(root.rglob("*.partial")) == {foreign}


def test_changed_source_is_not_published_as_current(repo, monkeypatch):
    root, source, _ = repo
    real_replace = contracts._replace

    def publish_then_mutate(*args):
        real_replace(*args)
        source.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(contracts, "_replace", publish_then_mutate)
    with pytest.raises(ValueError, match="changed during generation"):
        contracts.project(root, check=False)
    assert not (root / contracts.INDEX).exists()
    with pytest.raises(ValueError, match="unsupported scenario registry version"):
        contracts.project(root, check=True)


@pytest.mark.parametrize("working, expected", [(1999, True), (2000, False), (2001, False)])
def test_budget_boundary(working, expected):
    assert contracts.within_budget(500, 5500, working) is expected


def test_k3_mixed_inputs_are_not_a_complete_measurement():
    _, _, stages = contracts._load(ROOT)
    stage = next(stage for stage in stages if stage["id"] == "inspect")
    work, missing = contracts.select_working(ROOT, stage, {
        "JOB": "jobs/4bk-k3", "PARTS_LIST": "jobs/4bk-k3/parts/k3_parts_v001.json",
    })
    assert set(work) == {"$JOB/job.yaml", "$JOB/passport.json", "$JOB/sources.json", "$PARTS_LIST"}
    assert set(missing) == {"$MANIFEST_JSON", "$JOB/stage-sheet.json", "$JOB/gate1/confirmation.json"}
    assert "does not match" in work["$JOB/job.yaml"]
    assert "0.3048" in work["$JOB/passport.json"]
    assert "38f24c2857" in work["$JOB/sources.json"]
    parts = json.loads(work["$PARTS_LIST"])
    assert parts["status"] == "confirmed"  # historical field, never an approval on its own
    raw_parts = json.loads((ROOT / "jobs/4bk-k3/parts/k3_parts_v001.json").read_text(encoding="utf-8"))
    assert [p["id"] for p in parts["parts"]] == [p["id"] for p in raw_parts["parts"]]
    assert parts["triangle_budget"] == raw_parts["triangle_budget"]
    assert contracts.measurement_status(600, 3100, 3000, missing) == "unmeasured"


@pytest.mark.parametrize("missing,total,status", [
    ([], 7999, "pass"), ([], 8000, "fail"), ([], 8001, "fail"),
    (["manifest"], 5000, "unmeasured"), (["all"], 0, "unmeasured"),
    (["manifest"], 8000, "fail"), ([], -1, "fail"), ([], float("nan"), "fail"),
])
def test_measurement_states(missing, total, status):
    assert contracts.measurement_status(0, 0, total, missing) == status


@pytest.mark.parametrize("suffix,raw,message", [
    (".json", b"{}", "empty or unsupported"),
    (".json", b'{"other":1}', "missing context field id"),
    (".json", b'{"id":1,"other":1e999}', "Out of range"),
    (".json", b'{"id":1,"other":NaN}', "nonfinite"),
    (".yaml", b"id: old\nid: new\n", "Duplicate key"),
    (".fbx", b"not a receipt", "unsupported working text format"),
])
def test_invalid_receipt_next_to_valid_input(tmp_path, suffix, raw, message):
    stage = {"context": {"$VALID": ["id"], "$OTHER": ["id"]}}
    good = tmp_path / "good.json"
    good.write_bytes(b'{"id":1}')
    bad = tmp_path / f"bad{suffix}"
    bad.write_bytes(raw)
    with pytest.raises(ValueError, match=message):
        contracts.select_working(tmp_path, stage, {"VALID": good, "OTHER": bad})
    assert good.read_bytes() == b'{"id":1}'
    assert bad.read_bytes() == raw


def test_working_alias_is_not_second_input(tmp_path):
    stage = {"context": {"$A": ["whole"], "$B": ["whole"]}}
    raw = b'{"x":1}'
    source, alias = tmp_path / "one.json", tmp_path / "two.json"
    source.write_bytes(raw)
    os.link(source, alias)
    with pytest.raises(ValueError, match="aliased"):
        contracts.select_working(tmp_path, stage, {"A": source, "B": alias})
    assert source.read_bytes() == alias.read_bytes() == raw


def test_projected_receipt_defaults_and_large_tool_evidence(tmp_path):
    ref = "$PARTS_LIST"
    stage = {"context": {ref: ["object_id", "status?", "gate1?", "parts[].id"]}}
    path = tmp_path / "PartsList.json"
    raw = json.dumps({"object_id": "case", "parts": [{"id": "walls", "sources": ["ref" * 50000]}]})
    path.write_text(raw, encoding="utf-8")
    selected, missing = contracts.select_working(tmp_path, stage, {"PARTS_LIST": path})
    assert not missing
    assert json.loads(selected[ref]) == {
        "object_id": "case", "parts": [{"id": "walls"}], "unrecorded_fields": ["status", "gate1"],
    }
    assert path.read_text(encoding="utf-8") == raw
    with pytest.raises(ValueError, match="not a bounded text input"):
        contracts.select_working(tmp_path, {"context": {ref: ["whole"]}}, {"PARTS_LIST": path})


def test_task_headings_fail_closed_and_reset(tmp_path):
    ref = "$JOB/TASK.md"
    stage = {"context": {ref: ["task-headings"]}}
    task = tmp_path / "TASK.md"
    raw = "# Run\n## Required scope\nPart A.\n### Detail\nPart B.\n## Different scope\nPart C.\n"
    task.write_text(raw, encoding="utf-8")
    bindings = {"JOB": tmp_path}
    assert contracts.select_working(tmp_path, stage, bindings) == ({}, [ref])
    for heading in ["required scope", "Detail (old)"]:
        with pytest.raises(ValueError, match="missing or ambiguous"):
            contracts.select_working(tmp_path, stage, bindings, task_headings=[heading])
    first = contracts.select_working(tmp_path, stage, bindings, task_headings=["Required scope"])
    assert first == ({ref: "## Required scope\nPart A.\n### Detail\nPart B.\n"}, [])
    assert contracts.select_working(tmp_path, stage, bindings, task_headings=["Required scope"]) == first
    assert task.read_text(encoding="utf-8") == raw


def test_npm_index_and_commands_are_profile_specific():
    _, prerequisite, stages = contracts._load(ROOT, "oks-npm")
    assert "explicit NPM confirmation" in prerequisite
    assert [s["id"] for s in stages] == [
        "scene-prepare", "sources-dwg", "inspect", "body", "master-qa",
        "derive-npm", "package-npm", "validate-npm", "checker",
    ]
    index = (ROOT / "docs/scenarios/INDEX-npm.md").read_text(encoding="utf-8")
    for stage in stages:
        path = f"oks-npm/{stage['id']}/CONTEXT.md"
        assert path in index
        text = (ROOT / contracts.INDEX.parent / path).read_text(encoding="utf-8")
        assert "--cell oks-npm" in text and "VPM-OKS" not in text
        assert "--scope oks-vpm" not in text and "--scenario oks-vpm" not in text
    assert "--scope oks-npm" in stages[4]["steps"][0]
    assert "--source-sha256" in stages[2]["steps"][-1]
    assert "open-review \"$REVIEW_FBX\"" in stages[-1]["steps"][0]
    assert "--scene" in stages[-2]["steps"][-1] and "--master" in stages[-2]["steps"][-1]
