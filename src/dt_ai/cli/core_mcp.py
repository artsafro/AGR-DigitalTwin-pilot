"""Serve the scenario catalogue as local stdio MCP tools.

Pattern: n/a | new-case: typed catalogue-to-CLI translation without scenario logic.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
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
    result: dict[str, Any]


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


def _result_contract(name: str, result: dict, schema: dict, codes: dict) -> dict:
    exits = result.get("codes")
    if (not isinstance(exits, list) or 0 not in exits or len(set(exits)) != len(exits)
            or any(type(code) is not int or str(code) not in codes for code in exits)):
        raise ValueError(f"Result codes must be declared exits including 0 for {name}")
    fields = {"channel", "schema", "codes"}
    if result.get("channel") == "stdout" and set(result) == fields:
        return {"channel": "stdout", "codes": frozenset(exits)}
    if result.get("channel") == "json_file":
        key = "relative_path" if "relative_path" in result else "suffix"
        pattern = r"[a-zA-Z0-9_-]+\.json" if key == "relative_path" else r"\.[a-z0-9_]+\.json"
        parameter = result.get("parameter")
        if (set(result) == fields | {"parameter", key} and isinstance(result[key], str)
                and re.fullmatch(pattern, result[key]) and parameter in schema.get("required", [])
                and schema["properties"][parameter].get("type") == "string"):
            return {"channel": "json_file", "codes": frozenset(exits), "parameter": parameter, key: result[key]}
    # Refuse rather than scrape logs or present a different output (catalogue contract).
    raise ValueError(f"Unsupported result channel for {name}")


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
                or not all(isinstance(token, str) and re.fullmatch(r"[a-z][a-z0-9-]*", token) for token in argv[1:])):
            raise ValueError(f"Expected a fixed agr command for {ident}")
        # Never bypass operator ownership even if a catalogue accidentally marks this CLI writer as agent-facing.
        if (argv[1] in {"stage-decision", "delivery-export", "build-manifest", "package-npm", "checker", "npm-ids"}
                or argv[1] == "library" and argv[2:3] != ["check-job"]):
            continue
        name = entry["mcp_name"]
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", name) or name in result:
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
        # Reserve the NPM stage, while allowing independent read-only validate tools.
        if argv[1] in {"ground-repair-check", "twin-review", "stage-study"} and "--out" in seen_options:
            continue
        if argv[1] == "validate" and (ident in {"validate-npm", "validate-site-npm"}
                                      or name in {"validate_npm", "validate_site_npm"}
                                      or ("--build-manifest" in seen_options
                                          and seen_options.intersection({"--npm-atlas", "--site-layout"}))):
            continue
        mapped = [item["parameter"] for item in bindings]
        if len(set(mapped)) != len(mapped) or set(mapped) != set(props):
            raise ValueError(f"Each input field needs exactly one binding for {name}")
        codes = entry["exit_codes"]
        if (not isinstance(codes, dict) or "0" not in codes
                or any(not re.fullmatch(r"0|[1-9][0-9]*", code) for code in codes)):
            raise ValueError(f"Expected an exit-code map including 0 for {name}")
        contract = _result_contract(name, entry["result"], schema, codes)
        tool = types.Tool.model_validate({"name": name, "description": entry.get("description"), "inputSchema": schema})
        result[name] = Command(tool, argv[1:], bindings, _validator(schema), _validator(entry["result"]["schema"]),
                               frozenset(map(int, codes)), contract)
    return result


def _token(value: Any) -> str:
    if type(value) is int or type(value) is float and math.isfinite(value):
        value = str(value)
    # Catalogue bindings place values as separate argv entries; a leading dash would be read as an option.
    if type(value) is str and value and "\x00" not in value and not value.startswith("-"):
        return value
    raise ValueError("Expected a nonempty string or finite number that does not start with '-'")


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
            for item in value:
                argv.extend([option, _token(item)])
        else:
            argv.extend([option, _token(value)] if option else [_token(value)])
    return argv


def _result_file(command: Command, request: dict) -> Path | None:
    contract = command.result
    if contract["channel"] != "json_file":
        return None
    base = Path(request[contract["parameter"]])
    base = base if base.is_absolute() else ROOT / base  # the CLI runs in ROOT
    if "relative_path" in contract:
        return base / contract["relative_path"]
    return base.with_name(base.name + contract["suffix"])


def _invoke(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", *argv], cwd=ROOT,
                          stdin=subprocess.DEVNULL, capture_output=True, check=False,
                          encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})


def execute(command: Command, request: dict, invoke=_invoke) -> tuple[dict, bool]:
    """Run one catalogue command; return the MCP payload and whether it is an error."""
    try:
        argv = _arguments(command, request)
        target = _result_file(command, request)
        if target is not None and os.path.lexists(target):
            raise ValueError(f"Result file already exists; choose a new output: {target}")
    except Exception as exc:
        return {"error": str(exc)}, True
    process = invoke(argv)
    payload: dict[str, Any] = {"exit_code": process.returncode, "result": None}
    if process.returncode not in command.exit_codes:
        payload["error"] = f"Undeclared CLI exit: {process.returncode}"
    if process.returncode in command.result["codes"]:
        try:
            payload["result"] = read_json(target.read_bytes() if target is not None else process.stdout)
            command.output_validator.validate(payload["result"])
        except Exception as exc:
            payload.setdefault("error", f"CLI output did not satisfy the JSON contract: {exc}")
    elif process.stdout:
        payload["stdout"] = process.stdout  # diagnostic exit: no JSON guarantee, keep the text verbatim
    if process.stderr:
        payload["stderr"] = process.stderr
    return payload, process.returncode != 0 or "error" in payload


def _sheet_picture(payload: dict) -> types.ImageContent | None:
    """Attach a result picture only when its bytes still match the hash the command returned."""
    result = payload.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("png"), str) or not isinstance(result.get("sha256"), str):
        return None
    try:
        raw = Path(result["png"]).read_bytes()
    except OSError as exc:
        raise ValueError(f"Result picture is unreadable: {exc}") from exc
    if not raw.startswith(b"\x89PNG\r\n\x1a\n") or hashlib.sha256(raw).hexdigest() != result["sha256"]:
        raise ValueError("Result picture no longer matches its sha256; request a new one")
    return types.ImageContent.model_validate(
        {"type": "image", "mimeType": "image/png", "data": base64.b64encode(raw).decode("ascii")})


def _reply(payload: dict, *, failed: bool) -> types.CallToolResult:
    picture = None
    if not failed:
        try:
            # The operator answers the inline picture; the core OpenCode reply proof needs these exact bytes (D468).
            picture = _sheet_picture(payload)
        except ValueError as exc:
            payload, failed = {**payload, "error": str(exc)}, True
    text = types.TextContent(type="text", text=json.dumps(payload, ensure_ascii=True, allow_nan=False))
    content = [text] if picture is None else [text, picture]
    return types.CallToolResult.model_validate({"content": content, "structuredContent": payload, "isError": failed})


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
        async with serial:
            payload, failed = await anyio.to_thread.run_sync(execute, command, arguments if arguments is not None else {})
        return _reply(payload, failed=failed)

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
