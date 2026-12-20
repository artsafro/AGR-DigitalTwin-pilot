"""new-case: verify that an OpenCode adapter checkout holds only configuration and a thin launcher.

Usage: ``python tools/state/adapter_thin_check.py ADAPTER_DIR``. Reads the git-tracked files of the
adapter (never writes). Exit 0 = thin, 1 = findings (printed as JSON), 2 = unusable input.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path, PureWindowsPath

# Repository-owned MCP entry points; the adapter may start these but not implement tools itself.
CORE_MODULES = {"dt_ai.cli.core_mcp", "agr_mcp.server"}
LAUNCHERS = {"Open-AGR.cmd"}
DATA = {".gitignore", "opencode.jsonc"}


def _strip_jsonc(text: str) -> str:
    # Remove // and /* */ comments outside strings; JSONC allows nothing else.
    out, i, quoted = [], 0, False
    while i < len(text):
        char = text[i]
        if quoted:
            out.append(char)
            if char == "\\":
                out.append(text[i + 1:i + 2])
                i += 1
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
            out.append(char)
        elif text.startswith("//", i):
            i = text.find("\n", i)
            i = len(text) if i < 0 else i
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end < 0:
                raise ValueError("unterminated comment")
            i = end + 2
            continue
        else:
            out.append(char)
        i += 1
    return "".join(out)


# Only ``[python, flags..., "-m", core module]`` is a thin launch: anything else runs adapter code.
PYTHON_EXE = re.compile(r"^pythonw?(\d+(\.\d+)?)?(\.exe)?$", re.IGNORECASE)
PYTHON_FLAGS = {"-B", "-I", "-P", "-E", "-s", "-S", "-u", "-O", "-OO", "-q", "-b", "-bb"}
# PYTHON* variables that only change I/O or bytecode writing; every other one can load code.
SAFE_PYTHON_ENV = {"PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE", "PYTHONIOENCODING", "PYTHONUTF8",
                   "PYTHONSAFEPATH"}


def _inside(path: str, root: Path) -> bool:
    candidate = Path(path)
    if not candidate.is_absolute() and PureWindowsPath(path).is_absolute():
        # A drive-qualified string can still name an actual local POSIX entry.
        local = root / candidate
        return local.exists() or local.is_symlink()
    candidate = candidate if candidate.is_absolute() else root / candidate
    try:
        candidate.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _launch(name: str, server, root: Path) -> tuple[str | None, list[str]]:
    """Return (core module, findings) for one MCP server entry; any finding means not thin."""
    if not isinstance(server, dict) or server.get("type") != "local":
        return None, [f"MCP server '{name}' is not a local launch of a repository module {sorted(CORE_MODULES)}"]
    command = server.get("command")
    if not isinstance(command, list) or len(command) < 3 or not all(isinstance(t, str) for t in command):
        return None, [f"MCP server '{name}' command is not an argv list [python, flags, -m, module]"]
    findings = []
    exe, flags, tail = command[0], command[1:-2], command[-2:]
    if not PYTHON_EXE.match(Path(exe.replace("\\", "/")).name):
        findings.append(f"MCP server '{name}' executable is not Python: {exe}")
    elif ("/" in exe or "\\" in exe) and _inside(exe, root):  # a bare name is a PATH lookup
        findings.append(f"MCP server '{name}' runs a Python inside the adapter: {exe}")
    extra = [token for token in flags if token not in PYTHON_FLAGS]
    if extra:
        findings.append(f"MCP server '{name}' passes tokens before -m that are not plain interpreter flags: {extra}")
    if tail[0] != "-m" or tail[1] not in CORE_MODULES:
        findings.append(f"MCP server '{name}' does not end with -m <repository module {sorted(CORE_MODULES)}>")
    environment = server.get("environment", {})
    if not isinstance(environment, dict):
        findings.append(f"MCP server '{name}' environment is not an object")
        environment = {}
    unsafe = sorted(str(key) for key in environment
                    if str(key).upper().startswith("PYTHON") and str(key).upper() not in SAFE_PYTHON_ENV)
    if unsafe:
        findings.append(f"MCP server '{name}' sets interpreter variables that can load adapter code: {unsafe}")
    if not {"-I", "-P"} & set(flags):
        cwd = server.get("cwd")
        if not isinstance(cwd, str) or not cwd:
            findings.append(f"MCP server '{name}' has no cwd (defaults to the adapter) and no -I/-P")
        elif _inside(cwd, root):
            findings.append(f"MCP server '{name}' cwd is inside the adapter without -I/-P: {cwd}")
    return (None if findings else tail[1]), findings


def check(root: Path) -> dict:
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True)
    files = sorted(name for name in listed.stdout.decode("utf-8").split("\0") if name)
    findings, servers = [], {}
    for name in files:
        path = Path(name)
        if not (name in DATA or name in LAUNCHERS or path.suffix.lower() == ".md"):
            findings.append(f"adapter file is not configuration or documentation: {name}")
    if "opencode.jsonc" not in files:
        findings.append("opencode.jsonc is not tracked")
        return {"adapter": str(root), "files": len(files), "servers": servers, "findings": findings}
    config: dict = {}
    try:
        config = json.loads(_strip_jsonc((root / "opencode.jsonc").read_text(encoding="utf-8")))
        configured = config["mcp"]["servers"]
        if not isinstance(configured, dict):
            raise TypeError("mcp.servers is not an object")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        findings.append(f"opencode.jsonc has no readable mcp.servers: {exc}")
        configured = {}
    for key in ("plugin", "plugins"):
        if isinstance(config, dict) and key in config:
            findings.append(f"opencode.jsonc loads adapter code through '{key}'")
    for name, server in configured.items():
        module, problems = _launch(name, server, root)
        findings.extend(problems)
        if module is not None:
            servers[name] = module
    if "dt_ai.cli.core_mcp" not in servers.values():
        findings.append("no MCP server starts the core catalogue server dt_ai.cli.core_mcp")
    return {"adapter": str(root), "files": len(files), "servers": servers, "findings": findings}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("adapter", type=Path, help="git checkout of the OpenCode adapter")
    args = parser.parse_args(argv)
    if not (args.adapter / ".git").exists():
        print(f"Not a git checkout: {args.adapter}", file=sys.stderr)
        return 2
    try:
        report = check(args.adapter)
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError) as exc:
        print(f"Cannot read adapter: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
