"""new-case: local copy-side Ground map preparation for job #2233."""
import argparse
from io import BytesIO
from pathlib import Path

from PIL import Image

MAX_BYTES = 3 * 1024**2
PNG_IHDR_PREFIX = b'\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR'


def prepare_map(source, destination, *, replacement_colors=None, max_bytes=MAX_BYTES):
    """Write a new PNG from an opaque 8-bit RGB 2K source; default to exact pixels."""
    source, destination = Path(source), Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BYTES:
        raise ValueError('Invalid PNG byte ceiling')
    if replacement_colors is not None and (
        type(replacement_colors) is not int or not 2 <= replacement_colors <= 256
    ):
        raise ValueError('Invalid replacement palette size')
    raw = source.read_bytes()
    if len(raw) < 33 or not raw.startswith(PNG_IHDR_PREFIX):
        raise ValueError(f'{source.name}: PNG has no complete first IHDR chunk')
    # Pillow exposes 16-bit truecolour PNGs as RGB after discarding low sample bits.
    bit_depth, color_type = raw[24:26]
    if (bit_depth, color_type) != (8, 2):
        raise ValueError(f'{source.name}: PNG bit depth {bit_depth}, color type {color_type}; expected 8-bit RGB (type 2)')
    if not raw.endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82'):
        raise ValueError(f'{source.name}: PNG has no complete terminal IEND chunk')
    with Image.open(BytesIO(raw)) as image:
        image.verify()
    with Image.open(BytesIO(raw)) as image:
        if image.format != 'PNG' or image.mode != 'RGB' or image.size != (2048, 2048):
            raise ValueError(f'{source.name}: expected opaque RGB 2048 x 2048 PNG')
        if image.get_format_mimetype() == 'image/apng' or getattr(image, 'is_animated', False):
            raise ValueError(f'{source.name}: animated PNG is not a static Ground map')
        if 'transparency' in image.info:
            raise ValueError(f'{source.name}: PNG has transparency')
        image.load()
        metadata = {k: image.info[k] for k in ('icc_profile', 'dpi') if image.info.get(k)}
        if replacement_colors is None:
            colors = image.getcolors(256)
            if colors is None:
                raise ValueError(f'{source.name}: no exact indexed re-encode (more than 256 colors)')
            converted = image.quantize(colors=len(colors), dither=Image.Dither.NONE)
            if converted.convert('RGB').tobytes() != image.tobytes():
                raise ValueError(f'{source.name}: re-encode changes pixels')
        else:
            converted = image.quantize(colors=replacement_colors, dither=Image.Dither.NONE)
        buffer = BytesIO()
        converted.save(buffer, format='PNG', optimize=True, **metadata)
    encoded = buffer.getvalue()
    if len(encoded) > max_bytes:
        raise ValueError(f'{source.name}: {len(encoded)} bytes exceed {max_bytes}')
    if source.read_bytes() != raw:
        raise ValueError(f'{source.name}: input changed during preparation')
    with destination.open('xb') as target:
        target.write(encoded)
    return len(encoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--replacement-colors', type=int)
    args = parser.parse_args()
    print(prepare_map(args.source, args.destination, replacement_colors=args.replacement_colors))


if __name__ == '__main__':
    main()
