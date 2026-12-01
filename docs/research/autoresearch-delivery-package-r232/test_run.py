import numpy as np
import pytest

from run import compare, ground_index


def mesh(vertices, polygons, name='Terrain'):
    return {'name': name, 'face_geometry': {'vertices': vertices, 'polygons': polygons}}


def test_highest_interpolated_surface_and_missing_xy():
    ground = ground_index({'meshes': [mesh([(0, 0, 0), (4, 0, 4), (0, 4, 0),
                                           (0, 0, -2), (4, 0, -2), (0, 4, -2)],
                                          [(0, 1, 2), (3, 4, 5)])]})
    points = np.array([(1., 1., 1.), (0., 0., 0.), (5., 5., 20.)])
    clean = compare(ground, points, points)
    assert (clean['matched'], clean['p95_abs_m'], clean['alarm']) == (2, 0, True)
    lifted = compare(ground, points[:2], points[:2] + [0, 0, 1])
    assert (lifted['changed'], lifted['max_move_m'], lifted['p95_abs_m'], lifted['alarm']) == (2, 1, 1, True)
    assert compare(ground, points[:2], points[:2])['alarm'] is False
    miss = compare(ground, points[2:], points[2:])
    assert miss['matched'] == 0 and miss['p95_abs_m'] is None and miss['alarm']


def test_ground_refuses_nontriangles_and_not_a_collision_surface():
    points = [(0, 0, 10), (1, 0, 10), (0, 1, 10), (1, 1, 10)]
    with pytest.raises(ValueError, match='triangles'):
        ground_index({'meshes': [mesh(points, [(0, 1, 2, 3)])]})
    with pytest.raises(ValueError, match='projected'):
        ground_index({'meshes': [mesh(points, [(0, 1, 2)], 'UCX_Terrain')]})
