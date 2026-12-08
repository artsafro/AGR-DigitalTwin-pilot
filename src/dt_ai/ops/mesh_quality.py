"""new-case: hash-pinned OKS VPM OBSERVE command shared by the CLI and MCP (#2373)."""
from __future__ import annotations

import argparse
from functools import cache
import importlib.util
import json
from pathlib import Path
import re
from typing import Literal, TypedDict


Scope = Literal["oks-vpm"]
SCOPE: Scope = "oks-vpm"
SHA256_PATTERN = r"^[0-9a-f]{64}$"


class Measurement(TypedDict):
    status: Literal["measured"]
    scope: Scope
    approval: Literal["not_evaluated"]
    report: dict


@cache
def _observe():
    path = Path(__file__).resolve().parents[3] / "tools/qa/mesh_quality_observe.py"
    spec = importlib.util.spec_from_file_location("agr_mesh_quality_observe", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load mesh-quality stage: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def measure(*, scope: Scope, master: str | Path, master_sha256: str, out: str | Path,
            cell_m: float = 3.0) -> Measurement:
    """Measure these exact master bytes, not a cached dump or an approval."""
    if scope != SCOPE:
        raise ValueError(f"unsupported mesh-quality scope {scope!r}; expected {SCOPE}")
    if not re.fullmatch(SHA256_PATTERN, master_sha256):
        raise ValueError("master_sha256 must be 64 lowercase hexadecimal digits")
    source, output = Path(master).resolve(), Path(out)
    if source.suffix.lower() not in {".blend", ".fbx", ".obj"}:
        raise ValueError("unsupported master format; a fresh .blend, .fbx or .obj is required, not a recorded dump")
    if output.suffix.lower() != ".json":
        raise ValueError("mesh-quality output must be a new .json report")
    report = _observe().stage(source, output, cell_m=cell_m, expected_sha256=master_sha256)
    # The legacy score can flag a finding with status=fail. That is not a
    # failed measurement, nor is a successful measurement an approval.
    return {"status": "measured", "scope": scope, "approval": "not_evaluated", "report": report}


class _JsonParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main(argv: list[str]) -> int:
    parser = _JsonParser(prog="agr mesh-quality", allow_abbrev=False, description=(
        "Measure the exact OKS VPM wall/master in OBSERVE mode. Findings are not approval or a model gate. "
        "Uses the configured Blender (TWINQA_BLENDER)."))
    parser.add_argument("master", type=Path, help="current native .blend, .fbx or .obj master")
    parser.add_argument("--scope", required=True, choices=[SCOPE])
    parser.add_argument("--master-sha256", required=True, help="pinned SHA-256 of the selected master version")
    parser.add_argument("--out", type=Path, required=True, help="unused JSON path in the versioned work directory")
    parser.add_argument("--cell-m", type=float, default=3.0, help="positive finite facade cell size in metres")
    try:
        result = measure(**vars(parser.parse_args(argv)))
    except (ValueError, OSError, RuntimeError, OverflowError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 2
    print(json.dumps(result, allow_nan=False))
    return 0
