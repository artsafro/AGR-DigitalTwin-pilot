"""Pattern: new-case. Read operator-staged, hash-pinned review inputs. The launcher controls the workspace."""
from __future__ import annotations

import os
from pathlib import Path
import re

from dt_ai.core.io import file_sha256


def workspace() -> Path:
    root = Path(os.environ.get("AGR_INTAKE_ROOT", ""))
    if not root.is_absolute() or root.resolve(strict=True) != root or not root.is_dir():
        raise ValueError("Set AGR_INTAKE_ROOT to an absolute ordinary staging directory")
    return root


def staged_file(name: str, sha256: str, *, suffixes=(".json",)) -> Path:
    parts = name.split("/")
    if (len(parts) < 2 or parts[0] != "inputs"
            or any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", p) or p.endswith(".")
                   or getattr(os.path, "isreserved", lambda _: False)(p) for p in parts)):
        raise ValueError("Use a relative inputs/ path with simple file names")
    path = workspace().joinpath(*parts)
    if (path.suffix.lower() not in suffixes or path.resolve(strict=True) != path
            or not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError("Expected an ordinary, unaliased staged file")
    if file_sha256(path) != sha256:
        raise ValueError("Staged input SHA-256 mismatch")
    return path
