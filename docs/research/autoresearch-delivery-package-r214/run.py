"""Fresh official ZIP validation for the frozen round-214 opacity connection experiment."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import statistics
import struct
import subprocess
import sys
import time
from zipfile import ZIP_DEFLATED, ZipFile

from twinqa.fbx_header import _iter_nodes, _parse_props, fbx_header

ROOT = Path(__file__).resolve().parents[3]
BASE = '8de45d00a8944f4716c41e1c60dfe2dacc8739dd'
PREFIX = 'docs/research/autoresearch-delivery-package-r214'
STAR_NAME = '0205_ProezdStaropetrovskyi_ZU_7_A.zip'
FIXTURES = {
    'star': (Path('site4/package_v015') / STAR_NAME,
             '5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f',
             'M_ProezdStaropetrovskyi_ZU_7_A_Flora_1', True),
    'moskovsky': (Path('G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip'),
                  'ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d',
                  'M_MoskovskySosh1200_Flora_1', False),
}
SCOPE = [f'V00{i}' for i in range(1, 8)]


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def only(items):
    item, = items
    return item


def graph(blob, material):
    if fbx_header(blob) != ('binary', 7400):
        raise ValueError('expected binary FBX 7400')

    def children(node):
        return _iter_nodes(blob, node['props_end'], node['end_offset'], 7400)

    def props(node):
        return [v for _, v in _parse_props(blob, node['props_at'], node['props_end'], node['num_props'])]

    top = {n['name']: n for n in _iter_nodes(blob, 27, len(blob), 7400)}
    objects = {key: {} for key in ('Material', 'Texture')}
    for node in children(top['Objects']):
        if node['name'] in objects:
            oid, name, *_ = props(node)
            if not isinstance(oid, int) or not isinstance(name, str):
                raise ValueError('invalid FBX object identity')
            objects[node['name']][oid] = name.split('\x00\x01', 1)[0]
    mid = only(oid for oid, name in objects['Material'].items() if name == material)
    links = [(props(node), node['props_at']) for node in children(top['Connections']) if node['name'] == 'C']
    here = [(v, at) for v, at in links if v[0] == 'OP' and v[2] == mid]
    diff = only(v[1] for v, _ in here if v[3] == 'DiffuseColor')
    opacity, at = only((v[1], at) for v, at in here if v[3] == 'TransparencyFactor')
    if diff == opacity or {diff, opacity} - objects['Texture'].keys():
        raise ValueError('source opacity is not separate')
    unrelated = min(v[1] for v, _ in links if len(v) == 4 and v[0] == 'OP' and v[3] == 'DiffuseColor'
                    and isinstance(v[1], int)
                    and v[2] != mid and v[2] in objects['Material'] and v[1] in objects['Texture']
                    and v[1] not in (diff, opacity))
    prefix = b'S\x02\x00\x00\x00OPL'
    if blob[at:at + len(prefix)] != prefix:
        raise ValueError('connection source has unexpected encoding')
    offset = at + len(prefix)
    if struct.unpack_from('<q', blob, offset) != (opacity,):
        raise ValueError('connection source value mismatch')
    return offset, opacity, diff, unrelated


def change(blob, offset, tid):
    return blob[:offset] + struct.pack('<q', tid) + blob[offset + 8:]


def recover(blob, reference, offset, opacity, diffuse):
    if blob == reference:
        return blob
    if blob != change(reference, offset, diffuse):
        raise ValueError('unexpected preimage: refuses blind opacity replacement')
    return change(blob, offset, opacity)


def main(out, star_root):
    head = git('rev-parse', 'HEAD')
    if any(not path.startswith(PREFIX) for path in git('diff', '--name-only', BASE).splitlines()):
        raise ValueError('production tree drifted from frozen base')
    agr = Path(sys.executable).with_name('agr.exe' if sys.platform == 'win32' else 'agr')
    out.mkdir(parents=True, exist_ok=False)
    manifest = {(path if path.is_absolute() else star_root / path): digest
                for path, digest, *_ in FIXTURES.values()}
    manifest[star_root / 'final_2026-11-20/NPM' / STAR_NAME] = FIXTURES['star'][1]
    staged = {}
    rows = {key: {} for key in FIXTURES}
    facts = {}

    def verify():
        for file, digest in manifest.items():
            if sha(file) != digest:
                raise ValueError(f'input or candidate hash mismatch: {file}')
        if any(set(p.parent.iterdir()) != {p} for p in staged.values()):
            raise ValueError('unexpected validator-adjacent file')
        if git('rev-parse', 'HEAD') != head:
            raise ValueError('HEAD drift')

    verify()
    for fid in ('moskovsky', 'star'):
        zip_path, _, material, wrong_control = FIXTURES[fid]
        if not zip_path.is_absolute():
            zip_path = star_root / zip_path
        with ZipFile(zip_path) as zf:
            member = only(zf.namelist())
            if not member.endswith('_Ground.fbx'):
                raise ValueError('expected a Ground-only diagnostic archive')
            clean = zf.read(member)
        offset, opacity, diffuse, unrelated = graph(clean, material)
        aliased = change(clean, offset, diffuse)
        restored = recover(aliased, clean, offset, opacity, diffuse)
        if restored != clean or recover(clean, clean, offset, opacity, diffuse) != clean:
            raise ValueError('restoration parity failed')
        versions = {'clean': clean, 'aliased': aliased, 'restored': restored}
        if wrong_control:
            wrong = change(clean, offset, unrelated)
            try:
                recover(wrong, clean, offset, opacity, diffuse)
            except ValueError:
                pass
            else:
                raise ValueError('unexpected recovery on the distinct-wrong control')
            versions['distinct_wrong'] = wrong
        facts[fid] = dict(material=material, member=member, source_offset=offset,
                          opacity=opacity, diffuse=diffuse, distinct_wrong=unrelated if wrong_control else None,
                          restored_matches_clean=restored == clean, versions={})
        for state, blob in versions.items():
            if clean[:offset] != blob[:offset] or clean[offset + 8:] != blob[offset + 8:]:
                raise ValueError('FBX bytes outside the one connection ID changed')
            path = out / 'staged' / fid / state / zip_path.name
            path.parent.mkdir(parents=True)
            if state == 'clean':
                shutil.copyfile(zip_path, path)
            else:
                from zipfile import ZipInfo
                with ZipFile(path, 'x') as zf:
                    zf.writestr(ZipInfo(member), blob, compress_type=ZIP_DEFLATED, compresslevel=1)
            with ZipFile(path) as zf:
                if zf.namelist() != [member] or hashlib.sha256(zf.read(member)).digest() != hashlib.sha256(blob).digest():
                    raise ValueError('staged member or inventory drift')
            staged[fid, state] = path
            manifest[path] = sha(path)
            facts[fid]['versions'][state] = dict(fbx_sha256=hashlib.sha256(blob).hexdigest(),
                zip_sha256=manifest[path], changed_source_id_bytes=sum(x != y for x, y in zip(clean[offset:offset + 8], blob[offset:offset + 8])),
                changed_vertices=0, max_vertex_move_m=0)
            rows[fid][state] = []
    verify()

    start = time.monotonic()

    def save(status, **extra):
        (out / 'receipt.json').write_text(json.dumps(dict(status=status, base=BASE, measured_head=head,
            wall_s=round(time.monotonic() - start, 3), manifest={str(p): h for p, h in manifest.items()},
            facts=facts, rows=rows, **extra), ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')

    def measure(fid, state, path, repeat):
        before = time.monotonic()
        report = out / f'{fid}-{state}-{repeat}.json'
        with (out / f'{fid}-{state}-{repeat}.err').open('xb') as err, report.open('xb') as stdout:
            p = subprocess.run([str(agr), 'validate', str(path), '--scene', '--profile', 'npm', '--json'], cwd=ROOT,
                               stdout=stdout, stderr=err, timeout=min(115, 720 - (before - start)))
        if p.returncode not in (0, 1):
            raise ValueError(f'validator exited {p.returncode}: {report}')
        data = json.loads(report.read_bytes())
        if data.get('code_commit') != head or data.get('target_sha256') != manifest[path]:
            raise ValueError('official report is not bound to the measured head and archive')
        stages = {s['id']: s for s in data['stages']}
        material = facts[fid]['material']
        v005 = only(f for f in stages['V005']['findings'] if f['name'] == f'Flora maps: {material}')
        scope = {s: stages[s]['status'] if s in stages else 'absent' for s in SCOPE}
        return dict(scope=scope, count=sum(s == 'fail' for s in scope.values()), flora=v005,
                    wall_s=round(time.monotonic() - before, 3), report_sha256=sha(report))

    save('prepared')
    try:
        for repeat in range(1, 4):
            for (fid, state), path in staged.items():
                if time.monotonic() - start >= 720:
                    raise TimeoutError('measurement exceeded frozen 720 s budget')
                rows[fid][state].append(measure(fid, state, path, repeat))
                save('measuring')
            if repeat == 1 and 3 * (time.monotonic() - start) > 720:
                verify()
                save('inconclusive', error='one measured round projects beyond the frozen 720 s series budget',
                     projected_wall_s=round(3 * (time.monotonic() - start), 3))
                print('Budget stop after one measured round; no median of three.')
                return
            verify()
    except (TimeoutError, subprocess.TimeoutExpired, ValueError) as exc:
        save('inconclusive', error=str(exc))
        raise
    deltas, medians = {}, {}
    confirmed = True
    for fid, by_state in rows.items():
        medians[fid] = {state: statistics.median(r['count'] for r in rs) for state, rs in by_state.items()}
        deltas[fid] = {'alias_minus_clean': [], 'restored_minus_alias': []}
        for clean, aliased, restored in zip(*(by_state[s] for s in ('clean', 'aliased', 'restored')), strict=True):
            a, b = aliased['count'] - clean['count'], restored['count'] - aliased['count']
            deltas[fid]['alias_minus_clean'].append(a)
            deltas[fid]['restored_minus_alias'].append(b)
            confirmed &= (a, b) == (1, -1) and (clean['flora']['status'], aliased['flora']['status'],
                         restored['flora']['status']) == ('pass', 'fail', 'pass')
            confirmed &= 'diffuse alpha channel wired to Alpha' in aliased['flora']['observed']
            confirmed &= all(clean['scope'][s] == aliased['scope'][s] == restored['scope'][s] for s in SCOPE if s != 'V005')
        for clean, wrong in zip(by_state['clean'], by_state.get('distinct_wrong', [])):
            confirmed &= clean['scope'] == wrong['scope'] and wrong['flora']['status'] == 'pass'
    save('confirmed' if confirmed else 'refuted', deltas=deltas, medians=medians)
    print(json.dumps(dict(confirmed=confirmed, deltas=deltas, medians=medians)))


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
