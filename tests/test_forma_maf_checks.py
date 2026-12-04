"""New-case: fixed-view silhouette and local bend checks for Forma MAF."""
import math
from pathlib import Path

import numpy as np
import pytest

from tools.blender import forma_maf_checks as checks


def test_projection_distinguishes_layout_with_equal_bounds():
    # Two strips share a 4x4 envelope. Each strip has independently specified
    # triangles; a bbox-only checker would call the arrangements identical.
    triangles = [(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7)]
    row = [(0, 0), (4, 0), (4, 1), (0, 1), (0, 3), (4, 3), (4, 4), (0, 4)]
    crossed = [(0, 0), (1, 0), (4, 3), (4, 4), (0, 4), (0, 3), (3, 0), (4, 0)]
    project = lambda vertices, faces: checks.rasterize(vertices, faces, (0, 0, 4, 4), (80, 80))
    reference = project(crossed, triangles)
    assert checks.silhouette(project(row, triangles), reference, 0.8)["status"] == "fail"
    assert checks.silhouette(project(crossed, [f[::-1] for f in triangles]), reference, 0.8) == {
        "status": "pass", "iou": 1.0, "threshold": 0.8,
    }
    with pytest.raises(ValueError, match="outside"):
        project([(0, -0.01), *crossed[1:]], triangles)


def test_silhouette_threshold():
    candidate = np.array([[True, True]])
    reference = np.array([[True, False]])
    assert checks.silhouette(candidate, reference, 0.5)["status"] == "fail"
    assert checks.silhouette(candidate, reference, 0.49)["status"] == "pass"


def test_view_uses_fixed_frame_without_fit():
    faces = [(0, 1, 2), (0, 2, 3)]
    xyz = np.array([(0, 3, 0), (1, 3, 0), (1, 3, 1), (0, 3, 1)])
    view = {'u': [1, 0, 0], 'v': [0, 0, 1], 'bounds': [0, 0, 2, 1]}
    reference = np.array([[True, False]] * 5)
    assert checks.registered_view(xyz, faces, view, reference, 0.9)['status'] == 'pass'
    assert checks.registered_view(xyz + (1, 0, 0), faces, view, reference, 0.9)['status'] == 'fail'
    with pytest.raises(ValueError, match='orthonormal'):
        checks.registered_view(xyz, faces, {**view, 'v': view['u']}, reference, 0.9)


def test_bend_witness_checks_exported_edges_and_complete_span():
    # One hand-calculated 90° corner and one interior triangulation diagonal.
    p = [(0, 0, 0), (1, 0, 0), (1, 0, 1), (1, 1, 1), (2, 1, 1)]
    f = [(0, 1, 2), (1, 2, 3), (2, 3, 4)]
    assert checks.mesh_bend(p, f, [0, 1, 2, 3, 4], 15, 200)['status'] == 'fail'
    with pytest.raises(ValueError, match='complete span'):
        checks.mesh_bend(p, f, [0, 1, 2], 15, 200)
    with pytest.raises(ValueError, match='missing mesh edge'):
        checks.mesh_bend(p, f, [0, 1, 4, 3], 15, 10)


@pytest.mark.parametrize('step,status', [(10, 'pass'), (15, 'fail'), (20, 'fail')])
def test_exported_rings_measure_bend_not_radial_tessellation(step, status):
    # Square tube sections have 90° radial tessellation; the trajectory is a
    # different measurement, from equally spaced rings on a circular turn.
    points, faces, rings = [], [], []
    for i in range(8):
        phi = math.radians(step*i)
        rings.append(list(range(len(points), len(points)+4)))
        points.extend(((1+r)*math.cos(phi), z, (1+r)*math.sin(phi))
                      for r, z in [(-0.06, -0.06), (0.06, -0.06), (0.06, 0.06), (-0.06, 0.06)])
    for a,b in zip(rings, rings[1:]):
        for j in range(4):
            k=(j+1)%4
            faces.extend([(a[j], b[j], b[k]), (a[j], b[k], a[k])])
    row = checks.mesh_ring_bend(points, faces, rings, 15, 55)
    assert row['status'] == status and row['max_turn_deg'] == pytest.approx(step)
    with pytest.raises(ValueError, match='adjacent'):
        checks.mesh_ring_bend(points, faces, [rings[0], *rings[2:]], 15, 45)
    with pytest.raises(ValueError, match='invalid'):
        checks.mesh_ring_bend(points, faces, [rings[0], rings[0], *rings[1:]], 15, 45)


def test_route_and_skill_name_the_same_default():
    root = Path(__file__).resolve().parents[1]
    route = (root / 'routes/maf.md').read_text(encoding='utf-8')
    for token in ('Forma-Pipe', 'forma-3d@0.4.4', 'Blender', 'job report', '[D459]',
                  'tools.blender.forma_maf_handoff', 'tools.blender.forma_maf_checks'):
        assert token in route
    for mirror in ('.agents', '.claude'):
        text = (root / mirror / 'skills/model-maf/SKILL.md').read_text(encoding='utf-8')
        model = text.split('### Step 3', 1)[1].split('### Step 4', 1)[0]
        assert 'Forma' in model and 'routes/maf.md' in model and '[D459]' in model
    assert 'routes/maf.md' in (root / 'routes/site.md').read_text(encoding='utf-8') or (
        '(maf.md)' in (root / 'routes/site.md').read_text(encoding='utf-8'))


@pytest.mark.parametrize("degrees,status", [(10, "pass"), (15, "fail"), (30, "fail")])
def test_bend_local_turn(degrees, status):
    # A straight lead and four successive chords turning around the same axis.
    points = np.cumsum([(0, 0, 0), *[(math.cos(math.radians(n * degrees)), 0,
                                      math.sin(math.radians(n * degrees))) for n in range(5)]], axis=0)
    result = checks.bend(points, 15)
    assert result["status"] == status
    assert result["max_turn_deg"] == pytest.approx(degrees)
    assert result["segments"] == 5


@pytest.mark.parametrize("call", [
    lambda: checks.bend([], 15),
    lambda: checks.bend([(0, 0, 0), (1, 0, 0)], 15),
    lambda: checks.bend([(0, 0, 0), (0, 0, 0), (1, 0, 0)], 15),
    lambda: checks.bend([(0, 0, 0), (1, 0, 0), (2, 0, 0)], 15),
    lambda: checks.bend([(0, 0, 0), (1, 0, 0), (2, math.inf, 0)], 15),
    lambda: checks.bend([(0, 0, 0), (1, 0, 0), (2, 1, 0)], math.nan),
    lambda: checks.rasterize([], [], (0, 0, 1, 1), (10, 10)),
    lambda: checks.rasterize([(0, 0), (1, 0), (0, math.nan)], [(0, 1, 2)], (0, 0, 1, 1), (10, 10)),
    lambda: checks.rasterize([(0, 0), (1, 0), (0, 1)], [(0, 1, 2), (1, 2, -1)], (0, 0, 1, 1), (10, 10)),
    lambda: checks.silhouette(np.zeros((1, 1), bool), np.ones((1, 1), bool), 0.5),
    lambda: checks.silhouette(np.ones((1, 1), bool), np.ones((1, 1), bool), math.inf),
    lambda: checks.silhouette(np.ones((1, 1), bool), np.array([["1"]]), 0.5),
])
def test_invalid_geometry(call):
    with pytest.raises(ValueError):
        call()
