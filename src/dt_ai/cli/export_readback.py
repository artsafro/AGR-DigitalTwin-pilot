"""new-case: OKS VPM export readback on the actual delivery FBX (#2380), one core for CLI and MCP.

`agr export-readback REQUEST.json` and the MCP tool `agr_oks_export_readback` both call `run_export_readback`.
No second implementation and no second producer contract; the existing stage pieces are called as they are:

- `agr export-meta check` core (`adapters/max/agr_tools/export_meta.load_meta`) on the producer's export_meta;
- `tools/blender/fbx_readback.py` in a fresh factory Blender (`twinqa.scene.readback`), judged by the existing
  VPM OKS scene checks (`twinqa.scene.scene_findings(kind="vpm", role="oks")`, V013 with the export_meta record);
- `dt qa xview --profile VPM-OKS` (`dt_ai.ops.xview_gate.run`), its report checked like `agr delivery-export`.

Binding to exact bytes, scope and applied transform (read from the producers' own records, #2370/#2378):

- the export_meta written by the exporter (`record_export`) must name the delivery FBX in `exported_sha256` with
  its current SHA-256, profile `vpm`, no Methods-only `delivery: false` marker, and an `fbx_records` entry for these
  bytes whose `bounds_m` is the applied export-frame transform: all 6 coordinates of the read-back render bounds
  must match it within the exclusive 1 mm budget (V013 compares Z only; #2409 round 1);
- the #2378 `agr vpm-udim` result (`agr-vpm-udim-result/1`) must be `pass` for the same scope and for these bytes
  (`result.export_sha256`) with V009 `pass`; it is the only source of V009 here;
- `$JOB/job.yaml` must carry the scope's `job_id` and `run_id`; the work FBX must be a different, non-empty file.

Unmeasured readback findings fail, except the closed `DEFERRED` list (evidence owned by another stage), which is
reported in `readback.deferred` with its owner and never hidden. Evidence problems fail before any DCC launch. A missing Blender is `fail` (dcc=unavailable), never pass. Any fail or
unmeasured check is `fail`; a `review` finding is `needs_human`. Exit 0 only for `pass`, 1 for fail/needs_human,
2 for an invalid request. Inputs are hashed before and after and never written; the command writes nothing (the
xView report lives in a temporary directory). Recording the job's `export_readback` gate stays with the caller.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import re
import tempfile
from fractions import Fraction
from pathlib import Path

from dt_ai.core.io import one_line_error, snapshot_inputs
from dt_ai.core.provenance import StrictEvidence, Text
from dt_ai.intake.material_ids import MaterialIDScope
from twinqa.profiles import load_profiles
from twinqa.scene import find_blender, readback, scene_findings

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = "agr-export-readback-result/1"
UDIM_SCHEMA = "agr-vpm-udim-result/1"
DELIVERY_NAME = re.compile(r"SM_[A-Za-z0-9_]+\.fbx")
# Stages of the VPM OKS scene judge that must report at least one finding for a pass.
REQUIRED_STAGES = ("V002", "V003", "V004", "V005", "V010", "V013")
_UDIM = "udim_report: #2378 V009 pass for these exact bytes (archive Diffuse sides are measured there)"
# Closed list of readback findings whose evidence is outside this stage. Only their `not_run` is accepted, and each
# is reported in `deferred` with its owner; a `fail` or `review` of the same finding still counts, and any other
# unmeasured finding fails the readback.
DEFERRED = {
    ("V009", "texel density per polygon"): _UDIM,
    ("V009", "texel density"): _UDIM,
    ("V009", "texel density upper"): _UDIM,
    ("V008", "UV outside UDIM tile"): "package validation (`agr validate` on the VPM archive): needs the archive "
                                      "Diffuse sides; UDIM numbering itself is checked by the #2378 result",
    ("V010", "UCX coverage and offsets"): "ucx-oks stage: V016 needs the facade grade and a target/clearance overlay",
    ("V013", "MSK-77 point"): "package stage: GeoJSON point vs survey coordinates and project zero",
}
ROLES = ("job", "export meta", "delivery fbx", "work fbx", "udim report")
XVIEW_TIMEOUT = 1800
# Exclusive budget for each of the 6 render-bounds coordinates vs the recorded applied transform (V013's 1 mm).
TRANSFORM_TOL_M = Fraction(1, 1000)
READBACK_TIMEOUT = 900


class ExportReadbackRequest(StrictEvidence):
    """Explicit scope plus the exact files of this run (paths relative to the request file)."""

    scope: MaterialIDScope
    job: Text
    export_meta: Text
    delivery_fbx: Text
    work_fbx: Text
    udim_report: Text


def _find_blender():
    return find_blender()


def _readback(path: Path, blender: str) -> dict:
    return readback(path, blender, timeout=READBACK_TIMEOUT)


def _judge(rb: dict, record: dict) -> dict:
    return scene_findings(rb, "vpm", "oks", load_profiles().profile("vpm"), export_meta=record)


def _xview(path: Path, blender: str) -> dict:
    from dt_ai.ops.xview_gate import run

    with tempfile.TemporaryDirectory(prefix="agr-export-readback-") as work:
        return run(path, Path(work) / "xview.json", profile="VPM-OKS", blender=blender, timeout=XVIEW_TIMEOUT)


def _export_meta_core():
    """The `agr export-meta check` owner, loaded by path (the console entry point may run outside the checkout)."""
    spec = importlib.util.spec_from_file_location("agr_export_readback_export_meta",
                                                  ROOT / "adapters/max/agr_tools/export_meta.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("export_meta core could not be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _non_finite(value):
    raise ValueError(f"non-finite number {value}")


def _json(data: bytes, what: str):
    def reject(value):
        raise ValueError(f"{what}: non-finite number {value}")
    try:
        return json.loads(data.decode("utf-8"), parse_constant=reject)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{what}: not JSON ({exc})") from None


def _base(request: ExportReadbackRequest | None) -> dict:
    return dict(schema=SCHEMA, status="fail", scope=request.scope.model_dump() if request else None, errors=[],
                dcc=None, inputs=None, transform=None, udim=None, readback=None, xview=None,
                checks={name: "not_run" for name in ("export_meta", "udim_report", "readback", "xview")})


def _check_job(data: bytes, scope: MaterialIDScope, errors: list) -> None:
    from dt_ai.procedure import read_evidence_yaml

    job = read_evidence_yaml(data)
    if not isinstance(job, dict) or job.get("job_id") != scope.job_id or job.get("run_id") != scope.run_id:
        got = (job.get("job_id"), job.get("run_id")) if isinstance(job, dict) else None
        errors.append(f"job: job.yaml job_id/run_id {got} are not the scope ({scope.job_id}, {scope.run_id})")


def _check_meta(path: Path, data: bytes, paths: dict, digests: dict, result: dict, errors: list) -> dict | None:
    owner = _export_meta_core()
    name, work = paths["delivery fbx"].name, paths["work fbx"].name
    try:
        meta = owner.validate_meta(json.loads(data.decode("utf-8"), object_pairs_hook=owner.unique_object,
                                              parse_constant=_non_finite))
    except (ValueError, UnicodeDecodeError) as exc:
        errors.append(one_line_error(f"export meta: `agr export-meta check {path}` refused", exc))
        return None
    before = len(errors)
    if meta.get("profile") != "vpm":
        errors.append(f"export meta: profile {meta.get('profile')!r}, expected 'vpm' for an OKS VPM delivery")
    if "delivery" in meta:
        errors.append("export meta: Methods-only delivery: false marker; this export is never a delivery (#2025)")
    hashes = meta.get("exported_sha256")
    if not isinstance(hashes, dict) or hashes.get(name) != digests["delivery fbx"]:
        got = hashes.get(name) if isinstance(hashes, dict) else None
        errors.append(f"export meta: exported_sha256 does not bind {name} {digests['delivery fbx'][:12]} "
                      f"(recorded {str(got)[:12]}); stale or other export")
    if isinstance(hashes, dict) and work in hashes and hashes[work] != digests["work fbx"]:
        errors.append(f"work fbx: export meta records {work} as {hashes[work][:12]}, now {digests['work fbx'][:12]}")
    records = meta.get("fbx_records")
    record = records.get(name) if isinstance(records, dict) else None
    if record is None:
        errors.append(f"export meta: no fbx_records entry for {name}; the applied export transform (bounds_m) is "
                      "unverified")
    elif record.get("fbx_sha256") != digests["delivery fbx"]:
        errors.append(f"export meta: fbx_records.{name} is for {record['fbx_sha256'][:12]}, not these bytes")
    if isinstance(records, dict) and work in records and records[work].get("fbx_sha256") != digests["work fbx"]:
        errors.append(f"work fbx: export meta fbx_records.{work} is for other bytes")
    result["transform"] = dict(export_meta_bounds_m=record.get("bounds_m") if isinstance(record, dict) else None,
                               pivot_revit_internal_m=meta.get("pivot_revit_internal_m"),
                               bbox_after_pivot=meta.get("bbox_after_pivot"), readback_bounds_m=None,
                               fbx_units=None)
    result["checks"]["export_meta"] = "fail" if len(errors) > before else "pass"
    return record if len(errors) == before else None


def _check_udim(data: bytes, scope: MaterialIDScope, digest: str, result: dict, errors: list) -> None:
    before = len(errors)
    try:
        udim = _json(data, "udim report")
    except ValueError as exc:
        errors.append(str(exc))
        udim = None
    if not isinstance(udim, dict) or udim.get("schema") != UDIM_SCHEMA:
        errors.append(f"udim report: not an `agr vpm-udim` result ({UDIM_SCHEMA})")
    else:
        res = udim.get("result") if isinstance(udim.get("result"), dict) else {}
        if udim.get("status") != "pass":
            errors.append(f"udim report: status {udim.get('status')!r}, not pass")
        if udim.get("scope") != scope.model_dump():
            errors.append("udim report: scope differs from the requested scope")
        if res.get("export_sha256") != digest:
            errors.append(f"udim report: for export {str(res.get('export_sha256'))[:12]}, not the delivery "
                          f"{digest[:12]} (stale)")
        if res.get("v009") != ["pass"]:
            errors.append(f"udim report: V009 {res.get('v009')!r}, not ['pass']")
        result["udim"] = dict(status=udim.get("status"), export_sha256=res.get("export_sha256"), v009=res.get("v009"))
    result["checks"]["udim_report"] = "fail" if len(errors) > before else "pass"


def _status(value) -> str:
    return value if value in ("pass", "fail", "review", "not_run") else "fail"


def _check_findings(found: dict, errors: list) -> tuple[dict, bool]:
    stages, deferred, review = {}, [], False
    if not isinstance(found, dict):
        errors.append("readback: scene checks returned no stages")
        return stages, deferred, review
    for stage_id in sorted(set(found) | set(REQUIRED_STAGES)):
        rows = [dict(name=f.name, status=f.status, observed=f.observed) for f in found.get(stage_id) or []]
        if stage_id in REQUIRED_STAGES and not rows:
            errors.append(f"readback {stage_id}: no finding (unmeasured)")
        for row in rows:
            status = _status(row["status"])
            if status == "not_run" and (stage_id, row["name"]) in DEFERRED:
                deferred.append(dict(stage=stage_id, name=row["name"], owner=DEFERRED[stage_id, row["name"]]))
            elif status in ("fail", "not_run"):
                errors.append(f"readback {stage_id} {row['name']}: {status}: {row['observed']}")
            elif status == "review":
                review = True
        stages[stage_id] = rows
    return stages, deferred, review


def _check_xview(report: dict, digest: str, errors: list) -> dict | None:
    from dt_ai.cli.delivery_export import _check_result

    try:
        checked = _check_result("xview", report, digest)
    except (ValueError, TypeError, KeyError) as exc:
        errors.append(one_line_error("xview", exc))
        return None
    if checked["status"] != "pass":
        bad = [p["part"] for p in checked["parts"] if not p["passed"]]
        errors.append(f"xview: VPM-OKS gate failed on {bad}")
    return checked


def _valid_bounds(b) -> bool:
    """[[xmin, ymin, zmin], [xmax, ymax, zmax]] of finite real numbers (bool is no number)."""
    return (isinstance(b, (list, tuple)) and len(b) == 2
            and all(isinstance(v, (list, tuple)) and len(v) == 3 for v in b)
            and all(isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c) for v in b for c in v))


def _transform_errors(readback, recorded) -> list[str]:
    """All 6 coordinates of the read-back render bounds vs the export_meta record of the applied transform.

    1 mm is the exclusive V013 budget; rational operands keep an exactly-at-budget difference a fail.
    """
    if not _valid_bounds(recorded):
        return ["readback: transform unverified: export_meta bounds_m missing, partial or non-finite"]
    out = []
    for side, label in ((0, "min"), (1, "max")):
        for i, axis in enumerate("xyz"):
            got, want = readback[side][i], recorded[side][i]
            if abs(Fraction(str(got)) - Fraction(str(want))) >= TRANSFORM_TOL_M:
                out.append(f"readback: transform {axis} {label} {got} vs export_meta {want}: differs by >= 0.001 m "
                           "(applied export transform not reproduced)")
    return out


def build_export_readback(request: ExportReadbackRequest, *, pinned: dict) -> dict:
    result = _base(request)
    errors = result["errors"]
    paths = dict(zip(ROLES, (Path(p).resolve() for p in (request.job, request.export_meta, request.delivery_fbx,
                                                         request.work_fbx, request.udim_report))))
    try:
        digests, payloads, identities = snapshot_inputs({**pinned, **paths}, load=True)
    except ValueError as exc:
        errors.append(one_line_error("input", exc))
        return result
    result["inputs"] = {role: dict(path=str(paths[role]), sha256=digests[role]) for role in ROLES}
    review = False
    try:
        delivery, work = paths["delivery fbx"], paths["work fbx"]
        if delivery.suffix.lower() != ".fbx" or not DELIVERY_NAME.fullmatch(delivery.name):
            errors.append(f"delivery fbx: {delivery.name} is not a VPM delivery name SM_<token>.fbx")
        if work.suffix.lower() != ".fbx":
            errors.append(f"work fbx: {work.name} is not an .fbx")
        if digests["work fbx"] == digests["delivery fbx"]:
            errors.append("work fbx: has the delivery bytes; the non-triangulated work FBX must be a different file")
        _check_job(payloads["job"], request.scope, errors)
        record = _check_meta(paths["export meta"], payloads["export meta"], paths, digests, result, errors)
        _check_udim(payloads["udim report"], request.scope, digests["delivery fbx"], result, errors)
        if errors:
            return result

        blender = _find_blender()
        if not blender:
            result["dcc"] = "unavailable"
            errors.append("blender: not found; nothing was read back, this is no result")
            return result
        result["dcc"] = "blender"
        rb = _readback(delivery, blender)
        if not isinstance(rb, dict) or not rb.get("readback_ok"):
            reason = rb.get("error", "no meshes") if isinstance(rb, dict) else "no report"
            errors.append(f"readback: {delivery.name} did not read back: {reason}")
            result["checks"]["readback"] = "fail"
        else:
            before = len(errors)
            if Path(str(rb.get("source"))).resolve() != delivery:
                errors.append(f"readback: report is for {rb.get('source')}, not {delivery}")
            stages, deferred, review = _check_findings(_judge(rb, record), errors)
            meshes = [m for m in rb.get("meshes") or [] if isinstance(m, dict)]
            render = [m.get("bounds_m") for m in meshes if not str(m.get("name", "")).upper().startswith("UCX_")]
            result["transform"]["fbx_units"] = rb.get("fbx_units")
            if render and all(_valid_bounds(b) for b in render):
                result["transform"]["readback_bounds_m"] = [
                    [min(b[0][i] for b in render) for i in range(3)], [max(b[1][i] for b in render) for i in range(3)]]
                recorded = (record or {}).get("bounds_m")
                errors.extend(_transform_errors(result["transform"]["readback_bounds_m"], recorded))
            else:
                errors.append("readback: render bounds_m missing, partial or non-finite; the applied transform "
                              "is unverified")
            result["readback"] = dict(meshes=[dict(name=m.get("name"), polygons=m.get("polygons"),
                                                   triangles=m.get("triangles")) for m in meshes], stages=stages,
                                    deferred=deferred)
            result["checks"]["readback"] = "fail" if len(errors) > before else ("review" if review else "pass")
        before = len(errors)
        result["xview"] = _check_xview(_xview(delivery, blender), digests["delivery fbx"], errors)
        result["checks"]["xview"] = "fail" if len(errors) > before else "pass"
    except Exception as exc:  # noqa: BLE001 - any checker crash is a fail with one JSON result, never a traceback
        errors.append(one_line_error(f"error {type(exc).__name__}", exc))
    finally:
        try:
            after, _, after_ids = snapshot_inputs({**pinned, **paths})
            for label, digest in digests.items():
                if after[label] != digest or after_ids[label] != identities[label]:
                    errors.append(f"{label}: input changed during the run")
        except ValueError as exc:
            errors.append(one_line_error("input changed during the run", exc))
        if errors:
            result["status"] = "fail"
        elif review:
            result["status"] = "needs_human"
        else:
            result["status"] = "pass"
    return result


def _run(request: str) -> tuple[int, dict]:
    try:
        request_path = Path(request).absolute()
        _, payloads, _ = snapshot_inputs({"request": request_path}, load=True)
        raw = _json(payloads["request"], "request")
        if not isinstance(raw, dict):
            raise ValueError("expected a JSON object")
        base = request_path.parent
        raw = {k: str(base / v) if k != "scope" and isinstance(v, str) and v.strip() else v for k, v in raw.items()}
        parsed = ExportReadbackRequest.model_validate(raw)
    except (OSError, ValueError, TypeError) as exc:
        failure = _base(None)
        failure["errors"].append(one_line_error("request", exc))
        return 2, failure
    result = build_export_readback(parsed, pinned={"request": request_path})
    return (0 if result["status"] == "pass" else 1), result


def run_export_readback(request: str) -> dict:
    """The one shared call behind `agr export-readback` and MCP `agr_oks_export_readback`."""
    return _run(request)[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agr export-readback", description=(
        "OKS VPM export readback of the actual delivery FBX: export-meta check + byte binding, #2378 UDIM report "
        "binding, fresh-Blender FBX readback with the VPM OKS scene checks, and the VPM-OKS xView gate. Prints one "
        "JSON result; exit 0 only for pass, 1 for fail or needs_human (missing Blender: fail, dcc=unavailable), 2 "
        "for an invalid request. Writes nothing."))
    parser.add_argument("request", help="ExportReadbackRequest JSON: scope {job_id, run_id, object_id, selection, "
                                        "version}, job, export_meta, delivery_fbx, work_fbx, udim_report (paths "
                                        "relative to the request file)")
    args = parser.parse_args(argv)
    code, result = _run(args.request)
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return code
