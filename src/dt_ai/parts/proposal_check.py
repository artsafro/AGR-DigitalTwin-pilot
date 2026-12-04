"""Read-only OKS proposal admission shared by AGR and external adapters.

Pattern: n/a | new-case: check the trusted goal against a PartsList and a pinned Step-3 sheet.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
import sys
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from dt_ai.core.io import digest, json_bytes, read_json
from dt_ai.parts.model import PartsList


BODY_CLASSES = frozenset({"wall", "slab", "parapet", "superstructure"})
WINDOW_CLASSES = frozenset({"window", "frame"})
PICTURE = "modelling_plan.png"
MANIFEST = "modelling_plan.json"
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TextList = Annotated[list[Text], Field(min_length=1)]
SHA256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _Body(_Strict):
    operation: Literal["lattice"]
    input: Literal["BodyPlan"]
    measurements: TextList
    acceptance_material: TextList


class _Windows(_Strict):
    type_determination: Text
    library_match: Text
    generator_when: Text


class _Request(_Strict):
    scenario: Literal["oks-vpm", "oks-npm"]
    stage: Literal["body", "windows"]
    goal: Literal["model", "control_copy"]
    request_text: Text | None = None
    approval_ref: Text | None = None
    body: _Body | None = None
    windows: _Windows | None = None
    step3_plan_sha256: SHA256 | None = None


def _reason(code: str, message: str, **details) -> dict:
    return {"code": code, "message": message, **details}


def _validation_details(exc: Exception) -> dict:
    if isinstance(exc, ValidationError):
        # Report precise locations without echoing request text or evidence bytes.
        return {"fields": [list(error["loc"]) for error in exc.errors(include_input=False)]}
    return {}


@dataclass(frozen=True)
class _Snapshot:
    path: Path
    identity: tuple[int, int]
    sha256: str
    data: bytes

    @classmethod
    def read(cls, path: Path) -> _Snapshot:
        path = path.resolve(strict=True)
        if not path.is_file():
            raise ValueError("expected a regular file")
        with path.open("rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("expected a regular file")
            data = stream.read()
        return cls(path, (info.st_dev, info.st_ino), digest(data), data)


def _model_reasons(req: _Request, parts: PartsList) -> list[dict]:
    reasons = []
    classes = {part.part_class for part in parts.parts}
    has_body = bool(classes & BODY_CLASSES)
    has_windows = bool(classes & WINDOW_CLASSES)
    if req.stage == "body" and not has_body:
        reasons.append(_reason("body_missing", "В списке нет ни одной детали тела здания."))
    if req.stage == "windows" and not has_windows:
        reasons.append(_reason("windows_missing", "В списке нет ни одного окна или рамы."))
    if req.stage == "body" and has_body and req.body is None:
        reasons.append(_reason("body_plan_required", "Укажите сборку lattice из BodyPlan, обмеры и материалы приёмки."))
    if has_windows and req.windows is None:
        reasons.append(_reason("window_plan_required", "Укажите определение типа окна, сверку с библиотекой и условие запуска генератора."))
    for part in parts.parts:
        if req.stage == "body" and part.part_class in BODY_CLASSES:
            if part.operation == "keep":
                reasons.append(_reason("body_keep", "Нельзя сохранять исходное тело при запросе на моделирование: нужна сборка из BodyPlan.", part_id=part.id))
            elif part.operation != "contour_rebuild":
                reasons.append(_reason("body_operation", "Выбранная операция противоречит сборке lattice из BodyPlan: нужна contour_rebuild.", part_id=part.id))
        elif part.operation == "keep" and part.part_class in WINDOW_CLASSES:
            reasons.append(_reason("window_keep", "Нельзя сохранять исходный блок окна или рамы при запросе на моделирование: определите тип и проверьте библиотеку.", part_id=part.id))
        elif part.operation == "keep" and part.part_class == "other":
            reasons.append(_reason("unclassified_keep", "Деталь из инвентаризации не классифицирована: уточните её назначение перед предложением.", part_id=part.id))
    return reasons


def _plan_receipt(req: _Request, manifest: _Snapshot, picture: _Snapshot) -> tuple[dict | None, dict | None]:
    if manifest.sha256 != req.step3_plan_sha256:
        return None, _reason("step3_manifest", "Не совпал SHA-256 манифеста, полученного от modelling_plan.py.")
    try:
        plan = read_json(manifest.data)
        if not isinstance(plan, dict):
            raise ValueError("expected an object")
        expected = plan.get("expected_triangles")
        ceiling = plan.get("planning_ceiling_triangles")
        sheet_hash = plan.get("sheet_sha256")
        if not (
            plan.get("schema") == "agr-oks-modelling-plan/1"
            and plan.get("status") == "pending_picture_acceptance"
            and plan.get("split_status") == "accepted"
            and plan.get("profile") == req.scenario.removeprefix("oks-")
            and type(expected) is int and type(ceiling) is int and 0 < expected < ceiling
            and isinstance(sheet_hash, str) and re.fullmatch(r"[0-9a-f]{64}", sheet_hash)
        ):
            raise ValueError("invalid Step-3 manifest")
    except (ValueError, RecursionError):
        return None, _reason("step3_manifest", "Манифест Step 3 не соответствует профилю, принятому разбиению или лимиту плана.")
    if picture.sha256 != sheet_hash or not picture.data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None, _reason("step3_picture", "Покажите только modelling_plan.png с SHA-256 из манифеста, не рендер исходника.")
    return {"manifest_sha256": manifest.sha256, "picture_sha256": picture.sha256,
            "picture": PICTURE}, None


def check_proposal(request_path: str | Path, parts_path: str | Path,
                   plan_dir: str | Path | None = None) -> dict:
    """Check current files, not caller-supplied pass flags. A pass is never human approval.

    The adapter supplies scenario/stage/goal from the user's request, and pins the
    manifest from its own trusted Step-3 producer run, not from a candidate folder.
    See docs/procedure/oks-modelling-plan.md for the display and trust contract.
    """
    reasons: list[dict] = []
    snapshots: dict[str, _Snapshot] = {}

    def refuse() -> dict:
        return {"status": "refuse", "reasons": reasons}

    def capture(role: str, path: str | Path, code: str, message: str) -> None:
        try:
            snapshots[role] = _Snapshot.read(Path(path))
        except (OSError, ValueError, RuntimeError):
            reasons.append(_reason(code, message))

    capture("request", request_path, "invalid_request", "Не удалось прочитать файл запроса.")
    capture("parts", parts_path, "invalid_parts", "Не удалось прочитать файл списка деталей.")
    if plan_dir is not None:
        capture("manifest", Path(plan_dir) / MANIFEST, "step3_manifest", "В каталоге Step 3 нет читаемого modelling_plan.json.")
        capture("picture", Path(plan_dir) / PICTURE, "step3_picture", "В каталоге Step 3 нет читаемого modelling_plan.png.")
    ids: dict[tuple[int, int], str] = {}
    for role, item in snapshots.items():
        if item.identity in ids:
            reasons.append(_reason("input_alias", "Две роли указывают на один файл.", roles=[ids[item.identity], role]))
        ids[item.identity] = role
    if reasons:
        return refuse()
    try:
        req = _Request.model_validate(read_json(snapshots["request"].data))
    except (ValueError, RecursionError) as exc:
        reasons.append(_reason("invalid_request", "Запрос неполный, повреждён или не поддерживается.", **_validation_details(exc)))
        return refuse()
    try:
        parts = PartsList.model_validate(read_json(snapshots["parts"].data), strict=True)
    except (ValueError, RecursionError) as exc:
        reasons.append(_reason("invalid_parts", "Список деталей не соответствует PartsList.", **_validation_details(exc)))
        return refuse()

    if req.goal == "model":
        reasons.extend(_model_reasons(req, parts))
    elif not (req.request_text or req.approval_ref):
        reasons.append(_reason("control_copy_evidence", "Для контрольной копии нужна ссылка на согласование или явный текст запроса пользователя."))

    receipt = None
    if (plan_dir is None) != (req.step3_plan_sha256 is None):
        reasons.append(_reason("step3_required", "Для проверки Step 3 передайте каталог и доверенный SHA-256 манифеста вместе."))
    elif plan_dir is not None:
        receipt, error = _plan_receipt(req, snapshots["manifest"], snapshots["picture"])
        if error:
            reasons.append(error)
    if reasons:
        return refuse()

    # Recheck original paths (including aliases) before returning a pass. Adapters
    # must compare returned hashes at use time: no filesystem lease is implied.
    paths = {"request": request_path, "parts": parts_path}
    if plan_dir is not None:
        paths.update(manifest=Path(plan_dir) / MANIFEST, picture=Path(plan_dir) / PICTURE)
    for role, path in paths.items():
        try:
            now = _Snapshot.read(Path(path))
            before = snapshots[role]
            same = (now.path, now.identity, now.sha256) == (before.path, before.identity, before.sha256)
        except (OSError, ValueError, RuntimeError):
            same = False
        if not same:
            reasons.append(_reason("input_changed", "Входной файл изменился во время проверки.", role=role))
    if reasons:
        return refuse()
    return {"status": "pass", "reasons": [], "request_sha256": snapshots["request"].sha256,
            "parts_sha256": snapshots["parts"].sha256, "plan": receipt}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="agr proposal-check")
    parser.add_argument("request", metavar="REQUEST.json")
    parser.add_argument("parts", metavar="PARTS.json")
    parser.add_argument("plan_dir", metavar="PLAN_DIR", nargs="?")
    args = parser.parse_args(argv)
    result = check_proposal(args.request, args.parts, args.plan_dir)
    sys.stdout.buffer.write(json_bytes(result))
    return 0 if result["status"] == "pass" else 2
