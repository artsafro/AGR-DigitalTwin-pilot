"""Blender-only ``sources-dwg`` intake: verify a hash-bound DXF derivative of a DWG source (#1857).

Pattern: new-case: Autodesk-free DWG intake that accepts only a hash-bound DXF derivative and reads it back.

The trainer lane (#1855) runs ``oks-vpm`` without AutoCAD or Max. A DWG cannot be read there, so the
one supported forward path is an *intake derivative*: a DXF produced earlier by the unchanged AutoCAD
lane (``dwg_to_dxf.py``, receipt schema ``dwg-to-dxf/1``) and bound to the DWG by SHA-256. This tool
launches no process; it hashes, reads the DXF with ezdxf and hands it to ``plan_from_dxf.py``.

Shared command (skeleton ``sources-dwg``)::

    uv run python tools/methods/body/dxf_intake.py <source.dwg> <derivative.dxf> <provenance.json> <intake.json>
    uv run python tools/methods/body/plan_from_dxf.py extract <derivative.dxf> <plan.json> <report.json> ...

Provenance forms:
- ``dwg-to-dxf/1`` pass receipt: requires exit 0, source pre/post SHA agreement and matching current
  DWG/DXF hashes. Current receipts must say ``console_outcome: exited``. The archival shape without
  console metadata instead requires matching pre/post copy hashes and is reported as legacy.
- ``dxf-derivative/1`` manifest from a non-AutoCAD converter: accepted only when ``converter.name`` is
  in ``APPROVED_CONVERTERS``. The list is empty: no converter is approved yet, so such output is
  unverifiable and fails closed (an approval is a user decision).
- Anything else is unverifiable and fails.

Guarantees (each has a test in tests/methods/test_dxf_intake_1857.py):
- ``status`` is ``pass`` only when the provenance binds both current hashes, the DWG starts with the
  ``AC10`` magic, the ASCII DXF ends in ENDSEC/EOF, parses, did not change while read, has ``$INSUNITS`` = 4 (millimetres, what
  ``plan_from_dxf.py`` assumes) and a non-empty model space. Otherwise ``fail`` with ``reason`` and
  ``action`` (exit 3); a fail receipt has no ``inputs``, plan or body. Never a pass by default.
  ``passed`` is always ``false``: the intake is one gate, never a stage or model verdict.
- ``parity`` with the DWG is never claimed: it is ``not measured`` with the reason.
- The intake records the DWG and DXF SHA-256, units, ``$ACADVER``, the provenance SHA-256 and the
  measured plan/opening inputs (model-space layer and type counts, INSERT block names, block names
  that ``plan_from_dxf`` parses as opening symbols) plus the next ``plan_from_dxf.py`` command.
- A missing DWG, DXF or provenance, a wrong suffix, or unreadable provenance JSON is an error naming
  it and the forward path (exit 2, nothing written).
- The output must not exist and must not be any input (exit 4, nothing written). Inputs are never
  modified or deleted. No subprocess is started.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints, TypeAdapter

_BODY = Path(__file__).resolve().parent
if str(_BODY.parent) not in sys.path:
    sys.path.insert(0, str(_BODY.parent))
if str(_BODY) not in sys.path:
    sys.path.insert(0, str(_BODY))
from safe_write import Refused, guard_cli, publish_text, same_file  # noqa: E402

SCHEMA = "dxf-intake/1"
TOOL_REL = "tools/methods/body/dxf_intake.py"
RECEIPT_SCHEMA = "dwg-to-dxf/1"
_CONSOLE_FIELDS = {"console_outcome", "timeout_s", "console_elapsed_s", "dxf_bytes_observed"}
DERIVATIVE_SCHEMA = "dxf-derivative/1"
APPROVED_CONVERTERS: frozenset[str] = frozenset()  # user decision required before adding one (#1857)
INSUNITS_MM = 4
DWG_MAGIC = b"AC10"
FORWARD_PATH = ("supply a DXF derivative made by the AutoCAD lane: uv run python tools/methods/body/dwg_to_dxf.py "
                "<source.dwg> <out.dxf> <receipt.json> (outside the trainer lane), then pass that DXF and receipt here")
__all__ = ["verify_dxf_derivative", "main", "APPROVED_CONVERTERS"]


class InputError(ValueError):
    pass


class Unverified(ValueError):
    def __init__(self, reason: str, action: str):
        super().__init__(reason)
        self.reason, self.action = reason, action


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_inputs(source: Path, dxf: Path, provenance: Path) -> None:
    for what, path, suffix in (("source DWG", source, ".dwg"), ("DXF derivative", dxf, ".dxf"),
                               ("provenance", provenance, ".json")):
        if not path.is_file():
            raise InputError(f"{what} {path} is missing; {FORWARD_PATH}")
        if path.suffix.lower() != suffix:
            raise InputError(f"{what} {path} is not {suffix}")


def _unique_keys(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"duplicate JSON key {key!r}")
        data[key] = value
    return data


def _load_provenance(path: Path) -> tuple[dict, str]:
    try:
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
    except (OSError, ValueError) as exc:
        raise InputError(f"provenance {path} is not readable JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise InputError(f"provenance {path} is not a JSON object")
    return data, hashlib.sha256(raw).hexdigest()


def _bind(prov: dict, dwg_sha: str, dxf_sha: str, dxf_size: int) -> dict:
    """Check the provenance binds the current DWG and DXF. Returns the provenance facts or raises Unverified."""
    kind = prov.get("receipt") or prov.get("schema")
    if kind == RECEIPT_SCHEMA:
        code = prov.get("returncode")
        if prov.get("status") != "pass" or type(code) is not int or code != 0:
            raise Unverified(f"dwg-to-dxf receipt status is {prov.get('status')!r} "
                             f"(returncode {prov.get('returncode')!r}, reason {prov.get('reason')!r}), not pass",
                             FORWARD_PATH)
        source, derivative = prov.get("source"), prov.get("dxf")
        src = source.get("sha256") if isinstance(source, dict) else None
        after = prov.get("source_sha256_after")
        out = derivative.get("sha256") if isinstance(derivative, dict) else None
        if not (isinstance(src, str) and isinstance(derivative, dict) and isinstance(out, str)):
            raise Unverified("dwg-to-dxf receipt lacks source.sha256 or dxf.sha256", FORWARD_PATH)
        if not isinstance(after, str) or not after:
            raise Unverified("dwg-to-dxf receipt lacks source_sha256_after", FORWARD_PATH)
        if after != src:
            raise Unverified(f"dwg-to-dxf receipt source changed during conversion ({src} -> {after})", FORWARD_PATH)
        copy = prov.get("copy")
        if not isinstance(copy, dict):
            raise Unverified("dwg-to-dxf receipt lacks copy hash proof", FORWARD_PATH)
        for field in ("sha256", "sha256_after"):
            if copy.get(field) != src:
                raise Unverified(f"dwg-to-dxf receipt copy.{field} must match source.sha256", FORWARD_PATH)
        outcome = prov.get("console_outcome")
        legacy = _CONSOLE_FIELDS.isdisjoint(prov)
        if legacy:
            # Archived KPP1 receipts predate console metadata; the copy proof above still applies.
            receipt_format = "legacy-pre-console-metadata"
        elif outcome != "exited":
            raise Unverified(f"dwg-to-dxf receipt console_outcome must be 'exited', got {outcome!r}", FORWARD_PATH)
        else:
            receipt_format = "console-outcome"
        if src != dwg_sha:
            raise Unverified(f"stale DXF: derived from DWG sha256 {src}, the source given now is {dwg_sha}",
                             "re-run the AutoCAD lane on the current DWG: " + FORWARD_PATH)
        if out != dxf_sha:
            raise Unverified(f"DXF changed since conversion: receipt dxf sha256 {out}, file now {dxf_sha}",
                             "use the DXF the receipt names, unmodified, or " + FORWARD_PATH)
        if not legacy:
            observed, recorded = prov.get("dxf_bytes_observed"), derivative.get("bytes")
            if type(observed) is not int or observed <= 0:
                raise Unverified("dwg-to-dxf receipt dxf_bytes_observed must be a positive integer", FORWARD_PATH)
            if type(recorded) is not int or recorded <= 0:
                raise Unverified("dwg-to-dxf receipt dxf.bytes must be a positive integer", FORWARD_PATH)
            if observed != recorded or observed != dxf_size:
                raise Unverified("dwg-to-dxf receipt byte count mismatch: "
                                 f"dxf_bytes_observed={observed}, dxf.bytes={recorded}, verified DXF bytes={dxf_size}",
                                 FORWARD_PATH)
        return {"kind": RECEIPT_SCHEMA, "producer": "autocad-dxfout (dwg_to_dxf.py)", "format": receipt_format,
                "command": prov.get("command"), "source_sha256": src, "dxf_sha256": out}
    if kind == DERIVATIVE_SCHEMA:
        name = (prov.get("converter") or {}).get("name") if isinstance(prov.get("converter"), dict) else None
        if name not in APPROVED_CONVERTERS:
            raise Unverified(f"unverifiable converter output: converter {name!r} is not approved "
                             f"(approved: {sorted(APPROVED_CONVERTERS) or 'none'})",
                             "ask Artem to approve the converter for sources-dwg, or " + FORWARD_PATH)
        src = (prov.get("source") or {}).get("sha256")
        out = (prov.get("dxf") or {}).get("sha256")
        if src != dwg_sha or out != dxf_sha:
            raise Unverified(f"derivative manifest hashes ({src}, {out}) do not match the DWG/DXF given now "
                             f"({dwg_sha}, {dxf_sha})", FORWARD_PATH)
        return {"kind": DERIVATIVE_SCHEMA, "producer": name, "source_sha256": src, "dxf_sha256": out}
    raise Unverified(f"unverifiable provenance: schema {kind!r} is neither {RECEIPT_SCHEMA} nor {DERIVATIVE_SCHEMA}",
                     FORWARD_PATH)


def _inputs(doc) -> dict:
    """Measured plan/opening inputs from model space (counts only; nothing is inferred)."""
    from plan_from_dxf import _parse_symbol, sheet_census

    census = sheet_census(doc)
    types: dict[str, int] = {}
    inserts: dict[str, int] = {}
    for entity in doc.modelspace():
        types[entity.dxftype()] = types.get(entity.dxftype(), 0) + 1
        if entity.dxftype() == "INSERT":
            inserts[entity.dxf.name] = inserts.get(entity.dxf.name, 0) + 1
    symbols = {name: n for name, n in inserts.items() if _parse_symbol(name) is not None}
    return {"model_entities": census["model_entities"], "model_layers": census["model_layers"],
            "entity_types": types, "layouts": census["layouts"], "viewports": len(census["viewports"]),
            "insert_blocks": inserts, "opening_symbol_blocks": symbols,
            "opening_symbol_inserts": sum(symbols.values())}


def verify_dxf_derivative(source: Path, dxf: Path, provenance: Path, *, inspect=None) -> dict:
    """Return the intake record (status pass/fail). Raises InputError for missing/wrong inputs."""
    source, dxf, provenance = Path(source), Path(dxf), Path(provenance)
    _check_inputs(source, dxf, provenance)  # refuse missing inputs before the slow ezdxf import
    import ezdxf
    from ezdxf.filemanagement import dxf_stream_info
    from ezdxf.lldxf.validator import is_dxf_stream
    prov, prov_sha = _load_provenance(provenance)
    snapshot = dxf.read_bytes()
    dwg_sha, dxf_sha = _sha256(source), hashlib.sha256(snapshot).hexdigest()
    record = {"schema": SCHEMA, "tool": TOOL_REL, "stage": "sources-dwg", "status": "fail", "passed": False,
              "source": {"path": str(source), "sha256": dwg_sha},
              "dxf": {"path": str(dxf), "sha256": dxf_sha},
              "provenance": {"path": str(provenance), "sha256": prov_sha},
              "parity": {"status": "not measured",
                         "reason": "a DWG cannot be read without Autodesk; parity is not inferred from an exit code"},
              "autodesk_launched": False}
    try:
        with open(source, "rb") as f:
            if f.read(4) != DWG_MAGIC:
                raise Unverified(f"{source} does not start with the DWG magic {DWG_MAGIC!r}", "supply the original DWG")
        record["provenance"].update(_bind(prov, dwg_sha, dxf_sha, len(snapshot)))
        try:
            # ezdxf can read a file with complete sections but a missing EOF marker.
            # The authorized DXFOUT lane emits ASCII, with both closing tags on their own lines.
            tail = snapshot[-256:].rstrip().splitlines()
            if [line.strip() for line in tail[-4:]] != [b"0", b"ENDSEC", b"0", b"EOF"]:
                raise Unverified(f"DXF {dxf} does not parse as a complete DXF: missing terminal 0/EOF or ENDSEC",
                                 FORWARD_PATH)
            # Mirror readfile's ASCII encoding detection, but never reopen the mutable source path.
            with io.TextIOWrapper(io.BytesIO(snapshot), encoding="utf-8", errors="ignore") as header_stream:
                if not is_dxf_stream(header_stream):
                    raise Unverified(f"DXF {dxf} does not parse as ASCII DXF", FORWARD_PATH)
                header_stream.seek(0)
                encoding = dxf_stream_info(header_stream).encoding
            with io.TextIOWrapper(io.BytesIO(snapshot), encoding=encoding, errors="surrogateescape") as stream:
                doc = ezdxf.read(stream)
        except (OSError, ezdxf.DXFError, UnicodeDecodeError) as exc:
            raise Unverified(f"DXF {dxf} does not parse: {exc}"[:400], FORWARD_PATH) from exc
        if _sha256(dxf) != dxf_sha or _sha256(source) != dwg_sha:
            raise Unverified("an input changed while it was read", "re-run on a stable copy")
        header = doc.header
        units = header["$INSUNITS"] if "$INSUNITS" in header else None
        record["units"] = {"insunits": units, "measurement": header.get("$MEASUREMENT"),
                           "acadver": header.get("$ACADVER")}
        if units != INSUNITS_MM:
            raise Unverified(f"DXF $INSUNITS is {units!r}, plan_from_dxf.py needs {INSUNITS_MM} (millimetres)",
                             "supply a millimetre DXF; no unit is assumed")
        record["units"]["name"] = "mm"
        if not len(doc.modelspace()):
            raise Unverified("DXF model space is empty", FORWARD_PATH)
        # A bounded consumer gets the same verified readback without running the whole-sheet census.
        record["inputs"] = _inputs(doc) if inspect is None else inspect(doc, dwg_sha, dxf_sha)
    except Unverified as exc:
        record.update(reason=exc.reason, action=exc.action)
        return record
    record.update(status="pass", reason=None,
                  next={"tool": "tools/methods/body/plan_from_dxf.py",
                        "command": ["uv", "run", "python", "tools/methods/body/plan_from_dxf.py", "extract", str(dxf),
                                    "<plan.json>", "<report.json>", "--map-file", "<layers.txt>", "--levels",
                                    "<z0,z1,...>", "--opening-insert", "centre"]})
    # ``passed`` stays False: intake is one gate, never the stage verdict of the body.
    return record


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("dxf", type=Path)
    parser.add_argument("provenance", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    try:
        guard_cli([args.source, args.dxf, args.provenance], [args.out])
        if args.out.exists():
            raise Refused(f"{args.out} exists; write to a new versioned path")
        record = verify_dxf_derivative(args.source, args.dxf, args.provenance)
    except Refused as exc:
        print(f"DXF_INTAKE refused: {exc}", file=sys.stderr)
        return 4
    except InputError as exc:
        print(f"DXF_INTAKE sources-dwg stop: {exc}", file=sys.stderr)
        return 2
    publish_text(args.out, json.dumps(record, ensure_ascii=False, indent=1))
    if record["status"] != "pass":
        print(f"DXF_INTAKE sources-dwg stop: {record['reason']}; action: {record['action']}", file=sys.stderr)
        return 3
    print(json.dumps({"status": "pass", "dwg_sha256": record["source"]["sha256"],
                      "dxf_sha256": record["dxf"]["sha256"], "units": record["units"]["name"],
                      "model_entities": record["inputs"]["model_entities"]}))
    return 0


_Text = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
_Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
_Handle = Annotated[str, StringConstraints(pattern=r"^[1-9A-F][0-9A-F]*$")]
_Point = Annotated[list[FiniteFloat], Field(min_length=2, max_length=2)]


class _Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class _Approved(_Strict):
    approval_status: Literal["approved"]
    approval_ref: _Text
    source: _Text
    source_sha256: _Digest


class _Convert(_Approved):
    route: Literal["convert"]


class _Selection(_Approved):
    dxf: _Text
    dxf_sha256: _Digest
    provenance: _Text
    sheet: _Text
    region: _Text
    handles: Annotated[list[_Handle], Field(min_length=1)]
    datum_m: FiniteFloat


class _Census(_Selection):
    route: Literal["census"]


class _Plan(_Selection):
    route: Literal["plan"]
    origin_mm: _Point
    frame_shift_m: _Point
    levels_m: Annotated[list[FiniteFloat], Field(min_length=2)]
    layers: Annotated[dict[_Text, _Text], Field(min_length=1)]
    contour_source: Literal["lines", "hatch"]


class _Frame(_Strict):
    origin_mm: _Point
    direction: int  # the facade method validates the allowed values (-1 or 1)
    datum_m: FiniteFloat


class _Opening(_Strict):
    id: _Text
    kind: Literal["window", "door"]
    facade: _Text
    handles: Annotated[list[_Handle], Field(min_length=1)]


class _FacadeMap(_Strict):
    facades: Annotated[dict[_Text, _Frame], Field(min_length=1)]
    openings: Annotated[list[_Opening], Field(min_length=1)]
    drop: dict[_Handle, _Text]


class _Schedule(_Selection):
    route: Literal["schedule"]
    mapping: _FacadeMap


_REQUEST = TypeAdapter(Annotated[_Convert | _Census | _Plan | _Schedule, Field(discriminator="route")])


class _Region:
    layouts = ()  # paper annotations cannot be attributed to selected model-space handles

    def __init__(self, entities):
        self.entities = entities

    def modelspace(self):
        return self.entities


def _json(value):
    return json.dumps(value, allow_nan=False)


def _path(value, base=Path()):
    path = base / value
    if os.name == "nt":
        is_reserved = getattr(os.path, "isreserved", lambda name: Path(name).is_reserved() or ":" in name)
        if (path.drive and not path.is_absolute()) or any(map(is_reserved, path.parts[1:] if path.anchor else path.parts)):
            raise ValueError(f"reserved or drive-relative path: {path}")
    return path.absolute()


def _fresh(path, protected, *, suffix=None):
    guard_cli(protected, [path])
    if path.exists():
        raise ValueError(f"{path} already exists; use a new versioned path")
    if suffix and path.suffix.lower() != suffix:
        raise ValueError(f"output must end in {suffix}: {path}")


def _write(path, result):
    # Exclusive creation, not a check-then-replace or a shared .partial path.
    text = _json(result)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text + "\n")


def _scope(doc, request: _Selection):
    from tools.methods.body import facade_openings_from_dxf, plan_from_dxf

    if request.sheet not in {layout.name for layout in doc.layouts}:
        raise ValueError(f"unknown exact sheet {request.sheet!r}")
    model = list(doc.modelspace())
    by_handle = {entity.dxf.handle: entity for entity in model}
    if None in by_handle or len(by_handle) != len(model):
        raise ValueError("missing or duplicate model-space handles")
    handles = set(request.handles)
    if len(handles) != len(request.handles):
        raise ValueError("duplicate selected handles")
    missing = handles - by_handle.keys()
    if missing:
        raise ValueError(f"unknown model-space handles: {sorted(missing)}")
    selected = [by_handle[h] for h in request.handles]
    region = _Region(selected)
    excluded = [{"handle": h, "reason": "outside selected region"} for h in sorted(by_handle.keys() - handles)]
    if isinstance(request, _Plan):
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
    elif isinstance(request, _Schedule):
        if any(frame.datum_m != request.datum_m for frame in request.mapping.facades.values()):
            raise ValueError("facade datum must equal the selected datum_m")
        evidence = facade_openings_from_dxf.measure(selected, request.mapping.model_dump())
    else:
        evidence = plan_from_dxf.sheet_census(region)
        evidence.update(layouts=[request.sheet], entities=[{"handle": e.dxf.handle, "layer": e.dxf.layer,
                                                           "type": e.dxftype()} for e in selected])
    return {"evidence": evidence, "excluded": excluded}


def _measure_request(request, request_path, request_sha, out):
    source, dxf, receipt = (_path(p, request_path.parent) for p in (request.source, request.dxf, request.provenance))
    inputs = [request_path, source, dxf, receipt]
    for index, path in enumerate(inputs):
        if any(same_file(path, earlier) for earlier in inputs[:index]):
            raise ValueError(f"duplicate input file: {path}")
    if out is not None:
        _fresh(out, inputs, suffix=".json")
    _check_inputs(source, dxf, receipt)
    receipt_sha = _sha256(receipt)

    def inspect(doc, dwg_sha, dxf_sha):
        if (dwg_sha, dxf_sha) != (request.source_sha256, request.dxf_sha256):
            raise ValueError("DWG/DXF do not match the approved sha256 pair")
        return _scope(doc, request)

    record = verify_dxf_derivative(source, dxf, receipt, inspect=inspect)
    if record["status"] != "pass":
        return {"status": "fail", "reason": record["reason"], "action": record["action"]}
    if record["provenance"]["sha256"] != receipt_sha:
        raise ValueError(f"provenance changed during intake: {receipt}")
    for path, digest in zip(inputs, (request_sha, request.source_sha256, request.dxf_sha256, receipt_sha), strict=True):
        if _sha256(path) != digest:
            raise ValueError(f"input changed during intake: {path}")
    scoped = record.pop("inputs")
    record.pop("next")  # do not hand out the unscoped legacy command
    return {"status": "pass", "scope": request.model_dump(include={"sheet", "region", "handles", "datum_m"}),
            "derivative": record, **scoped}


def _convert_request(request, request_path, request_sha, out):
    from tools.methods.body import dwg_to_dxf

    source = _path(request.source, request_path.parent)
    if out is None:
        raise ValueError("convert requires out: a new AutoCAD run directory")
    _fresh(out, [request_path, source])
    with source.open("rb") as stream:
        if stream.read(4) != DWG_MAGIC:
            raise ValueError(f"{source} lacks the DWG signature")
    dxf, receipt_path = out / "derivative.dxf", out / "provenance.json"
    plan = dwg_to_dxf.plan(source, dxf, receipt_path, out, dwg_to_dxf.DEFAULT_ACCORECONSOLE)
    if plan["source"]["sha256"] != request.source_sha256:
        raise ValueError("source does not match approved sha256")
    out.mkdir()  # exclusively reserve this version before the DCC can write into it
    receipt = dwg_to_dxf.run(plan)
    if receipt["status"] == "pass" and _sha256(request_path) != request_sha:
        receipt.update(status="fail", reason="approved request changed during conversion")
    _write(receipt_path, receipt)
    return {"status": receipt["status"], "reason": receipt["reason"], "provenance_path": str(receipt_path),
            "conversion": receipt}


def _failure(reason):
    return {"schema": "source-intake/1", "stage": "sources-dwg", "status": "fail", "passed": False, "reason": reason}


def run_source_intake(request: str, sha256: str, out: str | None = None, *, allow_autocad=False) -> dict:
    """Consume the request digest from project review; do not issue or authenticate approval."""
    from shapely.errors import GEOSException

    try:
        if not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ValueError("expected the reviewed request sha256 (64 lowercase hex characters)")
        request_path = _path(request)
        raw = request_path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha256:
            raise ValueError("request does not match the reviewed sha256")
        scope = _REQUEST.validate_python(json.loads(raw, object_pairs_hook=_unique_keys))
        output = _path(out) if out is not None else None
        if isinstance(scope, _Convert):
            if not allow_autocad:
                raise ValueError("AutoCAD conversion is disabled over MCP; supply a verified DXF derivative")
            result = _convert_request(scope, request_path, sha256, output)
        else:
            result = _measure_request(scope, request_path, sha256, output)
        result.update(schema="source-intake/1", stage="sources-dwg", passed=False, route=scope.route,
                      request_sha256=sha256, approval_ref=scope.approval_ref)
        _json(result)
        if output is not None and not isinstance(scope, _Convert) and result["status"] == "pass":
            _write(output, result)
        return result
    except ModuleNotFoundError as exc:
        return _failure(f"missing reader {exc.name}; install the repository's cad extra")
    except (ValueError, OSError, RuntimeError, AttributeError, TypeError, OverflowError, GEOSException) as exc:
        return _failure(str(exc))


def source_intake_main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agr source-intake", exit_on_error=False,
                                     description="Run a reviewed convert, census, plan or schedule request.")
    parser.add_argument("request", help="reviewed request JSON (input paths relative to this file)")
    parser.add_argument("--sha256", required=True, help="exact request digest from the recorded review")
    parser.add_argument("--out", help="new JSON file; for convert, a new run directory (required)")
    try:
        args = parser.parse_args(argv)
    except argparse.ArgumentError as exc:
        result = _failure(str(exc))
    else:
        result = run_source_intake(**vars(args), allow_autocad=True)
    print(_json(result))
    return 0 if result["status"] == "pass" else 2


if __name__ == "__main__":
    sys.exit(main())
