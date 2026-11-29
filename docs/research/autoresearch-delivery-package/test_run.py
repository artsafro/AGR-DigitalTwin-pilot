from pathlib import Path
import runpy

import pytest

restore = runpy.run_path(str(Path(__file__).with_name('run.py')))['restore']


@pytest.mark.parametrize('damaged', [{'body': b'wrong'}, {}, {'body': b'oks', 'extra': b'x'}])
def test_refuses_drifted_survivor(damaged):
    with pytest.raises(ValueError):
        restore(damaged, {'body': b'oks', 'ground': b'approved'}, 'ground')


def test_refuses_wrong_donor_member():
    with pytest.raises(ValueError):
        restore({'body': b'oks'}, {'body': b'oks', 'foreign': b'other'}, 'ground')


def _box(x0, size=1.0):
    v = [(x0 + dx * size, x0 + dy * size, x0 + dz * size) for dx in (0, 1) for dy in (0, 1) for dz in (0, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return v, f


def test_round197_split_counts_crossings_between_pieces_as_inter():
    # Two boxes sunk 0.5 m into each other: separate pieces, one mesh. The unchanged counter
    # finds crossings with all candidate pairs and none when only same-piece pairs are tested.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
    from twinqa.geometry.topology import count_defects
    va, fa = _box(0.0)
    vb, fb = _box(0.5)
    verts = va + vb
    polys = [list(p) for p in fa] + [[i + 8 for i in p] for p in fb]
    piece = [0] * 6 + [1] * 6
    every = [(a, b) for a in range(12) for b in range(12) if a != b]
    total = count_defects(verts, polys, candidate_pairs=every)['self_intersections']
    intra = count_defects(verts, polys, candidate_pairs=[(a, b) for a, b in every
                                                         if piece[a] == piece[b]])['self_intersections']
    assert total > 0 and intra == 0


@pytest.mark.parametrize('script', ['decompose.py', 'topo_breakdown.py'])
def test_round197_refuses_existing_or_aliasing_output(tmp_path, script):
    import subprocess
    import sys
    zip_path = tmp_path / 'a.zip'
    zip_path.write_bytes(b'PK')
    for out in (zip_path, tmp_path / 'exists.json'):
        out.write_bytes(out.read_bytes() if out.exists() else b'{}')
        proc = subprocess.run([sys.executable, str(Path(__file__).with_name(script)), str(zip_path), str(out)],
                              capture_output=True, text=True)
        assert proc.returncode == 2 and 'refuse' in proc.stdout
    assert zip_path.read_bytes() == b'PK'


def test_restores_only_the_pinned_missing_member():
    complete = {'ground': b'approved', 'body': b'oks'}
    partial = {'body': b'oks'}
    assert restore(partial, complete, 'ground') == complete
    assert partial == {'body': b'oks'}
