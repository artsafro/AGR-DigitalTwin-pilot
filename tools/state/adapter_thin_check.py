"""new-case: verify that an OpenCode adapter checkout holds only configuration and a thin launcher.

Usage: ``python tools/state/adapter_thin_check.py ADAPTER_DIR``. Reads the git-tracked files of the
adapter (never writes). Exit 0 = thin, 1 = findings (printed as JSON), 2 = unusable input.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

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


def _module(command) -> str | None:
    if not isinstance(command, list) or not all(isinstance(token, str) for token in command):
        return None
    for index, token in enumerate(command[:-1]):
        if token == "-m":
            module = command[index + 1]
            return module if module in CORE_MODULES and index + 2 == len(command) else None
    return None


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
        module = _module(server.get("command")) if isinstance(server, dict) and server.get("type") == "local" else None
        if module is None:
            findings.append(f"MCP server '{name}' does not start a repository module {sorted(CORE_MODULES)}")
        else:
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
