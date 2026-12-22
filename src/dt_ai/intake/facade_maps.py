"""Pattern: new-case. Pixel-edge rectangles in a single top-down NPM facade atlas."""

from contextlib import nullcontext
import hashlib
from io import BytesIO
from itertools import combinations

import numpy as np
from PIL import Image

from dt_ai.geometry.facade import axes, number
from dt_ai.intake.facade import ROOT, _digest, _read
from dt_ai.intake.transfer_review import (
    _bounds,
    _building,
    _camera,
    _canvas,
    _coverage,
    _images,
    _views,
)


def _image(path, mode, size=None):
    with Image.open(path, formats=["PNG"]) as im:
        if (
            im.mode != mode
            or im.n_frames != 1
            or "transparency" in im.info
            or max(im.size) > 2048
            or (size and im.size != size)
            or path.read_bytes()[24] != 8
        ):
            raise ValueError(f"expected one 8-bit {mode} PNG with matching dimensions")
        a = np.array(im)
        if mode == "L" and ((a != 0) & (a != 255)).any():
            raise ValueError("expected binary glass mask")
        return a


def _layout(rects, n):
    for key, r in rects.items():
        if not key or not isinstance(r, list) or len(r) != 4 or any(type(v) != int for v in r):
            raise ValueError("expected region [x,y,width,height]")
        x, y, w, h = r
        if not (0 <= x < x + w <= n and 0 <= y < y + h <= n):
            raise ValueError(f"invalid atlas bounds for {key}")
    for (x, y, w, h), (u, v, a, b) in combinations(rects.values(), 2):
        # Repeat sampling also makes the outer edges of the atlas neighbours.
        dx = min(max(x - u - a, u - x - w), n + min(x - u - a, u - x - w))
        dy = min(max(y - v - b, v - y - h), n + min(y - v - b, v - y - h))
        if max(dx, dy) < 8:
            raise ValueError("distinct atlas regions require 8 px padding")


def _region(a, r):
    x, y, w, h = r
    return a[y : y + h, x : x + w]


def _pack(patches, n, previous=None):
    # Work in pixel-edge coordinates. Each placed image owns four extra texels on every side.
    rects = {}
    if previous:
        _layout(previous, n)
        for key, (x, y, w, h) in previous.items():
            if min(x, y, n-x-w, n-y-h) < 4:
                raise ValueError("pinned layout lacks four-pixel border")
            if key in patches and patches[key][1].shape == (h, w):
                rects[key] = previous[key]
    canvas = np.zeros((n, n, 3), np.uint8)
    labels = np.zeros((n, n), np.uint8)
    for key, (rgb, mask) in sorted(
        patches.items(), key=lambda row: (-row[1][0].shape[0], -row[1][0].shape[1], row[0])
    ):
        h, w = mask.shape
        if key in rects:
            x, y = rects[key][:2]
        else:
            xs = sorted({4} | {x + dx + 8 for x, y, dx, dy in rects.values()})
            ys = sorted({4} | {y + dy + 8 for x, y, dx, dy in rects.values()})
            place = next(
                (
                    (x, y)
                    for y in ys
                    if y + h + 4 <= n
                    for x in xs
                    if x + w + 4 <= n
                    and all(max(x - u - a, u - x - w, y - v - b, v - y - h) >= 8 for u, v, a, b in rects.values())
                ),
                None,
            )
            if place is None:
                raise ValueError("packing failed at this resolution with 8 px padding")
            x, y = place
            rects[key] = [x, y, w, h]
        region = np.s_[y - 4 : y + h + 4, x - 4 : x + w + 4]
        canvas[region] = np.pad(rgb, ((4, 4), (4, 4), (0, 0)), mode="edge")
        labels[region] = np.pad(mask, 4, mode="edge")
    _layout(rects, n)
    return canvas, labels, rects, None


def _components(plan, source):
    entries = plan["regions"]
    if not isinstance(entries, str):
        return entries
    # Read the same region format from another project, resolving only assigned images.
    path = source(entries)
    shared = _read(path)
    names = {plan["trim"]}
    for row in plan["panels"].values():
        names.add(row["wall"])
        names.update(row["windows"].values())
    return {
        key: {
            field: (path.parent / value).absolute() if field in ("image", "glass") else value
            for field, value in shared[key].items()
        }
        for key in sorted(names)
    }


def _swatches(entries, source):
    ids = {k: v["library_id"] for k, v in entries.items() if isinstance(v, dict) and "library_id" in v}
    if not ids:
        return {}
    from adapters.max.agr_tools.matlib_core import load_library

    source(ROOT / "tools/materials/ral_classic.json")
    lib = load_library(source(ROOT / "library/materials/materials.json"))
    source(lib["path"])
    if lib.get("ground"):
        source(lib["ground"]["path"])
    colors = {}
    for key, index in ids.items():
        row = lib["by_id"].get(index) if type(index) is int else None
        if (
            set(entries[key]) != {"library_id"}
            or not row
            or row["status"] != "approved"
            or row["recipe"]["kind"] != "solid"
            or row["class"] == "glass"
            or row.get("opacity", 1) != 1
            or row["metallic"]
            or row["emissive"]
        ):
            raise ValueError("expected approved nonmetallic solid library material")
        colors[key] = dict(library_id=index, rgb=row["rgb_srgb"], roughness=row["roughness"])
    return dict(version=lib["version"], sha256=lib["sha256"], swatches=colors)


def _pixels(values, ppm):
    px = np.asarray(values) * ppm
    if not np.isfinite(px).all() or not np.allclose(px, np.rint(px), atol=1e-6, rtol=0):
        raise ValueError("use a resolution that places region edges on whole texels")
    return tuple(map(int, np.rint(px)))


def _region_pixels(run, key, kind, inputs, produce):
    """Cache RGB only. Always reconstruct glass labels and verify current sources."""
    if run is None:
        return produce()
    if run.cache is None:
        with run.stage("atlas-region", key):
            return produce()

    def encode():
        rgb = produce()
        h, w, _ = rgb.shape
        return w.to_bytes(2, "big") + h.to_bytes(2, "big") + rgb.tobytes()

    raw = run.cached("atlas-region", key, [kind, inputs()], (__file__,), encode, binary=True)
    w, h = int.from_bytes(raw[:2], "big"), int.from_bytes(raw[2:4], "big")
    return np.frombuffer(raw[4:], dtype=np.uint8).reshape(h, w, 3).copy()


def _patches(plan, source, entries, library, scales, panels, baked, run=None):
    if bool(baked) != ("bake" in plan) or plan["trim"] in baked:
        raise ValueError("supply a bake source only for baked walls or windows")
    if baked:
        yield from _crops(plan, source, panels, baked, run)
    for key, entry in entries.items():
        if key in baked:
            continue
        if not isinstance(entry, dict):
            raise ValueError("expected a region object")
        entry = entry.copy()
        if "size_m" in entry:
            if not isinstance(entry["size_m"], list):
                raise ValueError("expected [width, height] in metres")
            size = tuple(map(number, entry.pop("size_m")))
            if len(size) != 2 or min(size) <= 0:
                raise ValueError("expected positive width and height in metres")
            scales[key] = size
        if "library_id" in entry:
            rgb = np.full((8, 8, 3), library["swatches"][key]["rgb"], np.uint8)
        elif "repeat_m" in entry:
            ppm = number(entry.pop("px_per_m"))
            if plan["method"] == "auto":
                # Reserve the last partial pixel, then map only the measured extent.
                w, h = (int(np.ceil(length * ppm)) for length in scales[key])
            else:
                w, h = _pixels(scales[key], ppm)
            if min(w, h) < 1 or max(w, h) > plan["size"]:
                raise ValueError("invalid metric region size")
            if set(entry) != {"image", "repeat_m"}:
                raise ValueError("expected only finish image and repeat_m")
            rgb = _region_pixels(run, key, "repeat",
                                 lambda: [_digest(source(entry["image"])), entry["repeat_m"], w, h, ppm],
                                 lambda: _finish(entry, source, w, h, ppm))
        elif set(entry) in ({"image"}, {"image", "glass"}):
            rgb = _region_pixels(run, key, "image", lambda: _digest(source(entry["image"])),
                                 lambda: _image(source(entry["image"]), "RGB"))
        else:
            raise ValueError("expected named image and optional mask")
        h, w = rgb.shape[:2]
        mask = _image(source(entry["glass"]), "L", (w, h)) if "glass" in entry else np.zeros((h, w), np.uint8)
        rgb[mask > 0] = 255
        yield key, rgb, mask


def _compose(plan, source, panels, run=None, previous=None):
    entries = _components(plan, source)
    library = _swatches(entries, source)
    baked = {
        k for k, v in entries.items() if isinstance(v, dict) and set(v) == {"bake"} and v["bake"] is True
    }
    patches, scales = {}, {}
    area = 0
    for key, rgb, mask in _patches(plan, source, entries, library, scales, panels, baked, run):
        if key in patches:
            color, labels = patches[key]
            if not np.array_equal(mask, labels) or not np.array_equal(rgb, color):
                raise ValueError(f"distinct projections require separate regions for {key}")
            continue
        h, w = mask.shape
        area += (h + 8) * (w + 8)
        if area > plan["size"] ** 2:
            raise ValueError("atlas capacity exceeded")
        patches[key] = (rgb, mask)
    if patches.keys() != entries.keys():
        raise ValueError("unused baked regions")
    return _pack(patches, plan["size"], previous), scales, library, baked


def _atlas(plan, source):
    n = plan["size"]
    rects = plan["regions"]
    _layout(rects, n)
    path = source(plan["diffuse"])
    rgb = _image(path, "RGB", (n, n))
    mask = _image(source(plan["glass"]), "L", (n, n))
    if (rgb[mask > 0] != 255).any():
        raise ValueError("opaque glass requires white diffuse in supplied atlas")
    return rgb, mask, rects, path


def _assign(panels, plan, rects, rgb, mask, scales, swatches):
    """Only an explicit, physically compatible region assignment permits reuse."""
    mapping = plan["panels"]
    if set(mapping) != set(panels):
        raise ValueError("supply each panel exactly once")
    trim = plan["trim"]
    samples = _region(rgb, rects[trim])
    if _region(mask, rects[trim]).any() or (samples != samples[0, 0]).any():
        raise ValueError("non-front faces need a flat non-glass trim region")
    used = {trim}

    def assign(key, w, h, window):
        r = rects[key]
        if _region(mask, r).any() != window:
            raise ValueError(f"unexpected glass coverage in {key}")
        if key not in swatches and not np.allclose(scales.setdefault(key, (w, h)), (w, h), rtol=0, atol=1e-6):
            raise ValueError(f"reused region {key} would stretch across unequal physical sizes")
        used.add(key)
        if plan["method"] == "auto" and "repeat_m" in plan["regions"][key]:
            ppm = plan["regions"][key]["px_per_m"]
            x, y, _, height = r
            return [x, y + height - h*ppm, w*ppm, h*ppm]
        return r

    slots = {}
    for i, (name, panel) in enumerate(panels.items()):
        rules = mapping[name]
        if set(rules) != {"wall", "windows"}:
            raise ValueError("expected wall and windows")
        w, _, h = panel["size_m"]
        slots[f"wall_{i}"] = (assign(rules["wall"], w, h, False), (0, 0, w, h))
        expected = set()
        for j, op in enumerate(panel["openings"]):
            if op["kind"] != "window":
                continue
            expected.add(op["id"])
            key = rules["windows"][op["id"]]
            x, z, b, t = op["rect_m"]
            slots[f"window_{i}_{j}"] = (assign(key, b - x, t - z, True), (x, z, b - x, t - z))
        if set(rules["windows"]) != expected:
            raise ValueError("unexpected window assignment")
    if used != set(rects):
        raise ValueError("unused atlas regions")
    return slots


def _apply(mesh, panels, offset, slots, trim, n):
    frames = [(np.asarray(p["origin_m"]) - offset, axes(p["outward"])) for p in panels.values()]
    for part in mesh["meshes"]:
        name = part["name"]
        points = np.asarray(part["vertices"])
        if name in slots:
            origin, basis = frames[int(name.split("_")[1])]
            local = (points - origin) @ basis.T
        charts = []
        for face in part["polygons"]:
            if name in slots and (name.startswith("window_") or np.max(abs(local[face, 1])) <= 1e-6):
                (x, y, w, h), (left, bottom, mw, mh) = slots[name]
                st = (local[face][:, [0, 2]] - [left, bottom]) / [mw, mh]
                if (st < -1e-7).any() or (st > 1 + 1e-7).any():
                    raise ValueError(f"projection outside region for {name}")
                st = np.clip(st, 0, 1)
            else:
                # Constant trim on the sides, reveals, back and projections. Drop the dominant normal.
                x, y, w, h = trim
                p = points[face] - points[face[0]]
                axis = np.argmax(abs(np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)))
                uv = np.delete(p, axis, axis=1)
                st = (uv - uv.min(axis=0)) / np.ptp(uv, axis=0)
            uv = ([x, n - y - h] + st * [w, h]) / n
            if not np.isfinite(uv).all():
                raise ValueError("invalid UV")
            charts.append(uv.tolist())
        part["polygon_uv"] = charts


def _finish(entry, source, w, h, ppm):
    if set(entry) != {"image", "repeat_m"} or len(entry["repeat_m"]) != 2:
        raise ValueError("expected image and XY repeat_m")
    tile = _image(source(entry["image"]), "RGB")
    dx, dz = map(number, entry["repeat_m"])
    if min(dx, dz) * ppm < 1:
        raise ValueError("finish period is below sample resolution")
    th, tw = tile.shape[:2]

    def samples(count, period, pixels):
        # Resolve texel-centre ties consistently in every complete repeat.
        span = period * ppm
        if span <= count and abs(span - round(span)) < 1e-10:
            n = round(span)
            return (2 * (np.arange(count) % n) + 1) * pixels // (2 * n)
        return (((np.arange(count) + 0.5) / ppm / period % 1) * pixels).astype(int)

    u = samples(w, dx, tw)
    v = th - 1 - samples(h, dz, th)[::-1]
    return tile[v[:, None], u]


def _references(plan, source, panels):
    model, ref, digest = _building(source(plan["building"]))
    if model["parameters"].get("variant", "vpm") != "vpm" or ref != panels:
        raise ValueError("expected a matching VPM building")
    path = source(plan["views"])
    views = _views(path, digest)
    finishes = plan.get("finishes", {})
    if set(views) != set(panels) or set(finishes) - set(panels):
        raise ValueError("wrong panel set")
    ppm = number(next(iter(views.values()))["camera"]["px_per_m"])
    return path, views, ppm


def _projection(source, path, view, panel, ppm):
    if view["camera"] != _camera(panel, ppm):
        raise ValueError("inconsistent camera or scale")
    w, h = _canvas(panel, ppm)
    for asset in ("render", "glass"):
        source((path.parent / view[asset]["file"]).absolute())
    rgba, glass = _images(path.parent, view, (w, h))
    support, holes = _coverage(panel, (w, h), ppm)
    if not np.array_equal(support, rgba[:, :, 3] != 0) or (glass & ~holes).any():
        raise ValueError("unexpected reference coverage or glass")
    for op in panel["openings"]:
        if op["kind"] == "window" and not glass[_bounds(op["rect_m"], ppm)].any():
            raise ValueError("window without glass")
    return rgba, glass, support, holes


def _wall_color(rgb, valid):
    """Continue wall colour into cutouts for linear filtering without copying glass."""
    if not valid.any():
        raise ValueError("no wall samples at this resolution")
    color = rgb.copy()
    color[~valid] = 0
    h, w = valid.shape
    for _ in range(4):
        boundary = np.pad(valid, 1)
        for i, j in ((1, 0), (1, 2), (0, 1), (2, 1)):
            y, x = np.nonzero(~valid & boundary[i : i + h, j : j + w])
            color[y, x] = color[y + i - 1, x + j - 1]
            valid[y, x] = True
    return color


def _crops(plan, source, panels, baked, run):
    """Derive each patch from its actual targets, comparing repeats before sharing UVs."""
    ref = plan["bake"]
    if set(ref) != {"building", "views"}:
        raise ValueError("expected building and views for baked regions")
    path, views, ppm = _references(ref, source, panels)
    for name, panel in panels.items():
        rules = plan["panels"][name]
        wall, windows = rules["wall"], rules["windows"]
        if wall not in baked and baked.isdisjoint(windows.values()):
            continue
        rgba, glass, support, holes = _projection(source, path, views[name], panel, ppm)
        if wall in baked:
            w, _, h = panel["size_m"]
            dx, dz = _pixels([w, h], ppm)
            if min(dx, dz) < 1 or max(dx, dz) > plan["size"]:
                raise ValueError("invalid baked wall size")
            samples, valid = rgba[:dz, :dx, :3], (support & ~holes)[:dz, :dx]
            rgb = _region_pixels(run, wall, "baked-wall",
                                 lambda: [dx, dz, hashlib.sha256(samples[valid]).hexdigest(),
                                          hashlib.sha256(valid.tobytes()).hexdigest()],
                                 lambda: _wall_color(samples, valid))
            yield wall, rgb[::-1], np.zeros((dz, dx), np.uint8)
        for op in panel["openings"]:
            if op["kind"] == "window" and (key := windows[op["id"]]) in baked:
                x, z, b, t = _pixels(op["rect_m"], ppm)
                samples = rgba[z:t, x:b, :3][::-1]
                mask = glass[z:t, x:b][::-1].astype(np.uint8) * 255
                rgb = _region_pixels(run, key, "baked-window",
                                     lambda: [samples.shape, hashlib.sha256(samples.tobytes()).hexdigest(),
                                              hashlib.sha256(mask.tobytes()).hexdigest()],
                                     lambda: np.where(mask[:, :, None], np.uint8(255), samples))
                yield key, rgb, mask


def _bake_patch(panel, view, finish, trim, ppm, source, path, run):
    # Always verify the reference images, hashes, camera, coverage and glass.
    rgba, glass, support, holes = _projection(source, path, view, panel, ppm)
    h, w = glass.shape

    def paint():
        rgb = rgba[::-1, :, :3].copy()
        if finish is not None:
            wall = (support & ~holes)[::-1]
            rgb[wall] = _finish(finish, source, w, h, ppm)[wall]
        rgb[glass[::-1]] = 255
        rgb[~support[::-1]] = trim
        return rgb, glass[::-1].astype(np.uint8) * 255

    if run is None or run.cache is None:
        with run.stage("bake-panel", panel["id"]) if run else nullcontext():
            return paint()

    def pack():
        rgb, mask = paint()
        return rgb.tobytes() + mask.tobytes()

    from dt_ai.intake import transfer_review

    tile = _digest(source(finish["image"])) if finish is not None else None
    inputs = (panel, view, finish, tile, trim, ppm)
    raw = run.cached(
        "bake-panel",
        panel["id"],
        inputs,
        (__file__, transfer_review.__file__),
        pack,
        binary=True,
    )
    data = np.frombuffer(raw, dtype=np.uint8)
    return data[: w * h * 3].reshape(h, w, 3), data[w * h * 3 :].reshape(h, w)


def _bake(plan, source, panels, run):
    """Orthographic diffuse bake onto planar front skins. Keep frame occlusion from the VPM."""
    if set(plan) - {"finishes"} != {"size", "method", "building", "views", "trim"}:
        raise ValueError("invalid bake recipe")
    path, views, ppm = _references(plan, source, panels)
    finishes = plan.get("finishes", {})
    if not isinstance(finishes, dict):
        raise ValueError("expected panel finish recipes")
    trim = plan["trim"]
    if (
        not isinstance(trim, list)
        or len(trim) != 3
        or any(type(c) != int or not 0 <= c <= 255 for c in trim)
    ):
        raise ValueError("expected trim RGB")
    key = "_trim"
    while key in panels:
        key += "_"
    patches = {
        key: (np.full((8, 8, 3), trim, dtype=np.uint8), np.zeros((8, 8), np.uint8))
    }
    area = 16**2
    for name, panel in panels.items():
        view = views[name]
        w, h = _canvas(panel, ppm)
        area += (w + 8) * (h + 8)
        if area > plan["size"] ** 2:
            raise ValueError("bake exceeds atlas capacity")
        if name in finishes and not isinstance(finishes[name], dict):
            raise ValueError("expected a finish recipe")
        patches[name] = _bake_patch(
            panel, view, finishes.get(name), trim, ppm, source, path, run
        )
    rgb, mask, rects, _ = _pack(patches, plan["size"])
    slots = {}
    for i, (name, panel) in enumerate(panels.items()):
        x, y, w, h = rects[name]
        # The last pixel may be partial. Anchor UVs at the lower-left edge, preserving metric scale.
        slot = (rects[name], (0, 0, w / ppm, h / ppm))
        slots[f"wall_{i}"] = slot
        for j, op in enumerate(panel["openings"]):
            if op["kind"] == "window":
                slots[f"window_{i}_{j}"] = slot
    return rgb, mask, rects, slots, rects[key]


def _channel_png(name, values, run):
    def encode():
        stream = BytesIO()
        Image.fromarray(values).convert("RGB").save(stream, format="PNG")
        return stream.getvalue()

    # Key the actual validated post-padding pixels. Changes in a mask need not
    # invalidate the diffuse channel and recipe paths alone cannot prove equality.
    key = [
        name,
        values.shape,
        values.dtype.str,
        hashlib.sha256(np.ascontiguousarray(values)).hexdigest(),
    ]
    return run.cached("texture", name, key, (__file__,), encode, binary=True)


def map_facade(model, panels, mesh, plan, source, folder, *, run=None, previous=None):
    n = plan["size"]
    if type(n) != int or n not in (256, 512, 1024, 2048):
        raise ValueError("unsupported square atlas size")
    scales, library, baked = {}, {}, set()
    if plan["method"] in ("atlas", "auto") and set(plan) - {"diffuse", "glass", "bake"} == {
        "method",
        "size",
        "panels",
        "regions",
        "trim",
    }:
        if {"diffuse", "glass"} & set(plan):
            if "bake" in plan:
                raise ValueError("prebuilt atlas cannot include baked regions")
            rgb, mask, rects, original = _atlas(plan, source)
        else:
            packed, scales, library, baked = _compose(plan, source, panels, run, previous)
            rgb, mask, rects, original = packed
        slots = _assign(
            panels, plan, rects, rgb, mask, scales, library.get("swatches", {})
        )
        trim = rects[plan["trim"]]
    elif plan["method"] == "bake":
        rgb, mask, rects, slots, trim = _bake(plan, source, panels, run)
        original = None
    else:
        raise ValueError("choose method bake, atlas or auto with its own recipe")
    offset = np.asarray(model["parameters"].get("mesh_origin_m", [0, 0, 0]))
    _apply(mesh, panels, offset, slots, trim, n)
    swatches = library.get("swatches", {})
    rough = np.where(mask, 0, 160).astype(np.uint8)
    for key, swatch in swatches.items():
        x, y, w, h = rects[key]
        rough[y - 4 : y + h + 4, x - 4 : x + w + 4] = swatch["roughness"]
    if not mask.any():
        mask = np.zeros((128, 128), np.uint8)
        values = {swatches.get(key, {}).get("roughness", 160) for key in rects}
        if len(values) == 1:
            rough = np.full_like(mask, values.pop())
    paths = {}
    for name, values in [
        ("diffuse", rgb),
        ("metallic", mask),
        ("roughness", rough),
    ]:
        out = folder / (name + ".png")
        if original and name == "diffuse":
            out.write_bytes(original.read_bytes())
        elif run is not None and run.cache is not None:
            out.write_bytes(_channel_png(name, values, run))
        else:
            with run.stage("texture", name) if run else nullcontext():
                Image.fromarray(values).convert("RGB").save(out)
        if out.stat().st_size > 3 * 1024**2:
            raise ValueError(f"{name} exceeds 3 MiB")
        paths[name] = out
    return rects, paths, library, sorted(baked)
