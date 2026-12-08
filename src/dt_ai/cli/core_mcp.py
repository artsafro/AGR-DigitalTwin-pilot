"""Serve the scenario catalogue as local stdio MCP tools.

Pattern: n/a | new-case: typed catalogue-to-CLI translation without scenario logic.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anyio
from jsonschema import Draft202012Validator
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from dt_ai.core.io import read_json

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / "docs/scenarios/stage-command-catalog.json"


@dataclass(frozen=True)
class Command:
    tool: types.Tool
    argv: list[str]
    bindings: list[dict[str, str]]
    input_validator: Draft202012Validator
    output_validator: Draft202012Validator
    exit_codes: frozenset[int]


def _validator(schema: dict[str, Any]) -> Draft202012Validator:
    # Stdio catalogues are local contracts: never resolve network or external references.
    def check(value):
        if isinstance(value, list):
            for child in value:
                check(child)
        elif isinstance(value, dict):
            for key, child in value.items():
                if key in ("$ref", "$dynamicRef", "$recursiveRef") and (not isinstance(child, str) or not child.startswith("#")):
                    raise ValueError("Catalogue schemas may only use local references")
                check(child)
    check(schema)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def load_commands(path: Path) -> dict[str, Command]:
    document = read_json(path.read_bytes())
    if type(document.get("version")) is not int or document["version"] != 1 or not isinstance(document["commands"], dict):
        raise ValueError("Expected a version 1 stage command catalogue")
    result = {}
    for ident, entry in document["commands"].items():
        if not isinstance(entry, dict):
            raise ValueError(f"Invalid catalogue entry: {ident}")
        if entry.get("access") != "agent":
            continue
        argv = entry["argv"]
        if (not isinstance(argv, list) or len(argv) < 2 or argv[0] != "agr"
                or not all(isinstance(token, str) and token and "\x00" not in token for token in argv)
                or not re.fullmatch(r"[a-z][a-z0-9-]*", argv[1])):
            raise ValueError(f"Expected a fixed agr command for {ident}")
        # Never bypass operator ownership even if a catalogue accidentally marks this CLI writer as agent-facing.
        if argv[1] == "stage-decision" or argv[:2] == ["agr", "library"] and argv[2:3] != ["check-job"]:
            continue
        name = entry["mcp_name"]
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", name) or name in result:
            raise ValueError(f"Invalid or duplicate MCP name: {name}")
        schema = entry["input_schema"]
        if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
            raise ValueError(f"Expected a closed JSON object input schema for {name}")
        props = schema.get("properties", {})
        bindings = entry["bindings"]
        seen_options = set()
        for binding in bindings:
            option = binding.get("option")
            kind = binding.get("kind", "value")
            if (set(binding) - {"parameter", "option", "kind"} or kind not in ("value", "flag", "repeat")
                    or (option is None and kind != "value")
                    or (option is not None and (not re.fullmatch(r"--[a-zA-Z][a-zA-Z0-9-]*", option)
                                                or option in ("--help", "--blender")
                                                or option in seen_options))):
                raise ValueError(f"Invalid argument binding for {name}")
            if option is not None:
                seen_options.add(option)
        mapped = [item["parameter"] for item in bindings]
        if len(set(mapped)) != len(mapped) or set(mapped) != set(props):
            raise ValueError(f"Each input field needs exactly one binding for {name}")
        if entry["result"]["channel"] != "stdout":
            raise ValueError(f"Unsupported result channel for {name}")
        codes = entry["exit_codes"]
        if (not isinstance(codes, dict) or not codes or any(not re.fullmatch(r"0|[1-9][0-9]*", code) for code in codes)):
            raise ValueError(f"Expected a nonempty exit-code map for {name}")
        tool = types.Tool.model_validate({"name": name, "description": entry.get("description"), "inputSchema": schema})
        result[name] = Command(tool, argv[1:], bindings, _validator(schema), _validator(entry["result"]["schema"]),
                               frozenset(map(int, codes)))
    return result


def _token(value: Any) -> str:
    if type(value) is str and value and "\x00" not in value:
        return value
    if type(value) is int or type(value) is float and math.isfinite(value):
        return str(value)
    raise ValueError("Expected a nonempty string or a finite number")


def _arguments(command: Command, request: dict) -> list[str]:
    command.input_validator.validate(request)
    argv = list(command.argv)
    for binding in command.bindings:
        param = binding["parameter"]
        if param not in request:
            continue
        value = request[param]
        option = binding.get("option")
        kind = binding.get("kind", "value")
        if kind == "flag":
            if type(value) is not bool or option is None:
                raise ValueError(f"Invalid flag value for {param}")
            if value:
                argv.append(option)
        elif kind == "repeat":
            if not isinstance(value, list) or option is None:
                raise ValueError(f"Expected an array for {param}")
            argv.extend(f"{option}={_token(item)}" for item in value)
        else:
            token = _token(value)
            if option is None and token.startswith("-"):
                raise ValueError(f"Positional value {param} cannot be an option")
            argv.append(f"{option}={token}" if option else token)
    return argv


def _invoke(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", *argv], cwd=ROOT,
                          stdin=subprocess.DEVNULL, capture_output=True, check=False,
                          encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})


def _reply(payload: dict, *, failed: bool) -> types.CallToolResult:
    text = types.TextContent(type="text", text=json.dumps(payload, ensure_ascii=True, allow_nan=False))
    return types.CallToolResult.model_validate({"content": [text], "structuredContent": payload, "isError": failed})


def create_server(catalog: Path) -> Server:
    commands = load_commands(catalog)
    server = Server("agr-core")
    serial = anyio.Lock()

    @server.list_tools()
    async def list_tools():
        return [command.tool for command in commands.values()]

    @server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict | None):
        command = commands.get(name)
        if command is None:
            return _reply({"error": f"Unavailable tool: {name}"}, failed=True)
        try:
            argv = _arguments(command, arguments if arguments is not None else {})
            async with serial:
                process = await anyio.to_thread.run_sync(_invoke, argv)
        except Exception as exc:
            return _reply({"error": str(exc)}, failed=True)
        payload: dict[str, Any] = {"exit_code": process.returncode, "result": None}
        try:
            payload["result"] = read_json(process.stdout)
            command.output_validator.validate(payload["result"])
        except Exception as exc:
            payload["error"] = f"CLI output did not satisfy the JSON contract: {exc}"
        if process.returncode not in command.exit_codes:
            payload["error"] = f"Undeclared CLI exit: {process.returncode}"
        if process.stderr:
            payload["stderr"] = process.stderr
        return _reply(payload, failed=process.returncode != 0 or "error" in payload)

    return server


async def _serve(catalog: Path) -> None:
    server = create_server(catalog)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m dt_ai.cli.core_mcp")
    parser.add_argument("--catalog", type=Path, default=CATALOG, help="trusted local catalogue file")
    args = parser.parse_args(argv)
    anyio.run(_serve, args.catalog)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
