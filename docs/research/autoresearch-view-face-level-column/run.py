"""Paired native readback and frozen OF vs LC comparison for #186."""

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
import types
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

from level_column import additional_drops

ROOT = Path('G:/Мой диск/AGR-evidence')
BLENDER = 'C:/Program Files/Blender Foundation/Blender 4.4/blender.exe'
BLENDER_SHA = 'fd21f4b9f9e7ae317d5bb7f27eada83aab3952cb27e245d0e3f8ab810eb277b5'
BUDGET = 600
OF = '0c0c7b41d44fc2268b0fafa59717ce69a5f60c83'
OF_PUB = '277a1ed3c761cdeaa85cf4a32cb2b3ec3e6b0561'
MV = '1ecdcd6b9b8791ab5d4f5427be88e3415fcc126b'
MV_PUB = 'a01dfe2c411e9d6788a1d3415ab644e3eab3ac99'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False).encode('utf-8')


def write(path, value):
    path.write_bytes(json_bytes(value) + b'\n')


def blob(rev, folder, filename, digest):
    raw = subprocess.check_output(['git', 'show', f'{rev}:docs/research/autoresearch-view-face-{folder}/{filename}'])
    if sha(raw) != digest:
        raise ValueError(f'Changed blob: {rev}:{folder}/{filename}')
    return raw


def module(name, raw, path):
    mod = types.ModuleType(name)
    mod.__file__ = str(path)
    exec(compile(raw, str(path), 'exec'), mod.__dict__)
    return mod


def key(row):
    return tuple(round(row[k], 3) for k in ('x', 'y', 'w', 'h'))


def family_labels(mod, path):
    import ezdxf
    from ezdxf import bbox

    out = defaultdict(set)
    cache = bbox.Cache()
    for item in ezdxf.readfile(path).modelspace().query('INSERT'):
        match = mod.ID_RE.search(item.dxf.name)
        if match and (extent := bbox.extents([item], cache=cache)).has_data:
            x, y, _ = extent.center
            w, h, _ = extent.size
            out[key(dict(x=x, y=y, w=w, h=h))].add(item.dxf.name[:match.start()])
    return out


def observe(mv, mod, orphan, root, vis, treatment):
    decide = mod.decide
    of_log, details = [], []
    prev_faces, filter_of = None, None

    def filtered(rows, faces, **flags):
        nonlocal prev_faces, filter_of
        if filter_of is None or prev_faces is not faces:
            prev_faces = faces
            filter_of = orphan.SizeOrphanFilter(faces, min_extent=mod.MIN_EXTENT, size_tol=mod.SIZE_TOL)
        kept, dropped = filter_of.split(rows)
        of_log.append({'dropped': len(dropped), 'keys': sorted(key(r) for r in dropped)})
        extra = additional_drops(kept, min_extent=mod.MIN_EXTENT) if treatment else set()
        final = [r for i, r in enumerate(kept) if i not in extra]
        eligible = [r for r in final if min(r['w'], r['h']) >= mod.MIN_EXTENT]
        axis = 'x' if flags.get('mirror') else 'y' if flags.get('flip') else None
        details.append({'of_retained': sorted(key(r) for r in kept if min(r['w'], r['h']) >= mod.MIN_EXTENT),
                        'lc_removed': sorted(key(kept[i]) for i in extra),
                        'transformed_presented': sum(r[axis] != 0 for r in eligible) if axis else None})
        return decide(final, faces, **flags)

    with patch.object(mod, 'decide', filtered):
        arm = mv.arm(mod, root, vis)
    if len(details) != len(arm['rows']):
        raise ValueError('Case trace incomplete')
    return arm, of_log, details


def compare(of, lc, before, after, families):
    rows, surviving, removed = [], set(), set()
    for a, b, d0, d1 in zip(of['rows'], lc['rows'], before, after, strict=True):
        fields = ('sheet', 'view', 'case', 'kind', 'truth', 'purity')
        ident = {k: a[k] for k in fields}
        if ident != {k: b[k] for k in fields} or d0['of_retained'] != d1['of_retained']:
            raise ValueError('Cases or OF rows drifted')
        if not d1['lc_removed'] and (a != b or d0['transformed_presented'] != d1['transformed_presented']):
            raise ValueError('No-drop case changed')
        sheet, kind = a['sheet'], a['kind']
        annotations = []
        for mark in d1['lc_removed']:
            tags = sorted(families.get(sheet, {}).get(mark, ())) if kind == 'full' else None
            annotations.append({'key': mark, 'families': tags})
        if kind == 'full':
            surviving.update((sheet, k) for k in d0['of_retained'])
            removed.update((sheet, k) for k in d1['lc_removed'])
        rows.append({**ident, 'OF': a['verdict'], 'LC': b['verdict'], 'of_pick': a['pick'], 'lc_pick': b['pick'],
                     'of_share': (a.get('shares') or {}).get(str(a['truth'])),
                     'lc_share': (b.get('shares') or {}).get(str(b['truth'])),
                     'removed': len(annotations), 'changes': annotations,
                     'filter_status': 'exercised' if annotations else 'not_exercised',
                     'of_transformed': d0['transformed_presented'], 'lc_transformed': d1['transformed_presented']})

    def labelled_level(sheet, mark):
        labels = families[sheet].get(mark, ())
        return len(labels) == 1 and 'Высотн' in next(iter(labels))

    levels = {k for k in surviving if labelled_level(*k)}
    diagnoses = {'level_survived_of': len(levels), 'level_removed_lc': len(levels & removed),
                 'full_keys_removed': len(removed),
                 'unknown_or_ambiguous_removed': sum(len(families[s].get(k, ())) != 1 for s, k in removed)}
    return rows, diagnoses


def summarize(rows, diagnoses):
    states = {state: [r for r in rows if r['kind'] == state] for state in ('full', 'crop', 'mirror', 'flip')}
    counts = {k: {variant: Counter(r[variant] for r in v) for variant in ('OF', 'LC')} for k, v in states.items()}
    witness, = [r for r in states['full'] if r['sheet'] == 'L02' and r['view'] == '4-1']
    targets = [r for r in states['full'] if r['view'] == 'А-В']
    clean, injected = states['full'] + states['crop'], states['mirror'] + states['flip']
    correct = sum(r['LC'] == 'correct' for r in clean)
    lost = sum(r['OF'] == 'correct' and r['LC'] != 'correct' for r in clean)
    wrong = sum(r['LC'] == 'wrong' for r in clean)

    def active_level(r):
        return any(len(c['families']) == 1 and 'Высотн' in c['families'][0] for c in r['changes'])

    control_active = active_level(witness)
    target_active = [r for r in targets if active_level(r)]
    hit = (correct >= 60 and lost == wrong == 0 and control_active and witness['LC'] == 'correct'
           and any(r['OF'] == 'abstain' and r['LC'] == 'correct' for r in target_active)
           and diagnoses['full_keys_removed'] == diagnoses['level_removed_lc']
           and len(injected) == 20 and all(r['LC'] == 'abstain' and r['of_transformed'] and r['lc_transformed']
                                            for r in injected))
    return dict(counts=counts, active={k: sum(r['removed'] > 0 for r in v) for k, v in states.items()},
                correct=correct, lost=lost, wrong=wrong, witness=witness, targets=targets,
                control_active=control_active, target_active=len(target_active), hit=hit)


def pair(args):
    start = time.perf_counter()
    root, out = args.evidence_root, args.output
    of_hist = json.loads(blob(OF_PUB, 'orphan', 'receipt.json',
                              'c70a2a715663b2d1b3f21ceee54f79b6c1912a14abac1717a36f7e79f2fe007c'))
    mv_hist = json.loads(blob(MV_PUB, 'meshvis', 'receipt.json',
                              '7e9d95da1b3705b89ccfdcd0753245277c9a7b0d79fd22381307be710c9d7534'))
    orphan = module('orphan185', blob(OF, 'orphan', 'orphan.py', of_hist['orphan_sha256']), out / 'orphan.py')
    mv = module('meshvis183', blob(MV, 'meshvis', 'run.py', mv_hist['runner_sha256']), out / 'run.py')
    (out / 'vis_blender.py').write_bytes(blob(MV, 'meshvis', 'vis_blender.py', mv_hist['sidecar_sha256']))
    pins = {'lock': sha(Path('uv.lock').read_bytes()), 'blender_exe': sha(Path(args.blender).read_bytes())}
    if pins['lock'] != mv_hist['lock_sha256'] or pins['blender_exe'] != BLENDER_SHA:
        raise ValueError('Dependency lock or Blender executable mismatch')
    mod = mv.load_baseline()
    paths = {k: (str(root / mv.FILES[k]), digest) for k, (_, digest) in mod.INPUTS.items()}
    with patch.object(mod, 'INPUTS', paths):
        inputs = mod.preflight(str(root / mv.CENSUS_REL))
    fbx = mv.fbx_preflight(root)
    if inputs != of_hist['inputs'] or inputs != mv_hist['inputs'] or fbx != of_hist['fbx'] or fbx != mv_hist['fbx']:
        raise ValueError('Historical manifest mismatch')
    vis = mv.run_sidecar(args.blender, root, out / 'vis.json')
    vis_hash = sha(json_bytes(vis['hits']))
    if vis_hash != mv_hist['vis_sha256'] or vis_hash != of_hist['vis_sha256']:
        raise ValueError('Historical visibility mismatch')
    of, log_of, before = observe(mv, mod, orphan, root, vis, False)
    lc, log_lc, after = observe(mv, mod, orphan, root, vis, True)
    of_log_hash = sha(json_bytes(log_of))
    if (of['sha256'] != of_hist['of_rows'] or of_log_hash != of_hist['log_sha256'] or log_of != log_lc
            or any(of[k] != lc[k] for k in ('inputs', 'trace', 'perturbations'))):
        raise ValueError('OF historical parity or A/B parity failed')
    labels = {k: family_labels(mod, paths[k][0]) for k in ('L01', 'L02')}
    rows, diagnoses = compare(of, lc, before, after, labels)
    write(out / 'rows.json', {'OF': of['rows'], 'LC': lc['rows'], 'case_deltas': rows})
    write(out / 'pair.json', dict(OF=of['sha256'], LC=lc['sha256'], visibility=vis_hash, of_filter_log=of_log_hash,
                                 row_deltas=sha(json_bytes(rows)), diagnoses=diagnoses, summary=summarize(rows, diagnoses),
                                 inputs=inputs, fbx=fbx, pins=pins, of_seconds=of['seconds'], lc_seconds=lc['seconds'],
                                 blender_seconds=vis['wall_s'], pair_seconds=round(time.perf_counter() - start, 3)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=lambda x: Path(x).resolve())
    parser.add_argument('--evidence-root', type=Path, default=ROOT)
    parser.add_argument('--blender', default=BLENDER)
    parser.add_argument('--pair', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    if args.pair:
        pair(args)
        return
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    start, runs, files = time.perf_counter(), [], {}
    status = 'complete'
    for i in range(1, 4):
        remaining = BUDGET - (time.perf_counter() - start)
        if runs and (4 - i) * 1.15 * runs[0]['pair_seconds'] > remaining:
            status = 'budget_stop'
            break
        sub = args.output / f'pair-{i}'
        try:
            subprocess.run([sys.executable, __file__, str(sub), '--pair', '--evidence-root',
                            str(args.evidence_root.resolve()), '--blender', args.blender], check=True, timeout=remaining)
        except subprocess.TimeoutExpired:
            status = 'budget_timeout'
            break
        except subprocess.CalledProcessError as error:
            status = f'pair_failed:{error.returncode}'
            break
        files.update({p.relative_to(args.output).as_posix(): sha(p.read_bytes()) for p in sorted(sub.iterdir())})
        runs.append(json.loads((sub / 'pair.json').read_bytes()))
        print(f"pair {i}: {runs[-1]['pair_seconds']} s", flush=True)
    elapsed = round(time.perf_counter() - start, 3)
    stamps = ('OF', 'LC', 'visibility', 'of_filter_log', 'row_deltas', 'summary', 'diagnoses', 'pins', 'inputs', 'fbx')
    stable = len(runs) == 3 and len({json_bytes({k: r[k] for k in stamps}) for r in runs}) == 1
    if status == 'complete' and (not stable or elapsed > BUDGET):
        status = 'parity_failed' if not stable else 'budget_stop'
    if subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() != head:
        status = 'head_drift'
    result = dict(status=status, hypothesis='inconclusive', elapsed_s=elapsed, stable=stable, head=head, files=files,
                  runner_sha256=sha(Path(__file__).read_bytes()), python=sys.version.split()[0],
                  candidate_sha256=sha(Path(__file__).with_name('level_column.py').read_bytes()))
    if runs:
        summary = runs[0]['summary']
        result.update({k: runs[0][k] for k in stamps})
        result['wall'] = {}
        for key_ in ('of_seconds', 'lc_seconds', 'blender_seconds', 'pair_seconds'):
            samples = [r[key_] for r in runs]
            result['wall'][key_] = dict(samples=samples, median=statistics.median(samples),
                                       spread=round(max(samples) - min(samples), 3))
        if status == 'complete':
            result['hypothesis'] = 'confirmed' if summary['hit'] else 'refuted'
    write(args.output / 'receipt.json', result)
    print(json.dumps({k: result[k] for k in ('status', 'hypothesis', 'elapsed_s')}))
    if runs:
        print(json.dumps({k: summary[k] for k in ('counts', 'active', 'correct', 'lost', 'wrong',
                                                 'control_active', 'target_active')}))
    if status.startswith('pair_failed') or status in ('parity_failed', 'head_drift'):
        sys.exit(1)


if __name__ == '__main__':
    main()
