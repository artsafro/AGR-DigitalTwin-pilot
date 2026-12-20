"""First pieces for a measured VPM band. Library identity excludes placement and approval."""
from __future__ import annotations

import hashlib
import json

import numpy as np

from dt_ai.geometry import facade


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def _box(width, height, depth, material, point):
    x, y, z = point
    return facade.projection_box((x, z, x + width, z + height), depth, material, y)


def _attachment(recipe):
    w, h, d, mid = (recipe[k] for k in ("width_m", "height_m", "depth_m", "material"))
    if recipe["kind"] != "basket":
        return [_box(w, h, d, mid, (0, 0, 0))]
    # An open enclosure with two cheeks, a base and independent horizontal slats.
    t, n = recipe["thickness_m"], recipe["slats"]
    if not (0 < t < min(w / 2, d, h / (n + 1))):
        raise ValueError("basket members do not fit")
    step = (h - t) / n
    return [_box(w, t, d, mid, (0, 0, 0)),
            *[_box(t, h-t, d, mid, (x, 0, t)) for x in (0, w-t)],
            *[_box(w-2*t, t, t, mid, (t, t-d, (i+1)*step)) for i in range(n)]]


def _inventory(previous):
    if previous is None:
        return {}
    if set(previous) != {"schema", "entries"} or previous["schema"] != "agr-component-library/1":
        raise ValueError("unsupported component library")
    for key, item in previous["entries"].items():
        if set(item) != {"recipe", "parts"} or key != digest(item):
            raise ValueError("damaged library entry")
    return previous["entries"]


def _attachments(panel, items):
    # All attachments reserve their full envelope, including spaces between slats.
    kinds = ("basket", "balcony_slab", "cornice", "decor")
    slots = []
    for item in items:
        extra = {"slats", "thickness_m"} if item["kind"] == "basket" else set()
        if not extra.issubset(item):
            raise ValueError("incomplete basket")
        slots.append({k: v for k, v in item.items() if k not in extra})
    for i, kind, (a,b,c,d), depth, mid in facade.projection_slots(slots, panel, kinds=kinds):
        item = items[i]
        recipe = dict(kind=kind, width_m=round(c-a, 6), height_m=round(d-b, 6), depth_m=depth, material=mid)
        if kind == "basket":
            n = item["slats"]
            if type(n) is not int or not 1 <= n <= 128:
                raise ValueError("invalid slat count")
            recipe.update(slats=n, thickness_m=facade.number(item["thickness_m"]))
        yield recipe, [a, 0, b]


def layout_from_type(library, token):
    """Reuse a window division, then remeasure the destination and classify it afresh."""
    entry = _inventory(library).get(token)
    if not entry or entry["recipe"]["kind"] != "window":
        raise ValueError("unknown window type")
    return {key: entry["recipe"][key] for key in ("columns", "rows", "inset_m")}


def classify(report, spec, standard, previous=None):
    """Generate one local mesh per exact recipe. Bind every occurrence to a rigid transform."""
    from adapters.max.agr_tools import windowgen_core as core

    if set(spec) != {"side", "layouts", "cornice", "attachments"}:
        raise ValueError("expected side, layouts, cornice and attachments")
    panel, basis, origin, seats, trims = facade.measured_panel(
        report, spec["side"], spec["layouts"], cornice=spec["cornice"])
    inventory = _inventory(previous)
    samples, targets, recipes = {}, [], {}
    standard_id = digest(standard)

    def register(name, recipe, pos, reveal=None):
        key = digest(recipe)
        if key not in recipes:
            if recipe["kind"] == "window":
                frame = facade._frame(core, standard, recipe["width_m"], recipe["height_m"],
                                      recipe["columns"], recipe["rows"], "vpm")
                parts = [{k: frame[k] for k in ("verts", "faces", "mat_ids")}]
            else:
                parts = _attachment(recipe)
            sample = dict(recipe=recipe, parts=parts)
            token = digest(sample)
            # Rebuild once to verify any match against the current generator and standard.
            samples[token] = inventory.get(token, sample)
            recipes[key] = token
        token = recipes[key]
        if reveal is not None:
            back = max(v[1] for v in samples[token]["parts"][0]["verts"])
            if recipe["inset_m"] + back > reveal + 1e-8:
                raise ValueError("frame exceeds measured reveal")
        targets.append(dict(source=name, type_id=token, origin_m=pos.tolist(), basis=basis.tolist()))

    for name, (w, h, cols, rows), inset, reveal, pos in seats:
        register(name, dict(kind="window", width_m=w, height_m=h, columns=cols, rows=rows,
                            inset_m=inset, standard_sha256=standard_id), pos, reveal)
    for i, (recipe, offset) in enumerate(_attachments(panel, trims + spec["attachments"])):
        register(f"{recipe['kind']}_{i}", recipe, origin + offset @ basis)
    return dict(samples=samples, targets=targets, reused=sorted(set(samples) & inventory.keys()))


def _place(plan, *, representatives):
    meshes, seen = [], set()
    for index, target in enumerate(plan["targets"]):
        token = target["type_id"]
        if representatives and token in seen:
            continue
        seen.add(token)
        sample = plan["samples"][token]
        for j, part in enumerate(sample["parts"]):
            mesh = facade._mesh(f"{sample['recipe']['kind']}_{index}_{j}", part["verts"], part["faces"],
                                part["mat_ids"], np.array(target["basis"]), np.array(target["origin_m"]))
            meshes.append(dict(mesh, type_id=token, target=index))
    return meshes
