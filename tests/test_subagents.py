"""The project's read-only subagents (.claude/agents/) and their hooks (.claude/hooks/subagents.py)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude/hooks/subagents.py"
AGENTS = ["source-inspector", "pattern-librarian", "bench-runner", "independent-checker", "mesh-reader"]
TABLE = ("| check | expected | measured | pass/fail |\n|---|---|---|---|\n| bbox | 10 | 10.0 | pass |\n"
         "| levels | 3 | 2 | fail |")


def run(mode, payload, root=ROOT, *, utf8=None):
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(root)}
    options = []
    if utf8 is not None:
        env.pop("PYTHONUTF8", None)
        env.pop("PYTHONIOENCODING", None)
        options = ["-X", f"utf8={int(utf8)}"]
    result = subprocess.run([sys.executable, *options, str(HOOK), mode], input=raw,
                            capture_output=True, encoding="utf-8", env=env)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout) if result.stdout.strip() else {}


def frontmatter(name):
    text = (ROOT / f".claude/agents/{name}.md").read_text(encoding="utf-8")
    assert text.startswith("---\n")
    return yaml.safe_load(text.split("---\n")[1])


@pytest.mark.parametrize("name", AGENTS)
def test_every_subagent_is_read_only(name):
    meta = frontmatter(name)
    assert meta["name"] == name and meta["description"].lower().startswith("use when")
    tools = [t.strip() for t in meta["tools"].split(",")]
    assert not {"Edit", "Write", "NotebookEdit"} & set(tools)
    assert {t.strip() for t in meta["disallowedTools"].split(",")} >= {"Edit", "Write"}
    assert meta["model"] == "inherit" and meta["memory"] == "project"
    assert not any(t.startswith("mcp__") and (t.endswith("__*") or t.count("__") == 1) for t in tools)
    assert not [t for t in tools if any(w in t for w in ("delete", "create", "set_", "save", "execute", "edit",
                                                          "move", "rename", "batch_replace", "transform"))]
    bash_hooks = [h for e in meta["hooks"]["PreToolUse"] if "Bash" in e["matcher"] for h in e["hooks"]]
    assert any(h["command"].endswith("subagents.py\" guard") for h in bash_hooks)


def test_subagent_hooks_are_wired():
    hooks = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]
    for event, mode in (("SubagentStart", "start"), ("SubagentStop", "stop")):
        entry = hooks[event][0]
        assert all(n in entry["matcher"] for n in AGENTS) and f"subagents.py\" {mode}" in entry["hooks"][0]["command"]
    checker = frontmatter("independent-checker")["hooks"]["PreToolUse"]
    assert any("deny-geometry" in h["command"] for e in checker for h in e["hooks"])


@pytest.fixture(autouse=True)
def isolated_snapshots(tmp_path, monkeypatch):
    # Agent IDs are fixed; parallel worktrees must not share their status files.
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmp_path))


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (["init", "-q"], ["config", "user.email", "t@x"], ["config", "user.name", "t"]):
        subprocess.run(["git", *args], cwd=repo, check=True)
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "a"], cwd=repo, check=True)
    return repo


def test_start_gives_the_read_only_reminder(repo):
    out = run("start", {"agent_type": "bench-runner", "agent_id": "t-start"}, root=repo)
    assert out["hookSpecificOutput"]["hookEventName"] == "SubagentStart"
    assert "Read-only" in out["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("message, ok", [
    ("Everything looks fine.", False),
    ("| check | expected | measured | pass/fail |\n|---|---|---|---|\n| bbox | 10 | 99 | unknown |", False),
    ("| pass |\n| prose |\n| no verdict table |", False),                    # review 1 of #86
    (TABLE, True),
    ("check | expected | measured | pass/fail\n---|---|---|---\nbbox | 10 | 10 | pass", True),   # no outer pipes
    ("| check | expected | measured | pass/fail |\n|---|---|---|---|\n| uv | - | - | not measured: no UV |", True),
    ("bbox | 10 | 10 | pass", False),                                          # review 2 of #86: no table
    ("| check | expected | measured | pass/fail |\n|---|---|---|---|\n| bbox | 10 | 10 | pass-through |", False),
])
def test_stop_wants_a_verdict_table_from_the_checker(message, ok, repo):
    run("start", {"agent_id": "t-stop"}, root=repo)
    out = run("stop", {"agent_type": "independent-checker", "agent_id": "t-stop", "last_assistant_message": message},
              root=repo)
    assert (out == {}) is ok, out
    if not ok:                                                                # a retry must comply too (review 2)
        run("start", {"agent_id": "t-stop"}, root=repo)
        assert run("stop", {"agent_type": "independent-checker", "agent_id": "t-stop", "stop_hook_active": True,
                            "last_assistant_message": message}, root=repo)["decision"] == "block"
    if not ok:
        assert out["decision"] == "block" and "report the table" in out["reason"]


def test_stop_names_tracked_files_a_subagent_changed(repo):
    run("start", {"agent_id": "t-changed"}, root=repo)
    (repo / "a.txt").write_text("changed\n", encoding="utf-8")
    out = run("stop", {"agent_type": "bench-runner", "agent_id": "t-changed", "last_assistant_message": "done"},
              root=repo)
    assert out["decision"] == "block" and "a.txt" in out["reason"]
    retry = {"agent_type": "bench-runner", "agent_id": "t-changed", "stop_hook_active": True}
    assert run("stop", {**retry, "last_assistant_message": "Done."}, root=repo)["decision"] == "block"   # review 2
    assert run("stop", {**retry, "last_assistant_message": "I changed a.txt."}, root=repo) == {}


@pytest.fixture
def worktree(repo):
    wt = repo.parent / "wt"
    subprocess.run(["git", "worktree", "add", "-q", "-b", "claude/x-fe12ef", str(wt)], cwd=repo, check=True,
                   capture_output=True)
    return wt


def test_stop_checks_the_checkout_the_subagent_runs_in(repo, worktree):
    """Harness audit 2026-12-07 F2: in a worktree session CLAUDE_PROJECT_DIR is the main checkout; payload cwd wins."""
    ids = {"agent_type": "bench-runner", "agent_id": "t-wt", "cwd": str(worktree)}
    run("start", ids, root=repo)
    (repo / "a.txt").write_text("main checkout edit\n", encoding="utf-8")      # another checkout entirely
    assert run("stop", {**ids, "last_assistant_message": "done"}, root=repo) == {}
    run("start", ids, root=repo)
    (worktree / "a.txt").write_text("changed\n", encoding="utf-8")
    out = run("stop", {**ids, "last_assistant_message": "done"}, root=repo)
    assert out["decision"] == "block" and "a.txt" in out["reason"]


@pytest.mark.parametrize("stop_cwd", ["missing", "main"])
def test_stop_uses_start_checkout_when_event_cwd_changes(repo, worktree, stop_cwd):
    ids = {"agent_type": "bench-runner", "agent_id": "t-bound-root"}
    run("start", {**ids, "cwd": str(worktree)}, root=repo)
    (worktree / "a.txt").write_text("changed\n", encoding="utf-8")
    event = {**ids, "last_assistant_message": "done"}
    if stop_cwd == "main":
        event["cwd"] = str(repo)
    out = run("stop", event, root=repo)
    assert out.get("decision") == "block" and "a.txt" in out["reason"]
    assert run("stop", {**event, "stop_hook_active": True, "last_assistant_message": "a.txt changed"},
               root=repo) == {}


def test_stop_blocks_if_start_checkout_is_gone(repo, worktree):
    ids = {"agent_id": "t-removed-root"}
    run("start", {**ids, "cwd": str(worktree)}, root=repo)
    subprocess.run(["git", "worktree", "remove", str(worktree)], cwd=repo, check=True)
    out = run("stop", ids, root=repo)
    assert out.get("decision") == "block" and "tracked-file check could not run" in out["reason"]


def test_stop_blocks_if_inferred_start_checkout_conflicts_with_stop(repo, worktree):
    ids = {"agent_id": "t-inferred-root"}
    run("start", ids, root=repo)
    (worktree / "a.txt").write_text("changed\n", encoding="utf-8")
    out = run("stop", {**ids, "cwd": str(worktree)}, root=repo)
    assert out.get("decision") == "block" and "tracked-file check could not run" in out["reason"], out


def test_stop_blocks_if_start_worktree_is_replaced_at_same_path(repo, worktree):
    ids = {"agent_id": "t-replaced-root", "cwd": str(worktree)}
    run("start", ids, root=repo)
    (worktree / "a.txt").write_text("changed\n", encoding="utf-8")
    moved = worktree.with_name("moved")
    subprocess.run(["git", "worktree", "move", str(worktree), str(moved)], cwd=repo, check=True)
    subprocess.run(["git", "worktree", "add", "-q", "--detach", str(worktree)], cwd=repo, check=True)
    assert (moved / "a.txt").read_text(encoding="utf-8") == "changed\n"
    assert (worktree / "a.txt").read_text(encoding="utf-8") == "a\n"
    out = run("stop", ids, root=repo)
    assert out.get("decision") == "block" and "tracked-file check could not run" in out["reason"], out


def test_stop_blocks_if_start_checkout_and_git_dir_paths_are_reused(repo):
    ids = {"agent_id": "t-reused-git-dir", "cwd": str(repo)}
    run("start", ids, root=repo)
    (repo / "a.txt").write_text("changed\n", encoding="utf-8")
    moved = repo.rename(repo.with_name("original"))
    subprocess.run(["git", "clone", "-q", str(moved), str(repo)], check=True)
    out = run("stop", ids, root=repo)
    assert out.get("decision") == "block" and "tracked-file check could not run" in out["reason"], out


def test_stop_accepts_inferred_start_when_stop_resolves_same_checkout(repo):
    ids = {"agent_id": "t-confirmed-fallback"}
    run("start", ids, root=repo)
    subdir = repo / "subdir"
    subdir.mkdir()
    assert run("stop", {**ids, "cwd": str(subdir)}, root=repo) == {}


@pytest.mark.skipif(os.name != "nt", reason="Windows legacy locale regression")
@pytest.mark.parametrize("start_utf8, stop_utf8", [(False, True), (True, False), (True, True)])
def test_non_ascii_checkout_and_status_under_windows_locale(repo, start_utf8, stop_utf8):
    wt = repo.parent / "Работа"
    name = "План.txt"
    (repo / name).write_text("original\n", encoding="utf-8")
    subprocess.run(["git", "add", "--", name], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "add tracked file"], cwd=repo, check=True)
    subprocess.run(["git", "worktree", "add", "-q", "--detach", str(wt)], cwd=repo, check=True)
    ids = {"agent_id": "t-locale", "cwd": str(wt)}
    assert run("start", ids, root=repo, utf8=start_utf8)["hookSpecificOutput"]["hookEventName"] == "SubagentStart"
    (wt / name).write_text("changed\n", encoding="utf-8")
    event = {**ids, "last_assistant_message": "done"}
    out = run("stop", event, root=repo, utf8=stop_utf8)
    assert out.get("decision") == "block" and name in out["reason"]
    assert run("stop", {**event, "last_assistant_message": f"{name} changed"}, root=repo, utf8=stop_utf8) == {}


def test_stop_reason_does_not_claim_the_subagent_changed_the_files(repo):
    """F2: the main agent keeps working while a background subagent runs; the block must not assert authorship."""
    run("start", {"agent_id": "t-who"}, root=repo)
    (repo / "a.txt").write_text("changed by the main agent\n", encoding="utf-8")
    reason = run("stop", {"agent_type": "bench-runner", "agent_id": "t-who", "last_assistant_message": "done"},
                 root=repo)["reason"]
    assert "during your run" not in reason
    assert "may have changed them" in reason and "whether you changed it" in reason and "a.txt" in reason


def test_checker_in_a_worktree_reads_geometry_of_neither_checkout(repo, worktree):
    """F2 root change must not open the main checkout's geometry to a checker running in a worktree."""
    for base in (repo, worktree):
        out = run("deny-geometry", {"tool_name": "Read", "cwd": str(worktree),
                                    "tool_input": {"file_path": str(base / "src/dt_ai/geometry/x.py")}}, root=repo)
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny", base
    out = run("deny-geometry", {"tool_name": "Grep", "cwd": str(worktree), "tool_input": {"pattern": "x"}}, root=repo)
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("raw", ["not json", "[]", "null", '"x"'])
def test_hooks_fail_closed_on_bad_input(raw):
    assert run("stop", raw)["decision"] == "block"
    for mode in ("guard", "deny-geometry"):
        assert run(mode, raw)["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("command, denied", [
    ("python -c \"from pathlib import Path; Path('docs/x.txt').write_text('y')\"", True),   # review 1 of #86
    ("echo x > docs/x.txt", True),
    ("git commit -qm x", True),
    ("sed -i s/a/b/ src/dt_ai/spec/mesh.py", True),
    ("rm -rf jobs/OBJ03", True),
    ("git -C . restore docs/probe.txt", True),                                  # review 2 of #86
    ("git -c core.x=y commit -qm x", True),
    ("uv run python tools/qa/run_benchmark.py --etalon e.fbx --object o.json --tolerances t.json --output C:/x/o", False),
    ("uv run python -m pytest -q -p no:cacheprovider --basetemp=C:/x/t tests/test_subagents.py", False),
    ("git log -1 --oneline", False),
    ("grep -n plane docs/domain/patterns/opening-plane.md 2>/dev/null", False),
])
def test_guard_denies_plain_writes_in_bash(command, denied):
    out = run("guard", {"tool_name": "Bash", "tool_input": {"command": command}})
    assert (out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny") is denied


@pytest.mark.parametrize("tool, tool_input, denied", [
    ("Read", {"file_path": "src/dt_ai/geometry/from_spec.py"}, True),
    ("Read", {"file_path": "src/dt_ai/./geometry/from_spec.py"}, True),                  # review 1 of #86
    ("Read", {"file_path": str(ROOT / "src/dt_ai/geometry/from_spec.py")}, True),
    ("Grep", {"pattern": "def build", "path": "src/dt_ai"}, True),                         # an ancestor search
    ("Grep", {"pattern": "def build"}, True),                                              # the whole project
    ("Glob", {"pattern": "src/dt_ai/geometry/*.py"}, True),
    ("Bash", {"command": "cd src/dt_ai && cat geometry/from_spec.py"}, True),
    ("Bash", {"command": "grep -rn build src"}, True),
    ("Bash", {"command": "grep -R FORBIDDEN ./src"}, True),                       # review 2 of #86
    ("Bash", {"command": "cat src/dt_ai/*/*.py"}, True),
    ("Bash", {"command": "grep -rn plane ."}, True),
    ("Bash", {"command": "git grep FORBIDDEN"}, True),                            # review 3 of #86
    ("Bash", {"command": "grep -R FORBIDDEN . docs"}, True),
    ("Bash", {"command": "grep -rn plane docs/domain/patterns"}, False),
    ("Read", {"file_path": "src/twinqa/geometry/checks.py"}, False),
    ("Grep", {"pattern": "opening", "path": "docs/domain/patterns"}, False),
    ("Bash", {"command": "uv run python tools/qa/check_geometry.py --model m.json"}, False),
])
def test_the_checker_never_reads_how_the_model_was_built(tool, tool_input, denied):
    out = run("deny-geometry", {"tool_name": tool, "tool_input": tool_input})
    assert (out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny") is denied
