"""Pattern: new-case. Calculations for manual steps, never an approval or a writer."""
from __future__ import annotations

from collections import defaultdict
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageChops
import shapely as sh

from dt_ai.core.heights import export_z_check
from dt_ai.core.io import digest, read_json
from dt_ai.geometry import ground_cake, ground_quads, ground_repair
from dt_ai.geometry.facade import number
from dt_ai.geometry.twin_review import label
from dt_ai.ops.texel_density_readout import density_bands


def count(n, minimum=1):
    if type(n) is not int or not minimum <= n <= 2**53:
        raise ValueError("expected an integer count in range")
    return n


def positive(n):
    if number(n) <= 0:
        raise ValueError("expected a positive measurement")
    return n


def quads(files, mesh, cell_m):
    data = read_json(files.pin(mesh).read_bytes())
    v, f, uv = ground_repair._arrays(data, 1)
    slots = [data["slots"][i] for i in data["mat"]]
    seed = ground_cake.Mesh(v, f, slots, np.asarray(data["level"]), uv, positive(cell_m))
    result = ground_quads.pair_triangles(seed, improve_matching=True)
    pairs = [list(map(int, ids)) for ids in result.source_faces if len(ids) == 2]
    return dict(seed_triangles=len(f), pairs=pairs, unpaired=len(f) - 2 * len(pairs),
                export_triangles=len(f), requires="Alternate diagonal and export checks")


def optimise(files, current, limit, options):
    def total(row):
        if row.keys() != {"ground", "flora", "maf"}:
            raise ValueError("expected Ground, Flora and MAF counts")
        return sum(count(n, 0) for n in row.values())

    baseline = total(current)
    if not 2 <= len(options) <= 3 or not baseline:
        raise ValueError("supply current counts and two or three options")
    table = []
    for name, row in options.items():
        triangles = total(row)
        table.append(dict(option=label(name), counts=row, triangles=triangles, saved=baseline - triangles,
                          over_by=max(0, triangles - count(limit))))
    return dict(current=baseline, limit=limit, options=table, decision="Artem (D167)")


def zero(files, plan, points, fbx_zero_m, tolerance_mm):
    data = read_json(files.pin(plan).read_bytes())
    if data["datum"] != "project-zero" or data["units"] != "m":
        raise ValueError("expected a project zero in metres, not a terrain mark")
    boundary = sh.Polygon([(number(x), number(y)) for x, y in data["boundary_xy"]])
    if not boundary.is_valid or boundary.area <= 0:
        raise ValueError("invalid site boundary")
    observed, relief = [], {}
    for x, y, z, absolute in points:
        xy = number(x), number(y)
        if not boundary.covers(sh.Point(xy)) or xy in relief:
            raise ValueError("outside or duplicate site control")
        observed.append((*xy, number(z), 0))
        relief[xy] = number(absolute)
    check = export_z_check(data["absolute_m"], fbx_zero_m, observed,
                           lambda pts: [relief[p] for p in pts], tol_m=number(tolerance_mm) / 1000)
    return dict(citation=label(data["citation"]), site_m2=boundary.area, controls=check,
                requires="Confirm the drawing, boundary and zero before checking the full export")


def segments(files, radius_mm, deviation_mm, current, triangles_per_segment, copies):
    r, d = positive(radius_mm), positive(deviation_mm)
    # Sagitta = 2r sin²(pi / 2n). Stable even for small tolerances.
    angle = math.asin(math.sqrt(min(1, d / (2 * r))))
    minimum = count(max(3, math.ceil(math.pi / (2 * angle))))
    candidate = max(count(current, 3), minimum)
    return dict(proposed=candidate, sagitta_mm=2 * r * math.sin(math.pi / (2 * candidate))**2,
                delta_triangles=(candidate - current) * count(triangles_per_segment) * count(copies),
                requires="Confirm round detail, UV seams, interfaces and silhouette on a copy")


def _image(files, ref):
    path = files.pin(ref, (".png",))
    with path.open("rb") as stream:
        header = stream.read(26)
    if (len(header) != 26 or header[12:16] != b"IHDR" or header[24] != 8 or header[25] not in (2, 6)
            or max(int.from_bytes(header[i:i+4], "big") for i in (16, 20)) > 8192):
        raise ValueError("expected RGB8 or RGBA8 PNG up to 8192 px")
    with Image.open(path) as img:
        if img.format != "PNG" or getattr(img, "n_frames", 1) != 1 or img.mode not in {"RGB", "RGBA"}:
            raise ValueError("expected a single RGB/RGBA PNG")
        if "transparency" in img.info or max(img.size) > 8192:
            raise ValueError("provide explicit alpha or an ordinary RGB map up to 8192 px")
        return img.copy()


def texture_class(files, diffuse):
    img = _image(files, diffuse)
    extrema = img.getextrema()
    solid = img.mode == "RGB" and all(a == b for a, b in extrema)
    return dict(size=img.size, channels=img.mode, extrema=extrema,
                proposal="solid-256-if-eligible" if solid else "retain-full-size",
                preserve_alpha=img.mode == "RGBA")


def stubs(files, record, tile):
    from adapters.max.agr_tools import tex_core, vpmmaps_core

    values = read_json(files.pin(record).read_bytes())
    if values["tile"] != label(tile) or values["flat_normal"] is not True:
        raise ValueError("expected a matching tile and explicit flat normal")
    if any(type(values[k]) is not int for k in ("emissive", "roughness", "metallic")):
        raise ValueError("explicit integer ERM levels required")
    palette = {"normal": vpmmaps_core.FLAT_NORMAL, "erm": vpmmaps_core.erm_colour(values)}
    return dict(tile=tile, citation=label(values["citation"]), rgb=palette,
                png256={k: digest(tex_core.solid_png(256, c)) for k, c in palette.items()})


def atlas(files, regions, padding_px):
    from tools.materials.atlas_maf import pack_uniform_tiles

    band = density_bands()["VPM"]
    bins = {method: defaultdict(list) for method in ("shared", "grouped", "per_maf")}
    spans, risks = {}, {}
    for item in regions:
        key = label(item["id"])
        if key in spans or any(type(item[k]) is not bool for k in ("repeat", "seam")):
            raise ValueError("duplicate region or invalid seam/repeat flags")
        spans[key] = positive(item["width_m"]), positive(item["height_m"])
        risks[key] = [k for k in ("repeat", "seam") if item[k]]
        rect = dict(key=key, width=count(item["width_px"]), height=count(item["height_px"]))
        for mode, bucket in zip(bins, ("all", label(item["group"]), label(item["maf"])), strict=True):
            bins[mode][bucket].append(rect)
    if not spans:
        raise ValueError("expected measured regions")
    options = {}
    for mode, groups in bins.items():
        tiles = []
        for key, items in sorted(groups.items()):
            packed = pack_uniform_tiles(items, 4096, padding_px=count(padding_px, 0))
            for slot in packed["slots"]:
                w, h = spans[slot["key"]]
                densities = [slot["content_w"] / w, slot["content_h"] / h]
                slot.update(px_m=densities, in_band=all(band["min"] <= x <= band["max"] for x in densities))
            tiles.append(dict(group=key, **packed))
        options[mode] = dict(tiles=tiles, count=len(tiles),
                             in_band=all(s["in_band"] for tile in tiles for s in tile["slots"]))
    return dict(options=options, risks=risks, band=band, requires="Check UV derivatives and site tile allocation")


def maf_sheet(files, before, after, views, min_px_m, max_px_m, checker):
    band = density_bands()["VPM"]
    lo, hi = positive(min_px_m), positive(max_px_m)
    if lo > hi or not views:
        raise ValueError("expected ordered physical density and matched views")
    rows = {}
    for name, pair in views.items():
        left, right = [_image(files, pin).convert("RGBA") for pin in pair]
        if left.size != right.size:
            raise ValueError("view sizes disagree")
        diff = np.asarray(ImageChops.difference(left, right))
        rows[label(name)] = dict(size=left.size, changed_pixels=int(np.any(diff, axis=2).sum()))
    return dict(delta_triangles=count(after) - count(before), views=rows, px_m=[lo, hi],
                in_band=band["min"] <= lo <= hi <= band["max"], checker=_checker(files, checker, "hp"),
                requires="Confirm camera alignment, source revision and physical measurements")


def _checker(files, pin, side):
    from tools.qa.sintez_checker import summarise

    if side not in ("lp", "hp"):
        raise ValueError("expected hp or lp")
    path = files.pin(pin)
    return summarise(read_json(path.read_bytes()), {side: path})


def recipe(files, checker, side, req, message):
    report = _checker(files, checker, side)
    rule, = [row for row in report["rules"] if row["req"] == req and row["status"] in ("review", "fail")]
    raw = read_json(files.pin(checker).read_bytes())
    text = label(message).strip().casefold()
    def matches(row):
        if (str(row.get("req_num", "")).strip() != req or row.get("auto") is not True
                or row.get("state") not in ("verified", "failed")):
            return False
        return any(row[k + "_count"] > 0 and isinstance(row.get(k), str)
                   and text in {line.strip().casefold() for line in row[k].splitlines()}
                   for k in ("errors", "recommendations"))
    if not any(matches(row) for row in raw[side]):
        raise ValueError("message must match an active checker finding")
    action = "Escalate the finding to its owner"
    if req == "2.1.1" and ("размер" in text or "size" in text):
        action = "Check profile size limit and compare all member bytes after lossless recompression"
    elif req == "2.1.1" and ("укэп" in text or "signature" in text):
        action = "Signature is the applicant's responsibility (D163). Verify size separately"
    elif side == "lp" and req == "2.1.2" and "fbx" in text:
        action = "Verify same-site, same-revision Ground and OKS members before package-npm"
    elif side == "hp" and req == "2.2.1" and "geojson" in text:
        action = "Verify the placement source and repair GeoJSON syntax on a copy. Preserve FBX and maps"
    elif side == "hp" and req == "2.2.6" and "fno_name" in text:
        action = "Check FNO_name against the project record on a copy"
    return dict(rule=rule, operator_message=message, suggestion=action, requires="Revalidate and rerun checker")


def sintez_sheet(files, before, after, side, before_readback, after_readback):
    from twinqa.sintez_uv import indexed_uv_drift

    old, new = [{r["req"]: r["status"] for r in _checker(files, pin, side)["rules"]} for pin in (before, after)]
    transitions = {k: [old.get(k, "absent"), new.get(k, "absent")] for k in sorted(old.keys() | new.keys())}
    captures = [read_json(files.pin(pin).read_bytes()) for pin in (before_readback, after_readback)]
    if any(c["readback_ok"] is not True or c.get("error") for c in captures):
        raise ValueError("incomplete drift evidence")
    drift = indexed_uv_drift(*(c["meshes"] for c in captures))
    return dict(transitions=transitions, drift=drift, unchanged=drift["max_uv"] == drift["max_world_m"] == 0,
                requires="Verify archive membership, texture bytes, bindings and approval separately")


STUDIES = {
    "ground-npm": {"quads": quads, "optimise": optimise},
    "ground-vpm": {"quads": quads, "zero": zero},
    "maf-npm-to-vpm": {"maf-segments": segments, "maf-texture-class": texture_class,
                       "maf-atlas-strategy": atlas, "maf-stubs": stubs, "maf-sheet": maf_sheet},
    "sintez-fix": {"sintez-recipe": recipe, "sintez-sheet": sintez_sheet},
}


def study(request, files):
    root = str(Path(__file__).resolve().parents[3])
    if root not in sys.path:
        sys.path.insert(0, root)
    if request.keys() != {"scenario", "stage", "data"}:
        raise ValueError("expected scenario, stage and data")
    scenario, stage = request["scenario"], request["stage"]
    evidence = STUDIES[scenario][stage](files, **request["data"])
    return dict(status="study", scenario=scenario, stage=stage, evidence=evidence)
