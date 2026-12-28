"""new-case: compose Russian review captions and exact-name question panel evidence."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from dt_ai.intake import scene_prepare as sp
from dt_ai.drawing.plan import plan_image
from dt_ai.intake.sheet_io import ROOT, StageSheetError, encode_sheet, read_sheet, require_roles

WIDTH = 2400
PANEL_SIZE = (1600, 860)


def _open(path):
    with Image.open(path) as image:
        return image.copy()


def _group_box(rows, padding):
    x0, y0 = (min(o["bbox"][i] for o in rows) for i in (0, 1))
    x1, y1 = (max(o["bbox"][i] for o in rows) for i in (3, 4))
    pad = max(padding, 0.03 * max(x1 - x0, y1 - y0), 0.001)
    return x0 - pad, y0 - pad, x1 + pad, y1 + pad


def _plan_panel(census, names, *, box=None, size=PANEL_SIZE):
    marked = dict(census, objects=[dict(o, flag="active" if o["name"] in names else None)
                                  for o in census["objects"]])
    coverage = {"highlighted": [], "context": [], "small": []}
    image = plan_image(marked, size, box=box, highlight="active", coverage=coverage)
    return image, coverage


def _verified(coverage, names, inventory):
    hot, context = coverage["highlighted"], coverage["context"]
    if set(hot) != names or len(hot) != len(names):
        difference = sorted(set(hot) ^ names)
        raise StageSheetError(f"Нет точного выделения группы на панели: {difference}")
    if set(context) & names or not set(context) <= inventory:
        raise StageSheetError("Состав серого окружения не соответствует исходнику.")
    if inventory - names and not context:
        raise StageSheetError("На панели нет серого окружения группы.")


def _native_groups(paths, groups, inventory, run, blender):
    data = run / "render-questions.json"
    data.write_bytes(encode_sheet(dict(inventory=sorted(inventory), groups=[sorted(names) for names in groups])))
    try:
        sp._blender(sp.BLENDER_SCRIPT, ["--question-panels", paths["source"], data, run], blender)
    except (OSError, sp.ScenePrepareError) as exc:
        inventory_path = run / "question-inventory.json"
        if inventory_path.is_file():
            native = read_sheet(inventory_path)
            if native["missing"] or native["no_faces"]:
                raise StageSheetError(f"Рендер не нашёл геометрию группы: {native}") from exc
        # A broken native render is not accepted as evidence. The existing, independently
        # checked plan projection is the only fallback, and is labelled as such in the PNG.
        return None, str(exc)
    report = read_sheet(run / "question-renders.json")
    if not isinstance(report, list) or len(report) != len(groups):
        raise StageSheetError("Рендер не подтвердил панель для каждого вопроса.")
    panels = []
    for i, (native, names) in enumerate(zip(report, groups, strict=True)):
        _verified(native, names, inventory)
        with Image.open(run / f"question-{i}-context.png") as a, Image.open(run / f"question-{i}-targets.png") as b:
            if b.mode != "RGBA" or b.getchannel("A").getbbox() is None or a.size != b.size:
                raise StageSheetError("На рендере нет выделенной геометрии.")
            ghost = Image.blend(a.convert("RGB"), Image.new("RGB", a.size, "white"), 0.64)
            ghost.paste(b, (0, 0), b.getchannel("A"))
            panels.append((ghost, native))
    return panels, None


def _wrap(text, font, width):
    words = text.split()
    line = ""
    for word in words:
        candidate = (line + " " + word).strip()
        if line and font.getlength(candidate) > width:
            yield line
            line = word
        else:
            line = candidate
        if font.getlength(line) > width:
            raise StageSheetError("Подпись не помещается на листе.")
    if line:
        yield line


def _closeup(census, rows, names):
    """A small group gets an enlarged plan; dispersed tiny targets get individual tiles."""
    detail, coverage = _plan_panel(census, names, box=_group_box(rows, 0.0), size=(1600, 520))
    if set(coverage["highlighted"]) != names:
        raise StageSheetError("На крупном плане не хватает объектов вопроса.")
    small = set(coverage["small"])
    if not small:
        return detail
    tiles = [o for o in rows if o["name"] in small]
    # Small individual tiles keep all tight objects reviewable without expanding the picture excessively.
    tw, th, columns = 100, 76, 16
    strip = Image.new("RGB", (1600, detail.height + ((len(tiles) + columns - 1) // columns) * th), "white")
    strip.paste(detail, (0, 0))
    for i, row in enumerate(tiles):
        subset = dict(census, objects=[row])
        tile, cov = _plan_panel(subset, {row["name"]}, box=_group_box([row], 0.0), size=(tw - 4, th - 4))
        if cov["highlighted"] != [row["name"]]:
            raise StageSheetError(f"Нет крупного вида объекта: {row['name']}")
        strip.paste(tile, ((i % columns) * tw, detail.height + (i // columns) * th))
    return strip


def floor_comparison(census, config):
    from dt_ai.parts.floor_evidence import floor_plan_panels

    source = census["source_floor"]
    prefixes = config.wall_name_prefixes
    if not prefixes or len(set(prefixes)) != len(prefixes) or any(not p.strip() for p in prefixes):
        raise StageSheetError("Нужны непустые уникальные префиксы имён исходных стен.")
    if missing := [p for p in prefixes if not any(name.startswith(p) for name in source)]:
        raise StageSheetError(f"На этаже нет исходных стен с префиксами: {missing}")
    walls = [name for name in source if name.startswith(tuple(prefixes))]
    facts, images = floor_plan_panels(source, wall_names=walls, crop=config.crop_xy_m,
                                      shown_names=config.shown_names, size=(760, 460))
    close = facts["closeup"]["counts"]
    captions = [f"Все стены этажа: {len(walls)}. Рамка — место крупного плана.",
                f"Исходник в рамке: {close['source']}",
                f"Отбор: {close['shown']}. Скрыто: {close['hidden']}"]
    return facts, images, captions


def compose(base, stage, judge, options, questions, census, paths, run, *, blender, plan_only, inventory_only,
            floor=None, scope_lines=()):
    font = ImageFont.truetype(str(paths["font"]), 32)
    heading = ImageFont.truetype(str(paths["font"]), 44)
    header = ["Текущий этап — НЕ ПРИНЯТО", "Что оценить"]
    header += [f"{i}. {text}" for i, text in enumerate(judge, 1)]
    header += ["Как ответить: " + "  /  ".join(options)]
    if inventory_only and stage == "0" and not scope_lines:
        header.append("Показаны исходные объекты этажа. Слои ещё не назначены.")
    image = _open(base).convert("RGB")
    # Preserve the canonical Step 3 plan's legibility. Do not substitute a source render for it.
    width = max(WIDTH, image.width + 60)
    header += [part for line in scope_lines for part in _wrap(line, font, width - 60)]
    rows = {row["name"]: row for row in census["objects"]} if census else {}
    groups = [set(q.names) for q in questions]
    for names in groups:
        if missing := names - rows.keys():
            raise StageSheetError(f"Группа вопроса отсутствует в показываемой части: {sorted(missing)}")
    native, render_error = _native_groups(paths, groups, set(rows), run, blender) if groups and not plan_only else (None, None)
    blocks = []
    for i, (q, names) in enumerate(zip(questions, groups, strict=True)):
        plan, plan_cov = _plan_panel(census, names)
        panel, coverage = native[i] if native is not None else (plan, plan_cov)
        _verified(coverage, names, set(rows))
        mode = "геометрия; окружение осветлено" if native is not None else "план по габаритам; окружение серым"
        lines = [f"{len(judge) + i + 1}. {q.question}  Объектов: {len(names)}.",
                 f"Предлагаем: {q.proposal}.", "Варианты: " + "  /  ".join(q.reply_options), "Вид: " + mode]
        lines = [part for line in lines for part in _wrap(line, font, width - 60)]
        close = None
        if plan_cov["small"] or len(names) <= 3:
            close = _closeup(census, [rows[name] for name in q.names], names)
        blocks.append((panel, coverage, q, lines, close))
    # The PNG parser defaults to an 89 MP limit. Refuse oversized review bundles rather than publish unreadable output.
    header_h = 54 * len(header) + 24
    height = header_h + image.height + 30 + sum(44 * len(lines) + p.height + 36
                     + (c.height + 48 if c else 0) for p, _, _, lines, c in blocks)
    floor_caption = []
    if floor is not None:
        height += floor[1]["overview"].height + 116
    if width * height > 80_000_000:
        raise StageSheetError("Лист слишком велик; покажите вопросы отдельными группами.")
    output = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(output)
    for i, text in enumerate(header):
        draw.text((30, 14 + i * 54), text, font=heading if i < 2 else font, fill="#182132")
    output.paste(image, (30, header_h))
    pos = header_h + image.height + 30
    if floor is not None:
        facts, images, captions = floor
        legend = "Проекции исходных мешей в одной рамке (не проверка видимости граней)."
        draw.text((30, pos), legend, font=font, fill="#182132")
        pos += 44
        boxes = {}
        for i, (key, caption) in enumerate(zip(("overview", "source", "shown"), captions, strict=True)):
            tile = images[key]
            x = 30 + i * 780
            for j, line in enumerate(_wrap(caption, font, tile.width)):
                draw.text((x, pos + j * 34), line, font=font, fill="#182132")
            output.paste(tile, (x, pos + 68))
            boxes[key] = [x, pos + 68, x + tile.width, pos + 68 + tile.height]
        facts["panel_boxes"] = boxes
        pos += images["overview"].height + 72
        floor_caption = [legend, *captions]
    receipts = []
    for panel, coverage, q, lines, close in blocks:
        for line in lines:
            draw.text((30, pos), line, font=font, fill="#182132")
            pos += 44
        output.paste(panel, (30, pos))
        panel_box = [30, pos, 30 + panel.width, pos + panel.height]
        pos += panel.height + 36
        close_box = None
        if close is not None:
            draw.text((30, pos - 20), "Крупнее: габариты выделенных деталей", font=font, fill="#182132")
            pos += 48
            close_box = [30, pos, 30 + close.width, pos + close.height]
            output.paste(close, (30, pos))
            pos += close.height
        receipts.append(dict(q.model_dump(), number=len(judge) + len(receipts) + 1,
                             highlighted_names=sorted(coverage["highlighted"]),
                             context_names=sorted(coverage["context"]), panel_box=panel_box, closeup_box=close_box,
                             mode="geometry" if native is not None else "plan", fallback=render_error is not None))
    return output, receipts, "\n".join(header + floor_caption + [line for _, _, _, lines, _ in blocks for line in lines])


def readback(paths, frame, run, blender):
    require_roles(paths, "review_scene")
    if not frame or paths["review_scene"].suffix.lower() != ".blend":
        raise StageSheetError("Для обзора нужны сцена Блендера и номер оконной рамы.")
    directory = run / "review"
    sp._blender(ROOT / "tools/blender/stage2_review.py",
                ["--load", paths["review_scene"], directory, frame], blender)
    panels = [_open(directory / f"{name}.png").convert("RGB") for name in ("iso", "window", "capsule", "cut")]
    w, h = panels[0].size
    board = Image.new("RGB", (w * 2, h * 2), "white")
    for i, panel in enumerate(panels):
        board.paste(panel, ((i % 2) * w, (i // 2) * h))
    result = run / "readback.png"
    board.save(result)
    return result
