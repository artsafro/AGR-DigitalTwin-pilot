"""Prove that a stage reply is the user's own OpenCode turn after the exact displayed sheet (D468).

Pattern: n/a | new-case: core-owned OpenCode transcript proof moved out of the adapter (#2384).

The check used to live in the OpenCode adapter (``opencode_decision.py``). The core reads the
session itself through the local OpenCode CLI, so neither the agent nor the adapter can supply
the evidence it is judged by.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Callable

SHEET_TOOL = "agrcore_stage_sheet"  # core MCP server "agrcore" + catalogue tool "stage_sheet"
PROMPT = "AGR_STAGE_SHEET_SHA256:"
SESSION = re.compile(r"ses_[A-Za-z0-9]+")
MISMATCH = "Expected one exact outstanding sheet with its inline PNG and question in the OpenCode session"


class OpenCodeSessionError(ValueError):
    """The OpenCode transcript does not prove the reply; nothing may be recorded."""


def opencode_project() -> Path:
    root = os.environ.get("AGR_INTAKE_ROOT")
    if not root:
        raise OpenCodeSessionError("Set AGR_INTAKE_ROOT to the OpenCode project directory to verify an opencode reply")
    return Path(root)


def export_session(session_id: str, root: Path) -> dict[str, Any]:
    if not isinstance(session_id, str) or not SESSION.fullmatch(session_id):
        raise OpenCodeSessionError("Invalid OpenCode session ID")
    cli = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/ai.opencode.desktop/resources/opencode-cli.exe"
    try:
        exported = subprocess.run([str(cli), "session", "export", session_id], cwd=root, check=True,
                                  stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=30)
        return json.loads(exported.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise OpenCodeSessionError("Cannot read the OpenCode session from the local desktop service") from exc


def _tool_payload(call: dict) -> tuple[dict, bytes]:
    content = call["state"]["content"]
    texts = [p["text"] for p in content if p["type"] == "text"]
    images = [p["uri"] for p in content if p["type"] == "file" and p["mime"] == "image/png"]
    prefix = "data:image/png;base64,"
    if len(content) != 2 or len(texts) != 1 or len(images) != 1 or not images[0].startswith(prefix):
        raise OpenCodeSessionError(MISMATCH)
    try:
        payload = json.loads(texts[0])
        raw = base64.b64decode(images[0][len(prefix):], validate=True)
    except (ValueError, binascii.Error) as exc:
        raise OpenCodeSessionError(MISMATCH) from exc
    if not isinstance(payload, dict) or payload.get("exit_code") != 0 or not isinstance(payload.get("result"), dict):
        raise OpenCodeSessionError(MISMATCH)
    return payload["result"], raw


def _check(session: dict, session_id: str, quote: str, data: dict, same_job: Callable[[Any], bool], root: Path) -> str:
    info = session["info"]
    if (info["id"] != session_id or info.get("parentID")
            or Path(info["location"]["directory"]).resolve() != root.resolve()):
        raise OpenCodeSessionError("The reply belongs to a different OpenCode session or project")
    dialogue = [m for m in session["messages"] if m["type"] in {"user", "assistant", "synthetic", "shell"}]
    users = [i for i, m in enumerate(dialogue) if m["type"] == "user"]
    if len(users) < 2 or not isinstance(quote, str) or not quote.strip():
        raise OpenCodeSessionError("Expected the latest verbatim user reply in the OpenCode session")
    first, last = users[-2:]
    reply = dialogue[last]
    if reply.get("text") != quote:
        raise OpenCodeSessionError("Expected the latest verbatim user reply in the OpenCode session")
    if reply.get("files", []) != []:
        raise OpenCodeSessionError("Expected a plain-text reply without attachments in the OpenCode session")
    turn = dialogue[first + 1:last]
    if not turn or any(m["type"] != "assistant" for m in turn) or turn[-1].get("finish") != "stop":
        raise OpenCodeSessionError(MISMATCH)
    prompt = [line for p in turn[-1]["content"] if p["type"] == "text"
              for line in p["text"].splitlines() if line.startswith(PROMPT)]
    if prompt != [f"{PROMPT} {data['sha256']}"]:
        raise OpenCodeSessionError(MISMATCH)

    def sheet_calls(messages):
        return [p for m in messages if m["type"] == "assistant" for p in m["content"]
                if p["type"] == "tool" and p["name"] == SHEET_TOOL]

    calls = sheet_calls(turn)
    if len(calls) != 1 or sheet_calls(dialogue[last + 1:]):
        raise OpenCodeSessionError(MISMATCH)
    # Another picture in the same turn could be what the user actually answered.
    for part in (p for m in turn for p in m["content"]):
        if part["type"] == "tool" and part is not calls[0] and any(
                item["type"] == "file" and item["mime"].startswith("image/") for item in part["state"].get("content", [])):
            raise OpenCodeSessionError(MISMATCH)
    state = calls[0]["state"]
    if state["status"] != "completed" or state["input"].get("stage") != data["requested_stage"]:
        raise OpenCodeSessionError(MISMATCH)
    if not same_job(state["input"].get("job")):
        raise OpenCodeSessionError(MISMATCH)
    shown, raw = _tool_payload(calls[0])
    if (hashlib.sha256(raw).hexdigest() != data["sha256"]
            or any(shown.get(key) != data[key] for key in ("sha256", "stage", "requested_stage"))
            or not isinstance(shown.get("receipt"), str)
            or Path(shown["receipt"]).resolve() != Path(data["receipt"]).resolve()):
        raise OpenCodeSessionError(MISMATCH)
    return reply["text"]


def verify_stage_reply(session_id: str, quote: str, data: dict, same_job: Callable[[Any], bool], *,
                       root: Path | None = None, export: Callable[[str, Path], dict] | None = None) -> str:
    """Return the verbatim reply only if the session proves it answers the exact sheet in ``data``."""
    root = opencode_project() if root is None else root
    if not isinstance(session_id, str) or not SESSION.fullmatch(session_id):
        raise OpenCodeSessionError("Invalid OpenCode session ID")
    session = (export or export_session)(session_id, root)
    try:
        return _check(session, session_id, quote, data, same_job, root)
    except (KeyError, TypeError, AttributeError) as exc:
        raise OpenCodeSessionError("Unexpected OpenCode session export format; no decision recorded") from exc
