"""new-case: bind the current OKS review picture and a local reply to its inputs."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from functools import cache
from hashlib import sha256
from importlib import import_module
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import uuid4

from PIL import Image
from PIL.PngImagePlugin import PngInfo
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints
from typing import Annotated, Any, Literal

from dt_ai.core.io import read_json
from dt_ai.intake import scene_prepare as sp
from dt_ai.intake import stage_sheet_selection as selection_input

ROOT = Path(__file__).resolve().parents[3]
STAGES = ("0", "3", "readback")
SOURCES = ("board", "telegram", "dsh", "opencode", "chat")
OPTIONS = ["Принимаю", "Правки: номер — что изменить", "Отклоняю"]
JUDGE = {
    "0": ["Правильно ли распределены видимые части здания?",
          "Какие отмеченные детали нужно перенести или уточнить?",
          "Всё ли нужное попало в показываемую часть исходника?"],
    "3": ["Какие стены строим решёткой по измеренным проёмам?",
          "Какие окна берём из библиотеки, а какие строим генератором?",
          "Что не показано на плане и остаётся за пределами этого шага?"],
    "readback": ["Совпадают ли силуэт и проёмы с согласованным предложением?",
                 "Видны ли стыки и откосы на крупных видах?",
                 "Что ещё надо исправить до следующего этапа?"],
}
RECEIPT = "stage-sheet.receipt.json"
PNG = "stage-sheet.png"
HASH = re.compile(r"[a-f0-9]{64}")
RUSSIAN = re.compile(r"[А-Яа-яЁё]")
Text = Annotated[str, StringConstraints(min_length=1, max_length=260)]


class StageSheetError(ValueError):
    """An input or a review receipt is not admissible."""


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    names: list[Text]
    question: Text
    proposal: Text
    reply_options: list[Text]

    def check(self):
        if not self.names or len(self.names) != len(set(self.names)) or any(not n.strip() for n in self.names):
            raise StageSheetError("Пустая группа или повтор имени в вопросе.")
        captions = [self.question, self.proposal, *self.reply_options]
        if not self.reply_options or any(not RUSSIAN.search(line) or re.search(r"[a-zA-Z/\\\r\n]", line)
                                         for line in captions):
            raise StageSheetError("Вопрос, предложение и варианты ответа нужны на русском, без путей.")
        return self


class FloorReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    wall_name_prefixes: list[Text]
    crop_xy_m: list[FiniteFloat]
    shown_names: list[Text]


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: Text
    split: Text | None = None
    scene: Text | None = None
    recipe: Text | None = None
    parts: Text | None = None
    request: Text | None = None
    dump: Text | None = None
    rules: Text | None = None
    font: Text | None = None
    review_scene: Text | None = None
    review_frame: Text | None = None
    review_report: Text | None = None
    review_artifact: Text | None = None
    review_picture: Text | None = None
    floor_z_m: list[FiniteFloat] | None = None
    inventory_only: bool = False
    questions: list[Question] = []
    floor_review: FloorReview | None = None
    selection: selection_input.Selection | None = None


class Remainder(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ids: list[Text]
    status: Literal["deferred", "rejected", "pending"]
    reason: Text


class DeferredGroup(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: Text
    reason: Text


class IndependentStep(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$", max_length=120)]
    text: Text
    who: Text
    session: Text


class PartialReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal["agr-partial-review/1"] = Field(alias="schema")
    inventory_ids: list[Text]
    detached_ids: list[Text]
    bake_ids: list[Text]
    remainder: list[Remainder]
    deferred_groups: list[DeferredGroup]
    method: Literal["separate_geometry"]
    assembly: Literal["partial", "complete"]
    assembled_ids: list[Text]
    serial_placement_allowed: Literal[False]
    independent_steps: list[IndependentStep]


def _json(doc):
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _read(path):
    return read_json(path.read_bytes())


def _job(job):
    path = Path(job)
    if not path.is_dir() and len(path.parts) == 1 and path.name not in {".", ".."}:
        path = ROOT / "jobs" / path
    path = path.resolve(strict=True)
    if not path.is_dir():
        raise StageSheetError("Нужна папка задания.")
    return path


def _regular(path):
    if not path.is_file():
        raise StageSheetError(f"Нет входного файла: {path}")
    return path


def _font_path():
    # No silent fallback to a font without Cyrillic.
    path = getattr(sp._font(24), "path", None)
    if not isinstance(path, (str, bytes, Path)):
        from PIL import ImageFont

        try:
            path = ImageFont.truetype("DejaVuSans.ttf", 24).path
        except OSError as exc:
            raise StageSheetError("Укажите шрифт с кириллицей в поле font.") from exc
    if not isinstance(path, (str, bytes, Path)):
        raise StageSheetError("Укажите файл шрифта с кириллицей в поле font.")
    return Path(os.fsdecode(path)).resolve(strict=True)


def _inputs(job):
    cfg_path = _regular(job / "stage-sheet.json")
    cfg_data = cfg_path.read_bytes()
    config = Config.model_validate(read_json(cfg_data))
    scope = config.floor_z_m
    if scope is not None and (len(scope) != 2 or not scope[0] < scope[1]):
        raise StageSheetError("Нужны две конечные отметки этажа по возрастанию.")
    if config.floor_review is not None and scope is None:
        raise StageSheetError("Сравнение планов требует диапазон этажа (floor_z_m).")
    paths = {role: (job / value).absolute() for role in (
        "source", "split", "scene", "recipe", "parts", "request", "dump", "rules", "font", "review_scene",
        "review_report", "review_artifact", "review_picture",
    ) if (value := getattr(config, role)) is not None}
    if config.selection is not None:
        if (scope is None or not config.inventory_only or config.floor_review is not None
                or paths.keys() & {"dump", "split", "scene", "parts", "recipe", "request", "review_scene",
                                   "review_report", "review_artifact", "review_picture"}):
            raise StageSheetError("Срез требует floor_z_m и inventory_only без полного дампа или разбиения.")
        paths.update({role: (job / path).absolute() for role, path in config.selection.inputs().items()})
    paths.setdefault("rules", sp.DEFAULT_RULES)
    if "font" not in paths:
        paths["font"] = _font_path()
    if paths["source"].suffix.lower() != ".fbx":
        raise StageSheetError("Для этого сценария источник должен быть в формате ФБХ.")
    # Absence of the configured split is itself an input, and later arrival invalidates Step 0.
    absent, present = [], {"config": cfg_path}
    for role, path in paths.items():
        if role == "split" and not path.exists() and not path.is_symlink():
            absent.append(role)
        else:
            present[role] = _regular(path)
    identities = set()
    for path in present.values():
        st = path.stat()
        identity = (st.st_dev, st.st_ino)
        if identity in identities:
            raise StageSheetError(f"Повтор входного файла (в том числе через ссылку): {path}")
        identities.add(identity)
    hashes = {role: sp._sha(path) for role, path in present.items() if role != "config"}
    hashes.update({role: None for role in absent})
    hashes["config"] = sha256(cfg_data).hexdigest()
    return config, paths, dict(sorted(hashes.items()))


def _require_complete_selection(report: PartialReview) -> None:
    targets = set(report.detached_ids)
    assembled = set(report.assembled_ids)
    if (not assembled or not assembled <= targets or len(assembled) != len(report.assembled_ids)
            or (report.assembly == "complete") != (assembled == targets)):
        raise StageSheetError("Состояние сборки не соответствует её ID.")
    if assembled != targets:
        raise StageSheetError(f"Собрано {len(assembled)} из {len(targets)} деталей; "
                              "лист приёмки требует сборки всех деталей выбранного набора.")


def _partial_review(actual, paths, hashes, config, census):
    roles = {"review_report", "review_artifact", "review_picture"}
    if not roles.intersection(paths):
        return None
    if (actual != "readback" or not roles <= paths.keys() or "review_scene" in paths
            or paths["review_picture"].suffix.lower() != ".png"):
        raise StageSheetError("Для частичной приёмки нужны отчёт, снимок PNG и артефакт сборки в readback.")
    raw = paths["review_report"].read_bytes()
    if sha256(raw).hexdigest() != hashes["review_report"]:
        raise StageSheetError("Отчёт изменился во время подготовки листа.")
    report = PartialReview.model_validate(read_json(raw))

    def unique(ids):
        if any(not item.strip() for item in ids) or len(set(ids)) != len(ids):
            raise StageSheetError("Пустые или пересекающиеся ID в отчёте.")
        return set(ids)

    inventory = unique(report.inventory_ids)
    targets = report.detached_ids
    remainder = [item for row in report.remainder for item in row.ids]
    partition = unique([*targets, *report.bake_ids, *remainder])
    known = {row["name"] for row in census["objects"]} if census else set()
    groups = unique([group.id for group in report.deferred_groups])
    unique([step.id for step in report.independent_steps])
    if partition != inventory or not inventory <= known or groups & inventory:
        raise StageSheetError("Неизвестные ID или неполное разбиение в отчёте.")
    if any(not row.ids or not row.reason.strip() for row in report.remainder) or any(
            not group.reason.strip() for group in report.deferred_groups):
        raise StageSheetError("Нужна причина для каждой отложенной группы или детали.")
    if not targets or config.questions:
        raise StageSheetError("Нужна одна панель с точным набором принимаемых ID.")
    _require_complete_selection(report)
    if any(not all(value.strip() for value in (step.text, step.who, step.session))
           for step in report.independent_steps):
        raise StageSheetError("Для независимого шага нужны отдельная реплика, автор и сессия.")
    return report.model_dump(by_alias=True)


@cache
def _modelling_plan():
    # agr is an editable package; tools/ is a repository directory, not a site-package.
    spec = spec_from_file_location("_agr_stage_modelling_plan", ROOT / "tools/methods/body/modelling_plan.py")
    if spec is None or spec.loader is None:
        raise StageSheetError("Генератор плана недоступен.")
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _stage(requested, paths, hashes):
    if requested not in STAGES:
        raise StageSheetError(f"Нет генератора листа для этапа {requested}.")
    if requested != "3":
        return requested
    if hashes.get("split") is None:
        return "0"
    split = _modelling_plan().Split.model_validate(_read(paths["split"]))
    if split.status == "proposed" and split.approval_ref is None:
        return "0"
    if split.status != "accepted" or not split.approval_ref:
        raise StageSheetError("Несогласованный статус разбиения и его решения.")
    return "3"


def _inventory_census(kept, source, source_sha256, rules):
    objects = []
    for obj in kept:
        x, y = zip(*obj["hull"], strict=True)
        objects.append({"name": obj["name"], "layer": "UNCLASSIFIED",
                        "bbox": [min(x), min(y), obj["z"][0], max(x), max(y), obj["z"][1]]})
    layer = next(layer for layer in rules["layers"] if layer["id"] == "UNCLASSIFIED")
    return dict(source=source, source_sha256=source_sha256, objects=objects,
                layers=[dict(layer, max_layer="ИСХОДНЫЕ ОБЪЕКТЫ", ru="Слои ещё не назначены", color=[166, 174, 184],
                             count=len(objects), families=[])], unclassified=[], flags=[])


def _census(config, paths, hashes, run, blender):
    if config.selection is not None:
        kept, coverage = selection_input.load(config.selection, config.floor_z_m, paths, hashes)
        for obj in kept:
            if not sp._check_record(obj):
                raise StageSheetError(f"Нет плана для измеренной записи: {obj['name']}")
        census = _inventory_census(kept, str(paths["source"]), hashes["source"], sp.load_rules(paths["rules"]))
        dropped = [dict(model_id=key, name=row["name"], reason=row["membership"])
                   for key, row in coverage["models"].items() if row["membership"] != "inside"]
        return dict(census, dropped=dropped, coverage=coverage, source_floor={obj["name"]: obj for obj in kept})
    dump_path = paths.get("dump", run / "dump.json")
    if "dump" not in paths:
        sp._blender(sp.DUMP_SCRIPT, [paths["source"], dump_path], blender)
    dump = _read(dump_path)
    if (not isinstance(dump, dict) or dump.get("schema") != "revit-fbx-dump/1"
            or dump.get("sha256") != hashes["source"] or not isinstance(dump.get("objects"), list)):
        raise StageSheetError("Дамп неполон или устарел относительно исходника.")
    rules = sp.load_rules(paths["rules"])
    scope = config.floor_z_m
    old, kept, dropped, seen = dump["objects"], [], [], set()
    for obj in old:
        if not isinstance(obj, dict):
            raise StageSheetError("В дампе встречена неполная запись объекта.")
        has_geometry = sp._check_record(obj)
        name = obj["name"]
        if name in seen:
            raise StageSheetError(f"Повтор имени: {name}")
        seen.add(name)
        if not has_geometry:
            dropped.append({"name": name, "reason": "no_geometry"})
        elif scope is not None and not (scope[0] <= obj["z"][0] <= obj["z"][1] <= scope[1]):
            dropped.append({"name": name, "reason": "outside_requested_floor"})
        else:
            kept.append(obj)
    if not kept:
        raise StageSheetError("В указанном объёме нет объектов с геометрией.")
    if not config.inventory_only:
        census = sp.classify(dict(dump, objects=kept), rules)
    else:
        if scope is None or not config.questions:
            raise StageSheetError("Инвентарный лист требует явного диапазона этажа и групп вопросов.")
        census = _inventory_census(kept, dump["source"], hashes["source"], rules)
    return dict(census, dropped=dropped, source_floor={obj["name"]: obj for obj in kept})


def _questions(config, census):
    questions = [q.check() for q in config.questions]
    if census is None:
        return questions
    covered = {name for q in questions for name in q.names}
    unresolved = [row["name"] for row in census["unclassified"] if row["name"] not in covered]
    if unresolved:
        questions.append(Question(names=unresolved, question="К каким группам отнести неопределённые детали?",
                                  proposal="Не назначать им слой без решения",
                                  reply_options=["Оставить на проверку", "Указать слой в правках"]))
        covered.update(unresolved)
    for flag in census["flags"]:
        names = [row["name"] for row in census["objects"] if row.get("flag") == flag["key"] and row["name"] not in covered]
        if names:
            layer_labels = sorted({layer["ru"].split(" (")[0] for layer in census["layers"] if layer["id"] in flag["layers"]})
            questions.append(Question(names=names, question="Подходит ли распределение отмеченных деталей?",
                                      proposal="Оставить предложенные группы: " + ", ".join(layer_labels),
                                      reply_options=["Оставить как показано", "Указать перенос в правках"]))
    return questions


def _optional_module(name):
    try:
        return import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name != name:
            raise
        return None


def _check_proposal(paths, hashes, plan_dir):
    # #2280 owns goal/operations and canonical Step 3 picture validation.
    owner = _optional_module("dt_ai.parts.proposal_check")
    if owner is None:
        raise StageSheetError("Проверка предложения #2280 недоступна; лист плана не публикуется.")
    request = _read(paths["request"])
    if not isinstance(request, dict) or "step3_plan_sha256" in request:
        raise StageSheetError("Запрос должен быть объектом без заранее заданного хеша плана.")
    bound_request = plan_dir.parent / "bound-request.json"
    bound_request.write_bytes(_json(dict(request, step3_plan_sha256=sp._sha(plan_dir / "modelling_plan.json"))))
    result = owner.check_proposal(bound_request, paths["parts"], plan_dir)
    proof = result.get("plan")
    if (result.get("status") != "pass" or result.get("parts_sha256") != hashes["parts"]
            or not isinstance(proof, dict) or proof.get("picture") != "modelling_plan.png"
            or proof.get("manifest_sha256") != sp._sha(plan_dir / "modelling_plan.json")
            or proof.get("picture_sha256") != sp._sha(plan_dir / "modelling_plan.png")):
        raise StageSheetError("Предложение отклонено проверкой: " + json.dumps(result.get("reasons"), ensure_ascii=False))
    return proof


def _plan(paths, hashes, run):
    _require(paths, "recipe", "parts", "request")
    target = run / "plan"
    _modelling_plan().generate(paths["split"], paths.get("scene", paths["source"]), paths["recipe"], target,
                               font=paths["font"])
    receipt = _check_proposal(paths, hashes, target)
    return target / "modelling_plan.png", receipt


def _require(paths, *roles):
    for role in roles:
        if role not in paths:
            raise StageSheetError(f"В настройках листа не задан вход: {role}")


def _new_output(out, job, paths):
    private = job / "stage-sheets" / "split-decision.json"
    gate = job / "gate1" / "confirmation.json"
    protected = [job / "stage-sheet.json", private, gate, *paths.values()]
    if (out.exists() or out.is_symlink() or any(
            out.resolve() == p.resolve() or p.resolve().is_relative_to(out.resolve()) for p in protected)):
        raise StageSheetError(f"Нужна новая папка, не совпадающая со входами: {out}")


def stage_sheet(job, stage, *, out=None, blender=None, plan_only=False) -> dict[str, Any]:
    """Generate a new review receipt. Revalidate it before displaying any question or PNG."""
    from dt_ai.intake import stage_sheet_picture as picture

    job = _job(job)
    stage = str(stage)
    config, paths, hashes = _inputs(job)
    if config.selection is not None and stage != "0":
        raise StageSheetError("Ограниченный обмер доступен только для явного Шага 0.")
    actual = _stage(stage, paths, hashes)
    output = Path(out).absolute() if out is not None else job / "stage-sheets" / uuid4().hex
    _new_output(output, job, paths)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".stage-sheet-", dir=output.parent) as scratch:
        run = Path(scratch)
        needs_census = actual == "0" or config.questions or config.review_report
        census = _census(config, paths, hashes, run, blender) if needs_census else None
        partial = _partial_review(actual, paths, hashes, config, census)
        questions = [] if partial is not None else _questions(config, census)
        judge, options = JUDGE[actual], OPTIONS
        coverage = census.get("coverage") if census else None
        if coverage is not None:
            judge = ["Верна ли рамка диагностического среза?", "Какие детали нужно обмерить дополнительно?"]
        proof = None
        if partial is not None:
            count = len(partial["detached_ids"])
            other = len(partial["inventory_ids"]) - count - len(partial["bake_ids"])
            judge = [f"Отдельная геометрия: {count}; остаток: {other}; к запеканию: {len(partial['bake_ids'])}.",
                     "Ответ только об отмеченных деталях, не обо всём этапе."]
            options = ["Да", "Нет"]
            questions = [Question(names=partial["detached_ids"],
                                  question="Принимаете только выделенные отдельные детали?",
                                  proposal="Не принимать остаток и не разрешать серийную расстановку",
                                  reply_options=options)]
            base = paths["review_picture"]
        elif actual == "0":
            assert census is not None
            base = run / "split.png"
            title = ("Шаг 0: исходные объекты типового этажа — НЕ ПРИНЯТО"
                     if config.inventory_only else "Шаг 0: разбиение по слоям — НЕ ПРИНЯТО")
            if coverage is not None:
                title = "Шаг 0: выборочный обмер — НЕ ПРИНЯТО"
            # The existing renderer's count is explicitly "without geometry". Never mix floor exclusions into it.
            no_geometry = [row for row in census["dropped"] if row["reason"] == "no_geometry"]
            sp.make_sheet(dict(census, dropped=no_geometry), base, title=title)
        elif actual == "3":
            base, proof = _plan(paths, hashes, run)
        else:
            base = picture.readback(paths, config.review_frame, run, blender)
        floor = picture.floor_comparison(census, config.floor_review) if actual == "0" and config.floor_review else None
        image, panels, caption = picture.compose(base, actual, judge, options, questions, census,
                                                  paths, run, blender=blender, plan_only=plan_only or coverage is not None,
                                                  inventory_only=config.inventory_only, floor=floor,
                                                  scope_lines=selection_input.captions(coverage) if coverage else ())
        payload = dict(schema="agr-stage-sheet/1", run=uuid4().hex, job=str(job), stage=actual,
                       requested_stage=stage, inputs=hashes, inputs_sha256=sha256(_json(hashes)).hexdigest(),
                       status="proposed", judge=judge, reply_options=options, questions=panels,
                       scope_z_m=config.floor_z_m, objects=len(census["objects"]) if census else None,
                       dropped=census["dropped"] if census else [], proposal_check=proof)
        if floor is not None:
            payload["floor_review"] = floor[0]
        if coverage is not None:
            payload["coverage"] = coverage
        if partial is not None:
            payload["partial_review"] = partial
        prepared = run / PNG
        metadata = PngInfo()
        metadata.add_itxt("review_caption", caption)
        metadata.add_text("review_binding", sha256(_json(payload)).hexdigest())
        image.save(prepared, pnginfo=metadata)
        receipt = dict(payload, sha256=sp._sha(prepared))
        if _inputs(job)[2] != hashes:
            raise StageSheetError("Лист устарел: входные данные изменились во время подготовки.")
        _new_output(output, job, paths)
        output.mkdir()  # no-clobber, including a racing writer
        for source, name in [(prepared, PNG), *((run / "plan" / key, key) for key in (
                "modelling_plan.png", "modelling_plan.json") if proof is not None)]:
            with (output / name).open("xb") as stream:
                stream.write(source.read_bytes())
        with (output / RECEIPT).open("xb") as stream:
            stream.write(_json(receipt))
    return dict(receipt, png=str(output / PNG), receipt=str(output / RECEIPT))


def validate_sheet(job, stage, sheet, *, receipt=None) -> dict[str, Any]:
    """Check exact picture bytes, its bound receipt, and current inputs; return paths for the adapter."""
    job = _job(job)
    if not isinstance(sheet, str) or not HASH.fullmatch(sheet):
        raise StageSheetError("Нужен точный хеш показанного листа.")
    if receipt is None:
        matches = []
        for path in (job / "stage-sheets").glob(f"*/{RECEIPT}"):
            try:
                data = _read(path)
                if isinstance(data, dict) and data.get("sha256") == sheet:
                    matches.append(path)
            except (OSError, ValueError):
                continue  # A truncated unrelated receipt cannot authorize a reply.
        if len(matches) != 1:
            raise StageSheetError("Лист не найден или устарел; покажите новый лист.")
        receipt = matches[0]
    receipt = Path(receipt).absolute()
    image_path = receipt.parent / PNG
    try:
        payload = _read(receipt)
        if not isinstance(payload, dict) or payload.pop("sha256", None) != sheet or sp._sha(image_path) != sheet:
            raise ValueError("picture digest")
        with Image.open(image_path) as image:
            if image.info.get("review_binding") != sha256(_json(payload)).hexdigest():
                raise ValueError("receipt binding")
        config, _, hashes = _inputs(job)
        if (payload["schema"] != "agr-stage-sheet/1" or payload["job"] != str(job)
                or payload["stage"] != str(stage) or payload["status"] != "proposed"
                or hashes != payload["inputs"]):
            raise ValueError("input digest or stage")
        if config.selection is not None:
            scope = selection_input.approved_scope(config.selection, config.floor_z_m, hashes)
            coverage = payload["coverage"]
            if (payload["stage"] != "0" or payload["scope_z_m"] != scope["floor_z_m"]
                    or not isinstance(coverage, dict) or coverage.get("kind") != "selected_geometry"
                    or coverage.get("full_dump") is not False or coverage.get("index_sha256") != hashes["source_index"]
                    or any(coverage.get(key) != value for key, value in scope.items())):
                raise ValueError("bounded scope receipt")
        if payload["stage"] == "3":
            proof = payload["proposal_check"]
            if (sp._sha(receipt.parent / "modelling_plan.png") != proof["picture_sha256"] or
                    sp._sha(receipt.parent / "modelling_plan.json") != proof["manifest_sha256"]):
                raise ValueError("canonical modelling plan changed")
        partial = PartialReview.model_validate(payload["partial_review"]) if "partial_review" in payload else None
    except (KeyError, OSError, TypeError, ValueError) as exc:
        raise StageSheetError("Лист устарел или не соответствует этапу; покажите новый лист.") from exc
    if partial is not None:
        # Old receipts may have highlighted every detached ID before it was assembled.
        _require_complete_selection(partial)
    return dict(payload, sha256=sheet, png=str(image_path), receipt=str(receipt))


def _intent(text, limit):
    phrase = text.strip().casefold()
    if re.fullmatch(r"(?:принимаю|принято|согласен|согласна)[.!]?", phrase):
        return "accept"
    if re.fullmatch(r"(?:отклоняю|не принимаю|не согласен|не согласна)[.!]?", phrase):
        return "reject"
    edit = re.fullmatch(r"правки\s*:\s*([1-9][0-9]{0,5})\s*[—–-]\s*(\S[^\r\n]*)", phrase)
    if edit and int(edit[1]) <= limit:
        return "edits"
    return None


def _write_decision(job, path, record, data, session, *, immutable=False):
    _, paths, _ = _inputs(job)
    protected = [*paths.values(), job / "stage-sheet.json", Path(data["receipt"]), Path(data["png"])]
    if path.parent.resolve().parent != job or path.parent.is_symlink() or path.is_symlink() or any(
            path.resolve() == p.resolve() or (path.exists() and p.exists() and path.samefile(p)) for p in protected):
        raise StageSheetError("Путь записи решения совпадает со входом или указывает за пределы задания.")

    def check_existing():
        if path.exists():
            existing = _read(path)
            if isinstance(existing, dict) and existing.get("status") == "project":
                raise StageSheetError("Локальный ответ не заменяет проектное подтверждение.")
            if (not isinstance(existing, dict) or existing.get("schema") != record["schema"]
                    or existing.get("status") != "local"):
                raise StageSheetError("По пути решения уже есть посторонний файл.")

    check_existing()
    path.parent.mkdir(exist_ok=True)
    temp = None
    encoded = _json(record) + b"\n"
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(encoded)
        validate_sheet(job, data["stage"], record["sheet_sha256"], receipt=data["receipt"])
        if record["stage"] == "gate1":
            # #2276's shared schema is closed. Store session provenance separately,
            # keyed by the exact confirmation bytes, before publishing the record.
            digest = sha256(encoded).hexdigest()
            provenance = path.parent / f"session-{digest}.json"
            if any(provenance.resolve() == p.resolve() for p in protected):
                raise StageSheetError("Путь записи сессии совпадает со входом.")
            with provenance.open("xb") as stream:
                stream.write(_json(dict(confirmation_sha256=digest, sheet_sha256=data["sha256"],
                                        stage=data["stage"], session=session)) + b"\n")
        if immutable:
            try:
                # Both operations publish complete bytes without replacing another reply.
                # Windows rename does not overwrite and avoids unlinking an open hardlink.
                if os.name == "nt":
                    os.rename(temp, path)
                else:
                    os.link(temp, path)
            except FileExistsError:
                existing = _read_partial(job, data)
                if {k: v for k, v in existing.items() if k != "when"} != {
                        k: v for k, v in record.items() if k != "when"}:
                    raise StageSheetError("На этот лист уже записан другой ответ; покажите новый лист.")
                return existing
        else:
            check_existing()
            os.replace(temp, path)
        return record
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _partial_path(job, data):
    return job / "stage-sheets" / f"readback-{data['sha256']}-decision.json"


def _partial_intent(text):
    match = re.fullmatch(r"(да|нет)[.!]?", text.strip().casefold())
    return {"да": "partial_accept", "нет": "partial_reject"}[match[1]] if match else None


def _partial_binding(data):
    return dict(schema="agr-stage-review-decision/2", stage="readback", status="local", stage_accepted=False,
                sheet_sha256=data["sha256"], inputs=data["inputs"], partial_review=data["partial_review"])


def _read_partial(job, data):
    path = _partial_path(job, data)
    if path.parent.resolve().parent != job or path.parent.is_symlink() or path.is_symlink():
        raise StageSheetError("Недопустимый путь записи решения.")
    if not path.is_file():
        raise StageSheetError("Нет локального решения для точной версии листа.")
    record = _read(path)
    binding = _partial_binding(data)
    metadata = {"who", "session", "source", "text", "when", "decision"}
    if (not isinstance(record, dict) or record.keys() != binding.keys() | metadata
            or _json({key: record[key] for key in binding}) != _json(binding)
            or any(not isinstance(record[key], str) or not record[key].strip() for key in metadata)
            or record["source"] not in SOURCES or record["decision"] != _partial_intent(record["text"])):
        raise StageSheetError("Запись решения не соответствует листу и исходной реплике.")
    return record


def read_stage_decision(job, stage, sheet, *, receipt=None) -> dict[str, Any]:
    """Read a partial reply from disk only after revalidating the exact displayed sheet."""
    job = _job(job)
    data = validate_sheet(job, stage, sheet, receipt=receipt)
    if "partial_review" not in data:
        raise StageSheetError("Чтение доступно только для листа частичной приёмки.")
    record = _read_partial(job, data)
    validate_sheet(job, stage, sheet, receipt=data["receipt"])
    return record


def stage_decision(job, stage, sheet, text, *, who, session, source, receipt=None) -> dict[str, Any]:
    """Record only local provenance; project authority belongs to the Gate 1 consumer."""
    job = _job(job)
    data = validate_sheet(job, stage, sheet, receipt=receipt)
    if source not in SOURCES or any(not isinstance(v, str) or not v.strip() for v in (who, session)):
        raise StageSheetError("Нужны автор, идентификатор сессии и источник ответа.")
    if not isinstance(text, str):
        raise StageSheetError("Нужна фраза пользователя.")
    if "partial_review" in data:
        intent = _partial_intent(text)
        if intent is None:
            return {"clarifying_question": "Принимаете только выделенные детали на этом листе? Ответьте «Да» или «Нет»."}
        record = dict(_partial_binding(data), decision=intent, text=text, who=who, session=session, source=source,
                      when=datetime.now(timezone.utc).isoformat())
        return _write_decision(job, _partial_path(job, data), record, data, session, immutable=True)
    intent = _intent(text, len(data["judge"]) + len(data["questions"]))
    if intent is None:
        return {"clarifying_question": "Принимаете лист, отклоняете его или укажете номер пункта и правку?"}
    gate = data["stage"] == "3"
    record = dict(schema="agr-gate1-confirmation/1" if gate else "agr-stage-review-decision/1",
                  parts_list_sha256=data["inputs"].get("parts"), sheet_sha256=sheet,
                  stage="gate1" if gate else data["stage"], decision=intent, deferred_groups=[], text=text, who=who,
                  when=datetime.now(timezone.utc).isoformat(), source=source, status="local", project_ref=None)
    if not gate:
        record["session"] = session
    path = job / ("gate1/confirmation.json" if gate else f"stage-sheets/{'split' if data['stage'] == '0' else 'readback'}-decision.json")
    if "coverage" in data:
        # Diagnostic replies cannot overwrite the full split reply or authorize modelling.
        path = job / "stage-sheets" / f"diagnostic-{sheet}-decision.json"
    _write_decision(job, path, record, data, session)
    return record


def current_gate1(job, sheet, *, receipt=None) -> bool:
    """Optional #2276 reader for adapters; there is no positive fallback to the local JSON."""
    job = _job(job)
    data = validate_sheet(job, "3", sheet, receipt=receipt)
    reader = _optional_module("dt_ai.parts.gate1")
    if reader is None:
        return False
    try:
        record = _read(job / "gate1" / "confirmation.json")
        if (record["sheet_sha256"] != sheet or record["parts_list_sha256"] != data["inputs"]["parts"]
                or record["stage"] != "gate1"):
            return False
    except (OSError, ValueError, TypeError, KeyError):
        return False
    return reader.gate1_confirmed(job) is True


def main(command, argv):
    parser = argparse.ArgumentParser(prog=f"agr {command}")
    parser.add_argument("job", help="job ID or job directory")
    parser.add_argument("stage", choices=STAGES)
    if command == "stage-sheet":
        parser.add_argument("--out", type=Path)
        parser.add_argument("--blender")
        parser.add_argument("--plan-only", action="store_true", help="explicitly use plan-view question panels")
    else:
        parser.add_argument("--sheet", required=True)
        action = parser.add_mutually_exclusive_group(required=True)
        action.add_argument("--text")
        action.add_argument("--read", action="store_true")
        parser.add_argument("--who")
        parser.add_argument("--session")
        parser.add_argument("--source", choices=SOURCES)
        parser.add_argument("--receipt", type=Path)
    args = vars(parser.parse_args(argv))
    try:
        if command == "stage-sheet":
            result = stage_sheet(**args)
        elif args.pop("read"):
            for key in ("text", "who", "session", "source"):
                if args.pop(key) is not None:
                    parser.error(f"--read does not take --{key}")
            result = read_stage_decision(**args)
        else:
            if args["source"] == "opencode":
                # D468 (#2384): the core, not the adapter, proves the reply is the user's own OpenCode turn.
                from dt_ai.intake.opencode_session import verify_stage_reply

                job = _job(args["job"])
                data = validate_sheet(job, args["stage"], args["sheet"], receipt=args["receipt"])

                def same_job(value):
                    try:
                        return isinstance(value, str) and _job(value) == job
                    except (OSError, ValueError):
                        return False

                verify_stage_reply(args["session"], args["text"], data, same_job)
            result = stage_decision(**args)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    # ASCII transport is safe even when an adapter captured stdout under a non-UTF-8 locale.
    print(json.dumps(result, allow_nan=False))
    return 0
