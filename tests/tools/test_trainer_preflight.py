"""#2114: sandbox write pre-flight of a fresh trainer run folder.

Pattern: n/a | new-case: trainer launcher write pre-flight tests (no production module added).
"""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/trainer"))
import trainer as T  # noqa: E402

_E = {"key": {"path": "C:/synthetic/review-k2/K2_v002r1_body_quad.fbx", "sha256": "ab" * 32},
      "rejected": [{"path": "C:/synthetic/review-k2/k2_v001_body_quad.fbx", "sha256": "cd" * 32}],
      "hidden_repo_paths": ["jobs/G22"]}
_ETALON = {**_E, "id": "synthetic", "practice_ready": True, "scenario": "fixture", "sources": [],
           "task": "Synthetic pre-flight probe."}


def _fresh_run(tmp_path):
    run = tmp_path / "slot"
    (run / "built").mkdir(parents=True)
    return run


def _scripted_probe(results, seen=None):
    """Probe double: returns the scripted (ok, detail) per call; records the built path it got."""
    calls = iter(results)

    def probe(built):
        if seen is not None:
            seen.append(Path(built))
        r = next(calls)
        if isinstance(r, BaseException):
            raise r
        return r
    return probe


def _practice_repo(tmp_path, monkeypatch, launched):
    src = tmp_path / "src"
    (src / "docs/agents").mkdir(parents=True)
    (src / "docs/agents/skeletons.json").write_text('{"cells": {}}', encoding="utf-8")
    for cmd in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "f"]):
        subprocess.run(["git", "-C", str(src), *cmd], check=True)
    monkeypatch.setattr(T, "ROOT", src)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "no-auth"))
    monkeypatch.setattr(T, "_run_windows_codex", lambda cmd, **kw: launched.append(cmd) or 0)
    real_run = subprocess.run

    def run(cmd, **kw):
        if len(cmd) > 1 and cmd[1] == "exec":
            launched.append(cmd)
            return subprocess.CompletedProcess(cmd, 0)
        return real_run(cmd, **kw)
    monkeypatch.setattr(T.subprocess, "run", run)


def test_write_preflight_passes_on_a_writable_fresh_built(tmp_path):
    run = _fresh_run(tmp_path)
    seen = []
    rec = T.sandbox_write_preflight(run, _scripted_probe([(True, "OK")], seen))
    assert rec["status"] == "pass" and len(rec["attempts"]) == 1 and rec["recreated"] is False
    assert seen == [(run / "built").resolve()]
    assert list((run / "built").iterdir()) == []


def test_write_preflight_recreates_built_once_then_passes(tmp_path):
    run = _fresh_run(tmp_path)
    rec = T.sandbox_write_preflight(run, _scripted_probe([(False, "Errno 13"), (True, "OK")]))
    assert rec["status"] == "pass" and rec["recreated"] is True and len(rec["attempts"]) == 2
    assert (run / "built").is_dir() and list((run / "built").iterdir()) == []


def test_write_preflight_stops_tool_broken_sandbox_write_after_one_recreate(tmp_path):
    run = _fresh_run(tmp_path)
    probe = _scripted_probe([(False, "Errno 13"), (False, "Errno 13"), (True, "never asked")])
    rec = T.sandbox_write_preflight(run, probe)
    assert rec["status"] == "fail" and rec["stop"] == "tool_broken" and rec["reason"] == "sandbox_write"
    assert len(rec["attempts"]) == 2 and rec["recreated"] is True
    assert all(a["ok"] is False and "Errno 13" in a["detail"] for a in rec["attempts"])


@pytest.mark.parametrize("bad", [OSError("launcher gone"), subprocess.TimeoutExpired("codex", 1)],
                         ids=["oserror", "timeout"])
def test_write_preflight_probe_crash_is_a_failure_not_a_pass(tmp_path, bad):
    run = _fresh_run(tmp_path)
    rec = T.sandbox_write_preflight(run, _scripted_probe([bad, bad]))
    assert rec["status"] == "fail" and rec["reason"] == "sandbox_write" and len(rec["attempts"]) == 2


def test_write_preflight_ok_claim_with_leftover_probe_file_fails_closed(tmp_path):
    run = _fresh_run(tmp_path)

    def liar(built):
        (Path(built) / T.WRITE_PROBE).write_text("left", encoding="utf-8")
        return True, "OK"
    rec = T.sandbox_write_preflight(run, liar)
    assert rec["status"] == "fail" and all("left" in a["detail"] for a in rec["attempts"])
    assert not (run / "built" / T.WRITE_PROBE).exists()  # the parent removes its own probe file


def test_write_preflight_never_deletes_foreign_built_content(tmp_path):
    run = _fresh_run(tmp_path)
    foreign = run / "built" / "parts.json"
    foreign.write_text("{}", encoding="utf-8")
    rec = T.sandbox_write_preflight(run, _scripted_probe([(False, "Errno 13"), (True, "OK")]))
    assert rec["status"] == "fail" and rec["reason"] == "sandbox_write" and rec["recreated"] is False
    assert foreign.read_text(encoding="utf-8") == "{}"


@pytest.mark.parametrize("layout", ["no-built", "built-is-file"])
def test_write_preflight_missing_or_alternate_built_is_an_error(tmp_path, layout):
    run = tmp_path / "slot"
    run.mkdir()
    if layout == "built-is-file":
        (run / "built").write_text("x", encoding="utf-8")
    with pytest.raises(T.TrainerError, match="built"):
        T.sandbox_write_preflight(run, _scripted_probe([(True, "OK")]))


def test_local_write_probe_writes_reads_and_deletes(tmp_path):
    ok, detail = T.local_write_probe(tmp_path)
    assert ok is True and detail.startswith(T.PROBE_TOKEN)
    assert list(tmp_path.iterdir()) == []


def test_codex_sandbox_probe_runs_through_the_launcher_with_the_run_as_root(tmp_path, monkeypatch):
    run = _fresh_run(tmp_path)
    seen = {}
    real_run = subprocess.run

    def fake(cmd, **kwargs):
        seen["cmd"], seen["env"] = cmd, kwargs.get("env")
        assert kwargs.get("stdin") is subprocess.DEVNULL and kwargs.get("timeout")
        return real_run(cmd[cmd.index("--") + 1:], **{k: v for k, v in kwargs.items() if k != "env"})
    monkeypatch.setattr(T.subprocess, "run", fake)
    ok, detail = T.codex_sandbox_write_probe(run, "codex.exe", env={"X": "1"})(run / "built")
    cmd = seen["cmd"]
    assert ok is True, detail
    assert cmd[:2] == ["codex.exe", "sandbox"]
    assert cmd[cmd.index("-C") + 1] == str(run.resolve()) and cmd[cmd.index("-P") + 1] == ":workspace"
    assert 'windows.sandbox="unelevated"' in cmd and seen["env"] == {"X": "1"}
    assert list((run / "built").iterdir()) == []


@pytest.mark.parametrize("rc,stdout", [(1, ""), (0, ""), (0, "something else")],
                         ids=["nonzero", "silent-zero", "no-token"])
def test_codex_sandbox_probe_needs_exit0_and_the_token(tmp_path, monkeypatch, rc, stdout):
    run = _fresh_run(tmp_path)
    monkeypatch.setattr(T.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, rc, stdout, "PermissionError: [Errno 13]"))
    ok, detail = T.codex_sandbox_write_probe(run, "codex.exe", env={})(run / "built")
    assert ok is False and f"rc={rc}" in detail


def test_cmd_run_stops_tool_broken_before_launch_when_built_is_not_writable(tmp_path, monkeypatch):
    launched = []
    _practice_repo(tmp_path, monkeypatch, launched)
    out = tmp_path / "run"
    args = SimpleNamespace(etalon="synthetic", lane="codex", out=out, head="HEAD", dry_run=False, timeout_s=30,
                           write_probe=_scripted_probe([(False, "Errno 13"), (False, "Errno 13")]))
    assert T.cmd_run(args, {"etalons": [_ETALON]}) == 1
    assert launched == []
    rec = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert rec["exit"] is None and rec["stop"] == "tool_broken: sandbox_write"
    assert rec["preflight"]["status"] == "fail" and len(rec["preflight"]["attempts"]) == 2


def test_cmd_run_records_a_passing_preflight(tmp_path, monkeypatch):
    launched = []
    _practice_repo(tmp_path, monkeypatch, launched)
    out = tmp_path / "run"
    args = SimpleNamespace(etalon="synthetic", lane="codex", out=out, head="HEAD", dry_run=False, timeout_s=30)
    assert T.cmd_run(args, {"etalons": [_ETALON]}) == 0
    assert len(launched) == 1
    rec = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert rec["preflight"]["status"] == "pass" and "stop" not in rec
