"""R227 static preflight: reach of the R217 fan + R218 exact UCX ownership on the R221 corpus.

python preflight.py OUT   -> OUT/predictions.json (+ OUT/<id>/before|after ZIPs for exercised fixtures)

Pure Python, no validator call. Predictions are frozen here, before any `agr validate` run.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DRIVE = Path('G:/Мой диск/AGR-evidence')
FAN = ('9c7309d84cbbed68997ae906453c787cca187f21', 'docs/research/autoresearch-delivery-package-r217/fbx_tri.py')
OWN = ('901b7db58c777378f8eb9683567ab400c683adab', 'docs/research/autoresearch-delivery-package-r218/run.py')
CORPUS = ('origin/research/autoresearch-standing-221', 'docs/research/autoresearch-delivery-package-r221/predictions.json')
STRESS = ('mutation', 'inject', 'stress', 'control', 'omit', 'expand', 'bad')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pinned(rev, path, out, name):
    raw = subprocess.check_output(['git', 'show', f'{rev}:{path}'], cwd=ROOT)
    file = out / name
    file.write_bytes(raw)
    return file, digest(raw)


def load(file, name):
    spec = importlib.util.spec_from_file_location(name, file)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def stratum(item):
    paths = [item['rel'], *item.get('also', [])]
    low = ' '.join(paths).lower()
    return 'stress_copy' if all(any(k in p.lower() for k in STRESS) for p in paths) else 'delivered_or_checker', low


def analyse(fan, own, data):
    """Per FBX member: non-tri counts by owner and the UCX-only rewrite."""
    doc = fan.parse(data)
    owners = own.model_owners(fan, doc)
    ucx = {g: m.startswith('UCX_') for g, m in owners.items()}
    nontri = {'ucx': 0, 'render': 0, 'ucx_objects': 0, 'render_objects': 0}
    for geo in fan.geometries(doc):
        code, pvi, enc = fan.array(fan.child(geo, b'PolygonVertexIndex').props[0])
        bad = sum(len(p) != 3 for p in fan.polygons(pvi))
        if bad:
            key = 'ucx' if ucx[fan.geometry_name(geo)] else 'render'
            nontri[key] += bad
            nontri[key + '_objects'] += 1
    updated, actions = fan.triangulate(data, only=lambda n: ucx[n])
    edited = {a['geometry'] for a in actions if a['action'] == 'triangulated'}
    refused = [a for a in actions if a['action'] not in ('triangulated', 'out_of_scope', 'unchanged_all_triangles')]
    parity = own.geometry_parity(fan, data, updated, edited, owners) if edited else None
    return updated, {'nontri': nontri, 'edited': sorted(edited), 'refused': refused, 'parity': parity,
                     'fbx': [digest(data), digest(updated)]}


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    fan_file, fan_sha = pinned(*FAN, out, 'prior_fbx_tri.py')
    own_file, own_sha = pinned(*OWN, out, 'prior_r218_run.py')
    corpus_raw = subprocess.check_output(['git', 'show', f'{CORPUS[0]}:{CORPUS[1]}'], cwd=ROOT)
    fan = load(fan_file, 'r217_fan')
    own = load(own_file, 'r218_run')
    rows = []
    for item in json.loads(corpus_raw):
        src = DRIVE / item['rel']
        data = src.read_bytes()
        assert digest(data) == item['sha256'], src
        row = {'id': item['id'], 'rel': item['rel'], 'sha256': item['sha256'], 'profile': item['profile']}
        row['stratum'], _ = stratum(item)
        members, totals, problems = {}, {'ucx': 0, 'render': 0, 'edited': 0, 'refused': 0}, []
        with zipfile.ZipFile(src) as zf:
            infos = zf.infolist()
            for info in infos:
                if not info.filename.lower().endswith('.fbx'):
                    continue
                try:
                    updated, rep = analyse(fan, own, zf.read(info))
                except Exception as exc:  # ownership / parse refusal: fixture not exercised
                    problems.append(f'{info.filename}: {type(exc).__name__}: {exc}'[:300])
                    continue
                members[info.filename] = (updated, rep)
                totals['ucx'] += rep['nontri']['ucx']
                totals['render'] += rep['nontri']['render']
                totals['edited'] += len(rep['edited'])
                totals['refused'] += len(rep['refused'])
            if problems:
                cls = 'refused_parse_or_ownership'
            elif totals['ucx'] + totals['render'] == 0:
                cls = 'all_tri'
            elif totals['refused'] or totals['render']:
                cls = 'mixed' if totals['edited'] else 'not_fixable'
            else:
                cls = 'ucx_only_fixable'
            row.update({'class': cls, 'totals': totals, 'problems': problems,
                        'members': {k: v[1] for k, v in members.items()}})
            # Frozen prediction on the official V003 'triangulated' findings (fail count) and V001-V007 stage delta.
            row['prediction'] = {
                'ucx_only_fixable': {'tri_fail_after': 0, 'stage_delta': [-1, 0], 'never_positive': True},
                'mixed': {'tri_fail_after': '>=1', 'stage_delta': [0], 'never_positive': True},
            }.get(cls, {'not_exercised': True})
            if cls in ('ucx_only_fixable', 'mixed'):
                base = out / 'fixtures' / item['sha256'][:12]
                for label in ('before', 'after'):
                    (base / label).mkdir(parents=True)
                before, after = base / 'before' / src.name, base / 'after' / src.name
                before.write_bytes(data)
                with zipfile.ZipFile(after, 'x') as dst:
                    for info in infos:
                        body = members[info.filename][0] if info.filename in members else zf.read(info)
                        dst.writestr(copy.copy(info), body)
                with zipfile.ZipFile(after) as chk:
                    for info in infos:
                        expect = members[info.filename][0] if info.filename in members else zf.read(info)
                        assert chk.read(info.filename) == expect
                row['arms'] = {'before': [str(before.relative_to(out)), digest(before.read_bytes())],
                               'after': [str(after.relative_to(out)), digest(after.read_bytes())]}
        rows.append(row)
        print(row['class'], row['stratum'], totals, item['rel'], flush=True)
    manifest = {'fan': list(FAN) + [fan_sha], 'ownership': list(OWN) + [own_sha],
                'corpus': list(CORPUS) + [digest(corpus_raw)], 'driver_sha256': digest(Path(__file__).read_bytes()),
                'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip(),
                'rows': rows}
    (out / 'predictions.json').write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    counts = {}
    for r in rows:
        counts[(r['class'], r['stratum'])] = counts.get((r['class'], r['stratum']), 0) + 1
    print(json.dumps({f'{a}|{b}': n for (a, b), n in sorted(counts.items())}, indent=1))


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
