"""Texture preparation contract for the copy-only Moskovsky v001 hook."""
from io import BytesIO
from pathlib import Path
from runpy import run_path

import pytest
from PIL import Image


@pytest.fixture
def prepare():
    hook = Path(__file__).resolve().parents[1] / 'jobs/moskovsky-sosh1200/2233/hooks/prepare_map.py'
    return run_path(str(hook))['prepare_map']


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
        assert 1 < len(actual.getcolors(16)) <= 16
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


@pytest.mark.parametrize('kind', ['empty', 'truncated', 'small', 'rgba', 'nan', 'inf', 'bound', 'bytes', 'too-many-colors'])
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
    elif kind == 'bytes':
        kwargs = {'replacement_colors': 16, 'max_bytes': 1}
    elif kind in {'nan', 'inf', 'bound'}:
        kwargs = {'replacement_colors': {'nan': float('nan'), 'inf': float('inf'), 'bound': 257}[kind]}
    src.write_bytes(raw)
    with pytest.raises((OSError, ValueError)):
        prepare(src, out, **kwargs)
    assert not out.exists()
    assert src.read_bytes() == raw
