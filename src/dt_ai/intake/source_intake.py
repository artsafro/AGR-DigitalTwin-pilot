"""new-case: bounded OKS VPM drawing evidence over the existing body methods.

The trusted caller supplies the SHA-256 from the recorded review, not a digest
computed on an unreviewed request. This consumes approval evidence; it does not
issue or authenticate project approval. No 3D build or DWG/DXF parity is claimed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints, TypeAdapter

Text = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Handle = Annotated[str, StringConstraints(pattern=r"^[1-9A-F][0-9A-F]*$")]
Point = Annotated[list[FiniteFloat], Field(min_length=2, max_length=2)]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Approved(Strict):
    approval_status: Literal["approved"]
    approval_ref: Text
    source: Text
    source_sha256: Digest


class Convert(Approved):
    route: Literal["convert"]


class Selection(Approved):
    dxf: Text
    dxf_sha256: Digest
    provenance: Text
    sheet: Text
    region: Text
    handles: Annotated[list[Handle], Field(min_length=1)]
    datum_m: FiniteFloat


class Census(Selection):
    route: Literal["census"]


class Plan(Selection):
    route: Literal["plan"]
    origin_mm: Point
    frame_shift_m: Point
    levels_m: Annotated[list[FiniteFloat], Field(min_length=2)]
    layers: Annotated[dict[Text, Text], Field(min_length=1)]
    contour_source: Literal["lines", "hatch"]


class Frame(Strict):
    origin_mm: Point
    direction: Literal[-1, 1]
    datum_m: FiniteFloat


class Opening(Strict):
    id: Text
    kind: Literal["window", "door"]
    facade: Text
    handles: Annotated[list[Handle], Field(min_length=1)]


class FacadeMap(Strict):
    facades: Annotated[dict[Text, Frame], Field(min_length=1)]
    openings: Annotated[list[Opening], Field(min_length=1)]
    drop: dict[Handle, Text]


class Schedule(Selection):
    route: Literal["schedule"]
    mapping: FacadeMap


REQUEST = TypeAdapter(Annotated[Convert | Census | Plan | Schedule, Field(discriminator="route")])


@dataclass(frozen=True)
class _Region:
    entities: list
    layouts: tuple = ()  # paper annotations cannot be attributed to the selected model-space handles

    def modelspace(self):
        return self.entities


def _json(value):
    return json.dumps(value, allow_nan=False)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate request key {key!r}")
        result[key] = value
    return result


def _path(value, base=Path()):
    path = base / value
    if os.name == "nt":
        is_reserved = getattr(os.path, "isreserved", lambda name: Path(name).is_reserved() or ":" in name)
        if (path.drive and not path.is_absolute()) or any(map(is_reserved, path.parts[1:] if path.anchor else path.parts)):
            raise ValueError(f"reserved or drive-relative path: {path}")
    return path.absolute()


def _sha(path):
    if not path.is_file():
        raise ValueError(f"missing input: {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _fresh(path, protected, *, suffix=None):
    from tools.methods.safe_write import guard_cli

    guard_cli(protected, [path])
    if path.exists():
        raise ValueError(f"{path} already exists; use a new versioned path")
    if suffix and path.suffix.lower() != suffix:
        raise ValueError(f"output must end in {suffix}: {path}")


def _write(path, result):
    # Exclusive creation, not an exists-then-replace or shared .partial path.
    text = _json(result)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text + "\n")


def _scope(doc, request: Selection):
    from tools.methods.body import facade_openings_from_dxf, plan_from_dxf

    if request.sheet not in {layout.name for layout in doc.layouts}:
        raise ValueError(f"unknown exact sheet {request.sheet!r}")
    model = list(doc.modelspace())
    by_handle = {entity.dxf.handle: entity for entity in model}
    if None in by_handle or len(by_handle) != len(model):
        raise ValueError("missing or duplicate model-space handles")
    if len(set(request.handles)) != len(request.handles):
        raise ValueError("duplicate selected handles")
    missing = set(request.handles) - by_handle.keys()
    if missing:
        raise ValueError(f"unknown model-space handles: {sorted(missing)}")
    selected = [by_handle[h] for h in request.handles]
    region = _Region(selected)
    excluded = [{"handle": h, "reason": "outside selected region"}
                for h in sorted(by_handle.keys() - set(request.handles))]
    if isinstance(request, Plan):
        if request.levels_m[0] != request.datum_m:
            raise ValueError("first plan level must equal the selected datum_m")
        evidence = plan_from_dxf.extract_plan(
            region, request.layers, z0=request.datum_m, levels_m=request.levels_m,
            origin_mm=tuple(request.origin_mm), frame_shift_m=tuple(request.frame_shift_m),
            contour_source=request.contour_source,
        )
        if evidence["provisional"] or evidence["empty_bands"]:
            raise ValueError("selected plan is incomplete")
        outside_layers = request.layers.keys() - {entity.dxf.layer for entity in selected}
        if outside_layers:
            raise ValueError(f"mapped layers not in the selected region: {sorted(outside_layers)}")
    elif isinstance(request, Schedule):
        if any(frame.datum_m != request.datum_m for frame in request.mapping.facades.values()):
            raise ValueError("facade datum must equal the selected datum_m")
        evidence = facade_openings_from_dxf.measure(selected, request.mapping.model_dump())
    else:
        evidence = plan_from_dxf.sheet_census(region)
        evidence.update(layouts=[request.sheet], entities=[{"handle": e.dxf.handle, "layer": e.dxf.layer,
                                                           "type": e.dxftype()} for e in selected])
    return {"evidence": evidence, "excluded": excluded}


def _measure(request, request_path, request_sha, out):
    from tools.methods.body import dxf_intake
    from tools.methods.safe_write import same_file

    source, dxf, receipt = (_path(p, request_path.parent) for p in (request.source, request.dxf, request.provenance))
    inputs = [request_path, source, dxf, receipt]
    for index, path in enumerate(inputs):
        if any(same_file(path, earlier) for earlier in inputs[:index]):
            raise ValueError(f"duplicate input file: {path}")
    if out is not None:
        _fresh(out, inputs, suffix=".json")
    receipt_sha = _sha(receipt)

    def inspect(doc, dwg_sha, dxf_sha):
        if (dwg_sha, dxf_sha) != (request.source_sha256, request.dxf_sha256):
            raise ValueError("DWG/DXF do not match the approved sha256 pair")
        return _scope(doc, request)

    record = dxf_intake.verify_dxf_derivative(source, dxf, receipt, inspect=inspect)
    if record["status"] != "pass":
        return {"status": "fail", "reason": record["reason"], "action": record["action"]}
    expected = (request_sha, request.source_sha256, request.dxf_sha256, receipt_sha)
    if record["provenance"]["sha256"] != receipt_sha:
        raise ValueError(f"provenance changed during intake: {receipt}")
    for path, digest in zip(inputs, expected, strict=True):
        if _sha(path) != digest:
            raise ValueError(f"input changed during intake: {path}")
    scoped = record.pop("inputs")
    record.pop("next")  # do not hand out the unscoped legacy command
    result = {"status": "pass", "scope": request.model_dump(include={"sheet", "region", "handles", "datum_m"}),
              "derivative": record, **scoped}
    return result


def _convert(request, request_path, request_sha, out):
    from tools.methods.body import dwg_to_dxf, dxf_intake

    source = _path(request.source, request_path.parent)
    if out is None:
        raise ValueError("convert requires out: a new AutoCAD run directory")
    _fresh(out, [request_path, source])
    if _sha(source) != request.source_sha256:
        raise ValueError("source does not match approved sha256")
    with source.open("rb") as stream:
        if stream.read(4) != dxf_intake.DWG_MAGIC:
            raise ValueError(f"{source} lacks the DWG signature")
    dxf, receipt_path = out / "derivative.dxf", out / "provenance.json"
    plan = dwg_to_dxf.plan(source, dxf, receipt_path, out, dwg_to_dxf.DEFAULT_ACCORECONSOLE)
    if plan["source"]["sha256"] != request.source_sha256:
        raise ValueError("source changed before conversion")
    out.mkdir()  # exclusively reserve this version before the DCC can write into it
    receipt = dwg_to_dxf.run(plan)
    if receipt["status"] == "pass" and _sha(request_path) != request_sha:
        receipt.update(status="fail", reason="approved request changed during conversion")
    _write(receipt_path, receipt)
    return {"status": receipt["status"], "reason": receipt["reason"], "provenance_path": str(receipt_path),
            "conversion": receipt}


def run_source_intake(request: str, sha256: str, out: str | None = None, *, allow_autocad=False) -> dict:
    """Run exactly one reviewed route, returning a JSON-safe pass or fail result."""
    from shapely.errors import GEOSException

    result = {"schema": "source-intake/1", "stage": "sources-dwg", "passed": False}
    try:
        if not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ValueError("expected the reviewed request sha256 (64 lowercase hex characters)")
        request_path = _path(request)
        raw = request_path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha256:
            raise ValueError("request does not match the reviewed sha256")
        scope = REQUEST.validate_python(json.loads(raw, object_pairs_hook=_pairs))
        output = _path(out) if out is not None else None
        result.update(route=scope.route, request_sha256=sha256, approval_ref=scope.approval_ref)
        if isinstance(scope, Convert):
            if not allow_autocad:
                raise ValueError("AutoCAD conversion is disabled over MCP; supply a verified DXF derivative")
            outcome = _convert(scope, request_path, sha256, output)
        else:
            outcome = _measure(scope, request_path, sha256, output)
        result = {**result, **outcome}
        _json(result)
        if output is not None and not isinstance(scope, Convert) and result["status"] == "pass":
            _write(output, result)
        return result
    except ModuleNotFoundError as exc:
        return {"schema": "source-intake/1", "status": "fail", "passed": False,
                "reason": f"missing reader {exc.name}; install the repository's cad extra"}
    except (ValueError, OSError, RuntimeError, AttributeError, TypeError, OverflowError, GEOSException) as exc:
        return {"schema": "source-intake/1", "status": "fail", "passed": False, "reason": str(exc)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agr source-intake", exit_on_error=False,
                                     description="Run a reviewed convert, census, plan or schedule request.")
    parser.add_argument("request", help="reviewed request JSON (input paths relative to this file)")
    parser.add_argument("--sha256", required=True, help="exact request digest from the recorded review")
    parser.add_argument("--out", help="new JSON file; for convert, a new run directory (required)")
    try:
        args = parser.parse_args(argv)
    except argparse.ArgumentError as exc:
        result = {"schema": "source-intake/1", "status": "fail", "passed": False, "reason": str(exc)}
    else:
        result = run_source_intake(**vars(args), allow_autocad=True)
    print(_json(result))
    return 0 if result["status"] == "pass" else 2
