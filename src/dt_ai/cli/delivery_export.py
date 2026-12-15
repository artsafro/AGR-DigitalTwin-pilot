"""new-case: VPM OKS delivery CLI/MCP over existing pre-export checks.

The generic writer is AGR Tools export.checked inside 3ds Max. The job-specific
Blender recipes are not interchangeable exporters for arbitrary scenes. This
adapter never starts Max, guesses a recipe, or writes a delivery without one.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MAX_REQUIRED = ("3ds Max is required for generic OKS VPM export (AGR Tools export.checked). "
                "Use an authorized copy in the 01:00–09:00 window. No Max session was contacted.")
CHECKS = ("master_topology", "xview")


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _master_check(scene: Path, tmp: Path) -> dict:
    # The console entry point and MCP server may run outside the checkout cwd.
    spec = importlib.util.spec_from_file_location("agr_delivery_master_topology", ROOT / "tools/qa/master_topology.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("master topology checker could not be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run(scene, tmp / "master.json")


def _xview_check(scene: Path, tmp: Path, *, profile: str) -> dict:
    from dt_ai.ops.xview_gate import run

    return run(scene, tmp / "xview.json", profile=profile, timeout=900)


def _check_result(name: str, report: dict, digest: str) -> dict:
    if report["input"]["sha256"] != digest:
        raise ValueError("check evidence does not match input SHA-256")
    if name == "master_topology":
        rows = report["objects"]
        verdict = report["status"]
        if not rows or verdict not in ("pass", "fail") or any(row["status"] not in ("pass", "fail") for row in rows):
            raise ValueError("missing master topology verdict")
        if (verdict == "pass") != all(row["status"] == "pass" for row in rows):
            raise ValueError("inconsistent master topology verdict")
        result = {"status": verdict, "objects": rows, "dropped": report["dropped"]}
    else:
        rows = report["parts"]
        passed = report["passed"]
        if not rows or type(passed) is not bool or any(type(row["passed"]) is not bool for row in rows):
            raise ValueError("missing xView verdict")
        if passed != all(row["passed"] for row in rows):
            raise ValueError("inconsistent xView verdict")
        parts = [{key: row[key] for key in ("part", "faces_count", "passed", "overlapping_vertices",
                                           "overlapping_faces", "reasons")} for row in rows]
        result = {"status": "pass" if passed else "fail", "parts": parts, "totals": report["totals"],
                  "thresholds": report["thresholds"], "dropped": report["input"]["dropped"]}
    json.dumps(result, allow_nan=False)
    return result


def scene_input(scene: str) -> tuple[Path, str]:
    """Resolve a working scene and pin its bytes; raise on missing, empty or unsupported input."""
    src = Path(scene).resolve(strict=True)
    if src.suffix.lower() not in {".max", ".blend", ".fbx"}:
        raise ValueError("expected a working .max, .blend, or .fbx scene")
    if not src.is_file() or not src.stat().st_size:
        raise ValueError("expected a non-empty scene file")
    return src, _sha256(src)


def pre_export_checks(src: Path, digest: str, *, profile: str = "VPM-OKS") -> tuple[int, str, str, dict]:
    """Shared D312 master_topology + D152 xView conjunction on one pinned non-Max scene.

    Returns (exit_code, code, reason, checks); exit_code 0 only when both checks pass on unchanged bytes.
    Reports live in a private temp directory; nothing is written next to the scene.
    """
    from functools import partial

    checks = {name: {"status": "not_run"} for name in CHECKS}
    try:
        with tempfile.TemporaryDirectory(prefix="agr-delivery-export-") as work:
            for name, checker in zip(CHECKS, (_master_check, partial(_xview_check, profile=profile)), strict=True):
                try:
                    report = checker(src, Path(work))
                    checks[name] = _check_result(name, report, digest)
                except (OSError, ValueError, RuntimeError, TypeError, KeyError, EOFError) as exc:
                    checks[name] = {"status": "error", "reason": str(exc)}
        if _sha256(src) != digest:
            return 2, "source_changed", "Scene SHA-256 changed during pre-export checks.", checks
    except OSError as exc:
        return 2, "check_error", str(exc), checks

    failed = {name: data["status"] for name, data in checks.items() if data["status"] != "pass"}
    if failed:
        has_error = "error" in failed.values()
        return (2 if has_error else 1, "check_error" if has_error else "check_failed",
                "Required checks not green: " + ", ".join(f"{name}={status}" for name, status in failed.items()),
                checks)
    return 0, "pass", "master_topology and xView both passed on the same input SHA-256.", checks


def run(scene: str, out: str) -> tuple[int, dict]:
    """Return the same non-delivery receipt for CLI and MCP. No output directory is created."""
    receipt = {"input": {"path": scene, "sha256": None}, "output": {"dir": out, "sha256": None},
               "checks": {name: {"status": "not_run"} for name in CHECKS}}

    def finish(exit_code: int, code: str, reason: str) -> tuple[int, dict]:
        status = "error" if code in {"invalid_input", "invalid_output", "source_changed", "check_error"} else "fail"
        return exit_code, dict(receipt, status=status, code=code, reason=reason, exit_code=exit_code)

    try:
        src, digest = scene_input(scene)
        receipt["input"] = {"path": str(src), "sha256": digest}
    except (OSError, ValueError, RuntimeError) as exc:
        return finish(2, "invalid_input", str(exc))

    try:
        if not out.strip() or os.path.lexists(out):
            raise ValueError("--out must name a new directory; existing paths (including aliases) are refused")
        dest = Path(out).resolve()
        if src == dest or dest.exists() or src in dest.parents:
            raise ValueError("--out resolves to an existing path or inside the input file")
        receipt["output"]["dir"] = str(dest)
    except (OSError, ValueError, RuntimeError) as exc:
        return finish(2, "invalid_output", str(exc))

    if src.suffix.lower() == ".max":
        return finish(2, "max_required", MAX_REQUIRED)

    exit_code, code, reason, receipt["checks"] = pre_export_checks(src, digest)
    if exit_code:
        return finish(exit_code, code, reason)
    return finish(2, "max_required", MAX_REQUIRED)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agr delivery-export", description=MAX_REQUIRED)
    parser.add_argument("scene", help="Working scene path (.max, .blend, or non-triangulated .fbx)")
    parser.add_argument("--out", required=True, help="New delivery directory (not created on refusal)")
    args = parser.parse_args(argv)
    code, receipt = run(args.scene, args.out)
    print(json.dumps(receipt, allow_nan=False))
    return code
