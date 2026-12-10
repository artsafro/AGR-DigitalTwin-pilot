"""new-case: read-only, whole-scope working material ID review for OKS VPM (#2375).

Public entry points: `agr material-ids REQUEST.json [--receipt RECEIPT.json]` and the MCP tool
`agr_oks_material_ids`; both call `run_material_ids`, which calls `review_material_ids`.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import os
import stat
from collections import Counter, defaultdict
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Annotated, Literal

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field


Text = Annotated[str, Field(min_length=1, pattern=r"^\S(?:[^\r\n]*\S)?$")]
Digest = Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")]
WorkingID = Annotated[int, Field(ge=0)]
Role = Literal["main", "glass", "frame", "capsule"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class MaterialIDScope(_Strict):
    job_id: Text
    run_id: Text
    object_id: Text
    selection: Text
    version: Text


class MaterialIDsRequest(_Strict):
    scope: MaterialIDScope
    scene: Text
    inventory: Text
    table: Text
    sheet: Text
    library: Text


class EvidenceHashes(_Strict):
    scene: Digest
    inventory: Digest
    table: Digest
    sheet: Digest
    library: Digest


class ProjectReview(_Strict):
    """Normalized read result from a trusted project adapter, never a request argument."""

    schema_: Literal["agr-material-id-project-review/1"] = Field(alias="schema")
    scope: MaterialIDScope
    status: Literal["project", "local", "pending"]
    decision: Literal["accept", "reject", "pending"]
    coverage: Literal["whole", "partial"]
    approval_ref: Text
    hashes: EvidenceHashes


# This is a dependency of the trusted host, not a switch, path, or serializer
# that CLI/MCP callers may supply. A syntactically valid record is not authority.
ReviewResolver = Callable[[MaterialIDScope], ProjectReview | None]


class _NativeFace(_Strict):
    face_id: Text
    mesh: Text
    index: Annotated[int, Field(ge=0)]
    role: Role
    working_id: WorkingID | None


class _IDReview(_Strict):
    face_id: Text
    disposition: Literal["matched", "unresolved"]
    source: Text | None
    working_id: WorkingID | None
    library_id: WorkingID | None
    reason: Text | None = None


class _Evidence(_Strict):
    scope: MaterialIDScope
    scene_sha256: Digest


class _Inventory(_Evidence):
    schema_: Literal["agr-material-id-inventory/1"] = Field(alias="schema")
    status: Literal["complete"]
    faces: list[_NativeFace] = Field(min_length=1)


class _IDTable(_Evidence):
    schema_: Literal["agr-material-id-table/1"] = Field(alias="schema")
    faces: list[_IDReview]


@cache
def _tools():
    """Reuse AGR Tools' pure table plan without importing/launching the Max adapter."""
    root = Path(__file__).resolve().parents[3] / "adapters/max/agr_tools"
    modules = []
    for name in ("matlib_core", "edit_core"):
        spec = importlib.util.spec_from_file_location(f"_agr_material_ids_{name}", root / f"{name}.py")
        if spec is None or spec.loader is None:
            raise ValueError(f"AGR Tools {name} unavailable")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        modules.append(module)
    return tuple(modules)


def _snapshot(paths, *, load=False):
    identities, seen, payloads, digests = {}, {}, {}, {}
    for role, path in paths.items():
        try:
            if not stat.S_ISREG(path.stat().st_mode):
                raise ValueError("expected a regular file")
            with path.open("rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or not info.st_size:
                    raise ValueError("expected a nonempty regular file")
                key = (info.st_dev, info.st_ino)
                if key in seen:
                    raise ValueError(f"file aliases {seen[key]}")
                seen[key] = role
                identities[role] = key
                if load and role != "scene":
                    payloads[role] = stream.read()
                    digests[role] = hashlib.sha256(payloads[role]).hexdigest()
                else:
                    digests[role] = hashlib.file_digest(stream, "sha256").hexdigest()
        except (OSError, ValueError) as exc:
            raise ValueError(f"{role}: {exc}") from exc
    return digests, payloads, identities


def _unresolved(record, reason, errors):
    record.update(disposition="unresolved", working_id=None, library_id=None, reason=reason)
    errors.append(f"{record['face_id']}: {reason}")


def _account(native, rows, udim_start, errors):
    native_ids = {f.face_id for f in native}
    review_by_id = defaultdict(list)
    for row in rows:
        review_by_id[row.face_id].append(row)
        if row.face_id not in native_ids:
            errors.append(f"{row.face_id}: unexpected review face")
    for key, matches in review_by_id.items():
        if len(matches) > 1:
            errors.append(f"{key}: duplicate review face")
    native_counts = Counter(f.face_id for f in native)
    locators = Counter((f.mesh, f.index) for f in native)
    accounted = []
    for face in native:
        key = face.face_id
        if native_counts[key] > 1:
            errors.append(f"{key}: duplicate inventory face")
        if locators[face.mesh, face.index] > 1:
            errors.append(f"{key}: repeated native face locator ({face.mesh}, {face.index})")
        matches = review_by_id[key]
        row = matches[0] if len(matches) == 1 else None
        record = {"face_id": key, "mesh": face.mesh, "index": face.index, "role": face.role,
                  "observed_working_id": face.working_id, "disposition": "unresolved", "working_id": None,
                  "library_id": None, "source": None, "reason": None}
        if row is None:
            record["reason"] = "missing review face" if not matches else "duplicate review face"
        else:
            record["source"] = row.source
            if row.disposition == "unresolved":
                record["reason"] = f"unresolved: {row.reason or 'reason missing'}"
                if row.working_id is not None:
                    record["reason"] += f"; unresolved row carries working ID {row.working_id}"
                if row.library_id is not None:
                    record["reason"] += f"; unresolved row carries library ID {row.library_id}"
            elif row.working_id is None or row.working_id == 0 or row.working_id != face.working_id:
                record["reason"] = f"working ID mismatch: review={row.working_id}; scene={face.working_id}"
            elif row.working_id >= udim_start:
                record["reason"] = f"udim_id_on_geometry: working ID {row.working_id}"
            elif not row.library_id:
                record["reason"] = "matched face requires an explicit library ID"
            elif not row.source or row.reason is not None:
                record["reason"] = "matched face requires a source and no unresolved reason"
            else:
                record.update(disposition="matched", working_id=row.working_id, library_id=row.library_id)
        if record["reason"]:
            errors.append(f"{key}: {record['reason']}")
        accounted.append(record)
    return accounted


def _table_plan(matlib, edit, accounted, library, errors):
    by_mesh = defaultdict(list)
    for face in accounted:
        by_mesh[face["mesh"]].append(face)
    items = []
    for handle, (mesh, faces) in enumerate(by_mesh.items(), 1):
        roles = {f["role"] for f in faces}
        if len(roles) != 1:
            for face in faces:
                _unresolved(face, f"mixed native roles on mesh {mesh}", errors)
            continue
        matched = [face for face in faces if face["disposition"] == "matched"]
        mappings = defaultdict(set)
        for face in matched:
            mappings[face["working_id"]].add(face["library_id"])
        for face in matched:
            working_id = face["working_id"]
            ids = mappings[working_id]
            if len(ids) > 1:
                _unresolved(face, f"conflicting library IDs {sorted(ids)} for {mesh} working ID {working_id}", errors)
        ids = Counter(f["library_id"] for f in matched if f["disposition"] == "matched")
        if ids:
            items.append(dict(handle=handle, name=mesh, role=roles.pop(), ids=dict(ids)))
    if not items:
        return []
    entries, table, _, skipped = matlib.table_plan(edit, items, library)
    for entry in entries:
        mesh = entry["name"]
        by_library_id = [(face, face["library_id"]) for face in by_mesh[mesh] if face["disposition"] == "matched"]
        for finding in entry["findings"]:
            ids = finding["ids"]
            for face, library_id in by_library_id:
                if not ids or library_id in ids:
                    _unresolved(face, f"{finding['code']}: library ID {library_id}: {finding['detail']}", errors)
    for item in skipped:
        errors.append(f"mat.table skipped {item}")
    return table


def review_material_ids(request: MaterialIDsRequest, *, resolve_review: ReviewResolver | None = None) -> dict:
    """Account for every measured face before accepting its exact current project review.

    A host resolver must independently verify native readback, display and project
    authority for the whole scope. It returns the current normalized review or
    None. Missing authority never falls back to a local file or a request hint.
    This consumer does not run a DCC, publish files, or write project state.
    """
    errors: list[str] = []
    result = dict(schema="agr-material-ids-result/1", status="fail", scope=request.scope.model_dump(),
                  errors=errors, faces=[], material_table=[], hashes=None, approval_ref=None)
    try:
        paths = {role: Path(getattr(request, role)).absolute() for role in EvidenceHashes.model_fields}
        hashes, data, original_identities = _snapshot(paths, load=True)
        result["hashes"] = hashes
        matlib, edit = _tools()
        native = _Inventory.model_validate(matlib.parse(data["inventory"].decode("utf-8")))
        table = _IDTable.model_validate(matlib.parse(data["table"].decode("utf-8")))
        for role, evidence in (("inventory", native), ("table", table)):
            if evidence.scope != request.scope or evidence.scene_sha256 != hashes["scene"]:
                errors.append(f"{role}: stale scene digest or mismatched scope/version")
        result["faces"] = _account(native.faces, table.faces, matlib.UDIM_START, errors)
        with Image.open(io.BytesIO(data["sheet"]), formats=["PNG"]) as image:
            image.verify()
        raw_library = matlib.parse(data["library"].decode("utf-8"))
        if not isinstance(raw_library, dict) or "current" in raw_library:
            raise ValueError("library: expected exact version, not a pointer")
        library = matlib.load_library(paths["library"])
        normalized_library = hashlib.sha256(data["library"].replace(b"\r\n", b"\n")).hexdigest()
        if library["pointer"] is not None or library["sha256"] != normalized_library:
            errors.append("library: expected exact version, not a pointer or changed bytes")
        rows = _table_plan(matlib, edit, result["faces"], library, errors)
        if errors or not rows:
            if not errors:
                errors.append("mat.table returned no rows")
            return result
        review = resolve_review(request.scope) if resolve_review is not None else None
        if (not isinstance(review, ProjectReview) or review.status != "project"
                or review.decision != "accept" or review.coverage != "whole"):
            errors.append("missing current project approval of the whole working ID set")
            return result
        if review.scope != request.scope or review.hashes.model_dump() != hashes:
            errors.append("project approval: stale evidence digest or mismatched scope/version")
            return result
        after, _, identities = _snapshot(paths)
        for role, digest in hashes.items():
            if after[role] != digest or identities[role] != original_identities[role]:
                errors.append(f"{role}: input changed during review")
        if not errors:
            result.update(status="pass", material_table=rows, approval_ref=review.approval_ref)
    except (OSError, ValueError, TypeError, SyntaxError, Image.DecompressionBombError) as exc:
        errors.append(str(exc))
    return result


def _failure(errors, scope=None) -> dict:
    return dict(schema="agr-material-ids-result/1", status="fail", scope=scope, errors=errors, faces=[],
                material_table=[], hashes=None, approval_ref=None)


def _one_line(prefix, exc) -> str:
    return f"{prefix}: {exc}".replace("\n", "; ")


def _receipt_resolver(path: Path, others: dict) -> tuple[ReviewResolver, tuple]:
    """Thin loader of an accepted ID receipt; it adds no review semantics.

    The receipt is the `agr-material-id-project-review/1` record of the existing decision,
    written by the orchestrator/client that holds the original reply (as for #2276 project
    records). This command never writes it. Only `status: project`, `decision: accept`,
    `coverage: whole` with the exact scope and five digests can pass in the core.
    """
    digests, payloads, identities = _snapshot({"receipt": path}, load=True)
    for role, identity in others.items():
        if identity == identities["receipt"]:
            raise ValueError(f"file aliases {role}")
    matlib, _ = _tools()
    review = ProjectReview.model_validate(matlib.parse(payloads["receipt"].decode("utf-8")))
    return (lambda _scope: review), (digests["receipt"], identities["receipt"])


def _run(request: str, receipt: str | None) -> tuple[int, dict]:
    errors: list[str] = []
    try:
        request_path = Path(request).absolute()
        _, payloads, identities = _snapshot({"request": request_path}, load=True)
        matlib, _ = _tools()
        raw = matlib.parse(payloads["request"].decode("utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("expected a JSON object")
        raw = dict(raw)
        for role in EvidenceHashes.model_fields:
            if isinstance(raw.get(role), str) and raw[role].strip():
                raw[role] = str(request_path.parent / raw[role])  # absolute paths stay absolute
        parsed = MaterialIDsRequest.model_validate(raw)
    except (OSError, ValueError, TypeError) as exc:  # ValidationError and UnicodeError are ValueErrors
        return 2, _failure([_one_line("request", exc)])
    resolver, bound, receipt_path = None, None, None
    if receipt is None:
        errors.append("receipt: no accepted ID receipt given; IDs are never filled by default")
    else:
        receipt_path = Path(receipt).absolute()
        try:
            others = dict(identities)
            for role in EvidenceHashes.model_fields:
                try:
                    info = Path(getattr(parsed, role)).absolute().stat()
                    others[role] = (info.st_dev, info.st_ino)
                except OSError:
                    continue  # the core reports the missing input by role
            resolver, bound = _receipt_resolver(receipt_path, others)
        except (OSError, ValueError, TypeError) as exc:
            errors.append(_one_line("receipt", exc))
    result = review_material_ids(parsed, resolve_review=resolver)
    result["errors"] = errors + result["errors"]
    if result["status"] == "pass" and receipt_path is not None and bound is not None:
        try:
            after, _, identity = _snapshot({"receipt": receipt_path})
            if (after["receipt"], identity["receipt"]) != bound:
                result["errors"].append("receipt: changed during review")
        except ValueError as exc:
            result["errors"].append(_one_line("receipt changed during review", exc))
    if result["errors"]:
        result.update(status="fail", material_table=[], approval_ref=None)
    return (0 if result["status"] == "pass" else 1), result


def run_material_ids(request: str, receipt: str | None = None) -> dict:
    """The one shared call behind `agr material-ids` and MCP `agr_oks_material_ids`."""
    return _run(request, receipt)[1]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="agr material-ids", description=(
        "Read-only OKS VPM working material ID review: prints one JSON result; exit 0 only for pass, "
        "1 for a failed review, 2 for an invalid request."))
    parser.add_argument("request", help="MaterialIDsRequest JSON: scope + scene/inventory/table/sheet/library "
                                        "(paths relative to the request file)")
    parser.add_argument("--receipt", help="accepted ID receipt (agr-material-id-project-review/1); "
                                          "without it the result is fail")
    args = parser.parse_args(argv)
    code, result = _run(args.request, args.receipt)
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return code
