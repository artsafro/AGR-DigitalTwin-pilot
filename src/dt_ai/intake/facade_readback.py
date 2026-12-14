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

from dt_ai.intake.facade import ROOT, _digest, _read


def blender(exe, script, *args):
    proc = subprocess.run(
        [
            exe,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "--python",
            ROOT / script,
            "--",
            *args,
        ],
        capture_output=True,
        timeout=240,
    )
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


def check(folder, fbx, exe):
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
    if not expected or any(_digest(folder / (name + ".png")) != key for name, key in maps.items()):
        raise ValueError("invalid reference maps or empty geometry")
    for channel in maps:
        with Image.open(folder / (channel + ".png"), formats=["PNG"]) as image:
            if image.size != (n, n) or image.mode != "RGB":
                raise ValueError("reference atlas size or mode mismatch")
    sha, raw = _sample(exe, fbx)
    actual = raw["meshes"]
    issues = set()
    if set(expected) != set(actual):
        issues.add("mesh_set")
    embedded = {k: base64.b64decode(v, validate=True) for k, v in raw["embedded"].items()}
    if any(k not in embedded or hashlib.sha256(embedded[k]).hexdigest() != k for k in maps.values()):
        issues.add("embedded_maps")
    rows = []
    for name, m in expected.items():
        if name in actual:
            row = _measure(m, actual[name], raw["bindings"], maps, layout["size"])
            rows.append(row)
            issues.update(row["issues"])
    report = dict(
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
    return report, raw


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


def _previews(folder, report, raw):
    from dt_ai.intake.transfer_review import _canvas

    layout = _read(folder / "layout.json")
    reference = {m["name"]: m for m in _read(folder / "mesh.json")["meshes"]}

    def read_maps(d, m):
        with Image.open(d, formats=["PNG"]) as color, Image.open(m, formats=["PNG"]) as metal:
            if (
                color.size != metal.size
                or max(color.size) > 2048
                or color.mode != "RGB"
                or metal.mode != "RGB"
            ):
                return None
            return np.dstack(
                [np.asarray(color), np.asarray(metal)[:, :, 0], np.full(color.size[::-1], 255, np.uint8)]
            )

    source = read_maps(folder / "diffuse.png", folder / "metallic.png")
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
        right = _raster(frame, raw["meshes"], actual, origin, ppm, size)
        changed = np.any(left != right, axis=-1)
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


def page(folder, report, raw):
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
    for panel, count, ppm, pics in _previews(folder, report, raw):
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
        report, raw = check(args.folder, args.fbx, args.blender)
        print(page(args.folder, report, raw) if args.html else json.dumps(report, allow_nan=False))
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
