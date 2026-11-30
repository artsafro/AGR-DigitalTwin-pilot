"""#203 replay: 3 fresh native readbacks per pinned input; scan + classify + OBSERVE-only C1."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

from dt_ai.core.blender_runner import run_blender

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'autoresearch-delivery-package-r202'))
sys.path.insert(1, str(HERE))
from run import CASES, digest, write  # noqa: E402  (#202 pins, unchanged)
from witness import witness  # noqa: E402  (#202 first-witness tracer, independent of core.scan)
import core  # noqa: E402

R202 = json.loads((HERE.parent / 'autoresearch-delivery-package-r202' / 'receipt.json').read_text(encoding='utf-8'))
GEOMETRY_202 = {tag: row['geometry_sha256'] for tag, case in R202['ar202-profile']['cases'].items()
                if tag != 'controls' for row in case['first_findings'][:1]}
CONTROLS = {  # name: (production, C1) expected (status, depth|None)
    'clean_Ground': (('ok', 1.25), ('ok', 1.25)),
    'missing_side_Ground': (('ok', 0.0), ('ok', 0.0)),
    'duplicate_top_Ground': (('fail', 0.0), ('fail', 0.0)),
    'step_clean_Ground': (('fail', 0.0), ('ok', 1.25)),
    'step_missing_side_Ground': (('fail', 0.0), ('ok', 0.0)),
    'step_open_riser_Ground': (('fail', 0.0), ('fail', 0.0)),
}
BUDGET_S = 600


def close(got, want):
    return got[0] == want[0] and (got[1] is None) == (want[1] is None) and (
        want[1] is None or abs(got[1] - want[1]) < 1e-9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('output', type=Path)
    ap.add_argument('--drive', type=Path, default=Path('G:/Мой диск/AGR-evidence'))
    ap.add_argument('--star', type=Path, default=Path('C:/x/staropetrovskiy-maf-claude'))
    ap.add_argument('--only', nargs='+', choices=['controls', *CASES])
    ap.add_argument('--repeats', type=int, default=3)
    args = ap.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    cases = {'controls': (None, None, 'controls', None)}
    for tag, (root, rel, pin, member, obj) in CASES.items():
        if args.only and tag not in args.only:
            continue
        source = getattr(args, root) / rel
        if digest(source) != pin:
            raise ValueError(f'{tag}: source hash drift')
        local = out / (member or source.name)
        local.write_bytes(ZipFile(source).read(member) if member else source.read_bytes())
        cases[tag] = (source, pin, local, digest(local))
    if args.only and 'controls' not in args.only:
        cases.pop('controls')
    write(out / 'inputs.json', {t: {'source_sha256': c[1], 'fbx_sha256': c[3]} for t, c in cases.items()})
    for repeat in range(1, args.repeats + 1):
        for tag, (_, _, local, fbx_hash) in cases.items():
            tick = time.monotonic()
            budget = BUDGET_S - (tick - start)
            if budget <= 0:
                raise TimeoutError('Frozen budget exhausted')
            stem = out / f'{tag}-{repeat}'
            facts = stem.with_suffix('.facts.json')
            rb = run_blender(HERE / 'native.py', [str(local), str(facts)], output_json=facts,
                             timeout=max(1, int(min(budget, 180))), log_path=stem.with_suffix('.log'))
            native_s = time.monotonic() - tick
            rows = []
            for mesh in rb['meshes']:
                row = {'mesh': mesh['name'], **core.analyse(mesh)}
                row['geometry_sha256'] = hashlib.sha256(
                    json.dumps(mesh['face_geometry'], sort_keys=True).encode()).hexdigest()
                ray = witness(mesh)
                row['r202_first_witness'] = ray['indices'] if ray else None
                if row['c1_identity'] != row['production']:
                    raise ValueError(f'{tag}: C1 identity differs from production')
                if tag in GEOMETRY_202 and row['geometry_sha256'] != GEOMETRY_202[tag]:
                    raise ValueError(f'{tag}: geometry differs from #202')
                if ray and row['first_overlap'] != ray['indices']:
                    raise ValueError(f'{tag}: first overlap differs from #202 witness')
                if tag == 'controls':
                    want_prod, want_c1 = CONTROLS[mesh['name']]
                    if not (close(row['production'], want_prod) and close(row['c1'], want_c1)):
                        raise ValueError(f"control {mesh['name']}: {row['production']} / {row['c1']}")
                rows.append(row)
            if fbx_hash and digest(local) != fbx_hash:
                raise ValueError(f'{tag}: extracted FBX changed')
            write(stem.with_suffix('.json'), {'blender': rb['blender'], 'rows': rows, 'native_s': native_s,
                                               'wall_s': time.monotonic() - tick})
            print(tag, repeat, round(time.monotonic() - tick, 1),
                  [(r['mesh'], r['production'], r['c1'], r['witness_counts'], r['overlap_classes']) for r in rows],
                  flush=True)
    for tag, (source, pin, _, _) in cases.items():
        if source and digest(source) != pin:
            raise ValueError(f'{tag}: source changed during replay')
    write(out / 'finished.json', {'inputs_unchanged': True, 'wall_s': time.monotonic() - start})


if __name__ == '__main__':
    main()
