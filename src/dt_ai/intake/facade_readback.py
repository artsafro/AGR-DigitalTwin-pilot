"""Pattern: new-case. Compare an isolated FBX against the NPM recipe output."""

import argparse
import base64
import hashlib
import html
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from dt_ai.core.blender_runner import blender_command
from dt_ai.intake.facade import ROOT, _digest, _read


def blender(exe, script, *args):
    # The probe streams packed PNGs and polygon evidence on stdout, without a report file.
    command = blender_command(ROOT / script, args, executable=exe)
    proc = subprocess.run(command, capture_output=True, timeout=240)
    if proc.returncode:
        raise ValueError((proc.stdout + proc.stderr).decode(errors="replace")[-1500:])
    return proc.stdout


def _sample(exe, fbx):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "isolated.fbx"
        path.write_bytes(fbx.read_bytes())
        sha = _digest(path)
        result = blender(exe, "tools/blender/facade_materials.py", path)
        if _digest(fbx) != sha:
            raise ValueError("FBX changed during import")
        rows = [r for r in result.splitlines() if r.startswith(b"AGR_READBACK ")]
        if len(rows) != 1:
            raise ValueError("missing FBX readback")
        return sha, json.loads(rows[0].split(b" ", 1)[1])


def _measure(m, actual, bindings, maps, n):
    issues = []
    a, b = np.asarray(m["vertices"]), np.asarray(actual["vertices"])
    if a.shape != b.shape or not np.isfinite(b).all() or np.max(abs(a - b)) > 0.0001:
        issues.append("geometry")
    if m["polygons"] != actual["polygons"]:
        issues.append("topology")
    expected = []
    first = 0
    for face in m["polygons"]:
        expected.append(f"ID_{m['material_ids'][first]:02d}")
        first += len(face) - 2
    if actual["materials"] != expected:
        issues.append("material")
    if any("unsupported_mapping" in bindings.get(label, {}) for label in set(actual["materials"])):
        issues.append("texture_mapping")
    if any(bindings.get(label) != maps for label in set(actual["materials"])):
        issues.append("map_binding")
    error = None
    if actual["channels"] == 1 and "topology" not in issues:
        pairs = [np.concatenate(q["polygon_uv"]) for q in (m, actual)]
        if pairs[0].shape == pairs[1].shape and np.isfinite(pairs[1]).all():
            error = float(np.max(abs(pairs[0] - pairs[1])) * n)
    if error is None or error > 0.01:
        issues.append("uv")
    return dict(name=m["name"], issues=issues, max_uv_px=error)


def check(folder, fbx, exe, *, pictures=True):
    identity = _digest(folder / "layout.json")
    layout = _read(folder / "layout.json")
    path = folder / "mesh.json"
    if layout["schema"] != "agr-facade-texture/1" or layout["mesh_sha256"] != _digest(path):
        raise ValueError("mismatched reference mesh")
    from dt_ai.intake.transfer_review import _index

    n = layout["size"]
    if type(n) is not int or n not in (256, 512, 1024, 2048):
        raise ValueError("invalid reference atlas size")
    expected = _index(_read(path)["meshes"], "name")
    maps = {name: layout["maps"][name]["sha256"] for name in ("diffuse", "metallic", "roughness")}
    originals = {channel: (folder / (channel + ".png")).read_bytes() for channel in maps}
    if any(hashlib.sha256(originals[name]).hexdigest() != key for name, key in maps.items()):
        raise ValueError("invalid reference maps or empty geometry")
    placeholders = set()
    varied_roughness = False
    for channel in maps:
        with Image.open(io.BytesIO(originals[channel]), formats=["PNG"]) as image:
            if channel != "diffuse" and image.size == (128, 128) and image.mode == "RGB":
                if not all(a == b for a, b in image.getextrema()):
                    raise ValueError("invalid placeholder")
                if channel == "metallic" and image.getpixel((0, 0)) != (0, 0, 0):
                    raise ValueError("expected zero metallic placeholder")
                placeholders.add(channel)
            elif image.size != (n, n) or image.mode != "RGB":
                raise ValueError("reference atlas size or mode mismatch")
            elif channel == "roughness" and "metallic" in placeholders:
                varied_roughness = any(a != b for a, b in image.getextrema())
    if placeholders and any(name.startswith("window_") for name in expected):
        raise ValueError("glass maps cannot be placeholders")
    if len(placeholders) == 1:
        library = layout.get("library")
        swatches = library.get("swatches") if isinstance(library, dict) else None
        if not (varied_roughness and isinstance(swatches, dict) and swatches):
            raise ValueError("expected paired placeholders")
    sha, raw = _sample(exe, fbx)
    actual = raw["meshes"]
    issues = set()
    if set(expected) != set(actual):
        issues.add("mesh_set")
    embedded = {k: base64.b64decode(v, validate=True) for k, v in raw["embedded"].items()}
    if set(embedded) != set(maps.values()) or any(
        hashlib.sha256(blob).hexdigest() != k for k, blob in embedded.items()
    ):
        issues.add("embedded_maps")
    rows = []
    for name, m in expected.items():
        if name in actual:
            row = _measure(m, actual[name], raw["bindings"], maps, layout["size"])
            rows.append(row)
            issues.update(row["issues"])
    visual = []
    previews = []
    for panel, count, ppm, images in _previews(layout, expected, originals, raw, pictures):
        visual.append(dict(panel=panel, changed_px=count, px_per_m=ppm))
        if count is None:
            issues.add("preview_unavailable")
        elif count:
            issues.add("appearance")
        previews.append((panel, count, ppm, images))
    if not visual:
        raise ValueError("missing reference panel frames")
    if (
        _digest(folder / "layout.json") != identity
        or _digest(path) != layout["mesh_sha256"]
        or any(_digest(folder / (k + ".png")) != v for k, v in maps.items())
    ):
        raise ValueError("reference changed during inspection")
    if _digest(fbx) != sha:
        raise ValueError("FBX changed during comparison")
    report = dict(
        views=visual,
        layout_sha256=identity,
        status="review" if issues else "match",
        delivery_passed=False,
        method=layout["method"],
        blender=raw["version"],
        fbx_sha256=sha,
        checked_meshes=len(rows),
        embedded_maps=len(embedded),
        missing=sorted(set(expected) - set(actual)),
        extra=sorted(set(actual) - set(expected)),
        issues=sorted(issues),
        meshes=rows,
    )
    return report, previews


def _raster(frame, meshes, channels, origin, ppm, size):
    """Preview the isolated front skin. Sample nearest texels in material space, including glass."""
    from dt_ai.geometry.facade import axes
    from dt_ai.intake.facade_capture import _paint

    width, height = size
    buffer = np.zeros((height, width, 5), np.uint8)
    z = np.full((height, width), np.inf)
    basis = axes(frame["outward"])
    for name in frame["parts"]:
        part = meshes.get(name)
        if not part or not part["polygon_uv"]:
            continue
        xyz = (np.asarray(part["vertices"]) - origin) @ basis.T
        screen = xyz[:, [0, 2, 1]] * [ppm, ppm, 1]
        for i, (poly, uv) in enumerate(zip(part["polygons"], part["polygon_uv"], strict=True)):
            if name.startswith("wall_") and max(abs(xyz[poly, 1])) > 0.001:
                continue
            image = channels(part, i)
            if image is None:
                continue
            chart = np.asarray(uv)
            for corner in range(1, len(poly) - 1):
                idx = [0, corner, corner + 1]
                _paint(buffer, z, screen[np.asarray(poly)[idx]], None, texture=image, chart=chart[idx])
    return buffer[::-1]


def _png(values):
    out = io.BytesIO()
    Image.fromarray(values).save(out, format="PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def _previews(layout, reference, originals, raw, pictures):
    from dt_ai.intake.transfer_review import _canvas

    def read_maps(d, m):
        with Image.open(d, formats=["PNG"]) as color, Image.open(m, formats=["PNG"]) as metal:
            if (
                color.width != color.height
                or (color.size != metal.size and metal.size != (128, 128))
                or max(color.size) > 2048
                or color.mode != "RGB"
                or metal.mode != "RGB"
            ):
                return None
            if metal.size != color.size:
                if not all(a == b for a, b in metal.getextrema()):
                    return None
                metal = metal.resize(color.size, Image.Resampling.NEAREST)
            return np.dstack(
                [np.asarray(color), np.asarray(metal)[:, :, 0], np.full(color.size[::-1], 255, np.uint8)]
            )

    source = read_maps(io.BytesIO(originals["diffuse"]), io.BytesIO(originals["metallic"]))
    cache = {}

    def actual(part, i):
        pair = raw["bindings"].get(part["materials"][i], {})
        keys = (pair.get("diffuse"), pair.get("metallic"))
        if not all(k in raw["embedded"] for k in keys):
            return None
        if keys not in cache:
            try:
                cache[keys] = read_maps(*(io.BytesIO(base64.b64decode(raw["embedded"][k])) for k in keys))
            except (OSError, Image.DecompressionBombError):
                cache[keys] = None
        return cache[keys]

    for panel, frame in layout["frames"].items():
        width, _, height = frame["size_m"]
        ppm = min(1200 / width, 840 / height, 100)
        size = _canvas(frame, ppm)
        origin = frame["origin"]
        left = _raster(frame, reference, lambda m, i: source, origin, ppm, size)
        if any(
            (not part["polygon_uv"] or any(actual(part, i) is None for i in range(len(part["materials"]))))
            for name in frame["parts"]
            if (part := raw["meshes"].get(name)) is not None
        ):
            yield panel, None, ppm, []
            continue
        right = _raster(frame, raw["meshes"], actual, origin, ppm, size)
        changed = np.any(left != right, axis=-1)
        if not pictures:
            yield panel, int(changed.sum()), ppm, []
            continue
        overlay = left[:, :, :3] // 3
        overlay[changed] = [255, 78, 58]
        overlay[changed & (left[:, :, 3] > right[:, :, 3])] = [255, 184, 42]
        overlay[changed & (left[:, :, 3] < right[:, :, 3])] = [0, 225, 187]
        yield (
            panel,
            int(changed.sum()),
            ppm,
            [_png(left[:, :, [0, 1, 2, 4]]), _png(right[:, :, [0, 1, 2, 4]]), _png(overlay)],
        )


def page(report, previews):
    issue = ", ".join(report["issues"]) or "No discrepancies"
    text = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AGR · NPM review</title>
<style>
body{{font:16px/1.5 system-ui;margin:3vw auto;padding:0 3vw;max-width:1480px;color:#1a3541;background:#eff2ee}}
section{{background:white;padding:1.25rem;border-radius:14px;margin:18px 0}}h1,h2,p{{margin:.25em 0}}
main{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}}
img{{width:100%;height:auto;background:#243c48;image-rendering:pixelated}}figure{{margin:0}}
code,pre{{white-space:pre-wrap;overflow-wrap:anywhere}}small{{color:#45636a}}
@media(max-width:820px){{main{{grid-template-columns:1fr}}}}</style>
<header>AGR / NPM &nbsp; · &nbsp; {html.escape(report["method"])} &nbsp; · &nbsp; Blender {html.escape(report["blender"])}</header>
<h1>{report["status"].upper()} · {issue}</h1>
<p>{report["checked_meshes"]} meshes · {report["embedded_maps"]} embedded maps · Geometry, materials and UV corners</p>
<small>Isolated front views. Red marks colour or coverage changes, gold marks lost glass and green marks added glass.
The preview samples nearest texels. Geometry and map checks include faces outside this view. Review only.</small>"""
    if "map_binding" in report["issues"]:
        text += "<p>Unresolved or transformed map bindings require inspection. Unsupported surfaces are omitted from the FBX preview.</p>"
    for panel, count, ppm, pics in previews:
        if count is None:
            text += f"<section><h2>{html.escape(panel)} · Preview unavailable</h2><p>Inspect map bindings, image format and UV channels.</p></section>"
            continue
        text += f"<section><h2>{html.escape(panel)} · {count:,} changed pixels at {ppm:.2f} px/m</h2><main>"
        for label, pic in zip(("Reference", "Reopened FBX", "Difference"), pics, strict=True):
            text += f'<figure><figcaption>{label}</figcaption><img alt="{label}" src="{pic}"></figure>'
        text += "</main></section>"
    return (
        text
        + "<details><summary>Measurements and file hash</summary><pre>"
        + html.escape(json.dumps(report, indent=2))
        + "</pre></details></html>"
    )


def main(argv):
    parser = argparse.ArgumentParser(prog="agr facade-readback", description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("fbx", type=Path)
    parser.add_argument("--blender", required=True)
    parser.add_argument("--html", action="store_true")
    args = parser.parse_args(argv)
    try:
        report, previews = check(args.folder, args.fbx, args.blender, pictures=args.html)
        print(page(report, previews) if args.html else json.dumps(report, allow_nan=False))
        return 0 if report["status"] == "match" else 1
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        OSError,
        OverflowError,
        subprocess.SubprocessError,
        Image.DecompressionBombError,
    ) as exc:
        print(f"{parser.prog}: {exc}", file=sys.stderr)
        return 2
