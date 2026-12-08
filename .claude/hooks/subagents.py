"""Hooks of the project's read-only subagents (.claude/agents/, docs/agents/WORKFLOW.md).

  py -3 .claude/hooks/subagents.py start          SubagentStart: the read-only reminder as additionalContext, and
                                                  a snapshot of `git status` for the stop check
  py -3 .claude/hooks/subagents.py stop           SubagentStop: tracked files changed during the run (by anyone,
                                                  not only the subagent) block the stop until the subagent names
                                                  them; for independent-checker also
                                                  a verdict table (a data row ending in pass / fail / not measured)
  py -3 .claude/hooks/subagents.py guard          PreToolUse in every subagent: Bash that plainly writes (a
                                                  redirect into a file, tee, sed -i, cp / mv / rm, git writes,
                                                  write_text / open(..., "w")) is denied
  py -3 .claude/hooks/subagents.py deny-geometry  PreToolUse in independent-checker: no reading of
                                                  src/dt_ai/geometry/ (it must not know how the model was built)

The hooks guard against a subagent forgetting it is read-only, not against a hostile one (user 2026-10-12 [D064]): Bash
stays arbitrary code. Input is the hook's JSON on stdin; anything but a JSON object blocks (fail closed).
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "hooks"))
from hook_input import read_stdin

REMINDER = ("Read-only subagent: report facts only - numbers, lists, tables, paths. No fixes, no proposals, no "
            "edits, no saves of any scene or file outside your report. The main agent decides.")
VERDICT_CELL = re.compile(r"^(pass|fail)$|^not measured\b", re.I)
WRITES = re.compile(r"(?<![<>=!-])>{1,2}\s*(?!&|\s*/dev/null|\s*nul\b)\S"     # a redirect into a file
                    r"|\btee\b|\bsed\s+(-\w*\s+)*-i|\b(cp|mv|rm|rmdir|del|copy|move|ren|mkdir -p\s+(src|docs|jobs))\b"
                    r"|\bgit\b[^|;&\n]*?\s(add|commit|push|checkout|switch|reset|restore|stash|rebase|merge|rm|mv"
                    r"|clean|apply|am|cherry-pick|revert|update-index|update-ref|config)\b"   # options may come first
                    r"|\b(Set-Content|Add-Content|Out-File|New-Item|Remove-Item|Copy-Item|Move-Item)\b"
                    r"|write_text|write_bytes|\.write\(|open\([^)]*['\"][wax]\+?b?['\"]", re.I)
SEARCH = re.compile(r"\b(grep|rg|find|findstr|Select-String|Get-ChildItem|dir|ls|cat|type|more|head|tail)\b", re.I)


_SESSION_ROOT = None                                 # the checkout of the hook payload's `cwd` (harness audit F2)


def _project_dir():
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


def _root():
    """The checkout the subagent runs in: a worktree session gets the MAIN checkout as CLAUDE_PROJECT_DIR."""
    return _SESSION_ROOT or _project_dir()


def _git_stdout(cwd, *args):
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, timeout=30)
        # Git emits UTF-8 paths on Windows, regardless of Python's legacy code page.
        return r.stdout.decode("utf-8") if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _checkout(cwd):
    path = Path((_git_stdout(cwd, "rev-parse", "--show-toplevel") or "").rstrip("\r\n"))
    try:
        return path if path.is_absolute() and path.is_dir() else None
    except OSError:
        return None


def _checkout_id(root):
    # The common Git dir is shared; --absolute-git-dir identifies the per-worktree admin dir.
    # The file ID also distinguishes a new admin directory created at the same path.
    git_dir = Path((_git_stdout(root, "rev-parse", "--absolute-git-dir") or "").rstrip("\r\n"))
    if git_dir.is_absolute():
        try:
            info = git_dir.stat()
            if info.st_ino:
                return [str(git_dir), info.st_dev, info.st_ino]
        except OSError:
            pass
    return None


def _forbidden():
    """src/dt_ai/geometry/ of the session's checkout AND of CLAUDE_PROJECT_DIR: a checker in a worktree must not
    read the main checkout's copy either."""
    return list(dict.fromkeys((base / "src" / "dt_ai" / "geometry").resolve() for base in (_root(), _project_dir())))


def _snapshot_path(agent_id):
    return Path(tempfile.gettempdir()) / f"agr-subagent-{re.sub(r'[^A-Za-z0-9_-]', '_', agent_id or 'x')}.status"


def _status(root):
    return _git_stdout(root, "-c", "core.quotepath=false", "status", "--porcelain", "--untracked-files=no")


def start(payload):
    cwd = payload.get("cwd")
    location = _project_dir() if cwd is None else cwd
    root = _checkout(location) if isinstance(location, (str, Path)) and location else None
    snapshot = _snapshot_path(payload.get("agent_id"))
    checkout_id = _checkout_id(root) if root is not None else None
    status = _status(root) if checkout_id is not None else None
    if status is None:
        snapshot.unlink(missing_ok=True)
    else:
        snapshot.write_text(json.dumps({"root": str(root), "checkout_id": checkout_id,
                                        "verified_cwd": cwd is not None, "status": status}), encoding="utf-8")
    return {"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": REMINDER}}


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")] if "|" in line else []


def _has_verdict_table(text):
    """A Markdown table: a header of 3+ cells, its delimiter row, then a data row whose last cell is exactly pass or
    fail, or starts with "not measured" (review 2 of #86)."""
    lines = text.splitlines()
    for i in range(len(lines) - 2):
        head, rule = _cells(lines[i]), _cells(lines[i + 1])
        if len(head) < 3 or len(rule) != len(head) or not all(c and set(c) <= set("-: ") for c in rule):
            continue
        for row in lines[i + 2:]:
            cells = _cells(row)
            if len(cells) != len(head):
                break
            if VERDICT_CELL.match(cells[-1]):
                return True
    return False


def _read_snapshot(path, stop_cwd):
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if (isinstance(record, dict) and isinstance(record.get("root"), str)
                and isinstance(record.get("status"), str) and isinstance(record.get("checkout_id"), list)
                and isinstance(record.get("verified_cwd"), bool)):
            root = Path(record["root"])
            if not root.is_absolute() or _checkout(root) != root or _checkout_id(root) != record["checkout_id"]:
                return None, None
            # A verified Start wins over the Stop cwd. An inferred Start cannot override contradictory evidence.
            if (record["verified_cwd"] or stop_cwd is None
                    or (isinstance(stop_cwd, str) and stop_cwd and _checkout(stop_cwd) == root)):
                return root, record["status"]
    except (OSError, ValueError):
        pass
    return None, None


def stop(payload):
    reasons = []
    before = _snapshot_path(payload.get("agent_id"))
    root, start_status = _read_snapshot(before, payload.get("cwd"))
    now = _status(root) if root is not None else None
    if now is None or start_status is None:
        reasons.append("the tracked-file check could not run; report that it was not checked and name any edits")
    elif now != start_status:
        changed = sorted(set(now.splitlines()) - set(start_status.splitlines()))
        paths = [line[3:].strip() for line in changed]
        last = payload.get("last_assistant_message") or ""
        unnamed = [p for p in paths if p not in last]
        if unnamed:                                  # named in the report, or the stop stays blocked
            reasons.append(f"tracked files changed while you ran (the main agent or another session may have "
                           f"changed them): {unnamed}; name each in your report and say whether you changed it "
                           "(you are read only)")
    if payload.get("agent_type") == "independent-checker" and not _has_verdict_table(
            payload.get("last_assistant_message") or ""):
        reasons.append("report the table: check | expected | measured | pass/fail")
    if reasons:                                      # a retry (stop_hook_active) must comply too (review 2 of #86)
        return {"decision": "block", "reason": "; ".join(reasons)}
    before.unlink(missing_ok=True)
    return {}


def _deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def guard(payload):
    if payload.get("tool_name") == "Bash" and WRITES.search(str((payload.get("tool_input") or {}).get("command", ""))):
        return _deny("read-only subagent: this command writes a file; report instead, the main agent writes")
    return {}


def _inside(path, base):
    try:
        return path == base or base in path.parents
    except TypeError:
        return False


def deny_geometry(payload):
    tool, args = payload.get("tool_name"), payload.get("tool_input") or {}
    geo = _forbidden()
    reason = ("independent-checker does not read src/dt_ai/geometry/: it checks the model, not how it was "
              "built")
    if tool == "Bash":                               # the checker runs tools/ and modules, it reads no source:
        low = str(args.get("command", "")).lower().replace("\\", "/")      # no path into src at all (review 2)
        recursive = SEARCH.search(low) and re.search(r"\s-[A-Za-z]*[rR][A-Za-z]*\b|--recursive|\brecurse\b|\bfind\b|"
                                                     r"\brg\b", str(args.get("command", "")))
        tokens = re.findall(r"[^\s'\"]+", low)
        root = any(t in (".", "./", "..", "../", "*", "./*", "~") or t.endswith("agr-digitaltwin") for t in tokens)
        allowed = re.search(r"(^|\s)(docs|benchmark|jobs|tools|tests|standards|c:/x)\S*", low)
        if "from_spec" in low or ("dt_ai" in low and "geometry" in low) \
                or re.search(r"(^|[\s'\"=:(/.])src(/|\s|$|['\")*])", low) \
                or re.search(r"\bgit\b[^|;&\n]*\sgrep\b", low) \
                or (recursive and (root or not allowed)):   # a root operand searches src too (review 3 of #86)
            return _deny(reason)
        return {}
    for key in ("file_path", "path", "notebook_path"):
        value = args.get(key)
        if not value:
            continue
        p = (_root() / value).resolve() if not Path(value).is_absolute() else Path(value).resolve()
        if any(_inside(p, g) or (tool in ("Grep", "Glob") and _inside(g, p)) for g in geo):   # an ancestor
            return _deny(reason)                                              # search reads it too
    if tool in ("Grep", "Glob") and not args.get("path") and any(_inside(g, _root().resolve()) for g in geo):
        return _deny(reason)                                                  # no path: the whole project
    pattern = str(args.get("pattern", "")) + str(args.get("glob", ""))
    if "dt_ai/geometry" in pattern.replace("\\", "/") or "from_spec" in pattern:
        return _deny(reason)
    return {}


def main(mode):
    global _SESSION_ROOT
    try:
        payload = json.loads(read_stdin() or "{}")
    except ValueError:
        payload = None
    if not isinstance(payload, dict):                # fail closed on anything but an object
        payload = None

    if mode == "start":
        out = start(payload or {})
    elif payload is None:
        out = {"decision": "block", "reason": "report the table (hook input unreadable)"} if mode == "stop" \
            else _deny("hook input unreadable")
    elif mode == "stop":
        out = stop(payload)
    elif mode == "guard":
        out = guard(payload)
    elif mode == "deny-geometry":
        cwd = payload.get("cwd")
        _SESSION_ROOT = _checkout(cwd) if isinstance(cwd, str) and cwd else None
        out = deny_geometry(payload)
    else:
        print(f"unknown mode {mode!r}", file=sys.stderr)
        return 2
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
