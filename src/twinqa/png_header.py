"""new-case: shared PNG channel metadata for archive QA and the stdlib-only Blender readback."""
import struct
import zlib
from dataclasses import dataclass

SIGNATURE = b"\x89PNG\r\n\x1a\n"
DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}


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
            ended = length == 0 and data[pos + 8:pos + 12] == b"\xaeB`\x82"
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