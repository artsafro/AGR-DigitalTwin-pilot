"""Round 199 harness tests: the clearance pair classifier on synthetic geometry (no Blender)."""
from pathlib import Path
import runpy

ns = runpy.run_path(str(Path(__file__).with_name('clearance_split.py')))
classify, inject, main = ns['classify'], ns['inject'], ns['main']
BAND = (0.005, 0.02)


def _quad(z, x0=0.0):
    return [[x0, 0, z], [x0 + 1, 0, z], [x0 + 1, 1, z], [x0, 1, z]]


def _mesh(name, quads, extra_polys=()):
    vertices, polygons = [], []
    for q in quads:
        polygons.append(list(range(len(vertices), len(vertices) + 4)))
        vertices += q
    return {'name': name, 'face_geometry': {'vertices': vertices, 'polygons': polygons + list(extra_polys)}}


def test_separate_pieces_of_one_mesh_are_inter_piece():
    res = classify([_mesh('A', [_quad(0), _quad(0.003)])], *BAND)
    assert res['bands']['below'] == {'cross_object': 0, 'inter_piece': 1, 'intra_piece': 0}
    assert res['left_after_best_per_piece'] == 1 and res['left_after_best_per_mesh'] == 0


def test_faces_of_two_meshes_are_cross_object():
    res = classify([_mesh('A', [_quad(0)]), _mesh('B', [_quad(0.003)])], *BAND)
    assert res['bands']['below']['cross_object'] == 1 and res['left_after_best_per_mesh'] == 1


def test_folded_piece_joined_by_a_strip_is_intra_piece():
    mesh = _mesh('A', [_quad(0), _quad(0.003)])
    mesh['face_geometry']['polygons'].append([1, 2, 6, 5])  # side strip joins both quads: one piece
    res = classify([mesh], *BAND)
    assert res['bands']['below']['intra_piece'] == 1 and res['left_after_best_per_piece'] == 0


def test_witnesses_move_the_expected_class():
    geo = [_mesh('A', [_quad(0, 0), _quad(0, 5)]), _mesh('B', [_quad(0, 10)])]
    base = classify(geo, *BAND)['bands']['below']
    w1 = classify(inject(geo, separate=False)[0], *BAND)['bands']['below']
    w2 = classify(inject(geo, separate=True)[0], *BAND)['bands']['below']
    assert w1['inter_piece'] > base['inter_piece'] and w1['cross_object'] == base['cross_object']
    assert w2['cross_object'] > base['cross_object'] and w2['inter_piece'] == base['inter_piece']
    assert geo[0]['face_geometry']['polygons'] == [[0, 1, 2, 3], [4, 5, 6, 7]]  # input not mutated


def test_refuses_existing_output(tmp_path):
    out = tmp_path / 'o.json'
    out.write_text('{}')
    assert main([str(tmp_path / 'x.zip'), 'npm', str(out)]) == 2
    assert out.read_text() == '{}'
