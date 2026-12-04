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
