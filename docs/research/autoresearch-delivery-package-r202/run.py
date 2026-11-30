"""Read-only #202 replay: native face facts + unchanged GND-03 finding."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

from dt_ai.core.blender_runner import run_blender
from twinqa import scene

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools.qa import archive_diff


CASES = {
    'kppnpm': ('drive', '1609-kpp1-package-v004/draft-b25-r1/npm/0000_Kpp_1.zip',
               '0ee309e7a6c5e51b297a38a1b9be255e4e73e986ca353b2b39a1bb6d7e228bfe',
               '0000_Kpp_1_Ground.fbx', 'SM_Kpp_1_Ground'),
    'starnpm': ('star', 'final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip',
                '5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f',
                '0205_ProezdStaropetrovskyi_ZU_7_A_Ground.fbx', 'SM_ProezdStaropetrovskyi_ZU_7_A_Ground'),
    'starvpm': ('star', 'final_2026-11-20/VPM/SM_ProezdStaropetrovskyi_ZU_7_A_Ground.zip',
                '32e415f872c58caaa8ab1b941ef96103027222664e27291ac6ab9225ff338bf0',
                'SM_ProezdStaropetrovskyi_ZU_7_A_Ground.fbx', 'SM_ProezdStaropetrovskyi_ZU_7_A_Ground'),
    'vatutino': ('drive', '1146-flora-star/run-v004/inputs/ground-v015/vpm/SM_Vatutino_Ground.fbx',
                 '39a45ab7004be8a1cf47a0c85b2d22f83d0e7b9a639c1c324344f5b914d3b188', None, None),
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, data):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        stream.write('\n')


def observe(mesh, src='test.fbx', raw=None):
    lines, operands = {}, {}
    skirt_code = scene._skirt_perimeter_drop.__code__
    ring_code = scene._boundary_rings.__code__

    def trace(frame, event, value):
        if event != 'return' or (frame.f_code is not skirt_code and frame.f_code is not ring_code):
            return
        name = frame.f_code.co_name.lstrip('_')
        lines[name] = frame.f_lineno
        operands.update({key: frame.f_locals[key] for key in ('top', 'boundary') if key in frame.f_locals})

    prior = sys.getprofile()
    sys.setprofile(trace)
    try:
        finding = scene._ground_skirt_finding([mesh], [], src)
    finally:
        sys.setprofile(prior)
    shape = mesh['face_geometry']
    polys, verts = shape['polygons'], shape['vertices']
    row = {**asdict(finding), 'mesh': mesh['name'], 'return_lines': lines,
           'faces': len(polys), 'vertices': len(verts),
           'geometry_sha256': hashlib.sha256(json.dumps(shape, sort_keys=True).encode()).hexdigest()}
    if 'boundary' not in operands:
        return row
    top = operands['top']
    boundary = operands['boundary']
    incoming, outgoing = Counter(b for _, b in boundary), Counter(a for a, _ in boundary)
    bad = sorted(v for v in incoming.keys() | outgoing.keys() if incoming[v] != outgoing[v])

    def incidence(faces):
        result = Counter()
        for i in top:
            p = faces[i]
            result.update(tuple(sorted((a, b))) for a, b in zip(p, p[1:] + p[:1]))
        return result

    counts = incidence(polys)
    # Independently rebuild the undirected incidence=1 set from the selected top faces.
    if {e for e, n in counts.items() if n == 1} != {tuple(sorted(e)) for e in boundary}:
        raise ValueError('Boundary incidence disagrees with production')
    raw_parity = raw is not None and raw[0] == len(verts) and raw[1] == polys
    row['boundary'] = {
        'top_faces': len(top), 'edges': len(boundary), 'imbalanced_vertices': len(bad),
        'incident_top_edge_counts': dict(Counter(counts.values())),
        'raw_ordered_polygon_parity': raw_parity if raw is not None else None,
        'raw_selected_top_incidence_equal': incidence(raw[1]) == counts if raw is not None and raw_parity else None,
        'witnesses': [{'vertex': v, 'world_m': verts[v], 'in': incoming[v], 'out': outgoing[v],
                       'top_faces': [i for i in sorted(top) if v in polys[i]]} for v in bad[:4]],
    }
    return row


def raw_shape(fbx, target):
    top = ('FBX', [], archive_diff.read_tree(fbx.read_bytes()))
    objects = archive_diff.child(top, 'Objects')[2]
    models = [p for t, p, _ in objects if t == 'Model' and
              p[1].split('\x00', 1)[0].removeprefix('Model::') == target and p[2] == 'Mesh']
    if len(models) != 1:
        raise ValueError(f'No unique raw mesh model: {target}')
    ids = [p[1] for t, p, _ in archive_diff.child(top, 'Connections')[2]
           if t == 'C' and p[0] == 'OO' and p[2] == models[0][0]]
    geoms = [n for n in objects if n[0] == 'Geometry' and n[1][0] in ids and n[1][2] == 'Mesh']
    if len(geoms) != 1:
        raise ValueError(f'No unique raw geometry: {target}')
    vertices = archive_diff.array(geoms[0], 'Vertices')
    indices = archive_diff.array(geoms[0], 'PolygonVertexIndex')
    return len(vertices) // 3, archive_diff.export_core._polygons(indices)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('output', type=Path)
    ap.add_argument('--drive', type=Path, default=Path('G:/Мой диск/AGR-evidence'))
    ap.add_argument('--star', type=Path, default=Path('C:/x/staropetrovskiy-maf-claude'))
    ap.add_argument('--only', nargs='+', choices=CASES, help='Replay an explicitly limited diagnostic series')
    args = ap.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    cases = {}
    for tag, (root, rel, pin, member, obj) in CASES.items():
        if args.only and tag not in args.only:
            continue
        source = getattr(args, root) / rel
        if digest(source) != pin:
            raise ValueError(f'{tag}: source hash drift')
        local = out / (member or source.name)
        if member:
            with ZipFile(source) as z:
                if z.namelist().count(member) != 1:
                    raise ValueError(f'{tag}: non-unique FBX member')
                local.write_bytes(z.read(member))
        else:
            local.write_bytes(source.read_bytes())
        cases[tag] = (source, pin, local, digest(local), obj)
    write(out / 'inputs.json', {tag: {'source_sha256': pin, 'fbx_sha256': fbx_hash,
                                    'member': local.name, 'mesh': obj}
                                for tag, (_, pin, local, fbx_hash, obj) in cases.items()})
    raw = {}
    for tag, (_, _, local, _, obj) in cases.items():
        if obj:
            raw[tag] = raw_shape(local, obj)
    for repeat in range(1, 4):
        cases_and_control = {'controls': (None, None, 'controls', None, None), **cases}
        for tag, (_, _, local, fbx_hash, obj) in cases_and_control.items():
            tick = time.monotonic()
            budget = 480 - (tick - start)
            if budget <= 0:
                raise TimeoutError('Frozen budget exhausted')
            stem = out / f'{tag}-{repeat}'
            facts = stem.with_suffix('.facts.json')
            rb = run_blender(Path(__file__).with_name('native.py'), [str(local), str(facts)],
                             output_json=facts, timeout=max(1, int(min(budget, 120))), log_path=stem.with_suffix('.log'))
            if obj and [m['name'] for m in rb['meshes']] != [obj]:
                raise ValueError(f'{tag}: wrong native mesh set')
            rows = [observe(m, local.name if fbx_hash else 'controls', raw.get(tag)) for m in rb['meshes']]
            if fbx_hash and digest(local) != fbx_hash:
                raise ValueError(f'{tag}: extracted FBX changed')
            if tag == 'controls':
                expected = [('pass', 1.25), ('fail', 0.0), ('fail', None)]
                if [(r['status'], r['measured']) for r in rows] != expected or not rows[2]['boundary']['imbalanced_vertices']:
                    raise ValueError(f'Control verdicts differ: {rows}')
                base, missing, duplicate = [m['face_geometry'] for m in rb['meshes']]
                if (base['vertices'] != missing['vertices'] or base['vertices'] != duplicate['vertices'] or
                        base['polygons'][:2] + base['polygons'][4:] != missing['polygons'] or
                        base['polygons'] + base['polygons'][:1] != duplicate['polygons']):
                    raise ValueError('Control variants do not match exact face/vertex deltas')
            write(stem.with_suffix('.json'), {'blender': rb['blender'], 'rows': rows,
                                               'wall_s': time.monotonic() - tick})
            print(tag, repeat, [(r['status'], r['return_lines']) for r in rows], flush=True)
    for tag, (source, pin, _, _, _) in cases.items():
        if digest(source) != pin:
            raise ValueError(f'{tag}: source changed during replay')
    write(out / 'finished.json', {'inputs_unchanged': True, 'wall_s': time.monotonic() - start})


if __name__ == '__main__':
    main()
