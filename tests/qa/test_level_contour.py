"""new-case: source-derived OKS setback and roof measurements (#2264)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest


def box(x0, x1, y0, y1, z0, z1):
    low = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    high = [(x, y, z1) for x, y, _ in low]
    faces = [low, high] + [[low[i-1], low[i], high[i], high[i-1]] for i in range(4)]
    return np.asarray([[a, b, c] for a, b, c, _ in faces] + [[a, c, d] for a, _, c, d in faces], float)


LOW = box(0, 10, 0, 10, 0, 10)
TOP = box(2, 8, 2, 8, 10, 12)
SOURCE = np.concatenate((LOW, TOP))


@pytest.mark.parametrize('dx', [0, 3, None])
def test_setback(dx):
    from tools.qa.level_contour import measure

    model = LOW if dx is None else np.concatenate((LOW, TOP + [dx, 0, 0]))
    facts = measure(SOURCE, model)
    assert facts['status'] == ('pass' if dx == 0 else 'fail')
    assert any(r['z_m'] < 10 and r['status'] == 'pass' for r in facts['levels'])
    upper = [r for r in facts['levels'] if r['z_m'] > 10]
    assert upper and all(r['status'] == ('pass' if dx == 0 else 'fail') for r in upper)
    if dx is None:
        assert upper[-1]['missing_loops'] == 1 and upper[-1]['iou'] == 0
    if dx == 3:
        assert upper[-1]['hausdorff_m'] == pytest.approx(3)


def test_roof_zones():
    from tools.qa.level_contour import measure

    top_raised = box(2, 8, 2, 8, 10, 13)
    facts = measure(SOURCE, np.concatenate((LOW, top_raised)))
    assert facts['status'] == 'fail'
    assert {r['source_top_m']: r['abs_dz_m'] for r in facts['roof_zones']} == {10: 0, 12: 1}
    assert facts['max_abs_dz_m'] == 1


PODIUM = box(0, 40, 0, 40, 0, 12)
TOWER = box(10, 30, 10, 30, 12, 30)
ROOF_SOURCE = np.concatenate((PODIUM, TOWER))


def upper_zone(facts):
    return next(row for row in facts['roof_zones'] if row['source_top_m'] == 30)


@pytest.mark.parametrize('kind,dz', [('penthouse', 4), ('raised_strip', 3)])
def test_roof_detects_local_raise(kind, dz):
    from tools.qa.level_contour import measure

    model = (np.concatenate((ROOF_SOURCE, box(24, 30, 24, 30, 30, 34))) if kind == 'penthouse' else
             np.concatenate((PODIUM, box(18, 30, 10, 30, 12, 30), box(10, 18, 10, 30, 12, 33))))
    for points in (None, [(20, 20)]):
        facts = measure(ROOF_SOURCE, model, roof_points=points)
        assert facts['roof_status'] == facts['status'] == 'fail'
        assert upper_zone(facts)['abs_dz_m'] == pytest.approx(dz)
        assert upper_zone(facts)['model_top_m'] == 30 + dz


def test_roof_detects_local_depression():
    from tools.qa.level_contour import measure

    model = np.concatenate((PODIUM, box(10, 30, 10, 24, 12, 30),
                            box(10, 24, 24, 30, 12, 30), box(24, 30, 24, 30, 12, 28)))
    facts = measure(ROOF_SOURCE, model, section_levels=[6, 20])
    assert all(row['status'] == 'pass' for row in facts['levels'])
    assert facts['roof_status'] == 'fail'
    zone = upper_zone(facts)
    assert zone['abs_dz_m'] == pytest.approx(2, abs=1e-6)
    assert zone['model_top_m'] == 30
    assert zone['model_min_top_m'] == pytest.approx(28, abs=1e-6)


@pytest.mark.parametrize('outside_top', [30, 34])
def test_roof_rejects_extra_upper_geometry(outside_top):
    from tools.qa.level_contour import measure

    model = np.concatenate((ROOF_SOURCE, box(33, 33.05, 33, 33.05, 29, outside_top)))
    facts = measure(ROOF_SOURCE, model, section_levels=[6, 20], roof_points=[(20, 20)])
    assert all(row['status'] == 'pass' for row in facts['levels'])
    assert upper_zone(facts)['status'] == 'pass'
    assert facts['status'] == facts['roof_status'] == 'fail'
    assert 'outside_top_plan' in facts['roof_envelope']['reasons']
    assert ('above_source_top' in facts['roof_envelope']['reasons']) == (outside_top == 34)


def test_roof_requires_coverage():
    from tools.qa.level_contour import measure

    # Only the roof and outer walls remain; a 1 m² gap has no lower face either.
    cap = np.concatenate([box(x0, x1, y0, y1, 12, 30)[[1, 7]]
                          for x0, x1, y0, y1 in [(10, 30, 10, 26), (10, 30, 27, 30),
                                                  (10, 26, 26, 27), (27, 30, 26, 27)]])
    model = np.concatenate((TOWER[list(range(2, 6)) + list(range(8, 12))], cap))
    zone = upper_zone(measure(ROOF_SOURCE, model, section_levels=[20]))
    assert zone['status'] == 'fail'
    assert zone['missing_area_m2'] == pytest.approx(1)
    assert zone['abs_dz_m'] is None


def gable(eave_dz: float = 0, alternate=False):
    """Closed 40 m square body; ridge runs along Y at X=20, Z=16."""
    near = [(0, 0, 0), (40, 0, 0), (40, 0, 10), (20, 0, 16), (0, 0, 10 + eave_dz)]
    if eave_dz or alternate:
        # Keep the original pitch near the ridge; change only the low half of one slope.
        near.insert(-1, (10, 0, 13))
    far = [(x, 40, z) for x, _, z in near]
    faces = [(ring[0], ring[i], ring[i + 1]) for ring in (near, far) for i in range(1, len(near) - 1)]
    for i in range(len(near)):
        j = (i + 1) % len(near)
        a, b, c, d = near[i], near[j], far[j], far[i]
        if alternate:
            a, b, c, d = b, c, d, a
        faces.extend(((a, b, c), (a, c, d)))
    return np.asarray(faces, dtype=float)


def _run_roof_cli(tmp_path, reference, candidate):
    source, model, report = [tmp_path / name for name in ('s.npy', 'm.npy', 'r.json')]
    np.save(source, reference)
    np.save(model, candidate)
    script = Path(__file__).resolve().parents[2] / 'tools/qa/level_contour.py'
    run = subprocess.run([sys.executable, str(script), str(source), str(model), '--out', str(report)],
                         capture_output=True, text=True, check=False)
    assert run.returncode in (0, 1), run.stderr
    return run.returncode, json.loads(report.read_text(encoding='utf-8'))


@pytest.mark.parametrize('eave_dz', [0, 0.25, -0.25])
def test_cli_pitched_roof(tmp_path, eave_dz):
    exit_code, facts = _run_roof_cli(tmp_path, gable(), gable(eave_dz))
    assert facts['level_selection'] == 'source_mesh'
    assert [row['status'] for row in facts['levels']] == ['pass', 'pass']
    assert facts['roof_envelope']['status'] == 'pass'
    status = 'fail' if eave_dz else 'pass'
    assert sum(row['footprint_area_m2'] for row in facts['roof_zones']) == pytest.approx(1600), facts
    assert all(row['missing_area_m2'] == 0 for row in facts['roof_zones'])
    assert facts['max_abs_dz_m'] == pytest.approx(abs(eave_dz), abs=3e-6)
    assert {reason for row in facts['roof_zones'] for reason in row['reasons']} == (
        {'roof_height'} if eave_dz else set())
    assert facts['roof_status'] == facts['status'] == status
    assert exit_code == int(bool(eave_dz))


def _off_grid(tris, theta, translation):
    c, s = np.cos(theta), np.sin(theta)
    return tris @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) + translation


@pytest.mark.parametrize('theta', [0.35, 0.7])
@pytest.mark.parametrize('eave_dz', [0, 0.25])
def test_cli_pitched_off_grid_retessellation(tmp_path, theta, eave_dz):
    shift = [0.1234, 0.5678, 0]
    source = _off_grid(gable(), theta, shift)
    model = _off_grid(gable(eave_dz, alternate=True), theta, shift)
    exit_code, facts = _run_roof_cli(tmp_path, source, model)
    zones = facts['roof_zones']
    assert [row['status'] for row in facts['levels']] == ['pass', 'pass']
    assert facts['roof_envelope']['status'] == 'pass'
    assert exit_code == int(bool(eave_dz)), zones
    assert facts['roof_status'] == ('fail' if eave_dz else 'pass')
    assert sum(row['footprint_area_m2'] for row in zones) == pytest.approx(1600)
    assert all(row['missing_area_m2'] == 0 for row in zones)
    assert min(row['model_min_top_m'] for row in zones) == pytest.approx(10, abs=3e-6)
    assert facts['max_abs_dz_m'] == pytest.approx(eave_dz, abs=3e-6)


@pytest.mark.parametrize(('cap_top', 'flat_area'), [(14, 50 / 3), (15, 25)])
def test_cli_pitched_off_grid_mixed_cap(tmp_path, cap_top, flat_area):
    def mesh():
        return _off_grid(np.concatenate((gable(), box(10, 15, 10, 15, 10, cap_top))),
                         0.45, [250.2133, -613.1141, 100.37])

    exit_code, facts = _run_roof_cli(tmp_path, mesh(), mesh())
    zones = facts['roof_zones']
    assert all(row['status'] == 'pass' for row in facts['levels'])
    assert facts['roof_envelope']['status'] == 'pass'
    assert exit_code == 0, zones
    assert facts['roof_status'] == 'pass'
    flat = [row for row in zones if row['source_top_m'] == pytest.approx(cap_top + 100.37)]
    assert 0 < len(flat) < len(zones)
    assert sum(row['footprint_area_m2'] for row in flat) == pytest.approx(flat_area)
    assert sum(row['footprint_area_m2'] for row in zones) == pytest.approx(1600)
    assert all(row['missing_area_m2'] == 0 for row in zones)
    assert facts['max_abs_dz_m'] == pytest.approx(0, abs=3e-6)


_REVIEW_SHIFT_XY = (-46363.556349963656, -23637.798469262827)


@pytest.mark.parametrize(('shift_xy', 'alternate', 'eave_dz'), [
    (_REVIEW_SHIFT_XY, True, 0),
    (_REVIEW_SHIFT_XY, False, 0),
    ((0, 0), True, 0),
    ((250.2133, -613.1141), True, 0),
    (_REVIEW_SHIFT_XY, True, 0.25),
], ids=['review', 'same-tessellation', 'local', 'small-shift', 'raised-eave'])
def test_cli_georeferenced_mixed_roof(tmp_path, shift_xy, alternate, eave_dz):
    cap_top = 14.182572589036837
    cap = box(10, 15, 10, 15, 10, cap_top)

    def mesh(eave=0, alternate=False):
        return _off_grid(np.concatenate((gable(eave, alternate=alternate), cap)),
                         0.2095710962952948, [*shift_xy, 100.37])

    exit_code, facts = _run_roof_cli(tmp_path, mesh(), mesh(eave_dz, alternate))
    zones = facts['roof_zones']
    assert facts['level_selection'] == 'source_mesh'
    assert [row['status'] for row in facts['levels']] == ['pass'] * 5
    assert facts['roof_envelope']['status'] == 'pass'
    flat = [row for row in zones if row['source_top_m'] == pytest.approx(cap_top + 100.37, abs=3e-6)]
    assert 0 < len(flat) < len(zones)
    assert sum(row['footprint_area_m2'] for row in flat) == pytest.approx((cap_top - 13) * 5 / 0.3)
    assert sum(row['footprint_area_m2'] for row in zones) == pytest.approx(1600, abs=1e-5)
    # The internal numerical origin must not change the public world XY witness.
    xy = np.array([row['xy_m'] for row in zones])
    local_xy = _off_grid(np.column_stack((xy - shift_xy, np.zeros(len(xy)))), -0.2095710962952948, 0)
    assert ((local_xy[:, :2] > 0) & (local_xy[:, :2] < 40)).all()
    assert all(row['missing_area_m2'] == 0 for row in zones)
    assert min(row['model_min_top_m'] for row in zones) >= 110.37 - 3e-6, zones
    assert facts['max_abs_dz_m'] == pytest.approx(eave_dz, abs=3e-6)
    assert exit_code == int(bool(eave_dz)), zones
    assert facts['status'] == facts['roof_status'] == ('fail' if eave_dz else 'pass')


def test_pitched_off_grid_identical():
    from tools.qa.level_contour import measure

    for theta in (0.1, 0.2, 0.3, 0.45, 0.7, 1.2):
        c, s = np.cos(theta), np.sin(theta)
        rotation = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        geom = gable() @ rotation + [250.2133, -613.1141, 100.37]
        facts = measure(geom, geom[::-1, ::-1])
        assert facts['status'] == facts['roof_status'] == 'pass', (theta, facts)
        assert all(r['missing_area_m2'] == 0 for r in facts['roof_zones'])


def test_pitched_off_grid_generated_crossings():
    from tools.qa.level_contour import measure

    rng = np.random.default_rng(2290)
    for theta, height, xy in zip(rng.uniform(0.02, 1.52, 24), rng.uniform(13.25, 14.4, 24),
                                 rng.uniform(-5e5, 5e5, (24, 2))):
        shift = [*xy, 100.37]
        source = _off_grid(gable(), theta, shift)
        cap = box(10, 15, 10, 15, 10, height)
        mixed = _off_grid(np.concatenate((gable(), cap)), theta, shift)
        equivalent = _off_grid(np.concatenate((gable(alternate=True), cap)), theta, shift)
        changed = _off_grid(np.concatenate((gable(0.25, alternate=True), cap)), theta, shift)
        for ref, cand, dz in ((source, _off_grid(gable(alternate=True), theta, shift), 0),
                              (mixed, mixed[::-1, ::-1], 0), (mixed, equivalent, 0),
                              (mixed, changed, 0.25)):
            facts = measure(ref, cand, section_levels=[105.37])
            zones = facts['roof_zones']
            assert facts['roof_status'] == ('fail' if dz else 'pass'), (theta, height, zones)
            assert sum(row['footprint_area_m2'] for row in zones) == pytest.approx(1600, abs=1e-5)
            assert all(row['missing_area_m2'] == 0 for row in zones)
            assert facts['max_abs_dz_m'] == pytest.approx(dz, abs=3e-6)


@pytest.mark.parametrize('seed', range(4))
def test_pitched_order_repeat_reset(seed):
    from tools.qa.level_contour import measure

    rotation = np.array([[0.8, -0.6, 0], [0.6, 0.8, 0], [0, 0, 1]])
    order = np.random.default_rng(seed).permutation(len(gable()))
    source = gable()[order] @ rotation
    for signed_limit in (0.2, -0.2, 0.2):
        facts = measure(source, gable(signed_limit, alternate=True)[::-1, ::-1] @ rotation)
        assert facts['roof_status'] == 'fail'
        assert facts['max_abs_dz_m'] == pytest.approx(0.2, abs=3e-6)
    for dz in (0.19, -0.19, 0):
        facts = measure(source, gable(dz, alternate=True)[::-1, ::-1] @ rotation)
        assert facts['roof_status'] == 'pass'
        assert facts['max_abs_dz_m'] == pytest.approx(abs(dz), abs=3e-6)


@pytest.mark.parametrize('eave_dz', [0, 0.25, -0.25])
def test_pitched_with_flat_cap(eave_dz):
    from tools.qa.level_contour import measure

    cap = box(10, 15, 10, 15, 10, 15)
    ref = np.concatenate((gable(), cap))
    cand = np.concatenate((gable(eave_dz), cap))
    facts = measure(ref, cand, section_levels=[5, 11])
    zones = facts['roof_zones']
    assert zones[0]['source_top_m'] == 15 and zones[0]['footprint_area_m2'] == 25
    assert sum(row['footprint_area_m2'] for row in zones) == pytest.approx(1600)
    assert facts['max_abs_dz_m'] == pytest.approx(abs(eave_dz), abs=3e-6)
    assert facts['roof_status'] == ('fail' if eave_dz else 'pass')


@pytest.mark.parametrize('georeferenced_mixed', [False, True], ids=['plain', 'georeferenced-mixed'])
def test_pitched_requires_coverage(georeferenced_mixed):
    from tools.qa.level_contour import measure

    source = gable()
    # Drop the floor and the left roof slope while retaining the closed wall section at Z=5.
    model = np.delete(source, [6, 7, 12, 13], axis=0)
    probe_z, missing_area = 5, 800
    if georeferenced_mixed:
        cap = box(10, 15, 10, 15, 10, 14.182572589036837)
        source, model = [_off_grid(np.concatenate((mesh, cap)), 0.2095710962952948,
                                   [*_REVIEW_SHIFT_XY, 100.37]) for mesh in (source, model)]
        probe_z, missing_area = 105.37, 775  # The cap supplies its full 25 m².
    facts = measure(source, model, section_levels=[probe_z])
    assert facts['levels'][0]['status'] == 'pass'
    assert facts['roof_status'] == 'fail'
    assert sum(r['missing_area_m2'] for r in facts['roof_zones']) == pytest.approx(missing_area)
    assert all('missing_roof_coverage' in r['reasons'] for r in facts['roof_zones'] if r['missing_area_m2'])


def test_pitched_small_facets_and_extra_top_geometry():
    from tools.qa.level_contour import measure

    source = gable() * [0.025, 0.025, 1]
    model = np.concatenate((source, box(2, 2.1, 2, 2.1, 15, 16)))
    facts = measure(source, model, section_levels=[5])
    assert facts['levels'][0]['status'] == 'pass'
    assert len(facts['roof_zones']) == 4
    assert all(r['status'] == 'pass' and r['footprint_area_m2'] == pytest.approx(0.25)
               for r in facts['roof_zones'])
    assert facts['status'] == facts['roof_status'] == 'fail'
    assert facts['roof_envelope']['reasons'] == ['outside_top_plan']


def test_roof_sloped_extrema():
    from tools.qa.level_contour import measure

    cap = box(24, 29, 24, 29, 30, 31)
    cap[:, :, 2] += np.where(cap[:, :, 2] == 31, (cap[:, :, 0] - 24) / 5, 0)
    zone = upper_zone(measure(ROOF_SOURCE, np.concatenate((ROOF_SOURCE, cap))))
    assert zone['abs_dz_m'] == pytest.approx(2)
    assert zone['model_top_m'] == pytest.approx(32)


def test_roof_clip_can_overlap_one_arm_and_touch_another():
    from tools.qa.level_contour import measure

    left = box(0, 2, 0, 6, 0, 8)
    base = box(2, 4, 0, 2, 0, 8)
    right = box(4, 6, 0, 6, 0, 8)
    source = np.concatenate((left, base, right))
    # Clipping this triangle against the U-shaped roof yields both a polygon
    # at the left arm and an isolated line touching the uncovered right arm.
    bridge = np.array([[(1, 3, 8), (4, 3, 8), (4, 5, 8)]])
    result = measure(source, np.concatenate((left, base, bridge)), section_levels=[4])
    assert result['roof_status'] == 'fail'
    assert result['roof_zones'][0]['missing_area_m2'] == pytest.approx(12)


def test_roof_strict_boundary_and_reset():
    from tools.qa.level_contour import Limits, measure

    # Rotate away from the world axes and permute/reverse the input faces.
    transform = np.array([[0.8, -0.6, 0], [0.6, 0.8, 0], [0, 0, 1]])
    source = ROOF_SOURCE @ transform
    limits = Limits(max_roof_dz_m=0.25)
    for x in (11, 16, 21, 26):
        for y in (11, 16, 21, 26):
            island = box(x, x + 0.15, y, y + 0.15, 30, 30.25) @ transform
            model = np.concatenate((source, island))[::-1, ::-1]
            facts = measure(source, model, limits=limits, section_levels=[6, 20])
            assert upper_zone(facts)['status'] == 'fail'
            assert upper_zone(facts)['abs_dz_m'] == pytest.approx(0.25)
    assert measure(source, source, limits=limits)['status'] == 'pass'


def test_roof_area_overlays_reject_collapsed_linework_as_coverage():
    from tools.qa.level_contour import measure

    # Union of these two snapped upper triangles produces mixed-dimensional
    # output in GEOS. Their collapsed edges cannot enter later area overlays.
    xy = np.array([[(3, 9), (6, 4), (10, 11)], [(11, 4), (6, 3), (3, 6)]]) / 10000
    thin = np.concatenate((xy, np.array([[[7]] * 3, [[6]] * 3])), axis=2)
    source = np.concatenate((box(2, 6, -2, 2, 0, 4), thin))
    facts = measure(source, source, section_levels=[2])
    assert facts['status'] == 'pass'
    assert len(facts['roof_zones']) == 1
    assert facts['roof_zones'][0]['source_top_m'] == 4


@pytest.mark.parametrize('bad', [np.empty((0, 3, 3)), SOURCE[:, :2],
                                 np.full_like(SOURCE, np.nan), np.full_like(SOURCE, np.inf)])
def test_invalid_geometry(bad):
    from tools.qa.level_contour import measure

    with pytest.raises(ValueError):
        measure(SOURCE, bad)


def test_threshold_boundary():
    from tools.qa.level_contour import Limits, measure

    result = measure(SOURCE, SOURCE + [1, 0, 0], limits=Limits(min_iou=0, max_hausdorff_m=1))
    assert result['status'] == 'fail'
    assert all(row['status'] == 'fail' for row in result['levels'])


def test_order_repeat_reset():
    from tools.qa.level_contour import measure

    ref = measure(SOURCE, SOURCE)
    for seed in range(6):
        permuted = SOURCE[np.random.default_rng(seed).permutation(len(SOURCE)), ::-1]
        assert measure(SOURCE, LOW)['status'] == 'fail'
        assert measure(permuted, SOURCE)['levels'] == ref['levels']
        assert measure(SOURCE, permuted)['status'] == 'pass'


def test_cli_no_clobber(tmp_path):
    source, model = tmp_path / 'source.npy', tmp_path / 'model.npy'
    np.save(source, SOURCE)
    np.save(model, SOURCE)
    before = source.read_bytes()
    script = Path(__file__).resolve().parents[2] / 'tools/qa/level_contour.py'
    alias = tmp_path / 'alias.npy'
    alias.hardlink_to(source)
    run = subprocess.run([sys.executable, str(script), str(source), str(model), '--out', str(alias)],
                         capture_output=True, text=True, check=False)
    assert run.returncode and 'exists' in run.stderr
    assert source.read_bytes() == alias.read_bytes() == before


def test_cli_typical_only_and_stale_plan(tmp_path):
    source, model, plan, report = [tmp_path / n for n in ('s.npy', 'm.npy', 'plan.json', 'r.json')]
    np.save(source, SOURCE)
    np.save(model, LOW)
    plan.write_text(json.dumps({'source_readback_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                                'section_levels': [5], 'typical_scope': [0, 10]}), encoding='utf-8')
    script = Path(__file__).resolve().parents[2] / 'tools/qa/level_contour.py'
    command = [sys.executable, str(script), str(source), str(model), '--plan', str(plan), '--out', str(report)]
    assert subprocess.run(command, capture_output=True, check=False).returncode == 0
    facts = json.loads(report.read_text(encoding='utf-8'))
    assert facts['scope'] == 'typical_only' and facts['roof_status'] == 'out_of_scope'
    report.unlink()
    np.save(source, SOURCE + [1, 0, 0])
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    assert result.returncode == 2 and 'bind the source' in result.stderr and not report.exists()


@pytest.mark.parametrize('points', [[(5, 5), (5, 5)], [(5, 5), (1,)],
                                   [(5, 5), (float('nan'), 2)], [(5, 5), (2, float('inf'))]])
def test_invalid_roof_plan(points):
    from tools.qa.level_contour import measure

    with pytest.raises(ValueError, match='roof probes'):
        measure(SOURCE, SOURCE, roof_points=points)


def test_cli_duplicate_inputs(tmp_path):
    from tools.qa.level_contour import main

    source, alias, report = [tmp_path / n for n in ('s.npy', 'alias.npy', 'r.json')]
    np.save(source, SOURCE)
    before = source.read_bytes()
    alias.hardlink_to(source)
    with pytest.raises(SystemExit) as exc:
        main([str(source), str(alias), '--out', str(report)])
    assert exc.value.code == 2 and not report.exists()
    assert source.read_bytes() == alias.read_bytes() == before


@pytest.mark.parametrize('race', ['changed_input', 'competing_writer'])
def test_cli_rejects_publication_race(tmp_path, monkeypatch, race):
    from tools.qa import level_contour

    source, model, report = [tmp_path / n for n in ('s.npy', 'm.npy', 'r.json')]
    np.save(source, SOURCE)
    np.save(model, SOURCE)
    before = source.read_bytes()
    real_measure = level_contour.measure

    def observed_measure(*args, **kwargs):
        facts = real_measure(*args, **kwargs)
        if race == 'changed_input':
            np.save(model, LOW)
        else:
            report.hardlink_to(source)
        return facts

    monkeypatch.setattr(level_contour, 'measure', observed_measure)
    with pytest.raises(SystemExit) as exc:
        level_contour.main([str(source), str(model), '--out', str(report)])
    assert exc.value.code == 2 and source.read_bytes() == before
    if race == 'changed_input':
        assert not report.exists()
        np.testing.assert_array_equal(np.load(model), LOW)
    else:
        assert report.samefile(source) and report.read_bytes() == before
