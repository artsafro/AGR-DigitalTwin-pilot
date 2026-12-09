"""Flora checks on a Ground FBX readback (tools/blender/fbx_readback.py), merged by twinqa.scene.

Pattern: none — delivery validator findings for Flora (REVIEW_CHECKLIST Q1: new-case).

- V015 "Flora dimensions" (both profiles): per placed plant with an expected height / crown diameter
  from the planting schedule, fail when the readback bounding box differs by more than 20 % [D099];
  the bbox height includes the 10 cm the plant sinks into the Ground [D100], so 0.10 m is subtracted.
  Crown diameter = the larger horizontal bbox side (world axes; a non-round crown rotated about Z
  reads larger than its true diameter, up to x1.41 for a square).
- V005 "Flora maps" (NPM): every Flora material carries the diffuse map and a separate opacity map,
  no other map (reg p.10 §5.13). Missing separate opacity, aliased diffuse/opacity and alpha in
  the bound diffuse PNG fail [D020, D406]. Absence of measurements is not a pass.
- V005 "Flora diffuse alpha" (VPM): check the archive diffuse for each measured Flora face's
  material and UDIM; missing alpha fails [D406]. This is not silhouette or cutoff validation.
  Generic merged Ground without per-face Flora identification has unmeasured role coverage.
- V003 "Flora triangle share" (NPM): Flora triangles vs the project share, default 70 000, and the
  Ground total vs the regulation 180 000 (reg p.7 §3.6, split [D097]). The share is a planning
  target: above it -> review, never fail; the Ground total keeps its own V003 "triangle count" fail.

Flora meshes and materials are recognised by the `Flora` name token (`SM_{Address}_Flora`,
`M_{Address}_Flora_1`, reg p.12-13), Blender duplicate suffixes `.001` tolerated: an exact schedule
name always wins; a sole `.001` alias is used only when the exact mesh is absent (several -> review).
V005 also fails every Flora mesh with no material or an empty slot, independent of its neighbours.
"""
import re
from collections import defaultdict
from typing import TypeGuard

from twinqa.png import DEPTHS, VPM_NAME
from twinqa.report import Finding
from twinqa.uv import confined_udim

DIM_TOL, SINK_M, FLORA_SHARE, EPS = 0.20, 0.10, 70_000, 1e-9
FLORA_TOKEN = re.compile(r"(?:^|_)Flora(?:_|$)")
PACKED_SHA256 = re.compile(r"[0-9a-f]{64}")
DIFFUSE, OPACITY = "Base Color", "Alpha"


def _base(name: str) -> str:
    return re.sub(r"\.\d{3}$", "", name or "")


def is_flora(name: str | None) -> bool:
    return bool(name) and bool(FLORA_TOKEN.search(_base(name)))


def _f(status, name, observed, expected, pages, evidence, conflicts=()):
    return Finding(name, status, observed, expected, list(pages), evidence, list(conflicts))


def deviation(measured: float, expected: float) -> float:
    return abs(measured / expected - 1)


def plant_size(bounds) -> tuple[float, float]:
    """(height above the Ground, crown diameter) from world bounds; height minus the 10 cm sinking."""
    lo, hi = bounds
    return (hi[2] - lo[2]) - SINK_M, max(hi[0] - lo[0], hi[1] - lo[1])


def dimension_findings(meshes: list[dict], schedule: dict | None, src: str) -> list[Finding]:
    """Check {mesh name: {"height_m": h, "crown_m": d}}; disclose uncovered Flora when supplied."""
    if schedule is None:
        if any(is_flora(m["name"]) for m in meshes):
            return [_f("not_run", "Flora dimensions", f"{src}: no planting schedule supplied",
                       "height and crown within 20 % of the schedule [D099]", [4, 24], src)]
        return []
    if not schedule:
        flora_names = sorted(m["name"] for m in meshes if is_flora(m["name"]))
        if not flora_names:
            return []
        return [_f("not_run", "Flora dimensions",
                   f"{src}: dimension check did not run: supplied Flora schedule has no rows for "
                   f"{', '.join(flora_names)}",
                   "height and crown within 20 % of the schedule [D099]", [4, 24], src)]
    exact, aliases = {}, {}
    for i, m in enumerate(meshes):
        mesh_name = m["name"]
        exact.setdefault(mesh_name, i)
        base = _base(mesh_name)
        if base != mesh_name:
            aliases.setdefault(base, []).append(i)
    matched = set()
    out = []
    for plant, want in sorted(schedule.items()):
        name = f"Flora dimensions: {plant}"
        # A uniquely matched mesh is covered even if its schedule or bounds yield review.
        candidates = [exact[plant]] if plant in exact else aliases.get(plant, [])
        if len(candidates) == 1:
            matched.add(candidates[0])
        expected_h, expected_d = want.get("height_m"), want.get("crown_m")
        if not all(isinstance(v, (int, float)) and v > 0 for v in (expected_h, expected_d)):
            out.append(_f("review", name, f"{src}: schedule entry {want}", "height_m > 0 and crown_m > 0",
                          [4, 24], src))
            continue
        if len(candidates) > 1:
            out.append(_f("review", name, f"{src}: no mesh named {plant}; ambiguous aliases "
                          f"{sorted(meshes[i]['name'] for i in candidates)}", "one mesh per placed plant in the checked FBX",
                          [4, 24], src))
            continue
        mesh = meshes[candidates[0]] if candidates else None
        if mesh is None or not mesh.get("bounds_m"):
            out.append(_f("review", name, f"{src}: no mesh named {plant} with bounds",
                          "one mesh per placed plant in the checked FBX", [4, 24], src))
            continue
        h, d = plant_size(mesh["bounds_m"])
        dh, dd = deviation(h, expected_h), deviation(d, expected_d)
        bad = dh > DIM_TOL + EPS or dd > DIM_TOL + EPS
        out.append(_f("fail" if bad else "pass", name,
                      f"{src}: height {h:.3f} m ({(h / expected_h - 1) * 100:+.1f} %), "
                      f"crown {d:.3f} m ({(d / expected_d - 1) * 100:+.1f} %); "
                      f"bbox height minus {SINK_M} m sinking",
                      f"height {expected_h} m, crown {expected_d} m, each within 20 % [D099, D100]", [4, 24], src))
    uncovered = sorted(m["name"] for i, m in enumerate(meshes) if i not in matched and is_flora(m["name"]))
    for name in uncovered:
        out.append(_f("not_run", f"Flora dimensions: {name}",
                      f"{src}: no planting schedule entry matched {name}",
                      "a schedule entry with height and crown for each placed Flora mesh [D099]", [4, 24], src))
    return out


def map_findings(rb: dict, flora_meshes: list[dict], src: str) -> list[Finding]:
    """NPM: each Flora material = diffuse (Base Color) + separate opacity (Alpha), nothing else."""
    names = {n for m in flora_meshes for n in (m.get("materials") or []) if n}
    expected = "RGB diffuse without alpha + distinct opacity only (reg p.9 §5.5, p.10 §5.13 [D020, D406])"
    if rb.get("materials") is None:
        if not flora_meshes:
            return []
        return [_f("not_run", "Flora maps", f"{src}: readback has no material map facts",
                   expected, [9, 10], src)]
    materials = _by_name(rb["materials"])
    names.update(n for n in materials if is_flora(n))
    # Blender can import one FBX texture as different datablocks for Base Color and Alpha.
    # Only measured packed payloads prove equality across names; keep name identity for older readbacks.
    images = _by_name(rb.get("images"))
    packed_hashes = {name: digest for name, records in images.items() if len(records) == 1
                     and records[0].get("packed") is True
                     and isinstance(digest := records[0].get("packed_sha256"), str) and PACKED_SHA256.fullmatch(digest)}
    out = []
    # coverage per Flora mesh: a good neighbour must not hide a plant with no / empty material slots
    for m in sorted(flora_meshes, key=lambda m: m["name"]):
        if "materials" not in m:
            out.append(_f("review", f"Flora maps: {m['name']}", f"{src}: no material slot readback", expected, [9, 10], src))
            continue
        slots = m.get("materials") or []
        if not slots or not all(slots):
            out.append(_f("fail", f"Flora maps: {m['name']}",
                          f"{src}: {m['name']} has no material in {'all slots' if not any(slots) else 'some slots'} "
                          f"({slots})", "every Flora mesh slot carries a diffuse + opacity material "
                          "(reg p.10 §5.13)", [9, 10], src))
    for name in sorted(names):
        records = materials[name]
        maps = records[0].get("maps") if len(records) == 1 else None
        if not _map_facts_present(maps):
            out.append(_f("review", f"Flora maps: {name}", f"{src}: {name}: missing or ambiguous material map readback",
                          expected, [9, 10], src))
            continue
        diffuse = {m["image"] for m in maps if m["socket"] == DIFFUSE}
        opacity = {m["image"] for m in maps if m["socket"] == OPACITY}
        other = sorted({m["socket"] for m in maps if m["socket"] not in (DIFFUSE, OPACITY)})
        diffuse_hashes = {packed_hashes[name] for name in diffuse if name in packed_hashes}
        alpha_channel = (opacity & diffuse) | {name for name in opacity if packed_hashes.get(name) in diffuse_hashes}
        separate = opacity - alpha_channel
        fails, unknown, measured = [], [], []
        if not diffuse:
            fails.append("no diffuse map")
        if alpha_channel:
            fails.append("diffuse alpha channel wired to Alpha")
        if other:
            fails.append(f"other maps on {other}")
        if not separate:
            fails.append("no separate opacity map")
        for image in sorted(diffuse):
            digest = packed_hashes.get(image)
            png = images[image][0].get("packed_png") if digest else None
            if not _measured_png(png):
                unknown.append(f"{image}: no packed diffuse PNG channel measurement")
                continue
            measured.append({"image": image, "packed_sha256": digest,
                             **{field: png[field] for field in ("has_alpha", "color_type", "bit_depth")}})
            if png["has_alpha"]:
                fails.append(f"{image}: alpha present in packed diffuse PNG")
            elif png.get("color_type") != 2:
                fails.append(f"{image}: packed diffuse PNG is not RGB")
        if separate and not (diffuse | opacity) <= packed_hashes.keys():
            unknown.append("cannot verify distinct packed diffuse and opacity payloads")
        if len(diffuse) > 1 or len(separate) > 1:
            unknown.append("ambiguous diffuse or opacity binding")
        status = "fail" if fails else "review" if unknown else "pass"
        row = _f(status, f"Flora maps: {name}", f"{src}: {'; '.join(fails + unknown) or 'diffuse + opacity'}",
                 expected, [9, 10], src)
        row.data = {"diffuse": measured, "opacity": [{"image": img, "packed_sha256": packed_hashes.get(img)}
                                                     for img in sorted(opacity)]}
        out.append(row)
    return out


def _by_name(records):
    grouped = defaultdict(list)
    for record in records or []:
        grouped[record["name"]].append(record)
    return grouped


def _map_facts_present(maps: object) -> TypeGuard[list[dict[str, str]]]:
    return isinstance(maps, list) and all(isinstance(m, dict) and isinstance(m.get("image"), str)
                                          and m["image"] and isinstance(m.get("socket"), str)
                                          and m["socket"] for m in maps)


def _measured_png(png: object) -> TypeGuard[dict]:
    if not isinstance(png, dict) or type(png.get("has_alpha")) is not bool:
        return False
    color, depth = png.get("color_type"), png.get("bit_depth")
    return (type(color) is int and type(depth) is int and depth in DEPTHS.get(color, ())
            and (color not in (4, 6) or png["has_alpha"]))


def _flora_face_tiles(mesh):
    """Yield (material, tile) from faces; None means an operand could not be read."""
    geom = mesh.get("face_geometry") or {}
    polys, mats, uvs = (geom.get(k) for k in ("polygons", "polygon_material", "polygon_uv"))
    slots = mesh.get("materials") or []
    all_flora = is_flora(mesh["name"])
    if not polys or not mats or len(polys) != len(mats):
        yield from ((name, None) for name in slots or [None] if all_flora or is_flora(name))
        return
    for i, (poly, name) in enumerate(zip(polys, mats, strict=True)):
        if not (all_flora or is_flora(name)):
            continue
        tile = None
        if name and name in slots and mesh.get("uv_channels") == 1 and uvs and len(uvs) == len(polys):
            try:
                if len(uvs[i]) == len(poly):
                    tile = confined_udim(uvs[i])
            except (ValueError, TypeError):
                pass
        yield name, tile


def _vpm_slot(name, tile, stem, maps, images):
    """Paths are normally stripped in VPM. Bind by the exact material mask, or an explicit diffuse link."""
    canonical = re.fullmatch(re.escape(f"M_{stem}_") + r"([0-9]+)", name)
    slot = int(canonical[1]) if canonical else None
    bound = {m["image"] for m in maps if m["socket"] == DIFFUSE}
    if not bound:
        return slot, None
    if len(bound) != 1:
        raise ValueError("ambiguous FBX diffuse links")
    image, = bound
    records = images[image]
    if len(records) != 1 or records[0].get("packed") is not False:
        raise ValueError("no unique external FBX diffuse reference")
    path = records[0].get("filepath") or ""
    linked = path.replace("\\", "/").rsplit("/", 1)[-1].replace("<UDIM>", str(tile))
    match = VPM_NAME.fullmatch(linked)
    if not match or match["address"] != stem or match["map"] != "Diffuse" or int(match["udim"]) != tile:
        raise ValueError("FBX diffuse reference does not identify this Ground UDIM")
    linked_slot = int(match["slot"])
    if slot is not None and slot != linked_slot:
        raise ValueError("FBX diffuse reference conflicts with the material slot")
    return linked_slot, linked


def vpm_ground_diffuse_resolver(rb, src, archive_diffuse, *, require_map_facts=False):
    """Bind a Ground (material, UDIM) to the same archive evidence for V005 and V009."""
    stem = src.rsplit(".", 1)[0].removeprefix("SM_")
    materials, images = _by_name(rb.get("materials")), _by_name(rb.get("images"))

    def resolve(name, tile, evidence=None):
        if not name or tile is None:
            raise ValueError("material or single-tile face UV not measured")
        if archive_diffuse is None:
            raise ValueError("no diffuse inventory bound to this Ground FBX")
        records = materials.get(name, [])
        # Density can use the exact material mask when no map readback exists. When
        # provided, map facts must be unambiguous and any explicit link must agree.
        maps = records[0].get("maps") if len(records) == 1 else None
        if not records and not require_map_facts:
            maps = []
        if not _map_facts_present(maps):
            raise ValueError("missing or ambiguous material readback")
        slot, linked = _vpm_slot(name, tile, stem, maps, images)
        if slot is None:
            raise ValueError("no recognized Ground material slot or diffuse link")
        if evidence is not None:
            evidence["slot"] = slot
        key = (slot, tile)
        if key in archive_diffuse and archive_diffuse[key] is None:
            raise ValueError("ambiguous archive Diffuse members")
        png = archive_diffuse.get(key)
        if png is None or not png.complete:
            raise ValueError("no measured archive Diffuse for this material and UDIM")
        match = VPM_NAME.fullmatch(png.name)
        if (not match or match["address"] != stem or match["map"] != "Diffuse"
                or (int(match["slot"]), int(match["udim"])) != key or (linked and linked != png.name)):
            raise ValueError("no measured archive Diffuse for this material and UDIM")
        return png, linked

    return resolve


def vpm_map_findings(rb, meshes, src, archive_diffuse):
    expected = "each bound Flora diffuse PNG carries alpha [D406] (reg p.36 §12.1–12.2)"
    ground_name = src.rsplit(".", 1)[0]
    resolve = vpm_ground_diffuse_resolver(rb, src, archive_diffuse, require_map_facts=True)
    out, unclassified = [], []
    for mesh in sorted(meshes, key=lambda m: m["name"]):
        if _base(mesh["name"]) == ground_name and not is_flora(mesh["name"]):
            geom = mesh.get("face_geometry") or {}
            face_materials = geom.get("polygon_material") or []
            if (not face_materials or len(face_materials) != len(geom.get("polygons") or [])
                    or not all(is_flora(name) for name in face_materials)):
                unclassified.append(mesh["name"])
        pairs = set(_flora_face_tiles(mesh))
        for name, tile in sorted(pairs, key=lambda pair: (pair[0] or "", pair[1] or 0)):
            label = f"{mesh['name']} / {name or '<unassigned>'}" + (f" / UDIM {tile}" if tile else "")
            data = {"mesh": mesh["name"], "material": name, "udim": tile}
            try:
                png, linked = resolve(name, tile, evidence=data)
            except ValueError as exc:
                status, observed = "review", str(exc)
            else:
                status = "pass" if png.has_alpha else "fail"
                observed = f"{png.name}: alpha {'present' if png.has_alpha else 'absent'}"
                data.update(png=png.name, has_alpha=png.has_alpha, bit_depth=png.bit_depth, color_type=png.color_type,
                            binding="fbx_diffuse_link" if linked else "ground_material_slot")
            row = _f(status, f"Flora diffuse alpha: {label}", f"{src}: {label}: {observed}", expected, [30, 34, 36], src)
            row.data = data
            out.append(row)
    if unclassified:
        row = _f("not_run", "Flora role coverage", f"{src}: {', '.join(unclassified)}: Flora role unmeasured "
                 "on faces without a Flora identifier; standard Ground names do not identify vegetation",
                 "Flora role evidence independent of material slot number and PNG alpha", [26, 34], src)
        row.data = {"meshes": unclassified}
        out.append(row)
    return out


def budget_finding(meshes: list[dict], ground_total: int, ground_limit: int, share: int, src: str) -> Finding:
    flora = sum(m["triangles"] for m in meshes if is_flora(m["name"]))
    over_ground = "over" if ground_total > ground_limit else "within"
    return _f("review" if flora > share else "pass", "Flora triangle share",
              f"{src}: Flora {flora} of share {share}; Ground total {ground_total} of {ground_limit} ({over_ground})",
              f"Flora <= {share} project share [D097] (planning target); Ground total <= {ground_limit} "
              f"(reg p.7 §3.6, V003 triangle count)", [7], src)


def flora_findings(rb: dict, kind: str, meshes: list[dict], ground_total: int, profile: dict,
                   schedule: dict | None = None, share: int = FLORA_SHARE, *, vpm_diffuse=None) -> dict[str, list[Finding]]:
    """Ground FBX only (the caller passes role='ground' readbacks); UCX meshes already removed."""
    src = rb["source"].replace("\\", "/").rsplit("/", 1)[-1]
    out = {"V015": dimension_findings(meshes, schedule, src), "V005": [], "V003": []}
    if kind == "npm":
        flora = [m for m in meshes if is_flora(m["name"])]
        out["V005"] = map_findings(rb, flora, src)
        out["V003"] = [budget_finding(meshes, ground_total, profile["geometry"]["ground_triangles_total_max"],
                                      share, src)]
    elif kind == "vpm":
        out["V005"] = vpm_map_findings(rb, meshes, src, vpm_diffuse)
    return {k: v for k, v in out.items() if v}
