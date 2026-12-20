"""new-case: shared, copy-only admission, measurement and review for one OKS wall band."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from textwrap import wrap

from dt_ai.intake.scene_prepare import ROOT, _blender, _sha
from dt_ai.parts.model import PartsList

NATIVE = ROOT / "tools/methods/body/body_chain_blender.py"
STEP0 = ("scene_layers.blend", "split_PROPOSED.fbx", "census.json")
COPY = ("scene_layers.blend", "split_CORRECTED.fbx")
PLAN = "BodyPlan.json"
MEASURE = "measurements.json"
SCHEDULE = "ContourSchedule.json"
RECORD = {"schema", "stage", "decision", "status", "source", "text", "who", "when", "project_ref",
          "deferred_groups", "parts_list_sha256", "sheet_sha256"}
LAYER = {"wall": "BODY", "window": "WINDOWS", "decor": "DECOR_INSET"}


def _pairs(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"Duplicate JSON key: {key}")
        data[key] = value
    return data


def _read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_pairs)


def _write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def _hashes(paths):
    unique = []
    for path in paths:
        if any(path.samefile(old) for old in unique):
            raise ValueError(f"Aliased inputs: {path}")
        unique.append(path)
    return {path: _sha(path) for path in unique}


def _unchanged(inputs):
    for path, expected in inputs.items():
        if _sha(path) != expected:
            raise ValueError(f"Input changed during the run: {path}")


def _out(path, inputs):
    path = path.resolve()
    if path.exists() or any(p.resolve().is_relative_to(path) for p in inputs):
        raise ValueError(f"--out must be a new directory: {path}")
    path.mkdir()  # exclusive ownership; no overwrite or removal on a failed attempt
    return path


def _decision(record):
    if (not isinstance(record, dict) or set(record) != RECORD or record["schema"] != "agr-gate1-confirmation/1"
            or record["stage"] != "gate1" or record["decision"] != "accept" or record["status"] != "project"
            or record["source"] not in ("chat", "board", "telegram", "dsh", "opencode")
            or not all(isinstance(record[k], str) and record[k].strip() for k in ("text", "who", "when", "project_ref"))
            or not re.fullmatch(r"https://[^\s]+", record["project_ref"])
            or not all(isinstance(record[k], str) and re.fullmatch(r"[0-9a-f]{64}", record[k])
                       for k in ("parts_list_sha256", "sheet_sha256"))):
        raise ValueError("Gate 1 не подтверждён: предъяви перечень партов и первый фрагмент")
    if datetime.fromisoformat(record["when"]).utcoffset() is None:
        raise ValueError("Gate 1: confirmation timestamp has no timezone")
    ids = record["deferred_groups"]
    if not isinstance(ids, list) or not all(isinstance(i, str) and i.strip() for i in ids) or len(ids) != len(set(ids)):
        raise ValueError("Gate 1: invalid deferred_groups")
    return record


def _project_sheet(job, split, decision, out):
    from dt_ai.parts import gate1

    # Keep the original stand-alone #2286 layout for archives outside the project store.
    # A partial or stale project must never fall back to a loose PNG and a second list.
    jobs = gate1.ROOT / "jobs"
    if (not job.is_relative_to(jobs)
            and not any((job / path).exists() or (job / path).is_symlink()
                        for path in ("parts.json", "gate1/request.json", "stage-sheet.json"))):
        return None
    return gate1.require_body_copy(job, split, decision, out, _read(split / "census.json")["source_sha256"])


def apply(job, split, decision, out, blender=None):
    from PIL import Image

    project = _project_sheet(job, split, decision, out)
    if project is None:
        parts_file, sheet = job / "PartsList.json", job / "gate1/sheet.png"
    else:
        evidence, sheet = project
        parts_file = job / "parts.json"
    native, fbx, census_path = [split / name for name in STEP0]
    inputs = _hashes([parts_file, sheet, decision, native, fbx, census_path])
    record = _decision(_read(decision))
    if project and (inputs[parts_file] != evidence["parts_list_sha256"] or inputs[sheet] != evidence["sheet_sha256"]):
        raise ValueError("Gate 1: project evidence changed before the copy")
    for key, path in (("parts_list_sha256", parts_file), ("sheet_sha256", sheet)):
        if record[key] != inputs[path]:
            raise ValueError(f"Gate 1: stale {key} ({path})")
    with Image.open(sheet, formats=["PNG"]) as image:
        image.verify()
    parts = PartsList.model_validate(_read(parts_file))
    if parts.synthetic:
        raise ValueError("Gate 1: synthetic PartsList cannot authorize a project copy")
    for name, path in zip(STEP0, (native, fbx, census_path)):
        bindings = [ref.sha256 for ref in parts.sources if ref.kind == "model" and ref.reference == name]
        if bindings != [inputs[path]]:
            raise ValueError(f"Gate 1: missing, duplicated or stale Step 0 binding: {name}")
    scheduled = [ref.sha256 for ref in parts.sources if ref.kind == "model" and ref.reference == SCHEDULE]
    if scheduled:
        schedule = job / SCHEDULE
        if any(schedule.samefile(path) for path in inputs):
            raise ValueError(f"Aliased contour schedule: {schedule}")
        inputs[schedule] = _sha(schedule)
        if scheduled != [inputs[schedule]]:
            raise ValueError("Gate 1: duplicated or stale contour schedule")
    census = _read(census_path)
    if census["schema"] != "agr-scene-census/1":
        raise ValueError("Expected agr-scene-census/1")
    inventory = [row["name"] for row in census["objects"]]
    names = set(inventory)
    if not names or len(names) != len(inventory):
        raise ValueError("Empty or duplicate census inventory")
    if missing := set(record["deferred_groups"]) - {part.id for part in parts.parts}:
        raise ValueError(f"Unknown deferred group(s): {sorted(missing)}")
    layers = {key: [] for key in (*LAYER.values(), "DEFERRED")}
    used = set()
    for part in parts.parts:
        layer = "DEFERRED" if part.id in record["deferred_groups"] else LAYER.get(part.part_class)
        if layer is None:
            raise ValueError(f"Unsupported group {part.id}: {part.part_class}")
        for ref in part.sources:
            name = ref.reference
            if ref.kind != "object" or name not in names or name in used:
                raise ValueError(f"Unmapped or duplicated object {name!r} in {part.id}")
            used.add(name)
            layers[layer].append(name)
    if not layers["BODY"] or not layers["WINDOWS"]:
        raise ValueError("No confirmed wall or window groups")
    out = _out(out, inputs)
    assignment = out / "assignment.json"
    _write(assignment, {"inventory": sorted(names), "layers": layers})
    _blender(NATIVE, ["apply", native, assignment, out], blender)
    _unchanged(inputs)
    if project and _project_sheet(job, split, decision, out) != project:
        raise ValueError("Gate 1: project evidence changed during the copy")
    report = {"schema": "agr-applied-scene-decision/1", "source_sha256": census["source_sha256"],
              "decision_sha256": inputs[decision], "parts_list_sha256": inputs[parts_file],
              "sheet_sha256": inputs[sheet], "step0_sha256": {p.name: inputs[p] for p in (native, fbx, census_path)},
              "copy_sha256": {name: _sha(out / name) for name in COPY}, "layers": layers,
              "unmoved_out_of_scope": sorted(names - used), "step0_dropped": census.get("dropped", [])}
    if scheduled:
        report["contour_schedule_sha256"] = scheduled[0]
    _write(out / "applied.json", report)
    return {"output": str(out), "decision_sha256": inputs[decision]}


def _applied(split):
    paths = [split / "applied.json", *(split / name for name in COPY)]
    inputs = _hashes(paths)
    receipt = _read(paths[0])
    if (receipt["schema"] != "agr-applied-scene-decision/1"
            or receipt["copy_sha256"] != {p.name: inputs[p] for p in paths[1:]}):
        raise ValueError("Stale or unsupported applied scene copy")
    return paths[0], paths[1], inputs


def body_plan(split, floor, out, blender=None, contour_schedule=None):
    import numpy as np

    from tools.methods.body.body_plan_measure import PLANE, measure

    levels = floor.split("..")
    if len(levels) != 2:
        raise ValueError("--floor must be Z0..Z1 in metres")
    z0, z1 = map(float, levels)
    if not all(map(math.isfinite, (z0, z1))) or z1 - z0 <= 4 * PLANE:
        raise ValueError("--floor must be finite, increasing and above measurement resolution")
    receipt, blend, inputs = _applied(split)
    applied = _read(receipt)
    expected = applied.get("contour_schedule_sha256")
    section_schedule = None
    if bool(expected) != (contour_schedule is not None):
        raise ValueError("Contour schedule must be supplied if and only if bound to the applied scene")
    if contour_schedule is not None:
        if any(contour_schedule.samefile(path) for path in inputs):
            raise ValueError("Aliased contour schedule input")
        inputs[contour_schedule] = _sha(contour_schedule)
        if inputs[contour_schedule] != expected:
            raise ValueError("Stale contour schedule")
        entry = _read(contour_schedule)
        if (not isinstance(entry, dict) or set(entry) != {"schema", "source_sha256", "floor_m", "levels_m",
                                                         "closure_polygons_xy_m"}
                or entry["schema"] != "agr-wall-section-schedule/1" or entry["floor_m"] != [z0, z1]
                or entry["source_sha256"] != applied["source_sha256"]):
            raise ValueError("Unsupported contour schedule or wrong source/band")
        section_schedule = {key: entry[key] for key in ("levels_m", "closure_polygons_xy_m")}
    out = _out(out, inputs)
    geometry = out / "wall-geometry.json"
    _blender(NATIVE, ["geometry", blend, receipt, geometry], blender)
    groups = _read(geometry)
    for layer, meshes in groups.items():
        for name, faces in meshes.items():
            z = np.asarray(faces)[:, :, 2]
            if layer == "BODY" and section_schedule is not None:
                if z.min() >= z1 or z.max() <= z0:
                    raise ValueError(f"Scheduled BODY object does not intersect the band: {name}")
                continue  # keep source surfaces outside the band for actual sill/head evidence
            if z.min() <= z0 - PLANE or z.max() >= z1 + PLANE:
                raise ValueError(f"{layer} object outside requested band: {name}")
    plan, measured = measure(groups["BODY"], groups["WINDOWS"], z0, z1, section_schedule=section_schedule)
    _unchanged(inputs)
    _write(out / PLAN, plan)
    measured.update({"applied_sha256": inputs[receipt], "plan_sha256": _sha(out / PLAN),
                     "geometry_sha256": _sha(geometry), "floor_m": [z0, z1]})
    if section_schedule is not None:
        measured["contour_schedule_sha256"] = expected
    _write(out / MEASURE, measured)
    return {"output": str(out), "matched": measured["matched"], "window_count": measured["window_count"]}


def body_sheet(split, plan, body, out, blender=None, zone_window=None):
    receipt, _, inputs = _applied(split)
    report, geometry, spec = (plan / name for name in (MEASURE, "wall-geometry.json", PLAN))
    build, candidate = body / "build.json", body / "body.blend"
    inputs = _hashes([*inputs, report, geometry, spec, build, candidate])
    measured, built = _read(report), _read(build)
    if (measured["schema"] != "agr-body-measurement/1" or measured["applied_sha256"] != inputs[receipt]
            or measured["plan_sha256"] != inputs[spec] or measured["geometry_sha256"] != inputs[geometry]
            or built.get("plan_sha256") != inputs[spec] or built.get("body_blend_sha256") != inputs[candidate]
            or built.get("openings") != measured["matched"]):
        raise ValueError("Stale or unrelated body build/measurement")
    out = _out(out, inputs)
    xyz = out / "body-geometry.json"
    _blender(NATIVE, ["body", candidate, xyz], blender)
    png = out / "sheet.png"
    camera = _draw_sheet(_read(geometry)["BODY"], _read(xyz), measured, png, zone_window=zone_window)
    _unchanged(inputs)
    result = dict(schema="agr-body-review/1", stage="body", requested_stage="body", status="awaiting_decision",
                  reply_options=["принимаю", "правки: 1 — …", "отклоняю"], png=str(png), sha256=_sha(png),
                  receipt=str(out / "receipt.json"), inputs_sha256={str(p.resolve()): h for p, h in inputs.items()},
                  matched=measured["matched"], window_count=measured["window_count"], camera=camera,
                  contour_deviation_mm=measured["contour_deviation_mm"],
                  judge=["Контур, уступы и положение проёмов; расхождение контура в мм"], questions=[])
    _write(out / "receipt.json", result)
    return result


BG = (250, 249, 246)
INK = (30, 45, 55)
BODY = (50, 111, 159)
SOURCE = (147, 149, 149)


def _viewport(lo, hi, dims):
    import numpy as np

    scale = min((np.asarray(dims) - 20) / (hi - lo))
    def pixels(points):
        return (np.asarray(points) - (lo + hi) / 2) * [scale, -scale] + np.asarray(dims) / 2
    return pixels


def _panel(triangles, origin, along, inward, lo, hi, dims, color):
    import numpy as np
    from PIL import Image, ImageDraw

    flat = triangles[:, :, :2] - origin
    uv = np.stack([flat @ along, triangles[:, :, 2]], axis=2)
    depth = flat @ inward
    visible = ((uv.max(axis=1) >= lo) & (uv.min(axis=1) <= hi)).all(axis=1)
    # Limited local elevation. Exclude the far wall on the opposite side of the building.
    visible &= (depth.max(axis=1) >= -1.0) & (depth.min(axis=1) <= 1.25)
    idx = np.flatnonzero(visible)
    canvas = Image.new("RGB", dims, BG)
    draw = ImageDraw.Draw(canvas)
    pts = _viewport(lo, hi, dims)(uv[idx])
    for i in np.argsort(-depth[idx].mean(axis=1), kind="stable"):
        draw.polygon([tuple(v) for v in pts[i]], fill=color)
    return canvas


def _draw_sheet(wall_geometry, body_geometry, measured, png, *, zone_window=None):
    import numpy as np
    from PIL import Image, ImageDraw

    from dt_ai.intake.scene_prepare import _font
    from tools.methods.body.body_plan_measure import section_segments

    walls = np.concatenate([np.asarray(x, dtype=float) for x in wall_geometry.values()])
    body = np.asarray(body_geometry, dtype=float)
    ring = np.asarray(measured["contour_xy_m"], dtype=float)
    openings = measured["openings"]
    if not openings:
        raise ValueError("Review needs a measured opening")
    row = next((r for r in openings if r["window"] == zone_window), None) if zone_window else openings[0]
    if row is None:
        raise ValueError(f"Zone A window is not matched: {zone_window}")
    side = row["side"]
    edges = np.roll(ring, -1, axis=0) - ring
    lengths = np.linalg.norm(edges, axis=1)
    along = edges[side] / lengths[side]
    inward = np.array([-along[1], along[0]])
    station = (row["s0"] + row["s1"]) / 2 - lengths[:side].sum()
    origin = ring[side] + station * along
    z0, z1 = measured["floor_m"]
    width = max(row["width_m"] + 2.0, 5.0)
    lo = np.array([-width / 2, z0 - .15])
    hi = np.array([width / 2, z1 + .15])
    dims = (620, 345)
    notes = []
    if "section_reconstruction" in measured:
        checks = measured["section_checks"]
        levels = "; ".join(str(c["height_m"]).replace(".", ",") for c in checks)
        notes = wrap(f"Отметки проверенных сечений (м): {levels}", width=100)
        fills = sum(row["status"] == "unscheduled" for c in checks for row in c["contour_fills"])
        spans = sum(row["status"] == "unscheduled" for c in checks for row in c["unsupported_contour_spans"])
        notes.append(f"Вне ведомости: заполнения — {fills}, участки без опоры — {spans} (по сечениям; см. отчёт).")
    header_extra = 23 * len(notes)
    sheet = Image.new("RGB", (1280, 855 + header_extra), (255, 255, 255))
    text = ImageDraw.Draw(sheet)
    text.text((15, 10), "Тело этажа · проверка, не приёмка", fill=INK, font=_font(28, True))
    text.text((15, 48), f"Проёмы: {measured['matched']}/{measured['window_count']} | "
              f"Макс. расхождение контура на проверенных сечениях: {measured['contour_deviation_mm']:.2f} мм",
              fill=INK, font=_font(20))
    for i, note in enumerate(notes):
        text.text((15, 81 + i * 23), note, fill=INK, font=_font(17))
    text.text((15, 81 + header_extra), "Обзор в плане: новое тело — синее, контур исходных стен — серый, зона A — метка",
              fill=INK, font=_font(19))
    h = measured["section_checks"][0]["height_m"]
    source_lines, body_lines = section_segments(walls, h), section_segments(body, h)
    if not source_lines or not body_lines:
        raise ValueError("No section readback for the sheet")
    overview = Image.new("RGB", (1250, 292), BG)
    d = ImageDraw.Draw(overview)
    view = _viewport(ring.min(axis=0), ring.max(axis=0), overview.size)
    for segments, color, weight in ((source_lines, SOURCE, 5), (body_lines, BODY, 2)):
        for segment in segments:
            d.line([tuple(p) for p in view(segment)], fill=color, width=weight)
    x, y = view(origin)
    d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=(218, 77, 46))
    d.text((x + 9, y - 10), "A", fill=INK, font=_font(18, True))
    sheet.paste(overview, (15, 110 + header_extra))
    for x, title, tris, color in ((15, "Зона A · исходные стены", walls, SOURCE),
                                    (645, "Зона A · новое тело", body, BODY)):
        text.text((x, 414 + header_extra), title, fill=INK, font=_font(21, True))
        sheet.paste(_panel(tris, origin, along, inward, lo, hi, dims, color), (x, 446 + header_extra))
    text.text((15, 805 + header_extra), "Что оценить: контур, уступы, число и положение проёмов. Обе панели — один ракурс и масштаб.",
              fill=INK, font=_font(19))
    text.text((15, 831 + header_extra), "Ответ: принимаю / правки: 1 — … / отклоняю", fill=INK, font=_font(17))
    with png.open("xb") as stream:
        sheet.save(stream, format="PNG")
    return {"projection": "orthographic", "origin_xy_m": origin.tolist(), "tangent_xy": along.tolist(),
            "inward_xy": inward.tolist(), "view_m": [lo.tolist(), hi.tolist()], "zone_window": row["window"]}


def main(command, argv):
    # The installed AGR launcher starts from Scripts/ on Windows, not the repository.
    # Use the same checkout as the anchored Blender scripts, independent of caller cwd.
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(prog=f"agr {command}")
    if command == "scene apply-decision":
        parser.add_argument("job", type=Path)
        parser.add_argument("--split", required=True, type=Path)
        parser.add_argument("--decision", required=True, type=Path)
        parser.add_argument("--out", type=Path, help="new directory (default: JOB/applied-scene)")
        fn = apply
    else:
        parser.add_argument("split", type=Path)
        parser.add_argument("--out", required=True, type=Path)
        if command == "body-plan":
            parser.add_argument("--floor", required=True)
            parser.add_argument("--contour-schedule", type=Path, help="exact project-confirmed ContourSchedule.json")
            fn = body_plan
        else:
            parser.add_argument("plan", type=Path)
            parser.add_argument("body", type=Path)
            parser.add_argument("--zone-window", help="exact matched source window name anchoring zone A")
            fn = body_sheet
    parser.add_argument("--blender")
    args = vars(parser.parse_args(argv))
    if args["out"] is None:
        args["out"] = args["job"] / "applied-scene"
    try:
        result = fn(**{k: v.resolve() if isinstance(v, Path) else v for k, v in args.items()})
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return 0
