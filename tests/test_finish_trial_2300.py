"""Exercise the shared client command and its native-copy boundary."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from dt_ai.core.blender_runner import blender_executable, run_blender


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(tmp_path, *args):
    return subprocess.run(
        [sys.executable, '-m', 'dt_ai.cli.agr', 'finish-trial', 'request.json',
         '--out', 'v002', *args], cwd=tmp_path, capture_output=True, encoding='utf-8', timeout=180,
    )


def request(tmp_path, scene):
    packet = {
        'scene': scene.name,
        'scene_sha256': sha(scene),
        'body_acceptance_ref': 'Fixture review: original body accepted',
        'region': {
            'exterior_evidence_ref': 'Fixture front elevation / outward face A',
            'face_indices': [0], 'normal_xy': [0, -1], 'depth_m': 0,
            'bounds_m': [0.2, 1.4, 0.2, 1.4],
        },
        'finish_source': {'status': 'unknown'},
        'trial_authorization_ref': 'Fixture owner: explicitly try brick on A',
        'trial': {'tile_mm': [280, 85], 'joint_mm': 10, 'alternate_phase_fraction': 0.5,
                  'color_srgb': [105, 63, 67], 'color_ref': 'Fixture digital swatch'},
    }
    (tmp_path / 'request.json').write_text(json.dumps(packet), encoding='utf-8')
    return packet


def test_ordinary_route_refuses_before_working_ids_acceptance(tmp_path):
    scene = tmp_path / 'accepted.blend'
    scene.write_bytes(b'not launched')
    request(tmp_path, scene)
    result = command(tmp_path, '--blender', 'not-installed')
    assert result.returncode == 2
    assert 'working ID acceptance required' in result.stderr
    assert not (tmp_path / 'v002').exists()


def test_experiment_is_not_a_gate1_waiver(tmp_path, monkeypatch):
    scene = tmp_path / 'accepted.blend'
    scene.write_bytes(b'not launched')
    request(tmp_path, scene)
    monkeypatch.delenv('AGR_JOB', raising=False)
    result = command(tmp_path, '--experiment', '--blender', 'not-installed')
    assert result.returncode == 2 and 'Gate 1' in result.stderr
    assert not (tmp_path / 'v002').exists()


@pytest.mark.parametrize('kind', ['pending', 'local_trial_only', 'stale_scene', 'missing_approval'])
def test_ordinary_route_rejects_nonacceptance_receipts(tmp_path, kind):
    scene = tmp_path / 'accepted.blend'
    scene.write_bytes(b'not launched')
    packet = request(tmp_path, scene)
    ids = {'status': 'working_ids_accepted', 'scene_sha256': packet['scene_sha256'], 'approval_ref': 'Owner: yes'}
    if kind == 'stale_scene':
        ids['scene_sha256'] = '0' * 64
    elif kind == 'missing_approval':
        ids.pop('approval_ref')
    else:
        ids['status'] = kind
    (tmp_path / 'id-review.json').write_text(json.dumps(ids), encoding='utf-8')
    result = command(tmp_path, '--working-ids-receipt', 'id-review.json', '--blender', 'not-installed')
    assert result.returncode == 2
    assert 'working ID acceptance required for this exact scene' in result.stderr
    assert not (tmp_path / 'v002').exists()


@pytest.fixture
def native_scene(tmp_path, admitted_writer_fixture, monkeypatch):
    import shutil

    checkout = admitted_writer_fixture
    root = Path(__file__).resolve().parents[1]
    shutil.copytree(root / 'src/dt_ai', checkout / 'src/dt_ai', ignore=shutil.ignore_patterns('__pycache__'))
    rel = Path('tools/materials/finish_trial_blender.py')
    (checkout / rel).parent.mkdir(parents=True)
    shutil.copyfile(root / rel, checkout / rel)
    for name in ('pyproject.toml', 'uv.lock'):
        shutil.copyfile(root / name, checkout / name)
    monkeypatch.setenv('PYTHONPATH', str(checkout / 'src'))
    monkeypatch.setenv('UV_PROJECT_ENVIRONMENT', str(Path(sys.executable).parents[1]))
    if not Path(blender_executable()).is_file():
        pytest.skip('requires native Blender')
    scene = tmp_path / 'accepted.blend'
    fixture = Path(__file__).parent / 'fixtures/finish_trial_2300_blender.py'
    run_blender(fixture, [scene], outputs=[scene], log_path=tmp_path / 'fixture.log')
    return scene


def test_explicit_experiment_reopens_only_confirmed_face_with_physical_scale(tmp_path, native_scene):
    packet = request(tmp_path, native_scene)
    result = command(tmp_path, '--experiment')
    assert result.returncode == 0, result.stderr
    out = tmp_path / 'v002'
    receipt = json.loads((out / 'receipt.json').read_bytes())
    assert receipt['finish_source'] == {'status': 'unknown'}
    assert receipt['mode'] == 'experiment' and receipt['status'] == 'local_trial_only'
    for key in ('stage_advanced', 'project_decision_written', 'working_ids_accepted_by_trial',
                'floor_texture_map', 'uv_authorized'):
        assert receipt[key] is False
    native = receipt['native']
    assert native['object'] == 'SM_Body_Main'
    assert native['changed_face_indices'] == [0]
    assert native['geometry_and_uv_unchanged'] is True
    assert native['tile_mm'] == pytest.approx([280, 85])
    assert native['pitch_mm'] == pytest.approx([290, 95])
    assert receipt['trial']['joint_status'] == receipt['trial']['phase_status'] == 'trial'
    assert receipt['inputs_sha256_before'] == receipt['inputs_sha256_after']
    assert sha(native_scene) == packet['scene_sha256']
    assert sha(out / 'before.png') != sha(out / 'after.png')


def test_ordinary_route_keeps_project_confirmation_separate_from_trial(tmp_path, native_scene):
    packet = request(tmp_path, native_scene)
    source = {'status': 'project_confirmed', 'ref': 'Fixture drawing A-01, callout 4',
              'approval_ref': 'Prior finish decision for fixture face A'}
    packet['finish_source'] = source
    (tmp_path / 'request.json').write_text(json.dumps(packet), encoding='utf-8')
    (tmp_path / 'id-review.json').write_text(json.dumps({
        'status': 'working_ids_accepted', 'scene_sha256': packet['scene_sha256'], 'approval_ref': 'Prior ID decision',
    }), encoding='utf-8')
    result = command(tmp_path, '--working-ids-receipt', 'id-review.json')
    assert result.returncode == 0, result.stderr
    receipt = json.loads((tmp_path / 'v002' / 'receipt.json').read_bytes())
    assert receipt['mode'] == 'after_working_ids'
    assert receipt['finish_source'] == source
    assert receipt['project_decision_written'] is False
    assert receipt['working_ids_accepted_by_trial'] is False
    assert receipt['inputs_sha256_after']['working_ids_receipt'] == sha(tmp_path / 'id-review.json')


@pytest.mark.parametrize('wrong_faces', [[0, 1], [0, 2], [1]])
def test_region_refuses_confirmed_list_with_neighbour_or_inward_face(tmp_path, native_scene, wrong_faces):
    packet = request(tmp_path, native_scene)
    packet['region']['face_indices'] = wrong_faces
    (tmp_path / 'request.json').write_text(json.dumps(packet), encoding='utf-8')
    result = command(tmp_path, '--experiment')
    assert result.returncode == 2
    assert 'confirmed faces do not equal native exterior overlaps: measured [0]' in result.stderr
    assert not (tmp_path / 'v002' / 'trial.blend').exists()
    assert not (tmp_path / 'v002' / 'receipt.json').exists()
    assert sha(native_scene) == packet['scene_sha256']
