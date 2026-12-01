"""Fresh official R230 replay on disposable, hash-pinned archives."""

import argparse
import hashlib
import json
import shutil
import statistics
import subprocess
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

DRIVE = Path('G:/Мой диск/AGR-evidence')
ROOT = Path(__file__).resolve().parents[3]
BASE = '8f3b88dc7e547f93d030a4c5a6c6214c43abc00b'
LABEL = ('1278-kpp1-package/sintez-v002/agr_check.json',
         '83038546c75116525df0eee6dfc12eb96bec2763a39dc8477303bb0a555ef20f')
FIXTURES = {
    'Tn': ('npm', '560-tec26-oks3-truba/package-npm/SM_Truba_1_003_Main.zip',
           '4a6e3a5db75b13486f1522b79ffeb32e695d1be5c3d46c1f3f3285544871749b'),
    'Tv': ('vpm', '560-tec26-oks3-truba/package-vpm/SM_Truba_1.zip',
           '2fe0dce55046baddce37fd64f9d11bc34a59d5a051ee4c7410266e84a358efa0'),
    'A': ('vpm', '1609-kpp1-package-v004/draft-b25-r1/vpm/SM_Kpp_1.zip',
          'd84d1df0adc2b80e35bc5c5eaecc47ea9fb5ec95553ac3756635848b12ce1bf9'),
    'R': ('vpm', '1278-kpp1-package/sintez-v002/SM_Kpp_1.zip',
          '3f4876addc766993fee18b8050518df4d7fb1241a9724bbe7986020c3193129b'),
    'M': ('npm', '1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip',
          'ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d'),
    'S': ('npm', '214-flora-opacity-recovery/star/final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip',
          '5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f'),
}
KNOWN = {
    'Tn': '08a6f3eeb800d0acfc9ef46618b878570eac1232d4b3814aeec76a3c95355e5d',
    'Tv': 'fd939ffa6196b0b424f78b7fd88fdd5fcdf846ee33421c5053033f6233fef24a',
}
NAME = 'manifest.json'
WITNESS = b'{"r230":"diagnostic sidecar control"}\n'
WRONG = b'{"r230":"wrong content"}\n'
SCORED = {f'V00{i}' for i in range(1, 8)}
PINNED = ('src', 'standards', 'tools/qa', 'tools/blender', 'adapters', 'pyproject.toml', 'uv.lock')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def write_json(path, data):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.write('\n')


def members(path):
    with ZipFile(path) as archive:
        names = archive.namelist()
        require(len(set(names)) == len(names), f'duplicate member in {path}')
        return {name: archive.read(name) for name in names}


def repack(path, contents):
    with ZipFile(path, 'x', compression=ZIP_DEFLATED) as archive:
        for name, payload in contents.items():
            archive.writestr(name, payload)


def separate(contents, expected):
    matches = [name for name in contents if name.replace('\\', '/').rsplit('/', 1)[-1].casefold() == NAME]
    if matches != [NAME] or digest(contents[NAME]) != expected:
        return None
    return {name: payload for name, payload in contents.items() if name != NAME}, contents[NAME]


def materialize(out, key, arm, src, data):
    path = out / 'inputs' / key / arm / src.name
    path.parent.mkdir(parents=True)
    if data is None:
        shutil.copyfile(src, path)
        require(sha(src) == sha(path), f'copy drift: {path}')
    else:
        repack(path, data)
        require(members(path) == data, f'roundtrip drift: {path}')
    return path


def prepare(out):
    paths, inventory = {}, {}
    for key, (_, rel, expected) in FIXTURES.items():
        src = DRIVE / rel
        require(sha(src) == expected, f'source drift: {src}')
        clean = members(src)
        baseline = materialize(out, key, 'original', src, None)
        plan = {'original': baseline}
        if key in KNOWN:
            before, expected_member = clean, KNOWN[key]
        else:
            require(separate(clean, digest(WITNESS)) is None and NAME not in clean,
                    f'expected no manifest in clean {key}')
            before, expected_member = {**clean, NAME: WITNESS}, digest(WITNESS)
            plan['injected'] = materialize(out, key, 'injected', src, before)
        candidate = separate(before, expected_member)
        if candidate is None:
            raise ValueError(f'no active trigger: {key}')
        survivors, payload = candidate
        if key not in KNOWN:
            require(survivors == clean, f'clean members changed: {key}')
        plan['separated'] = materialize(out, key, 'separated', src, survivors)
        quarantine = out / 'quarantine' / key / NAME
        quarantine.parent.mkdir(parents=True)
        quarantine.write_bytes(payload)
        require(sha(quarantine) == expected_member, f'quarantine drift: {key}')
        if key == 'A':
            for arm, extra in [('wrong', NAME), ('nested', 'nested/' + NAME)]:
                data = {**clean, extra: WRONG if arm == 'wrong' else WITNESS}
                require(separate(data, expected_member) is None, f'untrusted input accepted: {arm}')
                plan[arm] = materialize(out, key, arm, src, data)
        paths[key] = plan
        inventory[key] = {
            'source': rel, 'sha256': expected, 'separated_member_sha256': expected_member,
            'candidate_changed_member_count': 1, 'stored_vertex_move_m': 0,
            'arms': {arm: {'sha256': sha(path), 'members': {n: digest(d) for n, d in members(path).items()}}
                     for arm, path in plan.items()},
        }
    write_json(out / 'inventory.json', inventory)
    return paths, inventory


def report_facts(report):
    stages = report['stages']
    vector = {s['id']: s['status'] for s in stages}
    foreign = [f for s in stages if s['id'] == 'V001' for f in s['findings'] if f['name'] == 'foreign files']
    normalized = []
    for s in stages:
        fs = []
        for f in s['findings']:
            if s['id'] == 'V001' and f['name'] == 'foreign files':
                continue
            if s['id'] == 'V001' and f['name'] == 'archive size':
                f = {**f, 'observed': 'size text ignored'}
            fs.append(f)
        normalized.append((s['id'], s['status'] if s['id'] != 'V001' else None, fs))
    return {'score': sum(s == 'fail' for k, s in vector.items() if k in SCORED), 'stages': vector,
            'foreign': foreign, 'other_v001_fail': [f['name'] for s in stages if s['id'] == 'V001'
                                                    for f in s['findings'] if f['status'] == 'fail'
                                                    and f['name'] != 'foreign files'],
            'parity_signature': digest(json.dumps(normalized, sort_keys=True).encode())}


def measure(out, paths, inventory):
    plan = [(i, mode, key, arm, path) for i in range(1, 4)
            for mode in ('archive', 'scene') for key, arms in paths.items()
            if mode == 'archive' or key in ('A', 'R')
            for arm, path in arms.items() if mode == 'archive' or arm not in ('wrong', 'nested')]
    started = time.monotonic()
    rows = {}
    first = {'archive': [], 'scene': []}
    for j, (i, mode, key, arm, path) in enumerate(plan):
        remaining = 540 - (time.monotonic() - started)
        require(remaining > 0, 'inconclusive: 540 s budget exhausted; replay into a fresh output')
        pinned = inventory[key]['arms'][arm]['sha256']
        require(set(path.parent.iterdir()) == {path} and sha(path) == pinned, f'arm/sidecar drift: {path}')
        cmd = ['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(path), '--profile',
               FIXTURES[key][0], '--json']
        if mode == 'scene':
            cmd.append('--scene')
        stem = out / 'reports' / f'{i}-{mode}-{key}-{arm}'
        stem.parent.mkdir(exist_ok=True)
        t0 = time.monotonic()
        try:
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=remaining, check=False)
        except subprocess.TimeoutExpired as exc:
            stem.with_suffix('.json').write_bytes(exc.stdout or b'')
            stem.with_suffix('.log').write_bytes(exc.stderr or b'')
            raise
        elapsed = time.monotonic() - t0
        stem.with_suffix('.json').write_bytes(result.stdout)
        stem.with_suffix('.log').write_bytes(result.stderr)
        require(result.returncode in (0, 1, 2), f'validator exit {result.returncode}: {stem}')
        facts = report_facts(json.loads(result.stdout))
        require(set(path.parent.iterdir()) == {path} and sha(path) == pinned, f'post-run arm drift: {path}')
        row = {**facts, 'seconds': round(elapsed, 3), 'returncode': result.returncode}
        rows.setdefault(mode, {}).setdefault(key, {}).setdefault(arm, []).append(row)
        write_json(stem.with_suffix('.facts.json'), row)
        if len(first[mode]) < 2:
            first[mode].append(elapsed)
            if len(first[mode]) == 2:
                estimates = {m: statistics.mean(ts) if ts else 12 for m, ts in first.items()}
                projection = sum(estimates[m] for _, m, *_ in plan[j + 1:])
                require(projection < 540 - (time.monotonic() - started),
                        f'inconclusive: first-pair remaining projection {projection:.1f} s exceeds budget')
    return rows, round(time.monotonic() - started, 3)


def summarize(rows):
    result = {}
    for mode, cases in rows.items():
        summary = result[mode] = {}
        for key, arms in cases.items():
            for observations in arms.values():
                require(len(observations) == 3, 'incomplete series')
                signatures = [{k: r[k] for k in ('score', 'stages', 'foreign', 'parity_signature')} for r in observations]
                require(signatures[1:] == signatures[:1] * 2, f'unstable rounds: {mode} {key}')
            scores = {arm: [r['score'] for r in observations] for arm, observations in arms.items()}
            pre = 'original' if key in KNOWN else 'injected'
            delta = [a - b for a, b in zip(scores['separated'], scores[pre], strict=True)]
            summary[key] = {'median': {arm: statistics.median(ns) for arm, ns in scores.items()},
                            'delta': delta, 'range': [min(delta), max(delta)],
                            'vectors': {arm: obs[0]['stages'] for arm, obs in arms.items()},
                            'other_v001_fail': {arm: obs[0]['other_v001_fail'] for arm, obs in arms.items()}}
            require(all(d in (-1, 0) for d in delta), f'unexpected delta: {mode} {key}')
            require(all(r['foreign'] and r['foreign'][0]['status'] == 'fail' for r in arms[pre]),
                    f'known-bad foreign member missed: {mode} {key}')
            foreign_cleared = all(not r['foreign'] for r in arms['separated'])
            summary[key]['foreign_cleared'] = foreign_cleared
            if key not in KNOWN:
                require(foreign_cleared, f'injected foreign finding survived: {mode} {key}')
            for after, before in zip(arms['separated'], arms[pre], strict=True):
                require(after['parity_signature'] == before['parity_signature'], f'collateral drift: {mode} {key}')
            if key not in KNOWN:
                for original, after in zip(arms['original'], arms['separated'], strict=True):
                    require(not original['foreign'] and original['stages'] == after['stages'] and
                            original['parity_signature'] == after['parity_signature'], f'clean parity: {mode} {key}')
            for arm in ('wrong', 'nested'):
                for row, clean in zip(arms.get(arm, []), arms['original'] if arm in arms else [], strict=True):
                    require(row['foreign'] and row['foreign'][0]['status'] == 'fail' and
                            row['score'] - clean['score'] == int(clean['stages']['V001'] != 'fail'), f'negative: {arm}')
    confirmed = any(result['archive'][key]['delta'] == [-1] * 3 for key in KNOWN)
    return {'hypothesis': 'confirmed' if confirmed else 'refuted', 'metrics': result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    out = parser.parse_args().output.resolve()
    require(not out.is_relative_to(DRIVE.resolve()), 'replay output must not be in the source evidence tree')
    subprocess.run(['git', 'diff', '--quiet', BASE, '--', *PINNED], cwd=ROOT, check=True)
    require(sha(DRIVE / LABEL[0]) == LABEL[1], 'rejected-label receipt drift')
    out.mkdir(parents=True)
    paths, inventory = prepare(out)
    rows, seconds = measure(out, paths, inventory)
    subprocess.run(['git', 'diff', '--quiet', BASE, '--', *PINNED], cwd=ROOT, check=True)
    require(sha(DRIVE / LABEL[0]) == LABEL[1], 'post-run rejected-label receipt drift')
    for _, rel, expected in FIXTURES.values():
        require(sha(DRIVE / rel) == expected, f'post-run source drift: {rel}')
    result = summarize(rows)
    result.update({'measurement_seconds': seconds, 'runs': 72, 'source_base': BASE,
                   'replay_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                   'runner_sha256': sha(Path(__file__)), 'inventory_sha256': sha(out / 'inventory.json')})
    write_json(out / 'result.json', result)
    print(result['hypothesis'], seconds, out / 'result.json')


if __name__ == '__main__':
    main()
