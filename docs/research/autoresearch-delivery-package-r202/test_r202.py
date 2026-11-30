from run import observe


def test_return_traces_and_witnesses():
    verts = [[0, 0, 0], [4, 0, 0], [4, 4, 0], [0, 4, 0],
             [0, 0, -1.25], [4, 0, -1.25], [4, 4, -1.25], [0, 4, -1.25]]
    polys = [[0, 1, 2], [0, 2, 3], [1, 0, 4], [1, 4, 5], [2, 1, 5], [2, 5, 6],
             [3, 2, 6], [3, 6, 7], [0, 3, 7], [0, 7, 4]]

    def result(faces):
        return observe({'name': 'Test_Ground', 'face_geometry': {'vertices': verts, 'polygons': faces}})

    clean, missing, duplicate, malformed = (result(f) for f in
        (polys, polys[:2] + polys[4:], polys + polys[:1], [[0, 1, 999]]))
    assert (clean['status'], clean['measured']) == ('pass', 1.25)
    assert (missing['status'], missing['measured']) == ('fail', 0.0)
    assert duplicate['status'] == 'fail' and duplicate['measured'] is None
    assert duplicate['boundary']['imbalanced_vertices'] == 2
    assert duplicate['boundary']['incident_top_edge_counts'][3] == 1
    assert 'boundary_rings' not in malformed['return_lines']
    assert malformed['status'] == 'fail' and malformed['measured'] is None


def test_projected_ray_witness_retains_distinct_elevations():
    from witness import witness

    mesh = {'name': 'Test_Ground', 'face_geometry': {
        'vertices': [[0, 0, 0], [2, 0, 0], [0, 2, 0], [0, -1, 0], [1, 0, 1]],
        'polygons': [[0, 1, 2], [0, 3, 4]],
    }}
    result = witness(mesh)
    assert result is not None
    assert result['abs_angle_rad'] == 0
    assert result['overlap_xy_m'] == 1
    assert result['separation_at_overlap_end_z_m'] == 1
    assert result['incident_faces_pv'] == [1]
    assert result['incident_faces_vw'] == [0]
