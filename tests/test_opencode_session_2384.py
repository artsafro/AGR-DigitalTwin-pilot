"""#2384 / D468: the OpenCode reply proof runs in the core, and core MCP shows the exact sheet inline."""
import base64
import copy
import hashlib
import json
import os
import subprocess
import sys

import pytest
from PIL import Image

from dt_ai.cli import core_mcp
from dt_ai.intake import opencode_session, stage_sheet
from test_stage_sheet_2284 import bundle, sheet  # noqa: F401 - pytest fixture

SESSION = "ses_SheetReplyTest2384"
QUOTE = "Принимаю"


def transcript(job, data, project, *, reply=QUOTE):
    raw = open(data["png"], "rb").read()
    payload = {"exit_code": 0, "result": data}
    return {"info": {"id": SESSION, "location": {"directory": str(project)}}, "messages": [
        {"type": "user", "id": "msg_request", "text": "Покажи лист", "files": []},
        {"type": "assistant", "id": "msg_tool", "finish": "tool-calls", "content": [
            {"type": "tool", "id": "call_sheet", "name": "agrcore_stage_sheet", "state": {
                "status": "completed", "input": {"job": str(job), "stage": "3", "out": "x", "plan_only": True},
                "content": [{"type": "text", "text": json.dumps(payload)},
                            {"type": "file", "mime": "image/png",
                             "uri": "data:image/png;base64," + base64.b64encode(raw).decode()}]}}]},
        {"type": "assistant", "id": "msg_show", "finish": "stop", "content": [
            {"type": "text", "text": f"Принимаете лист?\nAGR_STAGE_SHEET_SHA256: {data['sha256']}"}]},
        {"type": "user", "id": "msg_reply", "text": reply, "files": []},
    ]}


def _other_image(t):
    t["messages"][1]["content"].append({"type": "tool", "name": "agrcore_preview", "state": {
        "status": "completed", "content": [{"type": "file", "mime": "image/png", "uri": "data:image/png;base64,AA=="}]}})


def _sheet_after_reply(t):
    t["messages"].append(copy.deepcopy(t["messages"][1]))


def _tool(t):
    return t["messages"][1]["content"][0]["state"]


def _swap_png(t):
    _tool(t)["content"][1]["uri"] = "data:image/png;base64," + base64.b64encode(b"\x89PNG other").decode()


def _payload(t, **change):
    payload = json.loads(_tool(t)["content"][0]["text"])
    payload.update(change)
    _tool(t)["content"][0]["text"] = json.dumps(payload)


MUTATIONS = {
    "other session id": lambda t: t["info"].update(id="ses_Other"),
    "subagent session": lambda t: t["info"].update(parentID="ses_Parent"),
    "other project": lambda t: t["info"]["location"].update(directory="C:/elsewhere"),
    "edited quote": lambda t: t["messages"][-1].update(text=QUOTE + "!"),
    "reply with attachment": lambda t: t["messages"][-1].update(files=[{"mime": "image/png"}]),
    "no hash question": lambda t: t["messages"][2]["content"][0].update(text="Принимаете?"),
    "other hash question": lambda t: t["messages"][2]["content"][0].update(text="AGR_STAGE_SHEET_SHA256: " + "0" * 64),
    "unfinished turn": lambda t: t["messages"][2].update(finish="tool-calls"),
    "two sheet calls": lambda t: t["messages"][1]["content"].append(copy.deepcopy(t["messages"][1]["content"][0])),
    "sheet after reply": _sheet_after_reply,
    "other picture in turn": _other_image,
    "other job": lambda t: _tool(t)["input"].update(job="OTHER-JOB"),
    "other stage": lambda t: _tool(t)["input"].update(stage="0"),
    "failed tool": lambda t: _tool(t).update(status="error"),
    "png bytes differ": _swap_png,
    "failed cli payload": lambda t: _payload(t, exit_code=2),
    "text only": lambda t: _tool(t)["content"].pop(),
    "extra content": lambda t: _tool(t)["content"].append({"type": "text", "text": "{}"}),
    "old adapter tool": lambda t: t["messages"][1]["content"][0].update(name="agrpilot_stage_sheet"),
    "format drift": lambda t: t.pop("messages"),
    "single user turn": lambda t: t["messages"].pop(0),
}


@pytest.fixture
def shown(bundle, tmp_path, monkeypatch):
    job = bundle[0]
    project = tmp_path / "opencode-project"
    project.mkdir()
    monkeypatch.setenv("AGR_INTAKE_ROOT", str(project))
    data = sheet(job)
    return job, data, project


def decide(job, data, *, quote=QUOTE, session=SESSION, source="opencode"):
    return stage_sheet.main("stage-decision", [str(job), data["stage"], "--sheet", data["sha256"], "--text", quote,
                                               "--who", "operator", "--source", source, "--session", session,
                                               "--receipt", data["receipt"]])


def files(job):
    return {p.relative_to(job): p.read_bytes() for p in job.rglob("*") if p.is_file()}


def test_opencode_reply_recorded_only_with_core_session_proof(shown, monkeypatch, capsys):
    job, data, project = shown
    seen = []
    monkeypatch.setattr(opencode_session, "export_session",
                        lambda sid, root: seen.append((sid, root)) or transcript(job, data, project))
    assert decide(job, data) == 0
    record = json.loads(capsys.readouterr().out)
    assert record["decision"] == "accept" and record["text"] == QUOTE and record["source"] == "opencode"
    assert seen == [(SESSION, project)]


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_opencode_reply_refused_without_exact_proof(shown, monkeypatch, capsys, name):
    job, data, project = shown
    exported = transcript(job, data, project)
    MUTATIONS[name](exported)
    monkeypatch.setattr(opencode_session, "export_session", lambda *_: exported)
    before = files(job)
    assert decide(job, data) == 2
    out = capsys.readouterr()
    assert not out.out and "ERROR:" in out.err
    assert files(job) == before


@pytest.mark.parametrize("quote", ["", "   "])
def test_opencode_empty_reply_refused(shown, monkeypatch, capsys, quote):
    job, data, project = shown
    monkeypatch.setattr(opencode_session, "export_session", lambda *_: transcript(job, data, project, reply=quote))
    before = files(job)
    assert decide(job, data, quote=quote) == 2
    assert files(job) == before


def test_opencode_reply_needs_project_and_valid_session(shown, monkeypatch, capsys):
    job, data, project = shown
    calls = []
    monkeypatch.setattr(opencode_session, "export_session", lambda *a: calls.append(a) or transcript(job, data, project))
    before = files(job)
    monkeypatch.delenv("AGR_INTAKE_ROOT")
    assert decide(job, data) == 2 and "AGR_INTAKE_ROOT" in capsys.readouterr().err
    monkeypatch.setenv("AGR_INTAKE_ROOT", str(project))
    assert decide(job, data, session="ses_bad-id") == 2 and "Invalid OpenCode session ID" in capsys.readouterr().err
    assert not calls and files(job) == before


def test_opencode_reply_fresh_cli_without_desktop_service_writes_nothing(shown, tmp_path):
    job, data, project = shown
    before = files(job)
    env = {**os.environ, "PYTHONUTF8": "1", "AGR_INTAKE_ROOT": str(project), "LOCALAPPDATA": str(tmp_path / "none")}
    run = subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", "stage-decision", str(job), data["stage"], "--sheet",
                          data["sha256"], "--text", QUOTE, "--who", "operator", "--source", "opencode",
                          "--session", SESSION, "--receipt", data["receipt"]],
                         capture_output=True, encoding="utf-8", env=env, timeout=120)
    assert run.returncode == 2 and not run.stdout
    assert "Cannot read the OpenCode session" in run.stderr
    assert files(job) == before


def test_other_sources_keep_their_contract(shown, monkeypatch, capsys):
    job, data, _ = shown
    monkeypatch.setattr(opencode_session, "export_session", lambda *_: pytest.fail("dsh must not read OpenCode"))
    assert decide(job, data, source="dsh", session="dsh-thread") == 0


def test_core_mcp_attaches_the_exact_sheet_png(tmp_path):
    png = tmp_path / "sheet.png"
    Image.new("RGB", (8, 8), "white").save(png)
    digest = hashlib.sha256(png.read_bytes()).hexdigest()
    payload = {"exit_code": 0, "result": {"png": str(png), "sha256": digest, "stage": "3"}}
    reply = core_mcp._reply(payload, failed=False)
    assert [c.type for c in reply.content] == ["text", "image"] and not reply.isError
    assert json.loads(reply.content[0].text) == payload
    assert hashlib.sha256(base64.b64decode(reply.content[1].data)).hexdigest() == digest
    assert reply.content[1].mimeType == "image/png"


@pytest.mark.parametrize("case", ["changed", "missing", "not png", "failed call"])
def test_core_mcp_never_attaches_an_unbound_picture(tmp_path, case):
    png = tmp_path / "sheet.png"
    Image.new("RGB", (8, 8), "white").save(png)
    digest = hashlib.sha256(png.read_bytes()).hexdigest()
    failed = case == "failed call"
    if case == "changed":
        Image.new("RGB", (8, 8), "black").save(png)
    elif case == "missing":
        png.unlink()
    elif case == "not png":
        png.write_bytes(b"GIF89a")
        digest = hashlib.sha256(b"GIF89a").hexdigest()
    reply = core_mcp._reply({"exit_code": 0, "result": {"png": str(png), "sha256": digest}}, failed=failed)
    assert [c.type for c in reply.content] == ["text"]
    assert reply.isError
    if not failed:
        assert "picture" in json.loads(reply.content[0].text)["error"]
