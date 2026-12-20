"""new-case: `agr gate1-check` / MCP `agr_gate1_check` - typed scope over the one #2276 Gate 1 reader.

Read-only. The project authority is `dt_ai.parts.gate1.read_confirmation` (proposal check #2280 + stage-3
sheet #2284 + the project confirmation record); this adapter only types the scope, compares the caller's
explicit expectations with the reader's bindings and returns one JSON result. It never promotes a local
reply, writes evidence or treats an uncovered stage as pass.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass

from dt_ai.parts import gate1

SCHEMA = "agr-gate1-check/1"
SCENARIOS = tuple(sorted(gate1.OKS_CELLS | gate1.UNCOVERED_CELLS))
DIGEST = re.compile(r"[0-9a-f]{64}")
FIELDS = ("job", "scenario", "stage", "parts_sha256", "sheet_sha256", "source_sha256")
INPUT_SCHEMA = {
    "type": "object", "required": ["job", "scenario", "stage"], "additionalProperties": False,
    "properties": {
        "job": {"type": "string", "pattern": f"^{gate1.JOB_ID.pattern}$"},
        "scenario": {"enum": list(SCENARIOS)},
        "stage": {"type": "string", "pattern": f"^{gate1.JOB_ID.pattern}$"},
        "parts_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "source_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "sheet_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    },
}


@dataclass(frozen=True)
class Scope:
    job: str
    scenario: str
    stage: str
    parts_sha256: str | None = None
    sheet_sha256: str | None = None
    source_sha256: str | None = None

    @classmethod
    def parse(cls, data: dict) -> "Scope":
        if not isinstance(data, dict) or set(data) - set(FIELDS):
            raise ValueError(f"unknown scope keys: {sorted(set(data) - set(FIELDS)) if isinstance(data, dict) else data}")
        for name in ("job", "stage"):
            if type(data.get(name)) is not str or not gate1.JOB_ID.fullmatch(data[name]):
                raise ValueError(f"invalid or missing {name}")
        if data.get("scenario") not in SCENARIOS:
            raise ValueError(f"invalid or missing scenario (one of {', '.join(SCENARIOS)})")
        for name in ("parts_sha256", "sheet_sha256", "source_sha256"):
            value = data.get(name)
            if value is not None and (type(value) is not str or not DIGEST.fullmatch(value)):
                raise ValueError(f"invalid {name}: lowercase SHA-256 required")
        return cls(**{name: data.get(name) for name in FIELDS})


def _result(status: str, scope, reason: str | None, evidence: dict | None) -> dict:
    return {"schema": SCHEMA, "status": status, "scope": scope, "reason": reason, "evidence": evidence}


def check(scope: Scope) -> dict:
    """One reader call for this exact scope; `pass` only for covered, matching, project-confirmed evidence."""
    binding = asdict(scope)
    if scope.source_sha256 is None:
        del binding["source_sha256"]  # preserve the original wire format
    expected_source = {"source_sha256": scope.source_sha256} if scope.source_sha256 else {}
    try:
        evidence = gate1.read_confirmation(gate1.ROOT / "jobs" / scope.job, **expected_source)
    except gate1.Gate1Refused as exc:
        return _result("fail", binding, str(exc), None)
    expected = (("scenario", scope.scenario, "scenario"), ("stage", scope.stage, "stage"),
                ("parts_sha256", scope.parts_sha256, "parts_list_sha256"),
                ("sheet_sha256", scope.sheet_sha256, "sheet_sha256"))
    mismatch = [name for name, want, key in expected if want is not None and want != evidence[key]]
    if mismatch:
        return _result("fail", binding, f"scope mismatch: {', '.join(mismatch)}", evidence)
    if evidence["coverage"] != "pass":
        return _result("fail", binding, f"proposal check {evidence['coverage']} for "
                       f"{scope.scenario}/{scope.stage}; not a Gate 1 stage pass", evidence)
    return _result("pass", binding, None, evidence)


def run(arguments: dict) -> dict:
    """Shared CLI/MCP entry: invalid scope -> status `error`, never a reader call."""
    try:
        scope = Scope.parse(arguments)
    except ValueError as exc:
        return _result("error", None, str(exc), None)
    return check(scope)


def exit_code(result: dict) -> int:
    return {"pass": 0, "fail": 1}.get(result["status"], 2)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="agr gate1-check", description=__doc__.splitlines()[0] + " Exit 0 only for pass; "
                     "1 for fail (missing, stale, local, mismatched or uncovered evidence); 2 for an invalid scope.")
    parser.add_argument("job", help="job id under jobs/ (no path)")
    parser.add_argument("--scenario", help=f"request scenario: {', '.join(SCENARIOS)}")
    parser.add_argument("--stage", help="request stage, e.g. body or windows")
    parser.add_argument("--parts-sha256", help="expected SHA-256 of jobs/JOB/parts.json")
    parser.add_argument("--source-sha256", help="expected source FBX SHA-256 from Step 0")
    parser.add_argument("--sheet-sha256", help="expected SHA-256 of the confirmed stage-3 sheet")
    try:
        args = vars(parser.parse_args(argv))
        result = run({key: value for key, value in args.items() if value is not None})
    except ValueError as exc:
        result = _result("error", None, str(exc), None)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return exit_code(result)


if __name__ == "__main__":
    sys.exit(main())
