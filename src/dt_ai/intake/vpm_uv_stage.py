"""new-case: OKS VPM UV stage on a new working master, scoped to accepted working IDs (#2377).

The existing VPM UV route, without UDIM numbering: `tools/blender/vpm_uv.py` `project` (world-metre
projection, winding follows the face) and `period_local` (whole-period shift, 1/S scale) applied by
the native worker `tools/blender/vpm_uv_stage_blender.py` to the faces of the requested working IDs
only, on a new copy of the accepted ID scene. Tile numbering, map export and their validation stay
with the vpm-udim stage (#2378). The AGR Tools Max UV workflow stays a manual route (D393: not moved).

Authority is re-verified at use time, never taken from the caller: the texture schedule must be
`pass` through the shared #2376 core (`run_texture_schedule`), at the start and again at the end,
and the scene must be the exact bytes the accepted ID evidence names. Inputs are only read; the one
output is a new directory with `uv_master.blend` (only on pass), `plan.json`, `native.json`,
`blender.log` and `report.json`.

Public entry points: `agr vpm-uv REQUEST.json --out NEW_DIR` and the MCP tool `agr_oks_vpm_uv`;
both call `run_vpm_uv` -> `build_vpm_uv`.
"""
from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from pydantic import Field

from dt_ai.core.blender_runner import BlenderRunError, blender_executable, run_blender
from dt_ai.core.io import one_line_error, snapshot_inputs
from dt_ai.core.provenance import StrictEvidence, Text
from dt_ai.intake.material_ids import MaterialIDScope, _tools
from dt_ai.intake.material_ids import run_material_ids
from dt_ai.intake.texture_schedule import run_texture_schedule

SCHEMA = "agr-vpm-uv-result/1"
WORKER = Path(__file__).resolve().parents[3] / "tools/blender/vpm_uv_stage_blender.py"
SCALE_TOL = 1e-4
ID = Annotated[int, Field(ge=1)]


class ScheduleEvidence(StrictEvidence):
    request: Text
    approval: Text


class VpmUvRequest(StrictEvidence):
    """Typed explicit scope: the exact accepted ID scene, its UV layer and the working IDs to project."""

    scope: MaterialIDScope
    schedule: ScheduleEvidence
    scene: Text
    uv_layer: Text
    working_ids: list[ID] = Field(min_length=1)


ScheduleVerifier = Callable[[str, str], dict]
IDVerifier = Callable[[str, str], dict]
Native = Callable[..., dict]


def _native_blender(scene: Path, plan: Path, out: Path, *, blender: str | None) -> dict:
    return run_blender(WORKER, [scene, plan, out], executable=blender, output_json=out / "native.json",
                       timeout=600, log_path=out / "blender.log")


def _base(request: VpmUvRequest | None) -> dict:
    return dict(schema=SCHEMA, status="fail", scope=request.scope.model_dump() if request else None, errors=[],
                schedule=None, scene_sha256=None, uv_layer=request.uv_layer if request else None,
                working_ids=list(request.working_ids) if request else [], faces=[], scope_seams=None,
                out_of_scope_unchanged=False, master=None, dcc=None, udim_assigned=False, next_stage="vpm-udim")


def _id_evidence(schedule_request: Path) -> tuple[str, str]:
    raw = _tools()[0].parse(schedule_request.read_bytes().decode("utf-8"))
    ids = raw.get("ids") if isinstance(raw, dict) else None
    if not (isinstance(ids, dict) and isinstance(ids.get("request"), str) and isinstance(ids.get("receipt"), str)):
        raise ValueError("schedule request names no ids {request, receipt}")
    base = schedule_request.parent
    return str(base / ids["request"]), str(base / ids["receipt"])


def _plan(request: VpmUvRequest, schedule: dict, ids: dict, errors: list) -> list[dict]:
    rows = {row["working_id"]: row for row in schedule["rows"]}
    faces = []
    if len(set(request.working_ids)) != len(request.working_ids):
        errors.append("working_ids: duplicate entries")
    for wid in sorted(set(request.working_ids)):
        row = rows.get(wid)
        if row is None:
            errors.append(f"working ID {wid}: not in the accepted texture schedule")
            continue
        if row["disposition"] != "scheduled":
            errors.append(f"working ID {wid}: schedule disposition {row['disposition']} has no texture scale")
            continue
        repeat = (row.get("tile") or {}).get("repeat_mm")
        if isinstance(repeat, bool) or not isinstance(repeat, (int, float)) or not math.isfinite(repeat) \
                or repeat <= 0:
            errors.append(f"working ID {wid}: schedule tile has no finite positive repeat_mm")
            continue
        mine = [f for f in ids["faces"] if f.get("working_id") == wid]
        if not mine:
            errors.append(f"working ID {wid}: no accepted faces")
        for face in mine:
            faces.append(dict(face_id=face["face_id"], object=face["mesh"], index=face["index"], working_id=wid,
                              S=repeat / 1000.0))
    keys = [(f["object"], f["index"]) for f in faces]
    if len(set(keys)) != len(keys):
        errors.append("ID evidence maps two face IDs to one native face")
    return faces


def build_vpm_uv(request: VpmUvRequest, out: str, *, blender: str | None = None,
                 verify_schedule: ScheduleVerifier = run_texture_schedule,
                 verify_ids: IDVerifier = run_material_ids, native: Native = _native_blender,
                 pinned: dict[str, Path] | None = None) -> dict:
    """Project and scale the faces of `request.working_ids` on a new copy; write only under `out`."""
    result = _base(request)
    errors: list = result["errors"]
    out_dir = Path(out).absolute()
    created = False
    try:
        sched_req, sched_app = request.schedule.request, request.schedule.approval
        schedule = verify_schedule(sched_req, sched_app)
        if (not isinstance(schedule, dict) or schedule.get("schema") != "agr-texture-schedule-result/1"
                or schedule.get("status") != "pass" or not schedule.get("uv_allowed")
                or schedule.get("scope") != result["scope"]):
            detail = "; ".join(schedule.get("errors") or []) if isinstance(schedule, dict) else repr(schedule)
            status = schedule.get("status") if isinstance(schedule, dict) else None
            errors.append(f"schedule: no approved texture schedule for this scope ({status}: {detail or 'not pass'})")
            return result
        result["schedule"] = dict(schedule_sha256=schedule["schedule_sha256"], approval_ref=schedule["approval_ref"])
        id_req, id_rec = _id_evidence(Path(sched_req).absolute())
        ids = verify_ids(id_req, id_rec)
        if (not isinstance(ids, dict) or ids.get("status") != "pass" or ids.get("scope") != result["scope"]
                or ids.get("hashes") != schedule["ids"]["hashes"]):
            errors.append("ids: accepted ID evidence is not the one the schedule approved")
            return result

        scene = Path(request.scene).absolute()
        if scene.suffix.lower() != ".blend":
            errors.append(f"scene: expected a native .blend, got {scene.name}")
            return result
        paths = {"scene": scene, "schedule request": Path(sched_req).absolute(),
                 "schedule approval": Path(sched_app).absolute()}
        paths |= {k: p.absolute() for k, p in (pinned or {}).items()}
        digests, _, identities = snapshot_inputs(paths)
        result["scene_sha256"] = digests["scene"]
        if digests["scene"] != ids["hashes"]["scene"]:
            errors.append("scene: bytes are not the accepted ID scene (stale or different version)")
            return result
        faces = _plan(request, schedule, ids, errors)
        if errors:
            return result
        exe = Path(blender_executable(blender))
        if not exe.is_file():
            result["dcc"] = "not_found"
            errors.append(f"blender: executable not found ({exe}); not run, nothing was written")
            return result
        if out_dir.exists() or out_dir.is_symlink():
            raise ValueError(f"out: {out_dir} already exists; give a new, unused directory")
        if not out_dir.parent.is_dir():
            raise ValueError(f"out: parent directory {out_dir.parent} does not exist")
        out_dir.mkdir()
        created = True
        plan_path = out_dir / "plan.json"
        plan_path.write_text(json.dumps(dict(uv_layer=request.uv_layer, faces=faces), allow_nan=False),
                             encoding="utf-8")
        try:
            report = native(scene, plan_path, out_dir, blender=blender)
        except BlenderRunError as exc:
            envelope = getattr(exc, "envelope", None)
            errors.append(one_line_error("blender", envelope.get("message") if isinstance(envelope, dict) else exc))
            return result
        if not isinstance(report, dict) or report.get("schema") != "agr-vpm-uv-native/1":
            errors.append("native: missing or malformed readback report")
            return result
        errors += [f"native: {e}" for e in report.get("errors") or []]
        measured: list[dict] = [m if isinstance(m, dict) else {"face_id": None} for m in report.get("faces") or []]
        for m in measured:
            ratio = m.get("scale_ratio")
            if not (isinstance(ratio, (int, float)) and not isinstance(ratio, bool) and math.isfinite(ratio)
                    and round(abs(ratio - 1), 12) < SCALE_TOL):  # exactly at the tolerance fails
                errors.append(f"face {m.get('face_id')}: measured scale ratio {ratio} != 1")
                if isinstance(ratio, float) and not math.isfinite(ratio):
                    m["scale_ratio"] = repr(ratio)  # keep the result valid JSON
        result.update(faces=measured, scope_seams=report.get("scope_seams"),
                      out_of_scope_unchanged=report.get("out_of_scope_unchanged") is True)
        planned = sorted(f["face_id"] for f in faces)
        if sorted(str(m.get("face_id")) for m in measured) != planned:
            errors.append("native: readback face set differs from the planned scope")
        if report.get("status") != "pass" or not result["out_of_scope_unchanged"]:
            errors.append("native: readback did not prove the scoped write and unchanged out-of-scope parts")

        after, _, after_ids = snapshot_inputs(paths)
        for label, digest in digests.items():
            if after[label] != digest or after_ids[label] != identities[label]:
                errors.append(f"{label}: input changed during the UV run")
        if verify_schedule(sched_req, sched_app) != schedule:
            errors.append("schedule: approved texture schedule changed during the UV run")
        partial = out_dir / "uv_master.partial.blend"
        if errors:
            return result
        master = out_dir / "uv_master.blend"
        partial.rename(master)
        master_sha = snapshot_inputs({"master": master})[0]["master"]
        result.update(status="pass", master=dict(path=str(master), sha256=master_sha))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        errors.append(one_line_error("error", exc))
    finally:
        if errors and result["status"] == "pass":
            result.update(status="fail", master=None)
        if created:
            with (out_dir / "report.json").open("x", encoding="utf-8") as stream:
                json.dump(result, stream, ensure_ascii=True, allow_nan=False, indent=1)
    return result


def _run(request: str, out: str, blender: str | None = None) -> tuple[int, dict]:
    try:
        request_path = Path(request).absolute()
        _, payloads, _ = snapshot_inputs({"request": request_path}, load=True)
        raw = _tools()[0].parse(payloads["request"].decode("utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("expected a JSON object")
        raw = dict(raw)
        base = request_path.parent
        if isinstance(raw.get("scene"), str) and raw["scene"].strip():
            raw["scene"] = str(base / raw["scene"])
        if isinstance(raw.get("schedule"), dict):
            raw["schedule"] = {k: str(base / v) if isinstance(v, str) and v.strip() else v
                               for k, v in raw["schedule"].items()}
        parsed = VpmUvRequest.model_validate(raw)
    except (OSError, ValueError, TypeError) as exc:
        failure = _base(None)
        failure["errors"].append(one_line_error("request", exc))
        return 2, failure
    result = build_vpm_uv(parsed, out, blender=blender, pinned={"request": request_path})
    return (0 if result["status"] == "pass" else 1), result


def run_vpm_uv(request: str, out: str) -> dict:
    """The one shared call behind `agr vpm-uv` and MCP `agr_oks_vpm_uv`."""
    return _run(request, out)[1]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="agr vpm-uv", description=(
        "OKS VPM UV (projection + scale, no UDIM) for the accepted working IDs on a new master in a new "
        "directory: prints one JSON result; exit 0 only for pass, 1 for fail (a missing Blender is fail, dcc=not_found), 2 for an invalid "
        "request. Blender: TWINQA_BLENDER or the pinned 5.1 install."))
    parser.add_argument("request", help="VpmUvRequest JSON: scope, schedule {request, approval}, scene, uv_layer, "
                                        "working_ids (paths relative to the request file)")
    parser.add_argument("--out", required=True, help="new, unused directory for the UV master and its evidence")
    args = parser.parse_args(argv)
    code, result = _run(args.request, args.out)
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return code
