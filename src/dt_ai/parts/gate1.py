"""new-case: enforce the project Gate 1 decision at scene/delivery writer admission."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from datetime import datetime
from importlib import import_module
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from .model import PartsList

ROOT = Path(__file__).resolve().parents[3]
STOP = "Gate 1 не подтверждён: предъяви перечень партов и первый фрагмент"
JOB_ENV = "AGR_JOB"
REPO = "artsafro/AGR-DigitalTwin-pilot"
PROJECT_REF = re.compile(rf"https://github\.com/{REPO}/issues/[1-9][0-9]*#issuecomment-([1-9][0-9]*)")
JOB_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")


class Gate1Refused(ValueError):
    """A writer must not start."""


def _unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"duplicate JSON key {key!r}")
        data[key] = value
    return data


def _nonfinite(value):
    raise ValueError(f"non-finite JSON number {value}")


def _json(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_nonfinite)


def _snapshot(job: Path, relative: str):
    path = job / relative
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"invalid evidence path: {relative}")
    with path.open("rb") as stream:
        info = os.fstat(stream.fileno())
        if info.st_nlink != 1:
            raise ValueError(f"linked evidence: {relative}")
        return (info.st_dev, info.st_ino, info.st_mtime_ns), stream.read()


def _issue_comment(comment_id: str) -> dict:
    result = subprocess.run(["gh", "api", "--hostname", "github.com", f"repos/{REPO}/issues/comments/{comment_id}"],
                            stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=15)
    return _json(result.stdout)


def _project_accepts(record: dict, job_id: str, request_sha256: str) -> bool:
    ref = record["project_ref"]
    match = PROJECT_REF.fullmatch(ref) if ref else None
    if match is None:
        return False
    comment = _issue_comment(match[1])
    if (comment["html_url"] != ref or comment["id"] != int(match[1])
            or comment["user"]["login"] != "artsafro" or comment["author_association"] != "OWNER"):
        return False
    # An explicit affirmative line, not a mere mention of the digest or a quoted refusal.
    line = f'Gate 1 accept {job_id} {record["parts_list_sha256"]} {record["sheet_sha256"]} {request_sha256}'
    return line in comment["body"].splitlines()


def gate1_confirmed(job_dir: Path) -> bool:
    """Read current evidence once per admission; never cache confirmation across writes."""
    try:
        job = Path(job_dir).absolute()
        if not JOB_ID.fullmatch(job.name) or job.resolve(strict=True) != job or not job.is_dir():
            return False
        names = ("parts.json", "gate1/confirmation.json", "gate1/request.json")
        parts, approval, request = snapshots = tuple(_snapshot(job, name) for name in names)
        if PartsList.model_validate(_json(parts[1])).synthetic:
            return False
        schema = _json((ROOT / "schemas/Gate1Confirmation.schema.json").read_bytes())
        record = _json(approval[1])
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        if not validator.is_valid(record):
            return False
        if datetime.fromisoformat(record["when"]).utcoffset() is None:
            return False
        if (record["stage"] != "gate1" or record["decision"] != "accept" or record["status"] != "project"
                or record["who"] != "artsafro" or record["parts_list_sha256"] != hashlib.sha256(parts[1]).hexdigest()):
            return False
        request_sha256 = hashlib.sha256(request[1]).hexdigest()
        if not _project_accepts(record, job.name, request_sha256):
            return False
        plan = job / "gate1/step3" if _json(request[1]).get("step3_plan_sha256") is not None else None
        # #2280 is the only proposal checker; an unavailable checker cannot authorize work.
        checker = import_module("dt_ai.parts.proposal_check").check_proposal
        result = checker(job / names[2], job / names[0], plan)
        if (result.get("status") != "pass" or result.get("request_sha256") != request_sha256
                or result.get("parts_sha256") != record["parts_list_sha256"]):
            return False
        return snapshots == tuple(_snapshot(job, name) for name in names)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, RuntimeError, subprocess.SubprocessError):
        return False


def require_write(job_id: str | None, *paths: str | Path) -> None:
    """Require an explicit same-job binding even when deliverables live outside jobs/."""
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        raise Gate1Refused(f"{STOP} ({JOB_ENV})")
    jobs = ROOT / "jobs"
    job = jobs / job_id
    for path in paths:
        supplied = Path(path).absolute()
        canonical = supplied.resolve()
        for candidate in (supplied, canonical):
            if candidate.is_relative_to(jobs) and not candidate.is_relative_to(job):
                raise Gate1Refused(f"{STOP} (job mismatch: {candidate})")
        if (supplied.is_relative_to(job) != canonical.is_relative_to(job)
                or canonical in {job / "parts.json", job / "passport.json"}
                or canonical.is_relative_to(job / "gate1")):
            raise Gate1Refused(f"{STOP} (protected job evidence: {canonical})")
    if not gate1_confirmed(job):
        raise Gate1Refused(STOP)


def require_bound_write(*paths: str | Path) -> None:
    """Bind a local command to its launcher's explicit job selection."""
    require_write(os.environ.get(JOB_ENV), *paths)


if __name__ == "__main__":
    import sys

    try:
        require_bound_write(*sys.argv[1:])
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)
