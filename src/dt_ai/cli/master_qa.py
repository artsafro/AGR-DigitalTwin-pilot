"""new-case: read-only OKS master QA (D312 topology + D152 xView) before triangulation (#2379).

A thin entry point over the delivery pre-export core in ``dt_ai.cli.delivery_export``: the same
``scene_input`` pin and the same ``pre_export_checks`` conjunction, without any delivery step.
It writes nothing (reports stay in the core's private temp directory), never starts 3ds Max and
returns one JSON result; exit 0 only when both checks pass on unchanged input bytes.
"""
from __future__ import annotations

import argparse
import json
from typing import Literal

from dt_ai.cli import delivery_export

Scope = Literal["oks-vpm", "oks-npm"]
# Scope -> xView profile applied by the shared core.
SCOPES: dict[str, str] = {"oks-vpm": "VPM-OKS", "oks-npm": "NPM-OKS"}
NATIVE_REQUIRED = ("A .max master needs native runtime.master_topology and xView inside 3ds Max (AGR Tools); "
                   "no Max session was contacted and nothing was measured. Check the exported non-triangulated "
                   "work FBX or a Blender copy instead, or run the native checks in an authorized Max window.")


def run(scene: str, scope: Scope) -> tuple[int, dict]:
    """Return (exit_code, result) for CLI and MCP alike; status is pass, fail or error, never pass by default."""
    valid_scope = isinstance(scope, str) and scope in SCOPES
    receipt = {"command": "agr master-qa",
               "scope": ({"cell": scope, "stage": "master-qa", "xview_profile": SCOPES[scope]} if valid_scope
                         else {"cell": None, "stage": "master-qa", "xview_profile": None}),
               "input": {"path": scene, "sha256": None},
               "checks": {name: {"status": "not_run"} for name in delivery_export.CHECKS}}

    def finish(exit_code: int, code: str, reason: str) -> tuple[int, dict]:
        status = {0: "pass", 1: "fail"}.get(exit_code, "error")
        return exit_code, dict(receipt, status=status, code=code, reason=reason, exit_code=exit_code)

    if not valid_scope:
        return finish(2, "invalid_scope", f"unsupported scope {scope!r}; expected one of {sorted(SCOPES)}")
    try:
        src, digest = delivery_export.scene_input(scene)
    except (OSError, ValueError, RuntimeError) as exc:
        return finish(2, "invalid_input", str(exc))
    receipt["input"] = {"path": str(src), "sha256": digest}
    if src.suffix.lower() == ".max":
        return finish(2, "max_required", NATIVE_REQUIRED)
    exit_code, code, reason, receipt["checks"] = delivery_export.pre_export_checks(
        src, digest, profile=SCOPES[scope])
    return finish(exit_code, code, reason)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agr master-qa",
                                     description="Read-only master_topology + xView on one untriangulated master.")
    parser.add_argument("scene", help="Untriangulated working master (.blend or work .fbx; .max refuses)")
    parser.add_argument("--scope", required=True, choices=sorted(SCOPES), help="Scenario cell (explicit)")
    args = parser.parse_args(argv)
    code, receipt = run(args.scene, args.scope)
    print(json.dumps(receipt, allow_nan=False))
    return code
