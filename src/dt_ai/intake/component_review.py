"""Pilot API for an operator adapter. No agent-facing approval or default production route.

The host owns lookup(job, stage, sha256). It must fetch the current authenticated
operator reply, including supersession/revocation, independently of the proposal.
Local answers, editable JSON files and the component library are not trust sources.
"""
from __future__ import annotations

import hashlib
import io
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from dt_ai.core.publication import rename_new
from dt_ai.geometry import components
from dt_ai.intake.body_chain import NATIVE, _hashes, _read, _sha, _unchanged, _write
from dt_ai.intake.scene_prepare import ROOT, _font, _prepare_blender
from dt_ai.parts import gate1

LABELS = {"window": "Окно", "cornice": "Карниз", "decor": "Накладка",
          "basket": "Корзина", "balcony_slab": "Балконная плита"}


def sheet(plan):
    """Draw the actual representative geometry in local coordinates with its placement count."""
    counts = Counter(t["type_id"] for t in plan["targets"])
    image = Image.new("RGB", (1340, 138 + 312 * ((len(counts) + 2) // 3)), "#eef1f1")
    draw = ImageDraw.Draw(image)
    ink = "#1c3742"
    draw.text((30, 24), "AGR    /    ВПМ      •      Образцы фасада", fill=ink, font=_font(34, True))
    draw.text((32, 78), f"Типов {len(counts)}    ·    Позиций {sum(counts.values())}    ·    Размеры Ш × В в мм"
              "    ·    Масштаб по ячейке", fill="#486570", font=_font(22))
    for i, (token, sample) in enumerate(plan["samples"].items()):
        r = sample["recipe"]
        x, y = 28 + i % 3 * 432, 124 + i // 3 * 312
        draw.rounded_rectangle((x, y, x+416, y+296), 14, fill="white")
        draw.text((x+18, y+15), f"{i+1:02}   {LABELS[r['kind']]}", font=_font(21, True), fill=ink)
        draw.text((x+395, y+16), f"× {counts[token]}", font=_font(21, True), fill="#087769", anchor="ra")
        faces = []
        for part in sample["parts"]:
            for ids, mid in zip(part["faces"], part["mat_ids"], strict=True):
                pts = [part["verts"][j] for j in ids]
                xy = [(a + .43*b, c + .26*b) for a, b, c in pts]
                shade = ("#77aabf" if mid == 10 and r["kind"] == "window" else
                         "#425661" if r["kind"] == "window" else "#ad673d")
                faces.append((sum(p[1] for p in pts)/len(pts), xy, shade))
        xs, ys = zip(*(p for _, poly, _ in faces for p in poly))
        scale = min(365 / (max(xs)-min(xs)), 167 / (max(ys)-min(ys)))
        for _, poly, color in sorted(faces, key=lambda f: -f[0]):
            draw.polygon([(x+208+scale*(a-(min(xs)+max(xs))/2), y+140-scale*(b-(min(ys)+max(ys))/2))
                          for a, b in poly], fill=color, outline=ink)
        size = f"{r['width_m']*1000:g} × {r['height_m']*1000:g}"
        detail = (f"деление {r['columns']} × {r['rows']}" if r["kind"] == "window"
                  else f"вылет {r['depth_m']*1000:g} мм")
        draw.text((x+18, y+235), f"{size}   /   {detail}", fill=ink, font=_font(18))
        draw.text((x+18, y+262), token[:16], fill="#52727a", font=_font(15))
    result = io.BytesIO()
    image.save(result, format="PNG")
    return result.getvalue()


def _authorize(lookup, job, stage, version, required):
    decision = lookup(job, stage, version)
    if (not isinstance(decision, dict) or decision.get("job") != job or decision.get("stage") != stage
            or decision.get("version_sha256") != version or decision.get("status") != "project"
            or decision.get("choices") != dict.fromkeys(required, "accept")
            or not all(isinstance(decision.get(k), str) and decision[k].strip()
                       for k in ("actor", "reply_ref"))):
        raise ValueError(f"{stage}: current project approval required for every item")
    return components.digest(decision)


def _snapshot(review, spec, previous, out):
    """Resolve the same body-sheet chain used by body_chain.body_sheet, then pin its inputs."""
    job_id = os.environ.get(gate1.JOB_ENV)
    gate1.require_write(job_id, review, spec, outputs=(out,), allow_replay=False)
    job = gate1.ROOT / "jobs" / job_id
    receipt = review / "receipt.json"
    start = _sha(receipt)
    review_doc = _read(receipt)
    pins = review_doc["inputs_sha256"]
    sources = {Path(k).name: Path(k) for k in pins}
    if (review_doc["schema"] != "agr-body-review/1" or review_doc["stage"] != "body"
            or review_doc["status"] != "awaiting_decision" or len(pins) != len(sources)
            or set(sources) != {"measurements.json", "wall-geometry.json", "BodyPlan.json", "build.json",
                                "body.blend", "applied.json", "scene_layers.blend", "split_CORRECTED.fbx"}
            or Path(review_doc["png"]) != review / "sheet.png"
            or any(not p.is_absolute() for p in sources.values())):
        raise ValueError("incomplete body review")
    standard = ROOT / "library/windows/standard.json"
    paths = [receipt, review / "sheet.png", spec, standard, *sources.values(), job / gate1.CONFIRMATION]
    if previous is not None:
        paths.append(previous)
    gate1.require_write(job_id, *paths, outputs=(out,), allow_replay=False)
    hashes = _hashes(paths)
    if (hashes[receipt] != start or hashes[review / "sheet.png"] != review_doc["sha256"]
            or any(hashes[p] != pins[str(p)] for p in sources.values())):
        raise ValueError("stale body review")
    applied = _read(sources["applied.json"])
    check = gate1.read_confirmation(job, source_sha256=applied["source_sha256"])
    if (check["coverage"] != "pass" or check["scenario"] != "oks-vpm" or check["stage"] != "body"
            or applied["decision_sha256"] != hashes[job / gate1.CONFIRMATION]
            or applied["parts_list_sha256"] != check["parts_list_sha256"]
            or applied["sheet_sha256"] != check["sheet_sha256"]):
        raise ValueError("different Gate 1 scope")
    measured = _read(sources["measurements.json"])
    built = _read(sources["build.json"])
    if (measured["applied_sha256"] != hashes[sources["applied.json"]]
            or measured["geometry_sha256"] != hashes[sources["wall-geometry.json"]]
            or measured["plan_sha256"] != hashes[sources["BodyPlan.json"]]
            or built["plan_sha256"] != measured["plan_sha256"]
            or built["body_blend_sha256"] != hashes[sources["body.blend"]]
            or built["openings"] != measured["matched"] or review_doc["matched"] != measured["matched"]):
        raise ValueError("inconsistent body chain")
    return job_id, hashes, measured, standard


def run(review, spec, out, *, lookup, previous=None, proposal=None, blender=None, side=None):
    """With no proposal, emit only the first pieces. Otherwise recheck and expand to a new copy.

    For automatic survey, pass the BLEND/FBX as spec. Specify side on multi-sided bands.
    All paths are Path objects. The library is optional and contains no decisions.
    The caller supplies the trusted operator adapter, never a client-supplied answer.
    """
    review, spec, out = map(Path, (review, spec, out))
    if out.exists() or out.is_symlink() or out.resolve() != out.absolute():
        raise ValueError("use a new unaliased output")
    job, hashes, measured, standard = _snapshot(review, spec, previous, out)
    body_key = hashes[review / "receipt.json"]
    body_reply = _authorize(lookup, job, "body", body_key, ["body"])
    library = _read(previous) if previous is not None else None
    window_standard = _read(standard)
    survey = None
    if spec.suffix.lower() in (".blend", ".fbx"):
        from dt_ai.intake.component_recognition import native

        survey = native(spec, measured, window_standard, library, side, blender)
        if survey["deviations"]:
            raise ValueError("resolve non-parametric source deviations before rebuilding")
        if survey["missing_materials"]:
            raise ValueError("verify source material assignments before review")
        config = survey["spec"]
    else:
        if side is not None:
            raise ValueError("manual spec already selects its side")
        config = _read(spec)
    plan = components.classify(measured, config, window_standard, library)
    image = sheet(plan)
    representatives = components._place(plan, representatives=True)
    request = dict(schema="agr-component-review/1", job=job, scenario="oks-vpm", stage="components",
                   body_sha256=body_key, body_reply_sha256=body_reply, spec_sha256=hashes[spec],
                   library_sha256=hashes.get(previous), standard_sha256=hashes[standard],
                   sheet_sha256=hashlib.sha256(image).hexdigest(), plan=plan,
                   representatives_sha256=components.digest(representatives), status="awaiting_decision")
    if survey is not None:
        request["recognition"] = survey
    key = components.digest(request)
    reply = None
    if proposal is not None:
        data, png = proposal / "request.json", proposal / "samples.png"
        first = proposal / "representatives.json"
        gate1.require_write(job, data, png, first, outputs=(out,), allow_replay=False)
        frozen = _hashes([data, png, first])
        if (components.digest(_read(data)) != key or frozen[png] != request["sheet_sha256"]
                or components.digest(_read(first)) != request["representatives_sha256"]):
            raise ValueError("stale component proposal")
        reply = _authorize(lookup, job, "components", key, plan["samples"])
    with TemporaryDirectory(dir=out.parent) as temp:
        stage = Path(temp) / "stage"
        stage.mkdir()
        if proposal is None:
            _write(stage / "request.json", request)
            (stage / "samples.png").write_bytes(image)
            _write(stage / "representatives.json", representatives)
        else:
            _write(stage / "placements.json", dict(schema="agr-component-copy/1", job=job,
                   status="review_copy", units="m", version_sha256=key, reply_sha256=reply,
                   targets=plan["targets"], meshes=components._place(plan, representatives=False)))
            body = next(p for p in hashes if p.name == "body.blend" and p != spec)
            scene = stage / "components.blend"
            readback = stage / "readback.json"
            _prepare_blender(NATIVE, ["components", body, stage / "placements.json", scene, readback],
                             blender, readback, 180, outputs=(scene,))
            entries = {**components._inventory(library), **plan["samples"]}
            _write(stage / "library.json", dict(schema="agr-component-library/1", entries=entries))
        if _authorize(lookup, job, "body", body_key, ["body"]) != body_reply:
            raise ValueError("body approval changed")
        if proposal is not None:
            if _authorize(lookup, job, "components", key, plan["samples"]) != reply:
                raise ValueError("component approval changed")
            _unchanged(frozen)
        _unchanged(hashes)
        if _snapshot(review, spec, previous, out)[:2] != (job, hashes):
            raise ValueError("project changed")
        rename_new(stage, out)
    return dict(version_sha256=key, types=len(plan["samples"]), occurrences=len(plan["targets"]),
                reused=len(plan["reused"]), status="review_copy" if reply else "awaiting_decision")
