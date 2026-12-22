"""Pattern: new-case. Pinned stage evidence and twin comparison. No stage transitions."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from shapely.errors import ShapelyError

from dt_ai.core.io import file_sha256, read_json
from dt_ai.intake.staged_review import staged_file, workspace


class Inputs:
    """Read only private snapshots. Verify both sides of each copy before returning."""

    def __init__(self, folder):
        self.folder = folder
        self.hashes = {}

    def pin(self, ref, suffixes=(".json",)):
        if not isinstance(ref, dict) or ref.keys() != {"path", "sha256"} or not isinstance(ref["path"], str):
            raise ValueError("expected a path and SHA-256")
        name, sha = ref["path"], ref["sha256"]
        original = staged_file(name, sha, suffixes=suffixes)
        copy = self.folder / name
        if name not in self.hashes:
            copy.parent.mkdir(parents=True, exist_ok=True)
            with copy.open("xb") as dst, original.open("rb") as src:
                shutil.copyfileobj(src, dst)
            self.hashes[name] = sha
        if file_sha256(copy) != sha:
            raise ValueError("staged bytes changed during copy")
        return copy

    def verify(self):
        for name, sha in self.hashes.items():
            self.pin(dict(path=name, sha256=sha), (Path(name).suffix.lower(),))


def _publish(path, html, files):
    root = workspace() / "previews"
    if (path.parent != root or path.suffix.lower() != ".html" or ":" in path.name
            or root.resolve(strict=True) != root or getattr(os.path, "isreserved", lambda _: False)(path.name)):
        raise ValueError("expected a fresh absolute HTML path in the staged previews directory")
    with TemporaryDirectory(dir=root) as tmp:
        draft = Path(tmp) / "report.html"
        draft.write_text(html, encoding="utf-8")
        files.verify()
        os.link(draft, path)


def main(command, argv):
    parser = argparse.ArgumentParser(prog="agr " + command, description=__doc__, allow_abbrev=False)
    parser.add_argument("source", help="inputs/request.json in AGR_INTAKE_ROOT")
    parser.add_argument("--sha256", required=True)
    if command == "twin-review":
        parser.add_argument("--out", type=Path, help="operator only, fresh absolute previews/NAME.html")
    args = parser.parse_args(argv)
    try:
        with TemporaryDirectory() as tmp:
            files = Inputs(Path(tmp))
            request = read_json(files.pin(dict(path=args.source, sha256=args.sha256)).read_bytes())
            if not isinstance(request, dict):
                raise ValueError("expected a JSON object")
            if command == "twin-review":
                from dt_ai.intake.twin_review import review
                result, html = review(request, files, args.out is not None)
            else:
                from dt_ai.intake.stage_study import study
                result = study(request, files)
            files.verify()
            result.update(schema=f"agr-{command}/1", advisory=True, inputs=files.hashes)
            payload = json.dumps(result, allow_nan=False, sort_keys=True)
            if getattr(args, "out", None):
                _publish(args.out, html, files)
            print(payload)
            return 1 if result["status"] == "review" else 0
    except (ValueError, OSError, KeyError, TypeError, AttributeError, IndexError, ArithmeticError,
            RuntimeError, ImportError, ShapelyError, subprocess.SubprocessError) as exc:
        print(json.dumps(dict(status="blocked", reason=str(exc))))
        return 2
