"""Review facts from an independently selected source-floor inventory, not a modelling decision.

Pattern: n/a | new-case: distinguish window-block projections from verified opening/face measurements;
keep complete source context separately from the filtered panel membership (#2285).
"""
from __future__ import annotations

import math
from collections.abc import Mapping

from shapely.geometry import Polygon, box


def _numbers(values, size, label):
    if not isinstance(values, (tuple, list)) or len(values) != size or not all(
        type(v) in (int, float) and math.isfinite(v) for v in values
    ):
        raise ValueError(f"{label}: expected {size} finite coordinates")
    return values


def _object(row):
    name = row.get("name") if isinstance(row, Mapping) else None
    if not isinstance(name, str) or not name.strip():
        raise ValueError("source row has no object name")
    hull = row.get("hull")
    if not isinstance(hull, list) or len(hull) < 3:
        raise ValueError(f"{name}: expected a non-empty XY polygon")
    points = [_numbers(p, 2, f"{name} hull") for p in hull]
    shape = Polygon(points)
    z0, z1 = _numbers(row.get("z"), 2, f"{name} Z range")
    if not shape.is_valid or not math.isfinite(shape.area) or shape.area <= 0 or z0 >= z1:
        raise ValueError(f"{name}: invalid footprint or height range")
    category = row.get("revit_category")
    if category is not None and (not isinstance(category, str) or not category.strip()):
        raise ValueError(f"{name}: invalid Revit category")
    return name, shape, [z0, z1], category


def _span(points, origin, direction):
    values = [(x - origin[0]) * direction[0] + (y - origin[1]) * direction[1] for x, y in points]
    if not all(map(math.isfinite, values)) or not math.isfinite(max(values) - min(values)):
        raise ValueError("non-finite facade projection")
    return [min(values), max(values)]


def _overlap(a, b):
    return min(a[1], b[1]) - max(a[0], b[0])


def _gap(a, b):
    return max(0.0, -_overlap(a, b))


def facade_role_evidence(wall, windows, candidates, *, origin, tangent):
    """Describe one local facade's wall, two source blocks and exact candidate names.

    ``tangent`` follows the facade in metres, with its left normal pointing out;
    the caller supplies that registered frame, not a direction inferred from names.
    Only hull/z projection and separation are measured. Zero separation is not
    mesh contact, and a window block's bounds are not the wall's aperture.
    """
    _numbers(origin, 2, "facade origin")
    tx, ty = _numbers(tangent, 2, "facade tangent")
    length = math.hypot(tx, ty)
    if not math.isfinite(length) or length <= 0.0:
        raise ValueError("facade tangent must have a finite nonzero length")
    if len(windows) != 2 or not candidates:
        raise ValueError("expected two source window blocks and at least one candidate")
    direction = (tx / length, ty / length)
    normal = (-direction[1], direction[0])
    seen = set()

    def measure(row):
        name, shape, z, category = _object(row)
        if name in seen:
            raise ValueError(f"duplicate source object: {name}")
        seen.add(name)
        u, d = (_span(shape.exterior.coords, origin, axis) for axis in (direction, normal))
        return shape, {"name": name, "u_m": u, "d_m": d, "z_m": z, "revit_category": category,
                       "projected_depth_m": d[1] - d[0], "face_coplanarity": None,
                       "opening_relation": None, "floor_repetition": None}

    host_shape, host = measure(wall)
    host.update(proposed_role="outer_wall",
                reason_ru=f"Опорный участок наружной стены; глубина проекции {host['projected_depth_m']:.3f} м.")
    blocks = sorted((measure(row) for row in windows), key=lambda pair: pair[1]["u_m"])
    gap = [blocks[0][1]["u_m"][1], blocks[1][1]["u_m"][0]]
    if gap[0] >= gap[1] or _overlap(blocks[0][1]["z_m"], blocks[1][1]["z_m"]) <= 0:
        raise ValueError("window blocks do not bound a positive gap at a common height")
    for _, block in blocks:
        block.update(proposed_role="window",
                     reason_ru=f"Опорный оконный блок: ширина проекции {block['u_m'][1] - block['u_m'][0]:.3f} м; "
                               "границы отверстия в стене ещё не измерены.")
    result = []
    for row in candidates:
        shape, member = measure(row)
        u, z = member["u_m"], member["z_m"]
        between = gap[0] < u[0] < u[1] < gap[1] and all(_overlap(z, b["z_m"]) > 0 for _, b in blocks)
        relations = {}
        proximity = {}
        for ref_shape, ref in [(host_shape, host), *blocks]:
            proximity[ref["name"]] = {"xy_hull_gap_m": shape.distance(ref_shape), "vertical_gap_m": _gap(z, ref["z_m"])}
        for _, block in blocks:
            if _overlap(u, block["u_m"]) <= 0:
                continue
            if z[1] <= block["z_m"][0]:
                relations[block["name"]] = "below"
            elif z[0] >= block["z_m"][1]:
                relations[block["name"]] = "above"
            else:
                relations[block["name"]] = "overlap"
        offset = member["d_m"][1] - host["d_m"][1]
        if not math.isfinite(offset) or not all(math.isfinite(x) for values in proximity.values() for x in values.values()):
            raise ValueError(f"{member['name']}: non-finite facade distance")
        summary = "между блоками" if between else "не доказано, что элемент лежит между блоками"
        if relations:
            labels = {"below": "ниже", "above": "выше", "overlap": "перекрывает по высоте"}
            summary += "; по проекции: " + ", ".join(f"{labels[relation]} «{name}»" for name, relation in relations.items())
        member.update(between_blocks=between, projected_block_relations=relations,
                      outward_offset_from_wall_m=offset, proximity=proximity, proposed_role="DISPUTED",
                      reason_ru=f"{summary.capitalize()}; глубина проекции {member['projected_depth_m']:.3f} м; "
                                f"смещение наружной границы {offset:+.3f} м. Контакт граней и роль не подтверждены.")
        result.append(member)
    return {"origin_xy_m": list(origin), "tangent_xy": list(direction), "wall": host,
            "window_names": [b["name"] for _, b in blocks], "windows": [b for _, b in blocks],
            "gap_u_m": gap, "candidates": result}


def _names(names, universe, field):
    if not isinstance(names, (tuple, list)) or not names:
        raise ValueError(f"{field}: expected non-empty exact name list")
    selected = set()
    for name in names:
        if not isinstance(name, str) or name not in universe:
            raise ValueError(f"{field}: {name!r} is unknown or outside the crop")
        if name in selected:
            raise ValueError(f"{field}: duplicate {name!r}")
        selected.add(name)
    return selected


def _source_objects(source_rows):
    if not isinstance(source_rows, Mapping) or not source_rows:
        raise ValueError("expected an independently selected source floor inventory")
    for key, row in source_rows.items():
        obj = _object(row)
        if key != obj[0]:
            raise ValueError(f"source key {key!r} does not match exact name {obj[0]!r}")
        yield obj


def floor_view_evidence(source_rows, *, wall_names, crop, shown_names):
    """Return a stage-sheet payload for a crop and the full source overview.

    The caller obtains ``source_rows`` and ``wall_names`` from the source floor
    census, never from proposal groups. The crops compare object eligibility by
    positive XY hull intersection, not opaque-camera pixel visibility.
    """
    x0, y0, x1, y1 = _numbers(crop, 4, "close-up locator")
    if x0 >= x1 or y0 >= y1 or not math.isfinite((x1 - x0) * (y1 - y0)):
        raise ValueError("close-up locator: expected positive finite crop area")
    window = box(x0, y0, x1, y1)
    source_names = set()
    for name, shape, _, _ in _source_objects(source_rows):
        if shape.intersection(window).area > 0:
            source_names.add(name)
    walls = _names(wall_names, source_rows, "source floor walls")
    shown = _names(shown_names, source_names, "close-up selection")
    hidden = source_names - shown
    return {"overview": {"wall_names": sorted(walls), "locator_xy_m": list(crop)},
            "closeup": {"source_names": sorted(source_names), "shown_names": sorted(shown),
                        "hidden_names": sorted(hidden), "counts": {"source": len(source_names),
                                                                  "shown": len(shown), "hidden": len(hidden)}}}


_ROLE_REASON = {
    "outer_wall": "Кандидаты в тело: предъявить полную проекцию стен и проверить наружный контур и проёмы.",
    "window": "Кандидаты в оконные блоки: размеры блока не заменяют измерение отверстия и посадки.",
    "separate_inset": "Отдельная вставка по составу предложения: не считать её стеной или частью окна без проверки стыка.",
    "DISPUTED": "Отложено: габарит и проекция не доказывают назначение и примыкания.",
}


def compose_role_proposal(source_rows, groups):
    """Bind explicit proposed roles to a complete source-name partition and measured size evidence.

    This is a supporting proposal payload, not a PartsList operation or a gate
    receipt. Local facade-plane observations belong beside it, not in defaults.
    """
    measured = {}
    for name, shape, (z0, z1), category in _source_objects(source_rows):
        rectangle = shape.minimum_rotated_rectangle
        if not isinstance(rectangle, Polygon):
            raise ValueError(f"{name}: unmeasurable XY spans")
        edges = list(rectangle.exterior.coords)
        spans = [math.dist(a, b) for a, b in zip(edges, edges[1:])]
        if min(spans) <= 0 or not all(map(math.isfinite, [z1 - z0, *spans])):
            raise ValueError(f"{name}: unmeasurable spans")
        measured[name] = {"name": name, "z_m": [z0, z1], "height_m": z1 - z0,
                          "plan_min_span_m": min(spans), "plan_max_span_m": max(spans),
                          "revit_category": category}
    if not isinstance(groups, Mapping) or not groups:
        raise ValueError("expected nonempty proposed role groups")
    out = []
    seen = set()
    for role, names in groups.items():
        if role not in _ROLE_REASON:
            raise ValueError(f"unknown proposed role: {role!r}")
        selected = _names(names, measured, role)
        if selected & seen:
            raise ValueError(f"objects assigned to multiple roles: {sorted(selected & seen)}")
        seen.update(selected)
        ordered = sorted(selected)
        values = [measured[name] for name in ordered]
        widths = [obj["plan_min_span_m"] for obj in values]
        heights = [obj["height_m"] for obj in values]
        out.append({"role": role, "object_names": ordered, "objects": values, "count": len(ordered),
                    "reason_ru": f"{_ROLE_REASON[role]} Мешей: {len(ordered)}; меньший размер в плане "
                                 f"{min(widths):.3f}–{max(widths):.3f} м; высота {min(heights):.3f}–{max(heights):.3f} м."})
    if seen != measured.keys():
        raise ValueError(f"missing role for source objects: {sorted(measured.keys() - seen)}")
    return {"status": "proposed", "groups": out}


_PLAN_COLORS = {"wall": (149, 149, 149), "window": (55, 120, 210), "other": (205, 110, 30)}


def floor_plan_panels(source_rows, *, wall_names, crop, shown_names, window_names=(), size=(420, 480)):
    """Return exact visibility accounting and three in-memory plan views for stage-sheet.

    Existing scene-prepare plan projection is reused; no separate sheet/decision
    publication or pretext of an opaque geometry render. Both close-ups use the
    same world box, scale and plotting area.
    """
    from dt_ai.intake.scene_prepare import _plan_image

    if len(size) != 2 or any(type(n) is not int or n <= 20 for n in size):
        raise ValueError("panel size must exceed the plot margins")
    facts = floor_view_evidence(source_rows, wall_names=wall_names, crop=crop, shown_names=shown_names)
    walls = set(wall_names)
    windows = _names(window_names, source_rows, "source floor windows") if window_names else set()
    if walls & windows:
        raise ValueError(f"source wall and window memberships overlap: {sorted(walls & windows)}")
    layers = [{"id": key, "color": color} for key, color in _PLAN_COLORS.items()]

    def census(names):
        objects = []
        for name in names:
            row = source_rows[name]
            xs, ys = zip(*row["hull"])
            z0, z1 = row["z"]
            layer = "wall" if name in walls else "window" if name in windows else "other"
            objects.append({"layer": layer, "hull": row["hull"],
                            "bbox": [min(xs), min(ys), z0, max(xs), max(ys), z1]})
        return {"layers": layers, "objects": objects}

    whole = census(facts["overview"]["wall_names"])
    bounds = [obj["bbox"] for obj in whole["objects"]]
    x0, y0, x1, y1 = crop
    overview_box = [min(x0, min(b[0] for b in bounds)), min(y0, min(b[1] for b in bounds)),
                    max(x1, max(b[3] for b in bounds)), max(y1, max(b[4] for b in bounds))]
    images = {"overview": _plan_image(whole, size, box=overview_box, locator=crop, ghost=True)}
    for kind in ("shown", "source"):
        images[kind] = _plan_image(census(facts["closeup"][kind + "_names"]), size, box=crop, clip=True)
    return facts, images
