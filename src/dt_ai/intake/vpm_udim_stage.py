"""new-case: OKS VPM UDIM stage over the accepted #2377 UV master: Max preview, button apply, fresh-result check (#2378).

The existing AGR Tools stage 5-6 route, kept as is (D213, Artem 2026-12-09 «Принимаю»):

1. phase `preview` (no `result` in the request): re-verifies the approved texture schedule (#2376 core) and the
   #2377 UV report and master bytes, then asks the pinned open 3ds Max for the existing `vpm.build` preview through
   the shared MCP v2 catalogue (`agr_mcp.catalog.Catalogue.preview`, the same call as `agr_op_preview`) with
   `projected_ids = []`: every face keeps the #2377 unwrap (no re-projection), the UDIM layout is numbered
   1001.. per body mesh (D209) and the declared MainGlass ids go to their own object in 1001 (D221). A clean
   preview answers `needs_human`: the apply is the vpm.build button in the AGR Tools panel/dock, never this call.
   A missing or unreachable Max is `fail` with `dcc = "unavailable"`, never a material result.
2. phase `result` (the request names `result`): checks the fresh output of that button apply offline: its
   `vpm_table.json` (the apply's own file step) must carry exactly the previewed options, dense UDIM tables per
   body mesh, MainGlass ids only in 1001 and every scoped working ID; the twinqa VPM report of the export must
   be for the export's current bytes with stage V009 `pass` (not_run, review or missing is fail). Only then `pass`.

Everything is read-only: inputs are hashed before and after, two roles may not be one file, nothing is written.
Public entry points: `agr vpm-udim REQUEST.json` and the MCP tool `agr_oks_vpm_udim`; both call `run_vpm_udim`.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Annotated

from pydantic import Field

from dt_ai.intake.material_ids import MaterialIDScope, Text, _one_line, _snapshot, _Strict
from dt_ai.intake.texture_schedule import run_texture_schedule
from dt_ai.intake.vpm_uv_stage import ScheduleEvidence

SCHEMA = "agr-vpm-udim-result/1"
UV_SCHEMA = "agr-vpm-uv-result/1"
OP = "vpm.build"
FIRST_UDIM = 1001
ROOT = Path(__file__).resolve().parents[3]
LibraryID = Annotated[int, Field(ge=1, le=1000)]
Handle = Annotated[int, Field(ge=1)]
# vpm_core.options keys that fix the layout; out_dir / library_path / map_dir are where the button writes
COMPARED = ("grid_zero_m", "step_m", "tile_px", "projected_ids", "glass_ids", "unroll", "address", "period_by_id",
            "texel_px_per_m")


class MaxTarget(_Strict):
    """The exact saved working copy open in the pinned Max and the node handles of the scoped meshes."""

    scene: Text
    handles: list[Handle] = Field(min_length=1)


class ResultEvidence(_Strict):
    """The fresh output of the vpm.build button apply and the V009 report of its scoped export."""

    table: Text
    export: Text
    v009: Text


class VpmUdimRequest(_Strict):
    scope: MaterialIDScope
    schedule: ScheduleEvidence
    uv_report: Text
    max: MaxTarget
    address: Text
    glass_ids: list[LibraryID]
    result: ResultEvidence | None = None


ScheduleVerifier = Callable[[str, str], dict]
Preview = Callable[..., tuple[dict, dict]]


class MaxUnavailable(RuntimeError):
    """Max could not be asked at all (no pinned pid, pipe, timeout): not a material result."""


@cache
def _vpm_core():
    """AGR Tools' pure vpm.build option rules, loaded without the Max adapter (one implementation)."""
    path = ROOT / "adapters/max/agr_tools/vpm_core.py"
    spec = importlib.util.spec_from_file_location("_agr_vpm_udim_vpm_core", path)
    if spec is None or spec.loader is None:
        raise ValueError("AGR Tools vpm_core unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def max_preview(scene: str, handles: list[int], options: dict, *, transport=None, store=None) -> tuple[dict, dict]:
    """The existing MCP v2 preview of vpm.build in the pinned open Max (same call as `agr_op_preview`)."""
    from agr_mcp import catalog as v2
    from agr_mcp.max_pipe import MaxError
    from agr_mcp.preview_store import PreviewStore

    cat = v2.Catalogue(v2.load_plan(), store or PreviewStore(), transport)
    try:
        out = cat.preview(OP, {"scene": scene, "handles": list(handles), "options": options})
    except MaxError as exc:
        if exc.payload:  # the bridge answered: Max ran and refused (scene_mismatch, stale, error)
            raise ValueError(f"max refused: {exc.args[0]}") from None
        raise MaxUnavailable(str(exc)) from None
    return out.result, out.meta


def _base(request: VpmUdimRequest | None) -> dict:
    return dict(schema=SCHEMA, status="fail", phase=None if request is None else (
        "result" if request.result else "preview"), scope=request.scope.model_dump() if request else None,
        errors=[], dcc=None, uv_master=None, options=None, preview=None, result=None, next_actions=[])


def _json(data: bytes, what: str):
    def reject(value):
        raise ValueError(f"{what}: non-finite number {value}")
    try:
        return json.loads(data.decode("utf-8"), parse_constant=reject)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{what}: not JSON ({exc})") from None


def _read(path: Path, digest: str, what: str):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{what}: changed while being read")
    return _json(data, what)


def _dense(values) -> bool:
    tiles = sorted(set(values))
    return bool(tiles) and tiles == list(range(FIRST_UDIM, FIRST_UDIM + len(tiles))) and len(tiles) == len(values)


def _udim_rows(rows: list, glass: set[int], working: set[int], errors: list, what: str) -> None:
    """Numbered sets per mesh: body 1001..N dense (D209), MainGlass ids only 1001 (D221), nothing dropped."""
    seen_glass, seen_work = set(), set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("udim_table"), dict) or row.get("part") not in (
                "body", "glass"):
            errors.append(f"{what}: malformed mesh row {row!r:.120}")
            continue
        name, table = row.get("object"), row["udim_table"]
        try:
            ids = {int(k) for k in table}
        except (TypeError, ValueError):
            errors.append(f"{what} {name}: udim_table keys are not library ids")
            continue
        values = list(table.values())
        if any(isinstance(v, bool) or not isinstance(v, int) for v in values):
            errors.append(f"{what} {name}: udim_table values are not UDIM numbers")
            continue
        if row["part"] == "glass":
            seen_glass |= ids
            if set(values) != {FIRST_UDIM} or not ids <= glass:
                errors.append(f"{what} {name}: MainGlass must hold only declared glass ids in {FIRST_UDIM} "
                              f"(got {sorted(table.items())})")
        else:
            seen_work |= ids
            if ids & glass:
                errors.append(f"{what} {name}: glass ids {sorted(ids & glass)} left on the body mesh")
            if not _dense(values):
                errors.append(f"{what} {name}: body UDIM numbering {sorted(values)} is not {FIRST_UDIM}.. without "
                              "gaps or duplicates (D209)")
    for wid in sorted(glass - seen_glass):
        errors.append(f"{what}: MainGlass id {wid} is in no glass part")
    for wid in sorted(working - seen_work):
        errors.append(f"{what}: scoped working ID {wid} is in no body UDIM table")


def _check_preview(report, meta: dict, request: VpmUdimRequest, expected: dict, working: set[int],
                   errors: list) -> dict | None:
    if not isinstance(report, dict) or report.get("tool") != OP:
        errors.append("preview: no vpm.build report from Max")
        return None
    plan = report.get("plan") if isinstance(report.get("plan"), dict) else {}
    if report.get("status") != "pass":
        bad = [f"{o.get('name')}: {[f.get('code') for f in o.get('findings') or []]}" for o in
               report.get("objects") or [] if isinstance(o, dict) and o.get("findings")]
        errors.append(f"preview: status {report.get('status')} ({'; '.join(bad) or 'no findings listed'})")
    if plan.get("mode") != "preview" or not plan.get("hash"):
        errors.append("preview: report is not a hashed preview")
    doc = meta.get("doc")
    if not isinstance(doc, str) or os.path.normcase(os.path.abspath(doc)) != os.path.normcase(
            os.path.abspath(request.max.scene)):
        errors.append(f"preview: Max answered for document {doc!r}, not {request.max.scene}")
    keys = sorted(o.get("key") for o in report.get("objects") or [] if isinstance(o, dict))
    if keys != sorted(request.max.handles):
        errors.append(f"preview: measured handles {keys} != requested {sorted(request.max.handles)}")
    for item in plan.get("skipped") or []:
        errors.append(f"preview: skipped {item.get('item') if isinstance(item, dict) else item}: "
                      f"{item.get('reason') if isinstance(item, dict) else ''}")
    options = plan.get("options")
    if not isinstance(options, dict) or {k: options.get(k) for k in COMPARED} != {k: expected[k] for k in COMPARED}:
        errors.append("preview: Max used other vpm.build options than requested")
    done = plan.get("done") if isinstance(plan.get("done"), list) else []
    for part in done:
        if isinstance(part, dict) and (part.get("projected_faces") != 0 or part.get("kept_uv_faces") !=
                                       part.get("faces_in")):
            errors.append(f"preview {part.get('object')}: re-projects UV ({part.get('projected_faces')} faces); "
                          "the #2377 unwrap must be kept")
    _udim_rows(done, set(request.glass_ids), working, errors, "preview")
    return dict(preview_id=meta.get("preview_id"), plan_hash=plan.get("hash"), state_hash=plan.get("state_hash"),
                doc=doc, runtime_version=meta.get("runtime_version"),
                parts=[{k: p.get(k) for k in ("object", "part", "udim_table", "tiles")} for p in done
                       if isinstance(p, dict)])


def _check_v009(report: dict, export_sha: str, errors: list) -> dict:
    from twinqa.report import read_stored_report

    try:
        old = read_stored_report(json.dumps(report).encode("utf-8"))
    except ValueError as exc:
        errors.append(_one_line("v009 report", exc))
        return {}
    if old.get("profile") != "vpm":
        errors.append(f"v009 report: profile {old.get('profile')} is not vpm")
    if old["target_sha256"] != export_sha:
        errors.append("v009 report: measured other bytes than the export now (stale)")
    stages = {s.get("id"): s for s in old.get("stages") or []}
    v009 = stages.get("V009")
    statuses = sorted({f.get("status") for f in (v009 or {}).get("findings") or []})
    if v009 is None or not statuses or statuses != ["pass"]:
        errors.append(f"v009 report: V009 is not measured pass ({statuses or 'missing'}); not_run/review is not "
                      "success")
    return dict(target_sha256=old["target_sha256"], v009=statuses)


def _expected_options(request: VpmUdimRequest, schedule: dict, working: list[int], errors: list) -> dict | None:
    glass = request.glass_ids
    if len(set(request.max.handles)) != len(request.max.handles):
        errors.append("max.handles: duplicate entries")
    if len(set(glass)) != len(glass):
        errors.append("glass_ids: duplicate entries")
    if set(glass) & set(working):
        errors.append(f"glass_ids {sorted(set(glass) & set(working))} are UV-scoped working IDs")
    rows = {row.get("working_id"): row for row in schedule.get("rows") or [] if isinstance(row, dict)}
    period = {}
    for wid in working:
        row = rows.get(wid)
        repeat = ((row or {}).get("tile") or {}).get("repeat_mm")
        if row is None or row.get("disposition") != "scheduled" or isinstance(repeat, bool) or not isinstance(
                repeat, (int, float)) or not math.isfinite(repeat) or repeat <= 0:
            errors.append(f"working ID {wid}: no scheduled finite positive repeat_mm in the approved schedule")
            continue
        period[str(wid)] = repeat / 1000.0
    if errors:
        return None
    return _vpm_core().options(dict(address=request.address, projected_ids=[], glass_ids=sorted(glass),
                                    period_by_id=period))


def build_vpm_udim(request: VpmUdimRequest, *, verify_schedule: ScheduleVerifier | None = None,
                   preview: Preview | None = None, pinned: dict[str, Path] | None = None) -> dict:
    """Preview (needs_human) or fresh-result check (pass) of the OKS VPM UDIM stage; writes nothing."""
    verify_schedule = verify_schedule or run_texture_schedule
    preview = preview or max_preview
    result = _base(request)
    errors: list = result["errors"]
    try:
        sched_req, sched_app = request.schedule.request, request.schedule.approval
        schedule = verify_schedule(sched_req, sched_app)
        if (not isinstance(schedule, dict) or schedule.get("status") != "pass" or not schedule.get("uv_allowed")
                or schedule.get("scope") != result["scope"]):
            status = schedule.get("status") if isinstance(schedule, dict) else None
            errors.append(f"schedule: no approved texture schedule for this scope ({status})")
            return result
        uv_path = Path(request.uv_report).absolute()
        uv_digest = _snapshot({"uv report": uv_path})[0]["uv report"]
        uv = _read(uv_path, uv_digest, "uv report")
        master = uv.get("master") if isinstance(uv, dict) else None
        working = uv.get("working_ids") if isinstance(uv, dict) else None
        if (not isinstance(uv, dict) or uv.get("schema") != UV_SCHEMA or uv.get("status") != "pass"
                or uv.get("udim_assigned") is not False or not isinstance(master, dict)
                or not isinstance(master.get("path"), str) or not isinstance(working, list) or not working
                or any(isinstance(w, bool) or not isinstance(w, int) for w in working)):
            errors.append("uv report: not a passing #2377 UV master report")
            return result
        if uv.get("scope") != result["scope"]:
            errors.append("uv report: other scope than the request")
            return result
        if uv.get("schedule") != dict(schedule_sha256=schedule.get("schedule_sha256"),
                                      approval_ref=schedule.get("approval_ref")):
            errors.append("uv report: made under another texture schedule than the approved one now (stale)")
            return result
        paths = {"schedule request": Path(sched_req).absolute(), "schedule approval": Path(sched_app).absolute(),
                 "uv report": uv_path, "uv master": Path(master["path"]).absolute(),
                 "max scene": Path(request.max.scene).absolute()}
        if request.result:
            paths |= {"result table": Path(request.result.table).absolute(),
                      "export": Path(request.result.export).absolute(),
                      "v009 report": Path(request.result.v009).absolute()}
        paths |= {k: p.absolute() for k, p in (pinned or {}).items()}
        digests, _, identities = _snapshot(paths)
        if digests["uv master"] != master.get("sha256"):
            errors.append("uv master: bytes are not the accepted #2377 master (stale or replaced)")
            return result
        if digests["uv report"] != uv_digest:
            errors.append("uv report: changed while being read")
            return result
        result["uv_master"] = dict(path=str(paths["uv master"]), sha256=digests["uv master"], working_ids=working)
        if paths["max scene"].suffix.lower() != ".max":
            errors.append(f"max scene: expected the saved .max working copy, got {paths['max scene'].name}")
            return result
        expected = _expected_options(request, schedule, sorted(working), errors)
        if expected is None:
            return result
        result["options"] = {k: expected[k] for k in COMPARED}

        if request.result is None:
            try:
                report, meta = preview(str(paths["max scene"]), request.max.handles,
                                       {k: expected[k] for k in ("address", "projected_ids", "glass_ids",
                                                                 "period_by_id")})
            except MaxUnavailable as exc:
                result["dcc"] = "unavailable"
                errors.append(_one_line("max unavailable", exc) + "; nothing was previewed, this is no result")
                return result
            except ValueError as exc:
                if str(exc).startswith("max refused"):
                    result["dcc"] = "max-live"
                raise
            result["dcc"] = "max-live"
            result["preview"] = _check_preview(report, meta if isinstance(meta, dict) else {}, request, expected,
                                               set(working), errors)
        else:
            table = _read(paths["result table"], digests["result table"], "result table")
            stamp = {k: paths[k].stat().st_mtime_ns for k in ("uv master", "result table", "export")}
            if not isinstance(table, dict) or table.get("tool") != OP or table.get("schema") != 1:
                errors.append("result table: not a vpm.build vpm_table.json")
                return result
            scene = table.get("scene")
            if not isinstance(scene, str) or os.path.normcase(os.path.abspath(scene)) != os.path.normcase(
                    str(paths["max scene"])):
                errors.append(f"result table: built in {scene!r}, not the requested Max copy")
            opts = table.get("options")
            if not isinstance(opts, dict) or {k: opts.get(k) for k in COMPARED} != result["options"]:
                errors.append("result table: applied with other options than the previewed ones")
            rows = table.get("meshes") if isinstance(table.get("meshes"), list) else []
            if not rows:
                errors.append("result table: no meshes")
            for row in rows:
                if isinstance(row, dict) and not (isinstance(row.get("copy"), str) and row["copy"]):
                    errors.append(f"result table {row.get('object')}: no built copy (not applied)")
            _udim_rows(rows, set(request.glass_ids), set(working), errors, "result table")
            if not stamp["uv master"] <= stamp["result table"] <= stamp["export"]:
                errors.append("result: table/export are older than the accepted UV master or each other (stale)")
            v009 = _check_v009(_read(paths["v009 report"], digests["v009 report"], "v009 report"),
                               digests["export"], errors)
            result["result"] = dict(table_sha256=digests["result table"], export_sha256=digests["export"],
                                    meshes=len(rows), **v009)

        after, _, after_ids = _snapshot(paths)
        for label, digest in digests.items():
            if after[label] != digest or after_ids[label] != identities[label]:
                errors.append(f"{label}: input changed during the run")
        if verify_schedule(sched_req, sched_app) != schedule:
            errors.append("schedule: approved texture schedule changed during the run")
        if errors:
            return result
        if request.result is None:
            result["status"] = "needs_human"
            result["next_actions"] = [
                f"needs_human: the user applies '{OP}' (Сборка ВПМ) with its button in the AGR Tools panel/dock "
                f"on {paths['max scene']} with exactly these options; chat confirmation does not count (D213)",
                "then rerun with result {table: <new vpm_table.json>, export: <scoped FBX>, v009: <twinqa vpm "
                "report of that FBX>}"]
        else:
            result["status"] = "pass"
    except (OSError, ValueError, TypeError, KeyError) as exc:
        errors.append(_one_line("error", exc))
    finally:
        if errors and result["status"] != "fail":
            result["status"] = "fail"
    return result


def _run(request: str, *, preview: Preview | None = None) -> tuple[int, dict]:
    try:
        request_path = Path(request).absolute()
        _, payloads, _ = _snapshot({"request": request_path}, load=True)
        raw = _json(payloads["request"], "request")
        if not isinstance(raw, dict):
            raise ValueError("expected a JSON object")
        raw, base = dict(raw), request_path.parent

        def rel(value):
            return str(base / value) if isinstance(value, str) and value.strip() else value
        if "uv_report" in raw:
            raw["uv_report"] = rel(raw["uv_report"])
        for key in ("schedule", "result", "max"):
            if isinstance(raw.get(key), dict):
                raw[key] = {k: rel(v) if k != "handles" else v for k, v in raw[key].items()}
        parsed = VpmUdimRequest.model_validate(raw)
    except (OSError, ValueError, TypeError) as exc:
        failure = _base(None)
        failure["errors"].append(_one_line("request", exc))
        return 2, failure
    result = build_vpm_udim(parsed, pinned={"request": request_path}, preview=preview)
    return (0 if result["status"] == "pass" else 1), result


def run_vpm_udim(request: str, *, transport=None, store=None) -> dict:
    """The one shared call behind `agr vpm-udim` and MCP `agr_oks_vpm_udim`."""
    def preview(scene, handles, options):
        return max_preview(scene, handles, options, transport=transport, store=store)
    return _run(request, preview=preview)[1]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="agr vpm-udim", description=(
        "OKS VPM UDIM layout/maps over the accepted #2377 UV master (AGR Tools vpm.build, keep UV). Without "
        "`result` in the request: Max preview -> needs_human (apply = the button in AGR Tools, D213). With "
        "`result`: checks the fresh vpm_table.json + V009 report -> pass. Prints one JSON result; exit 0 only for "
        "pass, 1 for fail or needs_human (missing Max: fail, dcc=unavailable), 2 for an invalid request. Writes "
        "nothing."))
    parser.add_argument("request", help="VpmUdimRequest JSON: scope, schedule {request, approval}, uv_report, "
                                        "max {scene, handles}, address, glass_ids, optional result {table, export, "
                                        "v009} (paths relative to the request file)")
    args = parser.parse_args(argv)
    code, result = _run(args.request)
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return code
