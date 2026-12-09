"""new-case: isolated OKS VPM texture schedule witnesses for CLI and MCP (#2376)."""
import hashlib
import itertools
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("scene", "inventory", "table", "sheet", "library")
MAPS = ("Diffuse", "ERM", "Normal")
SCOPE = dict(job_id="isolated", run_id="run-2", object_id="fixture", selection="floor-A", version="v002")


def put(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tile(**overrides):
    return dict(kind="course", basis="approved", source="fixture decision, scale row", floor_height_mm=3000.0,
                floor_course_count=30, tile_course_count=40, tile_unit_count=10, joint_px=4) | overrides


@pytest.fixture
def case(tmp_path):
    """Accepted ID set (one working ID 21 on two faces) + one textured schedule row; all isolated."""
    ev = tmp_path / "evidence"
    ev.mkdir()
    paths = dict(zip(ROLES, (ev / n for n in ("floor.blend", "faces.json", "ids.json", "shown.png", "lib_v901.json"))))
    paths["scene"].write_bytes(b"isolated scene snapshot")
    Image.new("RGB", (4, 4)).save(paths["sheet"])
    scene = sha(paths["scene"])
    put(paths["inventory"], dict(schema="agr-material-id-inventory/1", scope=SCOPE, scene_sha256=scene,
                                 status="complete", faces=[dict(face_id=f"shell:{i}", mesh="shell", index=i,
                                                                role="main", working_id=21) for i in (0, 1)]))
    put(paths["table"], dict(schema="agr-material-id-table/1", scope=SCOPE, scene_sha256=scene,
                             faces=[dict(face_id=f"shell:{i}", disposition="matched", working_id=21, library_id=71,
                                         source=f"fixture drawing, legend {i}") for i in (0, 1)]))
    put(paths["library"], dict(schema=1, version="v901", materials=[dict(
        library_id=71, key="fixture_brick", name_ru="Fixture", **{"class": "paint"}, ral=None,
        rgb_srgb=[10, 20, 30], rgb_note="fixture", roughness=200, metallic=0, emissive=0,
        recipe={"kind": "solid"}, base_map=None, status="approved", source={"decision": "fixture"},
        maf_v005_id=None)]))
    id_request = ev / "material-ids-request.json"
    put(id_request, dict(scope=SCOPE, **{k: p.name for k, p in paths.items()}))
    id_receipt = ev / "accepted-ids-receipt.json"
    put(id_receipt, dict(schema="agr-material-id-project-review/1", scope=SCOPE, status="project", decision="accept",
                         coverage="whole", approval_ref="https://example.invalid/ids",
                         hashes={k: sha(p) for k, p in paths.items()}))
    maps = {}
    for n, role in enumerate(MAPS):
        maps[role] = tmp_path / "maps" / f"Fixture_{role}.png"
        maps[role].parent.mkdir(exist_ok=True)
        Image.new("RGB", (2048, 2048), (40 * n + 1, 2, 3)).save(maps[role])
    sources = tmp_path / "sources.json"
    put(sources, dict(job="isolated", files=[dict(path=str(p), sha256=sha(p), kind="texture") for p in maps.values()]))
    row = dict(working_id=21, library_id=71, finish="Fixture brick", disposition="textured",
               maps={r: str(p) for r, p in maps.items()}, tile=tile(), phase="fixture phase: half bond, corner origin")
    request = dict(scope=SCOPE, ids=dict(request="evidence/material-ids-request.json",
                                         receipt="evidence/accepted-ids-receipt.json"),
                   sources="sources.json", rows=[row])
    req = tmp_path / "schedule-request.json"
    put(req, request)
    return dict(tmp=tmp_path, req=req, request=request, row=row, maps=maps, sources=sources, ev=paths,
                id_receipt=id_receipt)


def snapshot(root):
    return {p: p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


def cli(argv, capsys):
    from dt_ai.cli.agr import main

    rc = main(["texture-schedule", *argv])
    out = capsys.readouterr().out
    assert len(out.strip().splitlines()) == 1, out  # exactly one JSON document
    return rc, json.loads(out)


def mcp(args, tmp_path, monkeypatch):
    import anyio
    from mcp.shared.memory import create_connected_server_and_client_session as connect

    from agr_mcp.server import build_server

    for key in ("LOCK_DIR", "DATA_DIR", "AUDIT"):
        monkeypatch.setenv(f"AGR_MCP_{key}", str(tmp_path.parent / f"mcp-{key}"))
    monkeypatch.setenv("AGR_JOURNAL_DIR", str(tmp_path.parent / "mcp-journal"))
    monkeypatch.setenv("AGR_MCP_INLINE_MAX", "1000000")

    async def call():
        async with connect(build_server()) as client:
            listed = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert listed["agr_oks_texture_schedule"].annotations.readOnlyHint is True
            return await client.call_tool("agr_oks_texture_schedule", args)

    result = anyio.run(call)
    assert not result.isError, result.content
    envelope = result.structuredContent
    assert envelope["status"] == envelope["result"]["status"]
    return envelope["result"]


def both(c, capsys, monkeypatch, approval=None):
    """Run CLI and MCP on the same inputs; they must agree and leave every file untouched."""
    before = snapshot(c["tmp"])
    argv = [str(c["req"])] + (["--approval", str(approval)] if approval else [])
    rc, out = cli(argv, capsys)
    args = {"request": str(c["req"])} | ({"approval": str(approval)} if approval else {})
    assert mcp(args, c["tmp"], monkeypatch) == out
    assert snapshot(c["tmp"]) == before  # nothing written, nothing deleted
    assert (rc == 0) == (out["status"] == "pass") and (out["status"] == "pass") == out["uv_allowed"]
    return rc, out


def approve(c, schedule_sha256, name="schedule-approval.json", **overrides):
    path = c["tmp"] / name
    put(path, dict(schema="agr-texture-schedule-project-review/1", scope=SCOPE, status="project", decision="accept",
                   coverage="whole", approval_ref="https://example.invalid/schedule",
                   schedule_sha256=schedule_sha256) | overrides)
    return path


def rewrite(c, **changes):
    request = json.loads(json.dumps(c["request"]))
    request["rows"][0].update(changes.pop("row", {}))
    request.update(changes)
    put(c["req"], request)


def test_awaiting_then_pass_with_exact_schedule_approval(case, capsys, monkeypatch):
    rc, waiting = both(case, capsys, monkeypatch)
    assert rc == 1 and waiting["status"] == "needs_human" and waiting["uv_allowed"] is False
    assert waiting["errors"] == ["missing current project approval of the whole texture schedule; stop before UV"]
    row = waiting["rows"][0]
    assert row["disposition"] == "scheduled" and row["reasons"] == [] and row["face_count"] == 2
    assert {r: m["sha256"] for r, m in row["maps"].items()} == {r: sha(p) for r, p in case["maps"].items()}
    assert row["maps"]["Diffuse"]["size"] == [2048, 2048]
    # v012 formula with explicit inputs: course = 3000/30, repeat = course*40, width = repeat/10
    assert row["tile"] | {} == tile() | dict(course_mm=100.0, repeat_mm=4000.0, pattern_width_mm=400.0,
                                            joint_mm=4000 * 4 / 2048, map_px=2048, pixels_per_m=512.0)
    assert waiting["ids"]["approval_ref"] == "https://example.invalid/ids"
    rc, passed = both(case, capsys, monkeypatch, approve(case, waiting["schedule_sha256"]))
    assert rc == 0 and passed["status"] == "pass" and passed["errors"] == []
    assert passed["approval_ref"] == "https://example.invalid/schedule"
    assert passed["rows"] == waiting["rows"] and passed["schedule_sha256"] == waiting["schedule_sha256"]


def _fresh(case):
    from dt_ai.intake.texture_schedule import run_texture_schedule

    return run_texture_schedule(str(case["req"]))["schedule_sha256"]


FAIL = {
    "id_receipt_local": ("the ID receipt is local, not project", "ids: no current accepted working ID set"),
    "id_evidence_stale": ("one byte added to the shown ID sheet", "ids: no current accepted working ID set"),
    "id_receipt_missing": ("ID receipt path does not exist", "ids: no current accepted working ID set"),
    "map_missing": ("ERM null", "21: ERM map missing"),
    "map_unlisted": ("Normal path not in sources.json", "21: Normal map not listed in sources.json"),
    "map_hash": ("sources.json lists another Diffuse digest", "21: Diffuse map sha256"),
    "map_size": ("Normal 1000x1000", "21: Normal map size 1000x1000 is not a VPM 2048 or 4096 square"),
    "map_alpha": ("ERM RGBA", "21: ERM map mode RGBA not in ['RGB']"),
    "map_not_png": ("Diffuse is JPEG bytes", "21: Diffuse map unreadable as PNG"),
    "map_is_id_sheet": ("Diffuse is a copy of the shown ID sheet", "same bytes as ID evidence sheet"),
    "map_alias": ("ERM path is the Diffuse path", "file aliases map 21.Diffuse"),
    "local_trial": ("tile basis local_trial", "21: tile scale is a local_trial, not an approved scale"),
    "tile_missing": ("tile null", "21: tile size missing"),
    "phase_missing": ("phase null", "21: phase missing"),
    "unscheduled": ("only a row for unknown ID 99", "21: no schedule row"),
    "extra_row": ("a second row for unknown ID 99", "99: schedule row for a working ID outside the accepted set"),
    "duplicate_row": ("row 21 twice", "21: duplicate schedule rows"),
    "library": ("row library ID 72", "21: library ID 72 is not the accepted [71]"),
    "untextured_main": ("untextured row on main faces", "21: untextured is only for glass"),
    "sources_job": ("sources.json for another job", "sources: expected a job manifest for 'isolated'"),
    "other_scope": ("request scope floor-B", "ids: no current accepted working ID set"),
    "approval_local": ("schedule approval status local", "approval: local/accept/whole"),
    "approval_partial": ("schedule approval coverage partial", "approval: project/accept/partial"),
    "approval_pending": ("schedule approval decision pending", "approval: project/pending/whole"),
    "approval_stale": ("approval digest of another schedule", "approval: stale schedule digest"),
    "approval_scope": ("approval for floor-B", "approval: stale schedule digest or mismatched scope"),
    "approval_is_request": ("approval path = request path", "file aliases request"),
    "approval_is_sources": ("approval path = sources.json", "file aliases sources"),
    "approval_truncated": ("approval JSON truncated", "error:"),
    "approval_nan": ("approval with NaN", "error:"),
}


@pytest.mark.parametrize("name", sorted(FAIL))
def test_entry_points_fail_closed(case, capsys, monkeypatch, name):
    c, approval = case, None
    good = _fresh(c) if name.startswith("approval") else None
    maps = c["maps"]
    if name == "id_receipt_local":
        receipt = json.loads(c["id_receipt"].read_text(encoding="utf-8"))
        put(c["id_receipt"], receipt | {"status": "local"})
    elif name == "id_evidence_stale":
        c["ev"]["sheet"].write_bytes(c["ev"]["sheet"].read_bytes() + b"\0")
    elif name == "id_receipt_missing":
        c["id_receipt"].unlink()
    elif name == "map_missing":
        rewrite(c, row=dict(maps=c["row"]["maps"] | {"ERM": None}))
    elif name == "map_unlisted":
        other = c["tmp"] / "maps" / "Other_Normal.png"
        Image.new("RGB", (2048, 2048), (9, 9, 9)).save(other)
        rewrite(c, row=dict(maps=c["row"]["maps"] | {"Normal": str(other)}))
    elif name in ("map_hash", "map_size", "map_alpha", "map_not_png", "map_is_id_sheet", "sources_job"):
        role = {"map_size": "Normal", "map_alpha": "ERM"}.get(name, "Diffuse")
        if name == "map_size":
            Image.new("RGB", (1000, 1000), (5, 5, 5)).save(maps[role])
        elif name == "map_alpha":
            Image.new("RGBA", (2048, 2048), (5, 5, 5, 5)).save(maps[role])
        elif name == "map_not_png":
            Image.new("RGB", (2048, 2048), (5, 5, 5)).save(maps[role], format="JPEG")
        elif name == "map_is_id_sheet":
            maps[role].write_bytes(c["ev"]["sheet"].read_bytes())
        files = [dict(path=str(p), sha256=sha(p), kind="texture") for p in maps.values()]
        if name == "map_hash":
            files[0]["sha256"] = "0" * 64
        put(c["sources"], dict(job="other-job" if name == "sources_job" else "isolated", files=files))
    elif name == "map_alias":
        rewrite(c, row=dict(maps=c["row"]["maps"] | {"ERM": str(maps["Diffuse"])}))
    elif name == "local_trial":
        rewrite(c, row=dict(tile=tile(basis="local_trial")))
    elif name in ("tile_missing", "phase_missing"):
        rewrite(c, row={name.split("_")[0]: None})
    elif name in ("unscheduled", "extra_row", "duplicate_row"):
        other = c["row"] | ({"working_id": 99, "maps": dict.fromkeys(MAPS)} if name != "duplicate_row" else {})
        rewrite(c, rows=[other] if name == "unscheduled" else [c["row"], other])
    elif name == "library":
        rewrite(c, row=dict(library_id=72))
    elif name == "untextured_main":
        rewrite(c, row=dict(disposition="untextured", maps=dict.fromkeys(MAPS), tile=None))
    elif name == "other_scope":
        rewrite(c, scope=SCOPE | {"selection": "floor-B"})
    elif name == "approval_local":
        approval = approve(c, good, status="local")
    elif name == "approval_partial":
        approval = approve(c, good, coverage="partial")
    elif name == "approval_pending":
        approval = approve(c, good, decision="pending")
    elif name == "approval_stale":
        approval = approve(c, "f" * 64)
    elif name == "approval_scope":
        approval = approve(c, good, scope=SCOPE | {"selection": "floor-B"})
    elif name == "approval_is_request":
        approval = c["req"]
    elif name == "approval_is_sources":
        approval = c["sources"]
    elif name == "approval_truncated":
        approval = approve(c, good)
        approval.write_bytes(approval.read_bytes()[:40])
    elif name == "approval_nan":
        approval = c["tmp"] / "nan.json"
        approval.write_text('{"schema": NaN}', encoding="utf-8")
    rc, out = both(c, capsys, monkeypatch, approval)
    assert rc == 1 and out["status"] == "fail" and out["approval_ref"] is None, out
    assert any(FAIL[name][1] in e for e in out["errors"]), out["errors"]


@pytest.mark.parametrize("bad", [
    dict(row=dict(tile=tile(floor_height_mm=0.0))), dict(row=dict(tile=tile(floor_height_mm=-1.0))),
    dict(row=dict(tile=tile(floor_course_count=0))), dict(row=dict(tile=tile(joint_px=0))),
    dict(row=dict(tile=tile(kind="repeat"))), dict(row=dict(tile=dict(kind="repeat", basis="approved",
                                                                       source="x", repeat_mm=0.0, joint_mm=None))),
    dict(row=dict(phase="")), dict(row=dict(extra=1)), dict(rows=[]), dict(scope=SCOPE | {"version": ""}),
    dict(ids=dict(request="evidence/material-ids-request.json")), dict(sources=""), dict(approved=True),
])
def test_invalid_request_is_one_json_error(case, capsys, monkeypatch, bad):
    rewrite(case, **json.loads(json.dumps(bad)))
    rc, out = cli([str(case["req"])], capsys)
    assert rc == 2 and out["status"] == "fail" and out["errors"][0].startswith("request:"), out
    assert mcp({"request": str(case["req"])}, case["tmp"], monkeypatch) == out


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_non_finite_scale_is_rejected(case, capsys, token):
    text = json.dumps(case["request"]).replace('"floor_height_mm": 3000.0', f'"floor_height_mm": {token}')
    case["req"].write_text(text, encoding="utf-8")
    rc, out = cli([str(case["req"])], capsys)
    assert rc == 2 and out["status"] == "fail", out


@pytest.mark.parametrize("value", [3000, 3000.0, 2999.5])
def test_integer_and_float_scale_values_parse(case, value):
    from dt_ai.intake.texture_schedule import run_texture_schedule

    rewrite(case, row=dict(tile=tile(floor_height_mm=value)))
    out = run_texture_schedule(str(case["req"]))
    assert out["status"] == "needs_human", out["errors"]
    assert math.isclose(out["rows"][0]["tile"]["course_mm"], value / 30)


def test_glass_untextured_row(case):
    """An all-glass working ID can be scheduled as untextured; with a map it is unresolved."""
    from dt_ai.intake import texture_schedule as ts

    ids = dict(schema="agr-material-ids-result/1", status="pass", scope=SCOPE, errors=[], hashes={},
               approval_ref="https://example.invalid/ids",
               faces=[dict(face_id="g:0", mesh="g", index=0, role="glass", disposition="matched", working_id=5,
                           library_id=8)])
    row = dict(working_id=5, library_id=8, finish="glass", disposition="untextured", maps=dict.fromkeys(MAPS),
               tile=None, phase=None)
    req = ts.TextureScheduleRequest.model_validate(case["request"] | {"rows": [row]} | {
        "sources": str(case["sources"]), "ids": dict(request=str(case["tmp"] / "evidence/material-ids-request.json"),
                                                     receipt=str(case["id_receipt"]))})
    out = ts.build_texture_schedule(req, verify_ids=lambda *_: ids)
    assert out["status"] == "needs_human" and out["rows"][0]["disposition"] == "untextured", out
    row["maps"] = row["maps"] | {"Diffuse": str(case["maps"]["Diffuse"])}
    out = ts.build_texture_schedule(ts.TextureScheduleRequest.model_validate(req.model_dump() | {"rows": [row]}),
                                    verify_ids=lambda *_: ids)
    assert out["status"] == "fail" and "5: untextured row carries maps or a tile" in out["errors"]


def test_input_changed_during_schedule(case):
    """A map rewritten between the start and the end of the run is named, never passed."""
    from dt_ai.intake import material_ids, texture_schedule as ts

    calls = []

    def racing(request, receipt):
        calls.append(1)
        if len(calls) == 2:
            Image.new("RGB", (2048, 2048), (99, 0, 0)).save(case["maps"]["Normal"])
        return material_ids.run_material_ids(request, receipt)

    req = ts.TextureScheduleRequest.model_validate(case["request"] | {
        "sources": str(case["sources"]), "ids": dict(request=str(case["tmp"] / "evidence/material-ids-request.json"),
                                                     receipt=str(case["id_receipt"]))})
    out = ts.build_texture_schedule(req, verify_ids=racing)
    assert out["status"] == "fail" and "map 21.Normal: input changed during the schedule" in out["errors"]


def test_id_evidence_changed_during_schedule(case):
    from dt_ai.intake import material_ids, texture_schedule as ts

    calls = []

    def racing(request, receipt):
        calls.append(1)
        if len(calls) == 2:
            receipt_doc = json.loads(case["id_receipt"].read_text(encoding="utf-8"))
            put(case["id_receipt"], receipt_doc | {"approval_ref": "https://example.invalid/other"})
        return material_ids.run_material_ids(request, receipt)

    req = ts.TextureScheduleRequest.model_validate(case["request"] | {
        "sources": str(case["sources"]), "ids": dict(request=str(case["tmp"] / "evidence/material-ids-request.json"),
                                                     receipt=str(case["id_receipt"]))})
    out = ts.build_texture_schedule(req, verify_ids=racing)
    assert out["status"] == "fail" and "ids: accepted working ID evidence changed during the schedule" in out["errors"]


def test_completeness_grid_passes_only_with_every_required_field(case):
    """Generated probe: 2^3 map subsets x tile basis/null x phase/null; awaiting only for the full row."""
    from dt_ai.intake.texture_schedule import run_texture_schedule

    seen = 0
    for keep in itertools.product((True, False), repeat=3):
        for tile_value in (tile(), tile(basis="local_trial"), None):
            for phase in ("fixture phase", None):
                maps = {r: (str(case["maps"][r]) if k else None) for r, k in zip(MAPS, keep)}
                rewrite(case, row=dict(maps=maps, tile=tile_value, phase=phase))
                out = run_texture_schedule(str(case["req"]))
                complete = all(keep) and tile_value == tile() and phase is not None
                assert out["status"] == ("needs_human" if complete else "fail"), (keep, tile_value, phase)
                assert (out["rows"][0]["disposition"] == "scheduled") == complete
                seen += 1
    assert seen == 48


def test_fresh_process_cli(case):
    env = {k: v for k, v in os.environ.items() if k not in ("MSYS_NO_PATHCONV", "MSYS2_ARG_CONV_EXCL")}
    proc = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "texture-schedule", str(case["req"])],
                          cwd=ROOT, capture_output=True, text=True, env=env, timeout=120)
    assert proc.returncode == 1, proc.stderr
    out = json.loads(proc.stdout)
    assert out["status"] == "needs_human" and out["rows"][0]["disposition"] == "scheduled"
