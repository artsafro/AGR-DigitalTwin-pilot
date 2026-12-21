"""Pattern: new-case. NPM relief diagnostics and optional isolated JSON preview."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile

from dt_ai.core.io import digest, json_bytes, read_json
from dt_ai.geometry.ground_repair import repair_ground
from dt_ai.geometry.ground_texel import check_fbx
from dt_ai.intake.staged_review import staged_file, workspace


def _save(target: Path, data: bytes, source: str, pin: str, side: int):
    # Only the CLI operator can request a new preview in a dedicated staging directory.
    directory = workspace() / "previews"
    if (target.parent != directory or target.suffix.lower() != ".json" or ":" in target.name
            or directory.resolve(strict=True) != directory or not directory.is_dir()
            or getattr(os.path, "isreserved", lambda _: False)(target.name)):
        raise ValueError("Use a new absolute JSON path in the ordinary staged previews directory")
    with tempfile.TemporaryDirectory(dir=directory) as sandbox:
        draft = Path(sandbox) / "candidate.json"
        draft.write_bytes(data)
        actual = draft.read_bytes()
        if actual != data or repair_ground(read_json(actual), tex_px=side)["status"] != "clean":
            raise ValueError("Serialized candidate failed recheck")
        staged_file(source, pin)
        os.link(draft, target)  # atomic no-replace


def check(args):
    source = staged_file(args.source, args.sha256, suffixes=(".json", ".fbx"))
    report = dict(schema="agr-ground-repair-check/1", advisory=True, source_sha256=args.sha256, tex_px=args.tex_px)
    if source.suffix.lower() == ".fbx":
        if args.out is not None or not args.model:
            raise ValueError("FBX is read-only and requires --model NAME")
        td = check_fbx(source, args.tex_px, model=args.model, blender=os.environ.get("AGR_SCENE_BLENDER"))
        if td["source_sha256"] != args.sha256:
            raise ValueError("FBX changed during measurement")
        staged_file(args.source, args.sha256, suffixes=(".fbx",))
        return dict(report, scope="texel-only", status="clean" if td["ok"] else "review", texel=td)
    if args.model is not None:
        raise ValueError("--model applies only to FBX")
    raw = source.read_bytes()
    if digest(raw) != args.sha256:
        raise ValueError("Staged mesh changed during read")
    result = repair_ground(read_json(raw), tex_px=args.tex_px)
    candidate = result.pop("mesh")
    report.update(scope="relief", **result)
    staged_file(args.source, args.sha256)
    if candidate is not None:
        data = json_bytes(candidate)
        report["candidate_sha256"] = digest(data)
        if args.out is not None:
            _save(args.out, data, args.source, args.sha256, args.tex_px)
            report["preview"] = args.out.name
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="agr ground-repair-check", description=__doc__, allow_abbrev=False)
    parser.add_argument("source", help="inputs/mesh.json or inputs/relief.fbx in AGR_INTAKE_ROOT")
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--tex-px", type=int, required=True, help="square atlas side in pixels")
    parser.add_argument("--model", help="exact FBX relief mesh name")
    parser.add_argument("--out", type=Path, help="operator only, new absolute file under AGR_INTAKE_ROOT/previews/")
    args = parser.parse_args(argv)
    try:
        result = check(args)
        print(json.dumps(result, allow_nan=False))
        return 1 if result["status"] == "review" else 0
    except (ValueError, OSError, KeyError, TypeError, IndexError, ArithmeticError, RecursionError) as exc:
        print(json.dumps(dict(status="blocked", reason=str(exc))))
        return 2
