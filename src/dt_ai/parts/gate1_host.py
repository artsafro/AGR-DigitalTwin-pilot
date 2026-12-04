"""new-case: invoke the Gate 1 owner from a DCC's stdlib-only Python runtime."""
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def require_host_write(*paths: str | Path, first_body_preview: bool = False,
                       outputs: tuple[str | Path, ...] = ()) -> None:
    """Use the project environment without installing dependencies inside the DCC."""
    command = ["uv", "run", "--no-sync", "--project", str(ROOT), "python", "-X", "utf8",
               "-m", "dt_ai.parts.gate1"]
    if first_body_preview:
        command.append("--first-body-preview")
    elif outputs:
        command.extend(["--outputs", json.dumps([str(Path(p).absolute()) for p in outputs])])
    command.extend(str(Path(p).absolute()) for p in paths)
    # Do not import an editable installation of another worktree or the DCC's Python packages.
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    env.pop("VIRTUAL_ENV", None)
    env.pop("PYTHONHOME", None)
    try:
        subprocess.run(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit("Gate 1: штатная проверка не разрешила запись") from exc
