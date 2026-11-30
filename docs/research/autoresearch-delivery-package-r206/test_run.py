import io
import zlib

import pytest
from PIL import Image

from run import compare, recompress, replace_idat


def test_rgb_parity_and_perturbation():
    image = Image.new('RGB', (2, 2), (2, 3, 4))
    buf = io.BytesIO()
    image.save(buf, 'PNG', gamma=0.45)
    original = buf.getvalue()
    row = b'\x00' + b'\x02\x03\x04' * 2
    exact = replace_idat(original, zlib.compress(row * 2, level=0))
    assert exact != original
    compare(original, exact)
    changed = replace_idat(original, zlib.compress(row + row[:-1] + b'\x05'))
    with pytest.raises(ValueError, match='RGB samples'):
        compare(original, changed)
    result, options = recompress(exact)
    assert len(options) == 6
    assert len(result) < len(exact)
    compare(original, result)


def test_non_rgb_not_exercised():
    buf = io.BytesIO()
    Image.new('RGBA', (2, 2)).save(buf, 'PNG')
    data = buf.getvalue()
    assert recompress(data) == (data, {})
