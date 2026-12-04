"""new-case: enforce the project Gate 1 decision at scene/delivery writer admission."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from configparser import ConfigParser, Error as ConfigError
from datetime import datetime
from importlib import import_module
from io import BytesIO
from pathlib import Path

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image

from .model import PartsList

ROOT = Path(__file__).resolve().parents[3]
STOP = "Gate 1 не подтверждён: предъяви перечень партов и первый фрагмент"
JOB_ENV = "AGR_JOB"
REPO = "artsafro/AGR-DigitalTwin-pilot"
PROJECT_REF = re.compile(rf"https://github\.com/{REPO}/issues/[1-9][0-9]*#issuecomment-([1-9][0-9]*)")
JOB_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")
OWNER_KEY = "standards/gate1/Artem.ed25519.pub.pem"
SIGNATURE = "gate1/confirmation.ed25519.sig"
OKS_CELLS = frozenset({"oks-npm", "oks-vpm"})
UNCOVERED_CELLS = frozenset({"oks-npm-lite", "ground-npm", "ground-vpm", "maf", "flora", "ucx"})
REPLAY_IDS = {
    "trainer": frozenset({"kpp1-v004", "g22-k2-stage1", "63a-stage1", "kpp1-ucx-v004", "moskovsky-ground-v002"}),
    "research": frozenset({"b01-fixture"}),
}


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


def signature_payload(job_id: str, approval: bytes, request: bytes) -> bytes:
    """Bind the exact confirmation and request bytes to a job and this repository."""
    if not JOB_ID.fullmatch(job_id):
        raise ValueError("invalid Gate 1 job id")
    return (f"agr-gate1-project/1\n{REPO}\n{job_id}\n"
            f"{hashlib.sha256(approval).hexdigest()}\n{hashlib.sha256(request).hexdigest()}\n").encode("ascii")


def _verify_signature(job: Path, approval: bytes, request: bytes):
    try:
        pin = _snapshot(ROOT, OWNER_KEY)
        signature = _snapshot(job, SIGNATURE)
        key = load_pem_public_key(pin[1])
        if not isinstance(key, Ed25519PublicKey) or len(signature[1]) != 64:
            raise ValueError("not a raw Ed25519 signature and public key")
        key.verify(signature[1], signature_payload(job.name, approval, request))
    except (InvalidSignature, UnsupportedAlgorithm, OSError, ValueError) as exc:
        raise ValueError("нет проверенной личной подписи Артёма для текущего решения") from exc
    return pin, signature


def _proposal_check(job: Path, record: dict, request: dict, request_sha256: str) -> str:
    scenario, stage = request["scenario"], request["stage"]
    if request.get("goal") != "model":
        raise ValueError("запрос на контрольную копию не разрешает моделирование")
    if not isinstance(stage, str) or not JOB_ID.fullmatch(stage):
        raise ValueError("не указан этап запроса")
    if scenario in UNCOVERED_CELLS or (scenario in OKS_CELLS and stage in {"roof", "decor", "uv", "ucx"}):
        name = "gate1/first-fragment.png"
        snapshot = _snapshot(job, name)
        if hashlib.sha256(snapshot[1]).hexdigest() != record["sheet_sha256"]:
            raise ValueError("первый фрагмент изменился")
        with Image.open(BytesIO(snapshot[1]), formats=("PNG",)) as image:
            image.verify()
        if _snapshot(job, name) != snapshot:
            raise ValueError("первый фрагмент изменился во время проверки")
        return "not_covered"
    if scenario not in OKS_CELLS or stage not in {"body", "windows"}:
        raise ValueError("неизвестная ячейка или этап запроса")
    try:
        checker = import_module("dt_ai.parts.proposal_check").check_proposal
        validate_sheet = import_module("dt_ai.intake.stage_sheet").validate_sheet
    except ImportError as exc:
        raise ValueError("нет проверки предложения #2280 или проверки листа #2284") from exc
    inputs = {"parts": record["parts_list_sha256"], "request": request_sha256}
    plan = job / "gate1/step3" if request.get("step3_plan_sha256") is not None else None
    result = checker(job / "gate1/request.json", job / "parts.json", plan)
    if (result.get("status") != "pass" or result.get("request_sha256") != inputs["request"]
            or result.get("parts_sha256") != inputs["parts"]):
        raise ValueError("проверка предложения не прошла для текущих файлов")
    sheet = validate_sheet(job, "3", record["sheet_sha256"])
    if sheet["sha256"] != record["sheet_sha256"] or any(sheet["inputs"].get(k) != v for k, v in inputs.items()):
        raise ValueError("показанный лист не соответствует текущим файлам")
    return "pass"


def _confirmed(job_dir: Path) -> str:
    try:
        job = Path(job_dir).absolute()
        if not JOB_ID.fullmatch(job.name) or job.resolve(strict=True) != job or not job.is_dir():
            raise ValueError("недопустимый каталог job")
        names = ("parts.json", "gate1/confirmation.json", "gate1/request.json")
        parts, approval, request = snapshots = tuple(_snapshot(job, name) for name in names)
        model = PartsList.model_validate(_json(parts[1]))
        if model.synthetic:
            raise ValueError("синтетический перечень не может подтвердить производственный job")
        schema = _json((ROOT / "schemas/Gate1Confirmation.schema.json").read_bytes())
        record = _json(approval[1])
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        if not validator.is_valid(record):
            raise ValueError("запись подтверждения не соответствует схеме")
        if datetime.fromisoformat(record["when"]).utcoffset() is None:
            raise ValueError("нет часового пояса подтверждения")
        if (record["stage"] != "gate1" or record["decision"] != "accept" or record["status"] != "project"
                or record["who"] != "artsafro" or record["parts_list_sha256"] != hashlib.sha256(parts[1]).hexdigest()):
            raise ValueError("нужно проектное подтверждение текущего перечня")
        proof = _verify_signature(job, approval[1], request[1])
        request_sha256 = hashlib.sha256(request[1]).hexdigest()
        if not _project_accepts(record, job.name, request_sha256):
            raise ValueError("нет связанного подтверждения artsafro в комментарии")
        coverage = _proposal_check(job, record, _json(request[1]), request_sha256)
        if (snapshots != tuple(_snapshot(job, name) for name in names)
                or proof != (_snapshot(ROOT, OWNER_KEY), _snapshot(job, SIGNATURE))):
            raise ValueError("входные файлы изменились во время проверки")
        return coverage
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, RuntimeError,
            SyntaxError, subprocess.SubprocessError) as exc:
        reason = str(exc).splitlines()
        raise Gate1Refused(f"{STOP} ({reason[0] if reason else type(exc).__name__})") from exc


def gate1_confirmed(job_dir: Path) -> bool:
    """Read current evidence once per admission; never cache confirmation across writes."""
    try:
        _confirmed(job_dir)
    except Gate1Refused:
        return False
    return True


def _isolated_replay(job: Path, inputs: tuple, outputs: tuple) -> str | None:
    if not outputs or ROOT.name != "wt" or not (ROOT / ".git").is_dir():
        return None
    try:
        config = ConfigParser(interpolation=None)
        config.read_string(_snapshot(ROOT, ".git/config")[1].decode("utf-8"))
        if set(config.sections()) - {"core", "user"}:
            return None
        record = _json(_snapshot(job, "gate1/not-applicable.json")[1])
        kind, slug = job.name.split("-", 1)
        if slug not in REPLAY_IDS.get(kind, ()) or record != {
            "schema": "agr-gate1-not-applicable/1", "kind": kind, "id": slug
        }:
            return None
        built, copied = ROOT.parent / "built", ROOT.parent / "inputs"
        for path in (*inputs, *outputs):
            absolute = Path(path).absolute()
            if absolute.resolve() != absolute or (absolute.is_file() and absolute.stat().st_nlink != 1):
                return None
        if (not all(Path(p).absolute().is_relative_to(built) for p in outputs)
                or not all(any(Path(p).absolute().is_relative_to(root) for root in (built, copied)) for p in inputs)):
            return None
        return kind
    except (OSError, ValueError, TypeError, ConfigError):
        return None


def require_write(job_id: str | None, *paths: str | Path, outputs: tuple[str | Path, ...] = ()) -> None:
    """Require an explicit same-job binding even when deliverables live outside jobs/."""
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        raise Gate1Refused(f"{STOP} ({JOB_ENV})")
    jobs = ROOT / "jobs"
    job = jobs / job_id
    pin_paths = {(ROOT / OWNER_KEY), (ROOT / OWNER_KEY).resolve()}
    for i, path in enumerate((*paths, *outputs)):
        supplied = Path(path).absolute()
        canonical = supplied.resolve()
        for candidate in (supplied, canonical):
            if candidate.is_relative_to(jobs) and not candidate.is_relative_to(job):
                raise Gate1Refused(f"{STOP} (job mismatch: {candidate})")
        protected = (any(pin.is_relative_to(candidate) for pin in pin_paths for candidate in (supplied, canonical))
                     or canonical in jobs.parents or canonical in {jobs, job, job / "parts.json", job / "passport.json"}
                     or canonical.is_relative_to(job / "gate1") or canonical.is_relative_to(job / "stage-sheets"))
        if (supplied.is_relative_to(job) != canonical.is_relative_to(job)
                or (i >= len(paths) and protected)):
            raise Gate1Refused(f"{STOP} (protected job evidence: {canonical})")
        if i >= len(paths) and canonical.is_file() and canonical.stat().st_nlink != 1:
            raise Gate1Refused(f"{STOP} (output already exists as a hardlink: {canonical})")
    replay = _isolated_replay(job, paths, outputs)
    if replay:
        print(f"Gate 1 [{job_id}] not_applicable: {replay} (isolated output)", file=sys.stderr)
        return
    if _confirmed(job) == "not_covered":
        print(f"Gate 1 [{job_id}] proposal_check: not_covered", file=sys.stderr)


def require_bound_write(*paths: str | Path, outputs: tuple[str | Path, ...] = ()) -> None:
    """Bind a local command to its launcher's explicit job selection."""
    require_write(os.environ.get(JOB_ENV), *paths, outputs=outputs)


def body_preview_paths(job_id: str | None) -> tuple[Path, Path]:
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        raise Gate1Refused(f"{STOP} ({JOB_ENV})")
    gate = ROOT / "jobs" / job_id / "gate1"
    return gate / "preview-plan.json", gate / "first-preview"


def declare_trainer_replay(root: Path, etalon: dict) -> str:
    """Declare the copied job in the trainer's fresh practice tree, never on the project job."""
    slug = etalon["id"]
    if (slug not in REPLAY_IDS["trainer"] or etalon.get("practice_ready") is not True
            or etalon.get("status") != "complete" or not (etalon.get("key") or {}).get("accepted")
            or root.name != "wt" or not (root / ".git").is_dir()):
        raise Gate1Refused(f"{STOP} (эталон не допущен к изолированному повтору: {slug})")
    job = root / "jobs" / f"trainer-{slug}"
    directory = job / "gate1"
    directory.mkdir(parents=True)
    with (directory / "not-applicable.json").open("x", encoding="utf-8") as stream:
        json.dump({"schema": "agr-gate1-not-applicable/1", "kind": "trainer", "id": slug}, stream)
    return job.name


def reserve_body_preview(job_id: str | None, plan: str | Path, output: str | Path) -> None:
    """Exclusively reserve the one native module preview; no exports or subsequent slots."""
    expected = body_preview_paths(job_id)
    try:
        if tuple(Path(p).absolute() for p in (plan, output)) != expected:
            raise ValueError("доступен только фиксированный каталог первого фрагмента")
        job = expected[0].parents[1]
        model = PartsList.model_validate(_json(_snapshot(job, "parts.json")[1]))
        if model.synthetic:
            raise ValueError("нет перечня партов этого job")
        _snapshot(job, "gate1/preview-plan.json")
        expected[1].mkdir()  # even failed attempts are visible; never overwrite a prior preview
    except (OSError, ValueError) as exc:
        raise Gate1Refused(f"{STOP} (первый фрагмент: {exc})") from exc


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--signature-payload"] and len(sys.argv) == 3:
            job = Path(sys.argv[2]).absolute()
            sys.stdout.buffer.write(signature_payload(job.name, _snapshot(job, "gate1/confirmation.json")[1],
                                                      _snapshot(job, "gate1/request.json")[1]))
        elif sys.argv[1:2] == ["--first-body-preview"] and len(sys.argv) == 4:
            reserve_body_preview(os.environ.get(JOB_ENV), *sys.argv[2:])
        elif sys.argv[1:2] == ["--outputs"] and len(sys.argv) >= 3:
            require_bound_write(*sys.argv[3:], outputs=tuple(_json(sys.argv[2].encode("utf-8"))))
        else:
            require_bound_write(*sys.argv[1:])
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)
