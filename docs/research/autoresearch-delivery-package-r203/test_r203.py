"""#203 harness self-test on constructed meshes (no Blender): scan, classify and C1 controls."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

RING = [0, 1, 2, 3, 4, 5]
VERTS = [(0, 0, 0), (8, 0, 0), (8, 2, 0), (8, 4, 0), (0, 4, 0), (0, 2, 0),
         (1, 2, 0), (2.5, 2, 0), (4, 2, 0), (5.5, 2, 0), (7, 2, 0), (2.5, 2, -0.3), (5.5, 2, -0.3)]
VERTS += [(x, y, z - 1.25) for x, y, z in (VERTS[i] for i in RING)]
SURF = [[5, 6, 7, 8, 9, 10, 2, 3, 4], [0, 1, 2, 10, 12, 8, 11, 6, 5]]
RISERS = [[6, 7, 11], [7, 8, 11], [8, 9, 12], [9, 10, 12]]
SKIRT = [[RING[(k + 1) % 6], a, 13 + k, 13 + (k + 1) % 6] for k, a in enumerate(RING)]


def mesh(polys):
    return {'name': 'x_Ground', 'face_geometry': {'vertices': [list(v) for v in VERTS], 'polygons': polys}}


def test_step_clean_is_refused_by_production_and_measured_by_c1():
    m = mesh(SURF + RISERS + SKIRT)
    row = core.analyse(m)
    assert row['production'] == ['fail', 0.0]
    assert row['c1_identity'] == row['production']
    assert row['c1'] == ['ok', 1.25]
    assert row['overlap_classes'] == {'riser_closed/two_sided': 2}


def test_c1_keeps_known_bad_controls_failing():
    assert core.analyse(mesh(SURF + RISERS + SKIRT[1:]))['c1'] == ['ok', 0.0]
    assert core.analyse(mesh(SURF + RISERS[:1] + RISERS[2:] + SKIRT))['c1'] == ['fail', 0.0]


def test_scan_reports_every_overlap_not_only_the_first():
    m = mesh(SURF + RISERS + SKIRT)['face_geometry']
    top = core.top_faces(m)
    boundary, _ = core.top_boundary(m['polygons'], top)
    assert len(core.scan(m['vertices'], boundary)['overlap']) == 2
