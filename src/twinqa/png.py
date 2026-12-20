# Idea ported from AGR src/dt_ai/validate/bundle.py (sha256 f02a83cd99bb) PNG block on
# 2026-10-06; changes: re-implemented without layout.json - per-file facts from the PNG
# header, map sets from VPM file names, ERM order and DirectX green judged from pixels
# (heuristics end as review when undecidable), NPM rules for embedded atlases.
"""PNG checks: NPM atlases (V006, reg p.9) and VPM Diffuse/ERM/Normal UDIM maps (V007, reg p.30-31)."""
import re
import struct
import zlib
from dataclasses import dataclass
from io import BytesIO
from typing import TYPE_CHECKING

from twinqa.bundle import size_status

if TYPE_CHECKING:
    import numpy as np

    from twinqa.report import Finding

NPM_PLACEHOLDER_PX = 128  # Metallic/Roughness placeholders, as SINTEZ AGR Checker (conflict #5)

SIGNATURE = b"\x89PNG\r\n\x1a\n"
DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
# T_{Address}[_Ground]_{Diffuse|ERM|Normal}_{SlotNumber}.{UDIM}.png (reg p.34-35; VPM naming.texture_*)
VPM_NAME = re.compile(r"^T_(?P<address>[A-Za-z0-9_]+?)_(?P<map>Diffuse|ERM|Normal)_(?P<slot>[0-9]+)\.(?P<udim>[0-9]{4})\.png$")


@dataclass
class PngFacts:
    name: str
    width: int
    height: int
    bit_depth: int
    color_type: int  # 0 gray, 2 RGB, 3 palette, 4 gray+alpha, 6 RGBA
    has_trns: bool
    size_bytes: int
    complete: bool = True  # channel evidence, not validation of decompressed pixels

    @property
    def has_alpha(self) -> bool:
        return self.color_type in (4, 6) or self.has_trns


def png_facts(name: str, data: bytes) -> PngFacts:
    """Read channel metadata without pixel libraries; also used by the Blender FBX readback."""
    if not data.startswith(SIGNATURE) or data[12:16] != b"IHDR":
        raise ValueError("not a PNG")
    if len(data) < 26:
        raise ValueError("truncated IHDR fields: need 10 bytes at offset 16")
    width, height, bit_depth, color_type = struct.unpack(">IIBB", data[16:26])
    pos, has_trns, idat, ended, valid_trns = 8, False, False, False, True
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        if kind == b"IEND":
            # Legacy wrappers consume header facts even without a complete IEND. Flora does not.
            ended = length == 0 and data[pos + 8:pos + 12] == struct.pack(">I", zlib.crc32(kind))
            break
        if pos + 12 + length > len(data):
            raise ValueError(f"truncated {kind.decode('latin-1')} chunk body/CRC at offset {pos}")
        chunk = memoryview(data)[pos + 4:pos + 8 + length]
        if zlib.crc32(chunk) != struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])[0]:
            raise ValueError(f"CRC error in {kind.decode('latin-1')} chunk")
        if kind == b"tRNS":
            valid_trns &= not has_trns and not idat and (
                0 < length <= 256 if color_type == 3 else length == {0: 2, 2: 6}.get(color_type))
            has_trns = True
        elif kind == b"IDAT":
            idat |= length > 0
        pos += 12 + length
    complete = bool(idat and ended and valid_trns and data[8:12] == b"\x00\x00\x00\r" and width and height
                    and bit_depth in DEPTHS.get(color_type, ()) and data[26:29] in (b"\0\0\0", b"\0\0\1"))
    return PngFacts(name, width, height, bit_depth, color_type, has_trns, len(data), complete)


def pixels(data: bytes) -> "np.ndarray":
    import numpy as np
    from PIL import Image

    with Image.open(BytesIO(data)) as im:
        return np.asarray(im.convert("RGB"))


def normal_convention(rgb: "np.ndarray") -> tuple[str, float]:
    """Judge the green-channel convention of a tangent-space normal map.

    A map derived from a height field h has X = -dh/dx and Y = -dh/dy. With rows going
    down, the mixed derivatives d(X/Z)/d(row) and d(G/Z)/d(col) are equal when G stores
    -Y (DirectX, reg p.23: Y +1..-1 -> G 0..255) and opposite when G stores +Y (OpenGL).
    Returns ('directx'|'opengl'|'flat'|'undecided', correlation).
    """
    import numpy as np

    step = max(1, max(rgb.shape[:2]) // 1024)
    v = rgb[::step, ::step].astype(np.float32) / 127.5 - 1.0
    z = np.clip(v[..., 2], 0.05, None)
    a, b = v[..., 0] / z, v[..., 1] / z
    da = np.diff(a, axis=0)[:, :-1]
    db = np.diff(b, axis=1)[:-1, :]
    energy = float(np.sqrt((da * da).sum() * (db * db).sum()))
    if energy < 1e-6 * da.size:
        return "flat", 0.0
    corr = float((da * db).sum() / energy)
    if corr > 0.3:
        return "directx", corr
    if corr < -0.3:
        return "opengl", corr
    return "undecided", corr


def _f(status, name, observed, expected, pages, evidence, conflicts=()) -> "Finding":
    from twinqa.report import Finding

    return Finding(name, status, observed, expected, list(pages), evidence, list(conflicts))


def vpm_texture_findings(pngs: dict[str, bytes], profile: dict, prefix: str | None, *,
                         memoize: bool = False, decode_diffuse: bool = False,
                         ambiguous_diffuse: set[tuple[int, int]] | None = None):
    """V007 findings for VPM maps in the ZIP root. Returns (findings, sets) where
    sets = {(slot, udim): {map: PngFacts}} for the UDIM/UV stages, scoped to the
    full texture stem (e.g. T_Address_Ground) when a prefix is supplied. Other
    parsed stems get independent V007 diagnostics but supply no UDIM/UV evidence."""
    tex = profile["textures"]
    sizes = tex["allowed_square_sizes_px"]
    placeholder = tex["flat_placeholder"]["size_px"]
    out, sets, seen = [], {}, {}
    # Local to one archive. Cache immutable measurements, never decoded arrays,
    # map identities, validation decisions or failures. Bytes keys compare exactly.
    measurements = {}

    for name, data in sorted(pngs.items()):
        m = VPM_NAME.match(name)
        if not m:
            out.append(_f("fail", "texture name", name, "T_{Address}_{Diffuse|ERM|Normal}_{Slot}.{UDIM}.png", [34, 35], name))
            continue
        scope = f"T_{m['address']}" if prefix else prefix
        if scope != prefix:
            out.append(_f("fail", "texture address", name, f"{prefix}_...", [33, 34], name))
        kind, slot, udim = m["map"], int(m["slot"]), int(m["udim"])
        key = (scope, slot, udim, kind)
        # Numeric aliases (e.g. _1 and _01) must not replace the first map.
        # Track names separately: a decode failure can remove its facts from sets.
        if key in seen:
            if ambiguous_diffuse is not None and scope == prefix and kind == "Diffuse":
                ambiguous_diffuse.add((slot, udim))
            out.append(_f("fail", "duplicate map", f"{seen[key]} and {name}: slot {slot} UDIM {udim} {kind}",
                          "one PNG per slot, UDIM and map kind", [30, 34, 35], name))
            continue
        seen[key] = name
        try:
            facts = png_facts(name, data)
        except ValueError as exc:
            out.append(_f("fail", "PNG readable", f"{name}: {exc}", "valid PNG", [30], name))
            continue
        maps = sets.setdefault((scope, slot, udim), {})
        maps[kind] = facts
        # 8 bit per channel, RGB 24 bit or RGBA 32 bit (reg p.30 §5.1.9)
        if facts.bit_depth != 8 or facts.color_type not in (2, 6):
            out.append(_f("fail", "8-bit RGB/RGBA", f"{name}: bit depth {facts.bit_depth}, colour type {facts.color_type}",
                          "8 bit per channel, RGB or RGBA", [30], name))
        if facts.width != facts.height or facts.width not in sizes + [placeholder]:
            out.append(_f("fail", "map size", f"{name}: {facts.width}x{facts.height}",
                          f"square {sizes} or {placeholder} placeholder", [30, 31], name))
        if kind in ("ERM", "Normal") and facts.has_alpha:
            out.append(_f("fail", "no alpha in ERM/Normal", f"{name}: alpha present", "RGB without alpha", [30], name))
        operation = "placeholder" if facts.width == placeholder else kind
        if operation == "Diffuse" and not decode_diffuse:
            continue
        key = (operation, data)
        if memoize and key in measurements:
            value = measurements[key]
        else:
            try:
                px = pixels(data)
            except OSError as exc:
                out.append(_f("fail", "PNG readable", f"{name}: {exc}", "valid PNG", [30], name))
                maps.pop(kind)
                continue
            if operation == "Diffuse":
                value = True  # decoding was requested, only readability is measured
            elif operation == "placeholder":
                value = bool((px != px[0, 0]).any())
            elif operation == "ERM":
                value = float((px[..., 0] > 0).mean())
            else:
                value = normal_convention(px)
            del px
            if memoize:
                measurements[key] = value
        if operation == "placeholder":
            if facts.has_alpha or value:
                out.append(_f("fail", "flat placeholder", f"{name}: alpha or more than one colour",
                              "256x256, one colour, no alpha", [22, 31], name, [5]))
        elif kind == "ERM":
            if value >= 0.95:
                out.append(_f("review", "ERM channel order", f"{name}: R (emissive) non-zero on {value:.0%} of pixels",
                              "R=Emissive (black where nothing glows), G=Roughness, B=Metallic", [23, 37], name))
        elif kind == "Normal":
            convention, corr = value
            if convention == "opengl":
                out.append(_f("fail", "DirectX normal", f"{name}: green channel is OpenGL (+Y), curl correlation {corr:.2f}",
                              "DirectX (Y +1..-1 -> G 0..255)", [23, 30], name, [6]))
            elif convention == "undecided":
                out.append(_f("review", "DirectX normal", f"{name}: convention undecidable, correlation {corr:.2f}",
                              "DirectX", [23, 30], name, [6]))
    for (scope, slot, udim), maps in sorted(sets.items()):
        label = f"{scope}: slot {slot}" if scope != prefix else f"slot {slot}"
        missing = sorted({"Diffuse", "ERM", "Normal"} - set(maps))
        if missing:
            out.append(_f("fail", "map set", f"{label} UDIM {udim}: missing {missing}",
                          "Diffuse + ERM + Normal for every used UDIM", [30], label))
        d = maps.get("Diffuse")
        for other in ("ERM", "Normal"):
            o = maps.get(other)
            if d and o and d.width < o.width:
                status = "review" if d.width == placeholder else "fail"
                out.append(_f(status, "Diffuse >= ERM/Normal", f"{label} UDIM {udim}: Diffuse {d.width} < {other} {o.width}",
                              "Diffuse resolution >= ERM and Normal", [30], d.name))
    if not out:
        out.append(_f("pass", "VPM maps", f"{len(pngs)} PNG: names, 8-bit, sizes, alpha rules, sets, ERM order, DirectX green",
                      "reg p.30-31", [23, 30, 31], "ZIP root"))
    return out, {(slot, udim): maps for (scope, slot, udim), maps in sets.items() if scope == prefix}


def npm_texture_findings(images: dict[str, bytes], profile: dict):
    """V006 findings for NPM atlases (embedded, reg p.9 §5.1-5.5)."""
    tex = profile["textures"]
    out = []
    for name, data in sorted(images.items()):
        try:
            facts = png_facts(name, data)
        except ValueError as exc:
            out.append(_f("fail", "PNG readable", f"{name}: {exc}", "PNG atlas", [9], name))
            continue
        if facts.width == facts.height == NPM_PLACEHOLDER_PX:
            # One-colour Metallic/Roughness placeholder 128x128 (reg p.3-4; conflict #5 decided as the checker)
            try:
                px = pixels(data)
            except OSError as exc:
                out.append(_f("fail", "PNG readable", f"{name}: {exc}", "PNG atlas", [9], name))
                continue
            if facts.has_alpha or (px != px[0, 0]).any():
                out.append(_f("fail", "flat placeholder", f"{name}: alpha or more than one colour",
                              "128x128, one colour, no alpha", [3, 4], name))
        elif facts.width != facts.height or facts.width not in tex["allowed_square_sizes_px"]:
            out.append(_f("fail", "atlas size", f"{name}: {facts.width}x{facts.height}",
                          f"square {tex['allowed_square_sizes_px']} or {NPM_PLACEHOLDER_PX} placeholder", [9], name))
        status, observed = size_status(facts.size_bytes, tex["max_file_bytes"])
        if status != "pass":
            out.append(_f(status, "atlas file size", f"{name}: {observed}", "<= 3 MiB", [9], name))
        if facts.has_alpha:
            # reg p.9 §5.5; conflict #21 decided 2026-10-07 [D020] as the checker: RGB only, opacity as a separate _o_ map
            out.append(_f("fail", "no alpha", f"{name}: alpha channel present", "RGB only; opacity as a separate _o_ map",
                          [9], name))
        if facts.bit_depth != 8:
            out.append(_f("fail", "8-bit", f"{name}: bit depth {facts.bit_depth}", "8 bit per channel", [3, 9], name))
    if images and not out:
        out.append(_f("pass", "NPM atlases", f"{len(images)} images: sizes, <= 3 MB, no alpha, 8-bit", "reg p.9", [9], "embedded"))
    return out
