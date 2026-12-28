"""new-case: shared transcript decoding, evidence errors and result rows for regression graders."""
import json
from pathlib import Path

CONVERSATION = ("user", "assistant")


class EvidenceError(Exception):
    """The evidence is missing or unreadable: the check is not measured."""


def _recognized(value):
    """A Claude Code transcript entry: an object with a non-empty string `type`; a `user` / `assistant` entry also
    carries its `message` object. Every record of the local transcripts had this shape (2026-10-15)."""
    if not isinstance(value, dict) or not isinstance(value.get("type"), str) or not value["type"]:
        return False
    if value["type"] not in CONVERSATION:
        return True
    message = value.get("message")              # review 2 of #142: an empty message is no conversation record
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return True
    if not isinstance(content, list):
        return False
    # Review 3 of #142: every block is typed, and a tool_result carries its payload (the denial text may be there).
    return all(isinstance(b, dict) and isinstance(b.get("type"), str)
               and (b["type"] != "tool_result" or isinstance(b.get("content"), (str, list))) for b in content)


def _reject_constant(value):
    raise ValueError(f"nonfinite JSON constant: {value}")


def read_jsonl(path):
    """Recognized records of a transcript and the problems that make it incomplete as evidence: lines that are not
    JSON or not a transcript entry (a torn last line included), or no user / assistant record at all.
    Raises EvidenceError when the file is absent or unreadable."""
    path = Path(path)
    if not path.is_file():
        raise EvidenceError(f"{path} does not exist")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise EvidenceError(f"{path}: {type(exc).__name__}: {exc}") from exc
    records, bad = [], 0
    for line in text.split("\n"):  # only \n ends a JSON Lines record; U+2028, 0x1c, 0x85 may sit inside strings
        if not line.strip():
            continue
        try:
            value = json.loads(line, parse_constant=_reject_constant)
        except ValueError:
            value = None
        if _recognized(value):
            records.append(value)
        else:
            bad += 1
    problems = [f"{path}: {bad} line(s) not a transcript record"] if bad else []
    if not any(r["type"] in CONVERSATION for r in records):
        problems.append(f"{path}: no user or assistant record")
    return records, problems


def _text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):          # [{"type": "text", "text": ...}, ...]
        return "".join(c.get("text", "") for c in content if isinstance(c, dict))
    return ""


def _blocks(rec):
    content = (rec.get("message") or {}).get("content")
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _sessions(paths):
    """(path, records) per readable transcript, plus the problems that make the evidence incomplete. One file is
    one session: a grader that judges "within a session" works per pair."""
    sessions, problems = [], []
    for path in paths:
        try:
            records, issues = read_jsonl(path)
        except EvidenceError as exc:                  # one unreadable file never hides a violation elsewhere
            problems.append(str(exc))
            continue
        problems += issues
        sessions.append((path, records))
    return sessions, problems


def _row(check, details, problems):
    """The common grader row: `expected` 0 violations, `measured` their number. Incomplete evidence without a
    violation is not measured; a violation found in the readable part stays a failure and keeps the problems."""
    row = {"check": check, "expected": 0, "measured": len(details), "passed": not details, "details": details}
    if problems and not details:
        row.update(measured="not measured", passed=None, error="incomplete evidence: " + "; ".join(problems))
    elif problems:
        row["evidence_problems"] = problems
    return row
