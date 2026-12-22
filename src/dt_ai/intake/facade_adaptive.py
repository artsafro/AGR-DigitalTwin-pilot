"""Pattern: new-case. Resolve measured NPM facade surfaces into an explicit atlas recipe."""
from math import isclose

from dt_ai.geometry.facade import number
from dt_ai.intake.facade import _digest, _read


def _targets(plan, panels):
    sizes = {}
    mapping = plan["panels"]
    if set(mapping) != set(panels):
        raise ValueError("expected one mapping per measured panel")
    for name, panel in panels.items():
        row = mapping[name]
        width, _, height = panel["size_m"]
        sizes.setdefault(row["wall"], []).append((width, height))
        for opening in panel["openings"]:
            if opening["kind"] == "window":
                x, z, b, t = opening["rect_m"]
                sizes.setdefault(row["windows"][opening["id"]], []).append((b-x, t-z))
    if plan["trim"] in sizes:
        raise ValueError("use a separate trim region")
    return sizes


def resolve(plan, panels, source):
    if plan.keys() - {"method", "size", "panels", "trim", "regions", "px_per_m", "previous_layout", "bake"}:
        raise ValueError("unexpected adaptive texture field")
    density = number(plan["px_per_m"])
    if density <= 0 or type(plan["size"]) is not int or plan["size"] not in (256, 512, 1024, 2048):
        raise ValueError("expected positive px_per_m and a supported square atlas")
    sizes = _targets(plan, panels)
    trim = plan["trim"]
    entries = plan["regions"]
    if not isinstance(entries, dict) or trim not in entries or entries.keys() - sizes.keys() - {trim}:
        raise ValueError("declare the trim and only assigned regions")
    regions, strategies = {}, {}
    for key in sorted(sizes.keys() | {trim}):
        if not isinstance(key, str) or not key:
            raise ValueError("invalid region name")
        if key not in entries:
            if "bake" not in plan:
                raise ValueError(f"no finish or VPM projection for {key}")
            entry, strategy = {"bake": True}, "bake"
        else:
            entry = entries[key]
            if not isinstance(entry, dict):
                raise ValueError("expected a region recipe")
            if set(entry) == {"library_id"}:
                strategy = "solid"
            elif key == trim and set(entry) == {"image"}:
                strategy = "trim"
            elif key != trim and set(entry) == {"image", "repeat_m"}:
                strategy = "repeat"
                entry = dict(entry, size_m=list(sizes[key][0]), px_per_m=density)
            elif key != trim and set(entry) in ({"image", "size_m"}, {"image", "size_m", "glass"}):
                strategy = "image"
            elif key != trim and entry.keys() == {"bake"} and entry["bake"] is True:
                strategy = "bake"
            else:
                raise ValueError(f"ambiguous or unmeasured finish for {key}")
        if key != trim and strategy != "solid":
            w, h = sizes[key][0]
            if any(not isclose(w, x, abs_tol=1e-6, rel_tol=0) or not isclose(h, z, abs_tol=1e-6, rel_tol=0)
                   for x, z in sizes[key]):
                raise ValueError(f"assign distinct regions to unequal sizes for {key}")
        regions[key], strategies[key] = entry, strategy
    recipe = dict(method="auto", size=plan["size"], panels=plan["panels"], trim=trim, regions=regions)
    if "bake" in strategies.values():
        recipe["bake"] = plan["bake"]
    elif "bake" in plan:
        raise ValueError("unused VPM projection")
    previous = {}
    if "previous_layout" in plan:
        pin = plan["previous_layout"]
        if not isinstance(pin, dict) or set(pin) != {"path", "sha256"}:
            raise ValueError("pin the previous layout with path and sha256")
        path = source(pin["path"])
        if _digest(path) != pin["sha256"]:
            raise ValueError("previous layout hash mismatch")
        prior = _read(path)
        if (prior["schema"] != "agr-facade-texture/1" or prior["size"] != plan["size"]
                or prior["method"] not in ("auto", "atlas", "bake") or not isinstance(prior["regions"], dict)):
            raise ValueError("incompatible previous layout")
        previous = prior["regions"]
    return recipe, previous, dict(strategies=strategies, repeat_px_per_m=density, sizes_m=sizes)


def describe(report, previous, rects):
    report["retained"] = sorted(k for k, r in rects.items() if previous.get(k) == r)
    report["density_xy"] = {
        k: ([report["repeat_px_per_m"]]*2 if report["strategies"][k] == "repeat"
            else [rects[k][2]/w, rects[k][3]/h])
        for k, ((w, h), *_) in report["sizes_m"].items()
        if report["strategies"][k] != "solid"
    }
