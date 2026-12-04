"""new-case: orchestrate a local finish trial without writing any project/route state."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

from dt_ai.core.blender_runner import BlenderRunError, run_blender


def _sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _load(path):
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f'expected a JSON object: {path}')
    return value


def _reference(value):
    return isinstance(value, str) and bool(value.strip())


def _numbers(value, count):
    return (isinstance(value, list) and len(value) == count
            and all(type(x) in (int, float) and math.isfinite(x) for x in value))


def _validate(packet):
    for key in ('body_acceptance_ref', 'trial_authorization_ref'):
        if not _reference(packet[key]):
            raise ValueError(f'{key} must name the existing human decision')
    source = packet['finish_source']
    status = source['status']
    if status not in ('unknown', 'referenced', 'project_confirmed'):
        raise ValueError('invalid finish source status')
    if status != 'unknown' and not _reference(source.get('ref')):
        raise ValueError('finish source or callout reference required')
    if status == 'project_confirmed' and not _reference(source.get('approval_ref')):
        raise ValueError('existing project approval reference required')
    if status != 'project_confirmed' and 'approval_ref' in source:
        raise ValueError('an unconfirmed source cannot carry project approval')
    region = packet['region']
    ids, normal, depth, bounds = (region[k] for k in ('face_indices', 'normal_xy', 'depth_m', 'bounds_m'))
    if (not _reference(region['exterior_evidence_ref']) or not isinstance(ids, list) or not ids
            or not all(type(i) is int and i >= 0 for i in ids) or ids != sorted(set(ids))
            or not _numbers(normal, 2) or not math.isclose(math.hypot(*normal), 1, abs_tol=1e-7)
            or not _numbers([depth], 1) or not _numbers(bounds, 4)
            or not (bounds[0] < bounds[1] and bounds[2] < bounds[3])):
        raise ValueError('expected a measured exterior region and sorted unique native face indices')
    trial = packet['trial']
    tile, joint, phase, rgb = (trial[k] for k in ('tile_mm', 'joint_mm', 'alternate_phase_fraction', 'color_srgb'))
    if (not _numbers(tile, 2) or min(tile) <= 0 or not _numbers([joint, phase], 2)
            or joint <= 0 or not (0 <= phase < 1) or not _numbers(rgb, 3)
            or not all(type(x) is int and 0 <= x <= 255 for x in rgb)
            or not _reference(trial['color_ref'])):
        raise ValueError('expected positive tile and seam dimensions, fractional phase and sourced sRGB bytes')


def _run(args):
    request = args.request.resolve(strict=True)
    inputs = {'request': request}
    request_hash = _sha(request)
    packet = _load(request)
    if not args.experiment and args.working_ids_receipt is None:
        raise ValueError('working ID acceptance required (or separately authorized --experiment)')
    scene = (request.parent / packet['scene']).resolve(strict=True)
    if scene.suffix.lower() != '.blend':
        raise ValueError('expected a native .blend scene')
    inputs['scene'] = scene
    if args.working_ids_receipt is not None:
        inputs['working_ids_receipt'] = args.working_ids_receipt.resolve(strict=True)
    before = {key: _sha(path) for key, path in inputs.items()}
    if before['request'] != request_hash or before['scene'] != packet['scene_sha256']:
        raise ValueError('request or accepted scene hash mismatch')
    if args.working_ids_receipt is not None:
        ids = _load(inputs['working_ids_receipt'])
        if (ids.get('status') != 'working_ids_accepted' or ids.get('scene_sha256') != before['scene']
                or not _reference(ids.get('approval_ref'))):
            raise ValueError('working ID acceptance required for this exact scene')
    _validate(packet)
    out = args.out.resolve()
    from dt_ai.parts.gate1 import require_bound_write

    require_bound_write(*inputs.values(), outputs=(out,))
    out.mkdir(exist_ok=False)
    worker = Path(__file__).resolve().parents[3] / 'tools/materials/finish_trial_blender.py'
    outputs = [out / name for name in ('trial.blend', 'before.png', 'after.png')]
    native = run_blender(worker, [scene, request, out], executable=args.blender,
                         output_json=out / 'native.json', outputs=outputs, timeout=180,
                         log_path=out / 'blender.log')
    after = {key: _sha(path) for key, path in inputs.items()}
    if before != after:
        raise ValueError('input bytes changed during trial')
    if (native['changed_face_indices'] != packet['region']['face_indices']
            or not native['geometry_and_uv_unchanged']):
        raise ValueError('native readback did not verify scope')
    receipt = {
        'status': 'local_trial_only', 'mode': 'experiment' if args.experiment else 'after_working_ids',
        'stage_advanced': False, 'project_decision_written': False,
        'working_ids_accepted_by_trial': False, 'floor_texture_map': False, 'uv_authorized': False,
        'body_acceptance_ref': packet['body_acceptance_ref'], 'finish_source': packet['finish_source'],
        'trial_authorization_ref': packet['trial_authorization_ref'], 'region': packet['region'],
        'trial': {**packet['trial'], 'joint_status': 'trial', 'phase_status': 'trial'},
        'native': native, 'inputs_sha256_before': before, 'inputs_sha256_after': after,
        'artifacts_sha256': {path.name: _sha(path) for path in [*outputs, out / 'native.json']},
    }
    with (out / 'receipt.json').open('x', encoding='utf-8') as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)
    print(out / 'receipt.json')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='agr finish-trial', description=__doc__)
    parser.add_argument('request', type=Path, help='source/region/probe JSON with the accepted scene SHA-256')
    parser.add_argument('--out', type=Path, required=True, help='new directory for evidence only')
    parser.add_argument('--blender')
    gate = parser.add_mutually_exclusive_group()
    gate.add_argument('--working-ids-receipt', type=Path)
    gate.add_argument('--experiment', action='store_true', help='only when separately requested by the operator')
    try:
        return _run(parser.parse_args(argv))
    except (KeyError, ValueError, TypeError, OSError, OverflowError, BlenderRunError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2
