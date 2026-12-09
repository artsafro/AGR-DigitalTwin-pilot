"""new-case: texture preparation contract for the copy-only Moskovsky v001 hook."""
from io import BytesIO
from pathlib import Path
from runpy import run_path
import struct
import subprocess
import sys
import zlib

import pytest
from PIL import Image


HOOK = Path(__file__).resolve().parents[1] / 'jobs/moskovsky-sosh1200/2233/hooks/prepare_map.py'


@pytest.fixture
def prepare():
    return run_path(str(HOOK))['prepare_map']


@pytest.fixture
def rgb(tmp_path):
    src = tmp_path / 'source.png'
    gradient = Image.linear_gradient('L').resize((2048, 2048))
    Image.merge('RGB', (gradient, gradient.transpose(Image.Transpose.ROTATE_90), gradient)).save(src)
    return src


def test_exact_map_keeps_pixels(prepare, tmp_path):
    source, out = tmp_path / 'in.png', tmp_path / 'new.png'
    img = Image.new('RGB', (2048, 2048), (33, 44, 55))
    img.paste((77, 88, 99), (100, 100, 400, 400))
    img.save(source)
    before = source.read_bytes()
    prepare(source, out)
    assert out.stat().st_size <= 3 * 1024 ** 2
    assert Image.open(out).convert('RGB').tobytes() == img.tobytes()
    assert source.read_bytes() == before


def test_replacement_keeps_dimensions(prepare, tmp_path, rgb):
    out = tmp_path / 'new.png'
    prepare(rgb, out, replacement_colors=16)
    with Image.open(out) as actual:
        assert actual.size == (2048, 2048)
        colors = actual.getcolors(16)
        assert colors is not None and 1 < len(colors) <= 16
        assert actual.convert('RGB').tobytes() != Image.open(rgb).tobytes()
    assert out.stat().st_size <= 3 * 1024 ** 2


def test_prepare_map_no_clobber(prepare, rgb, tmp_path):
    alias, out = tmp_path / 'alias.png', tmp_path / 'new.png'
    alias.hardlink_to(rgb)
    before = rgb.read_bytes()
    for existing in (alias, rgb, alias):
        with pytest.raises(FileExistsError):
            prepare(rgb, existing, replacement_colors=16)
    assert rgb.read_bytes() == alias.read_bytes() == before
    prepare(rgb, out, replacement_colors=16)
    result = out.read_bytes()
    with pytest.raises(FileExistsError):
        prepare(rgb, out, replacement_colors=16)
    assert out.read_bytes() == result


@pytest.mark.parametrize('kind', ['empty', 'truncated', 'missing-iend', 'small', 'rgba', 'nan', 'inf', 'bound', 'bytes', 'too-many-colors'])
def test_reject_invalid_map(prepare, rgb, tmp_path, kind):
    src, out = tmp_path / 'bad.png', tmp_path / 'new.png'
    raw = rgb.read_bytes()
    kwargs = {}
    if kind in {'small', 'rgba'}:
        buf = BytesIO()
        size, mode = ((16, 16), 'RGB') if kind == 'small' else ((2048, 2048), 'RGBA')
        Image.new(mode, size).save(buf, format='PNG')
        raw = buf.getvalue()
    elif kind == 'empty':
        raw = b''
    elif kind == 'truncated':
        raw = raw[:len(raw) // 2]
    elif kind == 'missing-iend':
        raw = raw[:-12]
        kwargs = {'replacement_colors': 16}
    elif kind == 'bytes':
        kwargs = {'replacement_colors': 16, 'max_bytes': 1}
    elif kind in {'nan', 'inf', 'bound'}:
        kwargs = {'replacement_colors': {'nan': float('nan'), 'inf': float('inf'), 'bound': 257}[kind]}
    src.write_bytes(raw)
    with pytest.raises((OSError, ValueError)):
        prepare(src, out, **kwargs)
    assert not out.exists()
    assert src.read_bytes() == raw


@pytest.mark.parametrize('replacement_colors', [None, 16])
def test_reject_animated_png_without_dropping_frames(prepare, tmp_path, replacement_colors):
    source, out = tmp_path / 'animated.png', tmp_path / 'map.png'
    first = Image.new('RGB', (2048, 2048), (5, 7, 11))
    second = Image.new('RGB', (2048, 2048), (13, 17, 19))
    first.save(source, save_all=True, append_images=[second], duration=100)
    with Image.open(source) as animation:
        assert animation.n_frames == 2
        animation.seek(1)
        assert animation.getpixel((0, 0)) == (13, 17, 19)
    before = source.read_bytes()
    with pytest.raises(ValueError, match='animated PNG'):
        prepare(source, out, replacement_colors=replacement_colors)
    assert not out.exists() and source.read_bytes() == before


@pytest.mark.parametrize('depth', [8, 16])
@pytest.mark.parametrize('options', [(), ('--replacement-colors', '16')], ids=['exact', 'replacement'])
def test_png_sample_depth_in_both_cli_modes(tmp_path, depth, options):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    size = 2048
    low_bits = (0, 1, 2, 3, 0x7f)
    fmt = '>3B' if depth == 8 else '>3H'
    pixels = [(0x80, 0x50, 0x20)] * len(low_bits) if depth == 8 else [
        (0x8000 + low, 0x5000, 0x2000) for low in low_bits
    ]
    ihdr = struct.pack('>IIBBBBB', size, size, depth, 2, 0, 0, 0)
    rows = [b'\x00' + struct.pack(fmt, *pixel) * size for pixel in pixels]
    scanlines = b''.join(rows[i % len(rows)] for i in range(size))
    raw = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(scanlines)) + chunk(b'IEND', b'')
    source, out = tmp_path / 'source.png', tmp_path / 'map.png'
    source.write_bytes(raw)

    result = subprocess.run([sys.executable, str(HOOK), str(source), str(out), *options], capture_output=True, timeout=30)

    assert source.read_bytes() == raw
    if depth == 16:
        assert result.returncode != 0 and not out.exists()
        assert b'ValueError:' in result.stderr and b'bit depth 16' in result.stderr
    else:
        assert result.returncode == 0, result.stderr
        with Image.open(out) as image:
            assert image.size == (size, size)
            assert image.convert('RGB').tobytes() == bytes(pixels[0]) * (size * size)


@pytest.mark.parametrize('race', ['destination', 'source'])
def test_prepare_detects_race(prepare, rgb, tmp_path, monkeypatch, race):
    out = tmp_path / 'new.png'
    before = rgb.read_bytes()
    original = Image.Image.quantize

    def inject(image, *args, **kwargs):
        result = original(image, *args, **kwargs)
        if race == 'destination':
            out.hardlink_to(rgb)
        else:
            rgb.write_bytes(b'external mutation')
        return result

    monkeypatch.setattr(Image.Image, 'quantize', inject)
    with pytest.raises(FileExistsError if race == 'destination' else ValueError):
        prepare(rgb, out, replacement_colors=16)
    if race == 'destination':
        assert out.read_bytes() == rgb.read_bytes() == before
    else:
        assert not out.exists() and rgb.read_bytes() == b'external mutation'


def test_byte_threshold_is_inclusive(prepare, rgb, tmp_path):
    a, b, c = (tmp_path / f'{stem}.png' for stem in ('a', 'b', 'c'))
    count = prepare(rgb, a, replacement_colors=16)
    with pytest.raises(ValueError, match='exceed'):
        prepare(rgb, b, replacement_colors=16, max_bytes=count - 1)
    assert not b.exists()
    assert prepare(rgb, c, replacement_colors=16, max_bytes=count) == count
    assert a.read_bytes() == c.read_bytes()


def test_fresh_cli_refuses_default_loss_and_never_reuses_result(rgb, tmp_path):
    out = tmp_path / 'new.png'
    args = [sys.executable, str(HOOK), str(rgb), str(out)]
    bad = subprocess.run(args, capture_output=True, timeout=30)
    assert bad.returncode != 0 and not out.exists()
    good = subprocess.run([*args, '--replacement-colors', '16'], capture_output=True, timeout=30)
    assert good.returncode == 0 and int(good.stdout) == out.stat().st_size
    frozen = out.read_bytes()
    repeat = subprocess.run(args, capture_output=True, timeout=30)
    assert repeat.returncode != 0 and out.read_bytes() == frozen
