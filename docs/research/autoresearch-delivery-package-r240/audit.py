"""R240 read-only provenance audit on the pinned package and placement receipt."""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from tools.qa.validate_package import light_scene  # pyright: ignore[reportMissingImports]  # repo-root module
from twinqa.maf_checks import DIMENSION_NAME, maf_findings

DRIVE = Path('G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs')
JOB = Path('jobs/moskovsky-sosh1200/maf')
FILES = {
    'zip': (DRIVE / 'site-npm-v001/0000_MoskovskySosh1200.zip', 'ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d'),
    'assembly': (DRIVE / 'site-npm-v001/assembly.json', 'd457ffa587afb1ac0ff08de77b58195da695e6b62a63fe5114aa65e2f6767a18'),
    'upstream': (DRIVE / 'maf-npm-v002/npm/SM_MoskovskySosh1200_MAF_v002.fbx', 'e4e85d63c2f801680fc3156f7a94ee4d93e4991933661d03c7b6bd0393d7e5d3'),

    'points': (JOB / 'maf_points.json', '730459d065cb897816bc8d8ddf296f2711157a57caee87c43f1f04b9b1a8492a'),
    'plan': (JOB / 'maf_plan.json', '3443df80a9ea69452cf186a6fd64a891d39bda60e67a9f429c96fb16649706f5'),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def mesh_inventory(data):
    return Counter(r['name'] for r in light_scene(data).values() if r['kind'] == 'Mesh')


def dimensions(row):
    dims = row.get('dims_m') or {}
    return all(type(dims.get(k)) in (int, float) and math.isfinite(dims[k]) and dims[k] > 0 for k in ('L', 'W', 'H'))


def control():
    name = 'Synthetic_GroundEl'
    clean = {'name': name, 'bounds_m': [[0, 0, 0], [1, 2, 3]]}
    result = {}
    for variant, meshes, status, reason, changed in (
        ('clean', [clean], 'pass', 'within 0.1 m', 0),
        ('missing', [], 'fail', 'missing mesh', 1),
        ('foreign', [dict(clean, name='Foreign_GroundEl')], 'fail', 'missing mesh', 1),
        ('oversize', [dict(clean, bounds_m=[[0, 0, 0], [1, 2, 3.2]])], 'fail', 'Z 0.200', 1),
        ('restored', [clean], 'pass', 'within 0.1 m', 0),
    ):
        row, = [r for r in maf_findings(meshes, 'ground', 'R240 synthetic', maf_sizes={name: [1, 2, 3]}) if r.name == DIMENSION_NAME]
        assert row.status == status and reason in row.observed, row
        result[variant] = {'status': row.status, 'observed': row.observed, 'changed_vs_clean': changed}
    return result


def main(placement, out):
    files = {**FILES, 'placement': (placement, 'dd15b5749708dbe67073fc462888e81bb939eb17919b9a9a657ecdf7f467566e')}
    data = {}
    for key, (file, sha) in files.items():
        data[key] = file.read_bytes()
        if digest(data[key]) != sha:
            raise ValueError(f'Hash mismatch: {key}')
    out.mkdir(parents=True, exist_ok=False)
    doc = {k: json.loads(data[k].decode('utf-8-sig')) for k in ('assembly', 'placement', 'points', 'plan')}
    with ZipFile(io.BytesIO(data['zip'])) as archive:
        fbx_name, = [name for name in archive.namelist() if name.lower().endswith('.fbx')]
        packed = archive.read(fbx_name)
    bound = doc['assembly']
    assert bound['fbx']['sha256'] == digest(packed)
    assert bound['inputs']['maf_fbx']['sha256'] == digest(data['upstream'])
    upstream = mesh_inventory(data['upstream'])
    placed = Counter(row['name'] for row in doc['placement']['instances'])
    assert sum(upstream.values()) == bound['inputs']['maf_fbx']['objects']
    plan = {str(r['pos']): r for r in doc['plan']['rows']}
    full = sorted(k for k, r in plan.items() if dimensions(r))
    handles = defaultdict(list)
    for row in doc['points']['points']:
        if row.get('handle'):
            handles[row['handle'].upper()].append(row)
    joined_by_pos = Counter()
    joined_full = Counter()
    for row in doc['placement']['instances']:
        name = row['name']
        match = re.match(r'^INSERT ([0-9A-Fa-f]+)\b', row['source'])
        matches = handles[match[1].upper()] if match else []
        if upstream[name] == placed[name] == len(matches) == 1:
            pos = str(matches[0]['pos'])
            joined_by_pos[pos] += 1
            if pos in full:
                joined_full[pos] += 1
    # Prefix counts are a diagnostic, never a schedule join. It is unambiguous that
    # the plan omits 35 and 39 entirely; combined 37/38 is reported separately.
    prefix_counts = Counter(name.split('_', 1)[0] for name in placed.elements())
    no_row = {p: prefix_counts[p] for p in ('35', '39') if p not in plan}
    result = {
        'inputs': {k: {'path': str(path), 'sha256': sha} for k, (path, sha) in files.items()},
        'package_fbx': {'name': fbx_name, 'sha256': digest(packed), 'mesh_names': mesh_inventory(packed)},
        'upstream_mesh_rows': upstream.total(), 'placement_rows': placed.total(),
        'exact_singleton_names': sum(upstream[n] == placed[n] == 1 for n in upstream),
        'upstream_only': dict(upstream - placed), 'placement_only': dict(placed - upstream),
        'source_handle_unique_by_pos': joined_by_pos, 'source_handle_unique_full_lwh_by_pos': joined_full,
        'points_rows': len(doc['points']['points']), 'plan_rows': len(plan), 'full_numeric_lwh_positions': full,
        'producer_position_prefix_counts': prefix_counts, 'fence_prefixes_without_plan_row': no_row,
        'controls_at_unchanged_core_seam': control(),
    }
    for key, (path, sha) in files.items():
        if digest(path.read_bytes()) != sha:
            raise ValueError(f'Input changed during replay: {key}')
    (out / 'audit.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'inputs'}, ensure_ascii=False))


if __name__ == '__main__':
    placement_arg, output_arg = sys.argv[1:]
    main(Path(placement_arg), Path(output_arg))
