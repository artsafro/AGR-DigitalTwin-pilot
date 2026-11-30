from diagnose import discriminants, fans


def test_constructed_witnesses():
    rows = discriminants()
    assert rows['pinch'][0]['predecessor_ids'] == [2, 4]
    assert rows['pinch'][0]['claimed_edge'] == [0, 3]
    assert rows['pinch'][0]['indexed_fans'] == [[0], [1]]
    assert rows['pinch'][0]['coincident_boundary_ids'] == []
    assert rows['split_origin'][0]['coincident_boundary_ids'] == [5]
    assert rows['split_origin'][1]['coincident_boundary_ids'] == [0]
    assert rows['disjoint_sectors'][0]['claimed_edge'] is None


def test_fans_use_edges_not_position_or_shared_origin():
    faces = {7: (0, 1, 2), 8: (0, 2, 3), 9: (0, 4, 5), 10: (9, 4, 5)}
    assert fans(faces, {0}, 0, lambda v: v) == [[7, 8], [9]]
    assert fans(faces, {0, 9}, 0, lambda v: 0 if v == 9 else v) == [[7, 8], [9, 10]]
