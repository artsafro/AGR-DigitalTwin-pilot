"""new-case: enforce the project Gate 1 decision at scene/delivery writer admission."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
from configparser import ConfigParser, Error as ConfigError
from datetime import datetime
from importlib import import_module
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image

from .model import PartsList

ROOT = Path(__file__).resolve().parents[3]
STOP = "Gate 1 не подтверждён: предъяви перечень партов и первый фрагмент"
JOB_ENV = "AGR_JOB"

ACCEPT_REPLY = re.compile(r"(?:принимаю|принято|согласен|согласна)[.!]?")
JOB_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")
CONFIRMATION = "gate1/confirmation.json"
EVIDENCE = ("parts.json", CONFIRMATION, "gate1/request.json")
OKS_CELLS = frozenset({"oks-npm", "oks-vpm"})
UNCOVERED_CELLS = frozenset({"oks-npm-lite", "ground-npm", "ground-vpm", "maf", "flora", "ucx"})
REPLAY_IDS = {
    "trainer": frozenset({"kpp1-v004", "g22-k2-stage1", "63a-stage1", "kpp1-ucx-v004", "moskovsky-ground-v002"}),
    "research": frozenset({"b01-fixture", "body-methods"}),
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


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        _nonfinite(value)
    return number


def _json(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_nonfinite,
                      parse_float=_finite_float)


def _snapshot(job: Path, relative: str):
    path = job / relative
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"invalid evidence path: {relative}")
    with path.open("rb") as stream:
        info = os.fstat(stream.fileno())
        if info.st_nlink != 1:
            raise ValueError(f"linked evidence: {relative}")
        return (info.st_dev, info.st_ino, info.st_mtime_ns), stream.read()



def _proposal_check(job: Path, record: dict, request: dict, request_sha256: str,
                    source_sha256: str | None = None) -> tuple[str, str | None]:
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
        return "not_covered", None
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
    if source_sha256 is not None and sheet["inputs"].get("source") != source_sha256:
        raise ValueError("source_sha256 differs from the confirmed stage-3 FBX")
    if sheet["sha256"] != record["sheet_sha256"] or any(sheet["inputs"].get(k) != v for k, v in inputs.items()):
        raise ValueError("показанный лист не соответствует текущим файлам")
    return "pass", sheet.get("png")


def _read_evidence(job: Path) -> tuple:
    if not JOB_ID.fullmatch(job.name) or job.resolve(strict=True) != job or not job.is_dir():
        raise ValueError("недопустимый каталог job")
    return tuple(_snapshot(job, name) for name in EVIDENCE)


def _validate_record(record: dict) -> None:
    schema = _json((ROOT / "schemas/Gate1Confirmation.schema.json").read_bytes())
    if not Draft202012Validator(schema, format_checker=FormatChecker()).is_valid(record):
        raise ValueError("запись подтверждения не соответствует схеме")
    if datetime.fromisoformat(record["when"]).utcoffset() is None:
        raise ValueError("нет часового пояса подтверждения")


def _parts_model(data: bytes) -> PartsList:
    raw = _json(data)
    schema = _json((ROOT / "schemas/PartsList.schema.json").read_bytes())
    if not Draft202012Validator(schema, format_checker=FormatChecker()).is_valid(raw):
        raise ValueError("перечень партов не соответствует схеме PartsList")
    return PartsList.model_validate(raw)  # cross-field semantics, not raw schema validation


def _check_project(job: Path, record: dict, snapshots: tuple, source_sha256: str | None = None) -> tuple[str, str | None]:
    _validate_record(record)
    parts, _, request = snapshots
    if _parts_model(parts[1]).synthetic:
        raise ValueError("синтетический перечень не может подтвердить производственный job")
    if (record["stage"] != "gate1" or record["decision"] != "accept" or record["status"] != "project"
            or record["who"] != "artsafro" or record["parts_list_sha256"] != hashlib.sha256(parts[1]).hexdigest()):
        raise ValueError("нужно проектное подтверждение текущего перечня")
    if not ACCEPT_REPLY.fullmatch(record["text"].strip().casefold()):
        raise ValueError("нужен дословный ответ Артёма о принятии")
    checked = _proposal_check(job, record, _json(request[1]), hashlib.sha256(request[1]).hexdigest(), source_sha256)
    if snapshots != _read_evidence(job):
        raise ValueError("входные файлы изменились во время проверки")
    return checked


_EVIDENCE_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, RuntimeError, SyntaxError)


def _refused(exc: Exception) -> Gate1Refused:
    reason = str(exc).splitlines()
    return Gate1Refused(f"{STOP} ({reason[0] if reason else type(exc).__name__})")


def read_confirmation(job_dir: Path, *, source_sha256: str | None = None) -> dict:
    """The one project Gate 1 reader (#2276): bindings of the current confirmed evidence, or Gate1Refused.

    `coverage` is `pass` only when the #2280 proposal check and the #2284 stage-3 sheet bind these exact
    PartsList and request bytes; `not_covered` means only the first-fragment hash was checked.
    """
    return _verified_project(job_dir, source_sha256)[0]


def _verified_project(job_dir: Path, source_sha256: str | None) -> tuple[dict, str | None]:
    """Keep the resolved sheet local to the writer. Public receipts expose only its digest."""
    try:
        job = Path(job_dir).absolute()
        snapshots = _read_evidence(job)
        record = _json(snapshots[1][1])
        coverage, png = _check_project(job, record, snapshots, source_sha256)
        request = _json(snapshots[2][1])
        return {"coverage": coverage, "job": job.name, "scenario": request["scenario"], "stage": request["stage"],
                "parts_list_sha256": record["parts_list_sha256"], "sheet_sha256": record["sheet_sha256"],
                "request_sha256": hashlib.sha256(snapshots[2][1]).hexdigest(), "who": record["who"],
                "when": record["when"], "source": record["source"], "project_ref": record["project_ref"]}, png
    except _EVIDENCE_ERRORS as exc:
        raise _refused(exc) from exc


def _confirmed(job_dir: Path) -> str:
    return read_confirmation(job_dir)["coverage"]


def promote_confirmation(job_id: str, project_ref: str) -> dict:
    """Operator-only local-to-project transition; not authentication or OS isolation."""
    if (os.environ.get("HERMES_PROFILE", "").strip().lower().startswith("dt-")
            or os.environ.get("HERMES_KANBAN_TASK")
            or os.environ.get("AGR_GATE1_WRITER") not in {"orchestrator", "human-client"}):
        raise Gate1Refused(f"{STOP} (worker: только status local)")
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        raise Gate1Refused(f"{STOP} ({JOB_ENV})")
    job = ROOT / "jobs" / job_id
    temp = None
    try:
        snapshots = _read_evidence(job)
        record = _json(snapshots[1][1])
        _validate_record(record)
        if record["status"] != "local":
            raise ValueError("исходная запись должна иметь status local")
        project = dict(record, status="project", project_ref=project_ref)
        _check_project(job, project, snapshots)
        path = job / CONFIRMATION
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write((json.dumps(project, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8"))
        if snapshots != _read_evidence(job):
            raise ValueError("входные файлы изменились во время повышения статуса")
        os.replace(temp, path)
        return project
    except _EVIDENCE_ERRORS as exc:
        raise _refused(exc) from exc
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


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


def _write_scope(job_id: str | None, paths: tuple, outputs: tuple) -> Path:
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        raise Gate1Refused(f"{STOP} ({JOB_ENV})")
    jobs = ROOT / "jobs"
    job = jobs / job_id

    input_paths = {Path(p).resolve() for p in paths}
    output_paths: set[Path] = set()
    for i, path in enumerate((*paths, *outputs)):
        supplied = Path(path).absolute()
        canonical = supplied.resolve()
        for candidate in (supplied, canonical):
            if candidate.is_relative_to(jobs) and not candidate.is_relative_to(job):
                raise Gate1Refused(f"{STOP} (job mismatch: {candidate})")
        protected = (canonical in jobs.parents or canonical in {jobs, job, job / "parts.json", job / "passport.json"}
                     or canonical.is_relative_to(job / "gate1") or canonical.is_relative_to(job / "stage-sheets"))
        if (supplied.is_relative_to(job) != canonical.is_relative_to(job)
                or (i >= len(paths) and protected)):
            raise Gate1Refused(f"{STOP} (protected job evidence: {canonical})")
        if i >= len(paths) and canonical.is_file() and canonical.stat().st_nlink != 1:
            raise Gate1Refused(f"{STOP} (output already exists as a hardlink: {canonical})")
        if i >= len(paths):
            if canonical in input_paths or canonical in output_paths:
                raise Gate1Refused(f"{STOP} (output aliases input or another output: {canonical})")
            output_paths.add(canonical)
    return job


def require_body_copy(job: Path, split: Path, decision: Path, out: Path, source_sha256: str) -> tuple[dict, Path]:
    """Check the active job and its actual approved sheet once, without a second layout or replay."""
    active = _write_scope(os.environ.get(JOB_ENV), (job, split, decision), (out,))
    if active != job or decision != job / CONFIRMATION:
        raise Gate1Refused(f"{STOP} (wrong job or confirmation)")
    if not isinstance(source_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", source_sha256):
        raise Gate1Refused(f"{STOP} (invalid source_sha256)")
    evidence, png = _verified_project(job, source_sha256)
    if evidence["coverage"] != "pass" or evidence["stage"] != "body" or not png:
        raise Gate1Refused(f"{STOP} (a covered body decision is required)")
    return evidence, Path(png)


def require_write(job_id: str | None, *paths: str | Path, outputs: tuple[str | Path, ...] = (),
                  allow_replay: bool = True) -> None:
    """Require an explicit same-job binding even when deliverables live outside jobs/."""
    job = _write_scope(job_id, paths, outputs)
    replay = _isolated_replay(job, paths, outputs) if allow_replay else None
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
        model = _parts_model(_snapshot(job, "parts.json")[1])
        if model.synthetic:
            raise ValueError("нет перечня партов этого job")
        _snapshot(job, "gate1/preview-plan.json")
        expected[1].mkdir()  # even failed attempts are visible; never overwrite a prior preview
    except (OSError, ValueError) as exc:
        raise Gate1Refused(f"{STOP} (первый фрагмент: {exc})") from exc


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--promote"]:
            if len(sys.argv) != 4:
                raise ValueError("usage: python -m dt_ai.parts.gate1 --promote JOB_ID PROJECT_REF")
            print(json.dumps(promote_confirmation(*sys.argv[2:]), allow_nan=False))
        elif sys.argv[1:2] == ["--first-body-preview"] and len(sys.argv) == 4:
            reserve_body_preview(os.environ.get(JOB_ENV), *sys.argv[2:])
        elif sys.argv[1:2] == ["--outputs"] and len(sys.argv) >= 3:
            require_bound_write(*sys.argv[3:], outputs=tuple(_json(sys.argv[2].encode("utf-8"))))
        else:
            require_bound_write(*sys.argv[1:])
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)
