"""new-case: read-only OKS VPM texture schedule over the accepted working ID set (#2376).

The #2302 v012 `inventory.py` route, parameterised without its K3 values: verify each listed
source map against the job manifest, read it, derive the course scale
(course = floor height / floor courses; repeat = course * tile courses; px/m and joint from the
verified Diffuse width) and record the phase. Input is the accepted working ID set, verified at
use time by the shared #2375 core (`run_material_ids`). Unresolved rows are named and stop
before UV. Nothing is written; no DCC is started.

Public entry points: `agr texture-schedule REQUEST.json [--approval RECEIPT.json]` and the MCP
tool `agr_oks_texture_schedule`; both call `run_texture_schedule` -> `build_texture_schedule`.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal

from PIL import Image
from pydantic import Field

from dt_ai.core.io import one_line_error, snapshot_inputs
from dt_ai.core.provenance import StrictEvidence, Text
from dt_ai.intake.material_ids import Digest, MaterialIDScope, _tools
from dt_ai.intake.material_ids import run_material_ids

MAP_ROLES = ("Diffuse", "ERM", "Normal")  # VPM mandatory set, reg p.30 §5.1.4
VPM_SIZES = (2048, 4096)  # reg p.30 §5.1.2
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Count = Annotated[int, Field(gt=0)]
ID = Annotated[int, Field(ge=1)]


class CourseTile(StrictEvidence):
    """v012 brick scale: every number is an explicit, sourced input (no K3 default)."""

    kind: Literal["course"]
    basis: Literal["approved", "local_trial"]
    source: Text
    floor_height_mm: Positive
    floor_course_count: Count
    tile_course_count: Count
    tile_unit_count: Count
    joint_px: Count


class RepeatTile(StrictEvidence):
    kind: Literal["repeat"]
    basis: Literal["approved", "local_trial"]
    source: Text
    repeat_mm: Positive
    joint_mm: Positive | None


class Maps(StrictEvidence):
    """Exact `files[].path` strings of `$JOB/sources.json`; null = missing (to prepare)."""

    Diffuse: Text | None
    ERM: Text | None
    Normal: Text | None


class ScheduleRow(StrictEvidence):
    working_id: ID
    library_id: ID
    finish: Text
    disposition: Literal["textured", "untextured"]
    maps: Maps
    tile: Annotated[CourseTile | RepeatTile, Field(discriminator="kind")] | None
    phase: Text | None


class IDEvidence(StrictEvidence):
    request: Text
    receipt: Text


class TextureScheduleRequest(StrictEvidence):
    scope: MaterialIDScope
    ids: IDEvidence
    sources: Text
    rows: list[ScheduleRow] = Field(min_length=1)


class ScheduleReview(StrictEvidence):
    """Accepted schedule receipt, written from the recorded project decision, never by the command."""

    schema_: Literal["agr-texture-schedule-project-review/1"] = Field(alias="schema")
    scope: MaterialIDScope
    status: Literal["project", "local", "pending"]
    decision: Literal["accept", "reject", "pending"]
    coverage: Literal["whole", "partial"]
    approval_ref: Text
    schedule_sha256: Digest


IDVerifier = Callable[[str, str], dict]


def _accepted_ids(ids: dict, errors: list) -> dict:
    accepted: dict = defaultdict(lambda: {"library_ids": set(), "roles": set(), "faces": 0})
    for face in ids["faces"]:
        if face.get("disposition") != "matched" or not face.get("working_id"):
            errors.append(f"ids: face {face.get('face_id')} has no accepted working ID")
            continue
        entry = accepted[face["working_id"]]
        entry["library_ids"].add(face["library_id"])
        entry["roles"].add(face["role"])
        entry["faces"] += 1
    return dict(accepted)


def _manifest(data: bytes, job_id: str) -> dict:
    raw = _tools()[0].parse(data.decode("utf-8"))
    if not isinstance(raw, dict) or raw.get("job") != job_id or not isinstance(raw.get("files"), list):
        raise ValueError(f"sources: expected a job manifest for {job_id!r} with files[]")
    index = {}
    for rec in raw["files"]:
        if not (isinstance(rec, dict) and isinstance(rec.get("path"), str) and isinstance(rec.get("sha256"), str)):
            raise ValueError(f"sources: malformed files[] record {rec!r}")
        if rec["path"] in index:
            raise ValueError(f"sources: duplicate files[] path {rec['path']}")
        index[rec["path"]] = rec["sha256"]
    return index


def _read_map(data: bytes) -> dict:
    with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
        im.verify()
    with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
        return dict(size=list(im.size), mode=im.mode)


def _map_reasons(role: str, info: dict) -> list[str]:
    width, height = info["size"]
    reasons = []
    if width != height or width not in VPM_SIZES:
        reasons.append(f"{role} map size {width}x{height} is not a VPM 2048 or 4096 square")
    allowed = ("RGB", "RGBA") if role == "Diffuse" else ("RGB",)
    if info["mode"] not in allowed:
        reasons.append(f"{role} map mode {info['mode']} not in {list(allowed)}")
    return reasons


def _scale(tile, map_px: int | None) -> dict:
    """The v012 formula with explicit inputs; px values only from a verified Diffuse width."""
    out = tile.model_dump()
    if tile.kind == "course":
        course = tile.floor_height_mm / tile.floor_course_count
        repeat = course * tile.tile_course_count
        out.update(course_mm=course, repeat_mm=repeat, pattern_width_mm=repeat / tile.tile_unit_count)
        if map_px:
            out.update(joint_mm=repeat * tile.joint_px / map_px)
    if map_px:
        out.update(map_px=map_px, pixels_per_m=map_px * 1000 / out["repeat_mm"])
    return out


def _digest(payload) -> str:
    text = json.dumps(payload, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def build_texture_schedule(request: TextureScheduleRequest, *, approval: str | None = None,
                           verify_ids: IDVerifier = run_material_ids,
                           pinned: dict[str, Path] | None = None) -> dict:
    """Schedule every accepted working ID or name why it stops before UV.

    `verify_ids` is the shared #2375 verifier, called at the start and again at the end; a
    caller-supplied ID result is never authority. `pinned` names extra files (the request) that
    must not alias or change during the run. Writes nothing.
    """
    errors: list[str] = []
    result: dict = dict(schema="agr-texture-schedule-result/1", status="fail", scope=request.scope.model_dump(),
                  errors=errors, ids=None, sources_sha256=None, rows=[], schedule_sha256=None,
                  approval_ref=None, uv_allowed=False)
    try:
        ids = verify_ids(request.ids.request, request.ids.receipt)
        if (not isinstance(ids, dict) or ids.get("schema") != "agr-material-ids-result/1"
                or ids.get("status") != "pass" or ids.get("scope") != result["scope"]):
            detail = "; ".join(ids.get("errors") or []) if isinstance(ids, dict) else repr(ids)
            errors.append(f"ids: no current accepted working ID set for this scope ({detail or 'not pass'})")
            return result
        result["ids"] = dict(hashes=ids["hashes"], approval_ref=ids["approval_ref"])
        accepted = _accepted_ids(ids, errors)

        listed_maps = {}
        for row in request.rows:
            for role in MAP_ROLES:
                path = getattr(row.maps, role)
                if path is not None:
                    listed_maps[f"map {row.working_id}.{role}"] = path
        paths = {"sources": Path(request.sources).absolute(), "id request": Path(request.ids.request).absolute(),
                 "id receipt": Path(request.ids.receipt).absolute()}
        paths |= {key: p.absolute() for key, p in (pinned or {}).items()}
        if approval is not None:
            paths["approval"] = Path(approval).absolute()
        paths |= {label: Path(path) for label, path in listed_maps.items()}
        digests, payloads, identities = snapshot_inputs(paths, load=True, stream_only={"scene"})  # raises on alias / unreadable
        owners = {digest: f"ID evidence {role}" for role, digest in ids["hashes"].items()}
        for label, digest in digests.items():
            if digest in owners:
                errors.append(f"{label}: same bytes as {owners[digest]}")
            owners.setdefault(digest, label)
        result["sources_sha256"] = digests["sources"]
        index = _manifest(payloads["sources"], request.scope.job_id)

        out_rows: list[dict] = []
        result["rows"] = out_rows
        rows_by_id = defaultdict(list)
        for row in request.rows:
            rows_by_id[row.working_id].append(row)
        for wid in sorted(set(rows_by_id) - set(accepted)):
            errors.append(f"{wid}: schedule row for a working ID outside the accepted set")
        for wid in sorted(accepted):
            ids_entry = accepted[wid]
            rows = rows_by_id.get(wid, [])
            record: dict = dict(working_id=wid, library_ids=sorted(ids_entry["library_ids"]),
                          roles=sorted(ids_entry["roles"]), face_count=ids_entry["faces"], finish=None,
                          disposition="unresolved", maps={r: None for r in MAP_ROLES}, tile=None, phase=None)
            reasons: list[str] = []
            record["reasons"] = reasons
            out_maps: dict = record["maps"]
            if len(rows) != 1:
                reasons.append("no schedule row" if not rows else "duplicate schedule rows")
            else:
                row = rows[0]
                record.update(finish=row.finish, phase=row.phase)
                if ids_entry["library_ids"] != {row.library_id}:
                    reasons.append(f"library ID {row.library_id} is not the accepted "
                                   f"{sorted(ids_entry['library_ids'])}")
                maps = {r: getattr(row.maps, r) for r in MAP_ROLES}
                if row.disposition == "untextured":
                    if ids_entry["roles"] != {"glass"}:
                        reasons.append(f"untextured is only for glass, faces are {sorted(ids_entry['roles'])}")
                    if any(maps.values()) or row.tile is not None:
                        reasons.append("untextured row carries maps or a tile")
                else:
                    infos = {}
                    for role, path in maps.items():
                        label = f"map {wid}.{role}"
                        if path is None:
                            reasons.append(f"{role} map missing")
                        elif path not in index:
                            reasons.append(f"{role} map not listed in sources.json: {path}")
                        elif index[path] != digests[label]:
                            reasons.append(f"{role} map sha256 {digests[label]} != listed {index[path]}")
                        else:
                            try:
                                infos[role] = _read_map(payloads[label])
                            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
                                reasons.append(f"{role} map unreadable as PNG ({type(exc).__name__})")
                                continue
                            reasons += _map_reasons(role, infos[role])
                            out_maps[role] = dict(path=path, sha256=digests[label], **infos[role])
                    diffuse = infos.get("Diffuse")
                    for role in ("ERM", "Normal"):
                        if diffuse and role in infos and infos[role]["size"][0] > diffuse["size"][0]:
                            reasons.append(f"{role} map larger than Diffuse")
                    if row.tile is None:
                        reasons.append("tile size missing")
                    else:
                        if row.tile.basis != "approved":
                            reasons.append(f"tile scale is a {row.tile.basis}, not an approved scale")
                        record["tile"] = _scale(row.tile, diffuse["size"][0] if diffuse else None)
                    if row.phase is None:
                        reasons.append("phase missing")
                if not reasons:
                    record["disposition"] = "scheduled" if row.disposition == "textured" else "untextured"
            errors += [f"{wid}: {reason}" for reason in reasons]
            out_rows.append(record)

        result["schedule_sha256"] = _digest(dict(scope=result["scope"], ids=result["ids"],
                                                 sources_sha256=result["sources_sha256"], rows=result["rows"]))
        review = None
        if approval is not None:
            review = ScheduleReview.model_validate(_tools()[0].parse(payloads["approval"].decode("utf-8")))
        if verify_ids(request.ids.request, request.ids.receipt) != ids:
            errors.append("ids: accepted working ID evidence changed during the schedule")
        after, _, after_identities = snapshot_inputs(paths)
        for label, digest in digests.items():
            if after[label] != digest or after_identities[label] != identities[label]:
                errors.append(f"{label}: input changed during the schedule")
        if errors:
            return result
        if review is None:
            result["status"] = "needs_human"
            errors.append("missing current project approval of the whole texture schedule; stop before UV")
        elif (review.status, review.decision, review.coverage) != ("project", "accept", "whole"):
            errors.append(f"approval: {review.status}/{review.decision}/{review.coverage} is not project/accept/whole")
        elif review.scope.model_dump() != result["scope"] or review.schedule_sha256 != result["schedule_sha256"]:
            errors.append("approval: stale schedule digest or mismatched scope/version")
        else:
            result.update(status="pass", approval_ref=review.approval_ref, uv_allowed=True)
    except (OSError, ValueError, TypeError, KeyError) as exc:  # ValidationError, UnicodeError are ValueErrors
        errors.append(one_line_error("error", exc))
    if errors and result["status"] == "pass":
        result.update(status="fail", approval_ref=None, uv_allowed=False)
    return result


def _failure(errors) -> dict:
    return dict(schema="agr-texture-schedule-result/1", status="fail", scope=None, errors=errors, ids=None,
                sources_sha256=None, rows=[], schedule_sha256=None, approval_ref=None, uv_allowed=False)


def _run(request: str, approval: str | None) -> tuple[int, dict]:
    try:
        request_path = Path(request).absolute()
        _, payloads, _ = snapshot_inputs({"request": request_path}, load=True)
        raw = _tools()[0].parse(payloads["request"].decode("utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("expected a JSON object")
        raw = dict(raw)
        base = request_path.parent
        if isinstance(raw.get("sources"), str) and raw["sources"].strip():
            raw["sources"] = str(base / raw["sources"])
        if isinstance(raw.get("ids"), dict):
            raw["ids"] = {k: str(base / v) if isinstance(v, str) and v.strip() else v for k, v in raw["ids"].items()}
        parsed = TextureScheduleRequest.model_validate(raw)
    except (OSError, ValueError, TypeError) as exc:
        return 2, _failure([one_line_error("request", exc)])
    result = build_texture_schedule(parsed, approval=approval, pinned={"request": request_path})
    return (0 if result["status"] == "pass" else 1), result


def run_texture_schedule(request: str, approval: str | None = None) -> dict:
    """The one shared call behind `agr texture-schedule` and MCP `agr_oks_texture_schedule`."""
    return _run(request, approval)[1]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="agr texture-schedule", description=(
        "Read-only OKS VPM texture schedule over the accepted working ID set: prints one JSON result; "
        "exit 0 only for pass, 1 for fail or needs_human, 2 for an invalid request."))
    parser.add_argument("request", help="TextureScheduleRequest JSON: scope, ids {request, receipt}, sources, rows "
                                        "(ids/sources paths relative to the request file)")
    parser.add_argument("--approval", help="accepted schedule receipt (agr-texture-schedule-project-review/1); "
                                           "without it a complete schedule is needs_human (awaiting project approval)")
    args = parser.parse_args(argv)
    code, result = _run(args.request, args.approval)
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return code
