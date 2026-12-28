"""Bootstrap a Step 0 config from operator-staged input.

Pattern: n/a | new-case: fail-closed intake over the existing stage-sheet preflight.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints

from dt_ai.core.io import read_json
from dt_ai.intake.sheet_io import encode_sheet
from dt_ai.intake import stage_sheet as owner

SCHEMA = "agr-stage-bootstrap/1"
INTAKE = "stage-sheet-input.json"
DUMP = "stage-sheet-dump.json"
CONFIG = "stage-sheet.json"
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Digest = Annotated[str, StringConstraints(pattern=r"\A[a-f0-9]{64}\z")]


class StagedInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal["opencode-stage-sheet-input/1"] = Field(alias="schema")
    source_sha256: Digest
    dump_sha256: Digest
    section: Text
    floor_z_m: tuple[FiniteFloat, FiniteFloat]
    coverage: Literal["complete-section-at-floor-z"]
    scope_evidence: Text


def _directory(path: Path) -> Path:
    if path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError(f"Expected an ordinary staged directory: {path}")
    return path


def _file(path: Path) -> Path:
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"Expected an ordinary staged file without aliases: {path}")
    return path


def _publish(config: Path, data: bytes) -> None:
    with tempfile.TemporaryDirectory(prefix=".stage-bootstrap-", dir=config.parent) as work:
        draft = Path(work) / CONFIG
        with draft.open("xb") as output:
            output.write(data)
        os.link(draft, config)  # atomic no-replace on both POSIX and Windows


def bootstrap(job_id: str, source_arg: str) -> dict:
    root = Path(os.environ.get("AGR_INTAKE_ROOT", ""))
    if not root.is_absolute():
        raise ValueError("Set AGR_INTAKE_ROOT to an absolute operator-staged workspace")
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}", job_id) or getattr(os.path, "isreserved", lambda _: False)(job_id):
        raise ValueError("Use a single staged job ID beginning with an ASCII letter")
    rel = Path(source_arg)
    if (rel.anchor or len(rel.parts) < 2 or rel.parts[0] != "inputs" or ".." in rel.parts
            or rel.suffix.lower() != ".fbx"):
        raise ValueError("Stage the authorized FBX and name it by a relative inputs/ path")
    job = _directory(root / "jobs" / job_id)
    output = job / CONFIG
    if os.path.lexists(output):
        raise ValueError("Stage config already exists; keep the prior job or stage a new version")
    source = _file(root / rel)
    receipt = _file(job / INTAKE)
    raw = receipt.read_bytes()
    # JSON strict mode (rather than Python validation) accepts JSON arrays as tuples.
    read_json(raw)  # refuse duplicate keys and non-finite constants before schema validation
    scope = StagedInput.model_validate_json(raw)
    if scope.floor_z_m[0] >= scope.floor_z_m[1]:
        raise ValueError("Obtain two strictly ordered floor marks in world metres")
    dump = _file(job / DUMP)
    expected = {source: scope.source_sha256, dump: scope.dump_sha256, receipt: sha256(raw).hexdigest()}
    for path, digest in expected.items():
        if owner.sp._sha(path) != digest:
            raise ValueError(f"SHA-256 mismatch for {path.name}; restage the intake for these exact bytes")

    font = owner._font_path()
    config = {"source": str(source), "dump": DUMP, "floor_z_m": list(scope.floor_z_m), "font": str(font)}
    canonical = owner.Config.model_validate(config)
    paths = {"source": source, "dump": dump, "rules": owner.sp.DEFAULT_RULES}
    owner._census(canonical, paths, {"source": scope.source_sha256}, job, None)
    data = encode_sheet(config)
    for path, digest in expected.items():
        if owner.sp._sha(_file(path)) != digest:
            raise ValueError(f"Staged input changed during bootstrap: {path.name}")
    _directory(job)
    _publish(output, data)
    return {"status": "prepared", "job": job_id, "config": str(output),
            "config_sha256": sha256(data).hexdigest(), "source_sha256": scope.source_sha256,
            "input_sha256": expected[receipt], "scope": scope.model_dump(mode="json", by_alias=True)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agr stage-bootstrap", description=__doc__)
    parser.add_argument("job", help="staged job ID under $AGR_INTAKE_ROOT/jobs")
    parser.add_argument("source", help="workspace-relative path of the authorized FBX under inputs/")
    args = parser.parse_args(argv)
    try:
        result = bootstrap(args.job, args.source)
    except (ValueError, OSError, KeyError, TypeError, owner.StageSheetError, owner.sp.ScenePrepareError) as exc:
        result = {"status": "blocked", "reason": str(exc)}
    print(json.dumps({"schema": SCHEMA, **result, "step0_accepted": False}, allow_nan=False))
    return 0 if result["status"] == "prepared" else 2
