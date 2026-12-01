"""Measure whole-tile map loss using R224's sealed delivery identities and ZIP helpers."""
import argparse
import io
import json
import os
from pathlib import Path
import statistics
import subprocess
import time
import types
import zipfile

ROOT = Path(__file__).resolve().parents[3]
BASE = '088660c913fbf5d24bbaf6d3cec950a81a90c739'
R224 = 'f7d61c70f7293519db40e1109940fa42760e53f6:docs/research/autoresearch-delivery-package-r224/run.py'
R224_SHA = '2020521aa3316dfd5e97f8add878de245efd1f3855fe13c90be1e5e65a6a11ed'
TAIL = {'accepted': 1008, 'rejected': 1007}
ARMS = ('clean', 'partial-tail', 'whole-tail', 'whole-interior', 'restored')


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def load_prior():
    import hashlib

    blob = git('show', R224)
    if hashlib.sha256(blob).hexdigest() != R224_SHA:
        raise ValueError('R224 helper hash drift')
    module = types.ModuleType('r224')
    module.__file__ = str(__file__)
    exec(compile(blob, R224, 'exec'), module.__dict__)
    return module


def tile_members(tile):
    return {f'T_Kpp_1_{kind}_1.{tile}.png' for kind in ('Diffuse', 'ERM', 'Normal')}


def zip_bytes(members):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        for name, body in sorted(members.items()):
            archive.writestr(zipfile.ZipInfo(name), body, compress_type=zipfile.ZIP_DEFLATED)
    return stream.getvalue()


def variants(prior, out, originals):
    cases = {}
    for lineage, tile in TAIL.items():
        raw = originals[lineage]
        clean = prior.inventory(raw)
        expected = prior.hashes(clean)
        tail, interior = tile_members(tile), tile_members(1004)
        partial = {f'T_Kpp_1_Diffuse_1.{tile}.png'}
        if not tail | interior <= clean.keys():
            raise ValueError('fixture lacks frozen map set')
        for arm, removed in zip(ARMS, (set(), partial, tail, interior, set()), strict=True):
            members = {n: b for n, b in clean.items() if n not in (tail if arm == 'restored' else removed)}
            if arm == 'restored':
                members.update({n: clean[n] for n in tail})
            body = raw if arm == 'clean' else zip_bytes(members)
            inventory = prior.hashes(prior.inventory(body))
            if inventory != {n: h for n, h in expected.items() if n not in removed}:
                raise ValueError('unexpected member or body change')
            case = f'{lineage}-{arm}'
            path = out / case / 'SM_Kpp_1.zip'
            path.parent.mkdir()
            path.write_bytes(body)
            cases[case] = {'zip_sha256': prior.digest(body), 'members': inventory,
                           'removed_vs_clean': sorted(removed), 'added_vs_whole_tail': sorted(tail) if arm == 'restored' else [],
                           'max_stored_vertex_move_m': 0}
    return cases


def save(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, indent=2, ensure_ascii=False)
        f.write('\n')


def measure(prior, out, case, pin, lap, head, scene, timeout):
    path = out / case / 'SM_Kpp_1.zip'

    def preflight():
        if list(path.parent.iterdir()) != [path] or prior.digest(path.read_bytes()) != pin:
            raise ValueError(f'package bytes or sidecars drifted: {path}')

    preflight()
    cmd = ['agr', 'validate', str(path), '--profile', 'vpm', '--json']
    if scene:
        cmd.append('--scene')
    started = time.perf_counter()
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=timeout,
                          env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    sec = round(time.perf_counter() - started, 3)
    (out / f'{lap}-{case}.json').write_bytes(proc.stdout)
    (out / f'{lap}-{case}.stderr.txt').write_bytes(proc.stderr)
    preflight()
    report = json.loads(proc.stdout)
    stages = {s['id']: s for s in report['stages']}
    if (proc.returncode not in (0, 1, 2) or report['code_commit'] != head
            or not set(prior.STAGES) <= stages.keys()):
        raise ValueError(f'invalid official report: {case}')
    if scene and stages['V002']['status'] != 'pass':
        raise ValueError(f'native readback not established: {case}')
    status = {k: v['status'] for k, v in stages.items()}
    diagnostics = {k: [f for f in v['findings'] if f['status'] != 'pass' or k == 'V008']
                   for k, v in stages.items() if k in {'V007', 'V008', 'V009'}}
    for v in stages.values():
        v['findings'] = [f for f in v['findings'] if f['name'] != 'archive size']
    count = sum(status[k] == 'fail' for k in prior.STAGES)
    print(lap, case, count, status['V007'], status['V008'], status['V009'], sec, flush=True)
    return {'n': count, 'status': status, 'diagnostics': diagnostics, 'sec': sec, 'exit': proc.returncode,
            'report_sha256': prior.digest(proc.stdout),
            'semantic_sha256': prior.digest(json.dumps(stages, sort_keys=True).encode())}


def summarize(rows):
    result = {}
    for lineage in TAIL:
        arms = {arm: rows[f'{lineage}-{arm}'] for arm in ARMS}
        counts = {k: [r['n'] for r in v] for k, v in arms.items()}
        result[lineage] = {
            'counts': counts, 'median': {k: statistics.median(v) for k, v in counts.items()},
            'partial_delta': [b - a for a, b in zip(counts['clean'], counts['partial-tail'], strict=True)],
            'recovery_delta': [b - a for a, b in zip(counts['whole-tail'], counts['restored'], strict=True)],
            'partial_witness': [r['status']['V007'] == 'fail'
                                and any(f['name'] == 'map set' and f['status'] == 'fail'
                                        for f in r['diagnostics']['V007']) for r in arms['partial-tail']],
            'restore_parity': [a['semantic_sha256'] == b['semantic_sha256']
                               for a, b in zip(arms['clean'], arms['restored'], strict=True)],
            'stable': {k: len({r['semantic_sha256'] for r in v}) == 1 for k, v in arms.items()},
        }
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output', type=Path)
    ap.add_argument('--scene', action='store_true')
    args = ap.parse_args()
    prior = load_prior()
    head = git('rev-parse', 'HEAD').decode().strip()
    if git('diff', BASE, '--', 'src/', 'tools/', 'standards/', 'adapters/', 'uv.lock', 'pyproject.toml'):
        raise ValueError('validator inputs differ from the frozen baseline')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    sources = {k: prior.SOURCES[k] for k in TAIL}
    originals = {k: prior.read_pinned(*v) for k, v in sources.items()}
    prior.read_pinned(*prior.LABEL)
    cases = variants(prior, out, originals)
    save(out / 'inputs.json', {'runner': prior.digest(Path(__file__).read_bytes()), 'r224': R224,
                              'r224_sha256': R224_SHA, 'sources': sources, 'label': prior.LABEL,
                              'revision': head, 'cases': cases})
    rows = {case: [] for case in cases}
    receipt = {'scene': args.scene, 'run_status': 'running', 'result': 'inconclusive', 'rows': rows,
               'manifest_sha256': prior.digest((out / 'inputs.json').read_bytes())}
    start = time.perf_counter()
    budget = 450 if args.scene else 120
    try:
        for lap in range(1, 4):
            for case, pin in cases.items():
                remaining = budget - (time.perf_counter() - start)
                if remaining <= 0:
                    raise TimeoutError('wall budget exhausted')
                row = measure(prior, out, case, pin['zip_sha256'], lap, head, args.scene, min(remaining, 105))
                rows[case].append(row)
                if lap == 1 and case == 'accepted-partial-tail':
                    estimate = 15 * (row['sec'] + rows['accepted-clean'][0]['sec'])
                    receipt['pair_projected_s'] = round(estimate, 3)
                    if estimate > budget:
                        raise TimeoutError('pair projects beyond frozen budget')
        receipt['summary'] = summaries = summarize(rows)
        receipt['run_status'] = 'complete'
        if all(s['partial_delta'] == [1] * 3 and all(s['partial_witness'])
               and all(s['stable'].values()) for s in summaries.values()):
            receipt['result'] = ('confirmed' if all(s['recovery_delta'] == [-1] * 3 and all(s['restore_parity'])
                                                    for s in summaries.values()) else 'refuted') if args.scene else 'archive_only'
    except (TimeoutError, subprocess.TimeoutExpired) as exc:
        receipt.update(run_status='budget_stop', stop_reason=str(exc))
    except Exception as exc:
        receipt.update(run_status='error', stop_reason=str(exc))
        raise
    finally:
        receipt['wall_s'] = round(time.perf_counter() - start, 3)
        for source in (*sources.values(), prior.LABEL):
            prior.read_pinned(*source)
        save(out / 'receipt.json', receipt)
    print(receipt['run_status'], receipt['result'], receipt['wall_s'], flush=True)


if __name__ == '__main__':
    main()
