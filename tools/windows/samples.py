"""new-case: one source-bound VPM window sample per type, never production repetition."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
from math import hypot, isfinite
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))
from dt_ai.core.publication import rename_new  # noqa: E402

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ID = re.compile(r'[A-Za-z0-9_-]{1,60}\Z')
FORMAT = 'agr-window-samples/1'
DEFAULT_CATALOGUE = Path('G:/Мой диск/AGR-evidence/k3-e2e/windows/2288-library-v004')
SIZE_TOL = .001  # Reject exactly on the bound, do not rescale native assets.
FORM_TOL = .020  # D140, relative to the first member, not transitive.
PROFILE_TOL = .002
REQUEST = 'Нужен чертёж: узел примыкания окна к низу проёма, лист АР (отлив, подставочный элемент и откос в разрезе).'


def number(value, key):
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError(f'invalid {key}: {value!r}')
    return value


def distance(a, b):
    return max(abs(x-y) for x, y in zip(a, b, strict=True))


def dims(row):
    return [number(row[k], k) for k in ('width_m', 'height_m')]


def rects(row):
    return row['panes_m']


def sashes(row):
    return row.get('sash_outer_m', [None]*len(rects(row)))


def form_error(a, b):
    # Sort whole fields, keeping the sash attached to its corresponding opening.
    pairs = [sorted(zip(rects(r), sashes(r), strict=True)) for r in (a, b)]
    if len(pairs[0]) != len(pairs[1]):
        return None
    errors = []
    for (l, ls), (r, rs) in zip(*pairs, strict=True):
        if (ls is None) != (rs is None):
            return None
        errors.append(distance(l, r))
        if ls is not None:
            errors.append(distance(ls, rs))
    return max(errors, default=None)


def profile(row):
    p = row['frame_profile_m']
    return [number(p.get(k) if p.get(k) is not None or k not in ('face_bottom_m', 'face_top_m') else p.get('face_m'), k)
            for k in ('face_m', 'face_bottom_m', 'face_top_m', 'impost_m', 'depth_m')]


def group_types(rows):
    if not rows:
        raise ValueError('empty openings')
    groups, seen = [], set()
    for row in rows:
        name = row['source_name']
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError(f'missing or duplicate source_name: {name!r}')
        seen.add(name)
        w, h = dims(row)
        if min(w, h) <= 0:
            raise ValueError(f'{name}: nonpositive width or height')
        if not rects(row) or len(sashes(row)) != len(rects(row)) or min(profile(row)) <= 0:
            raise ValueError(f'{name}: missing or invalid frame / fields')
        if len(set(map(tuple, rects(row)))) != len(rects(row)):
            raise ValueError(f'{name}: duplicate field')
        for pane, sash in zip(rects(row), sashes(row), strict=True):
            for rect in [pane] + ([sash] if sash is not None else []):
                a,b,c,d = [number(v, f'{name}.field') for v in rect]
                if not (0 <= a < c <= w and 0 <= b < d <= h):
                    raise ValueError(f'{name}: unsupported field rectangle {rect}')
        matches = []
        for g in groups:
            error = form_error(row, g)
            if (error is not None and error + 1e-10 < FORM_TOL
                    and distance(dims(row), dims(g)) + 1e-10 < SIZE_TOL
                    and distance(profile(row), profile(g)) + 1e-10 < PROFILE_TOL):
                matches.append(g)
        if len(matches) > 1:
            raise ValueError(f'{name}: ambiguous type association')
        if matches:
            matches[0]['instances'].append(name)
        else:
            groups.append(dict(row, instances=[name]))
    return groups


def validate_placement(row):
    name=row['source_name']
    origin,*axes=([number(v,k) for v in row[k]] for k in ('origin_xyz','tangent_xy','inward_xy'))
    if (len(origin)!=3 or any(len(v)!=2 or abs(hypot(*v)-1)>=.0001 for v in axes) or
            abs(axes[0][0]*axes[1][1]-axes[0][1]*axes[1][0]-1)>=.0001):
        raise ValueError(f'{name}: unsupported placement basis')
    w,b,t,setback,reveal=[number(row[k],k) for k in ('opening_width_m','opening_bottom_m','opening_top_m',
                                                   'front_setback_m','reveal_m')]
    number(row.get('opening_offset_m',0),'opening_offset_m')
    if not (w>0 and b<t and setback>0 and reveal>0):
        raise ValueError(f'{name}: invalid opening placement')


def choose(row, assets, physical):
    """Return ranked candidates and all rejection reasons, even for no-match builds."""
    reasons = []
    for asset in assets:
        size = distance(dims(row), dims(asset))
        form = form_error(row, asset) if asset.get('panes_m') else None
        p_error = distance(profile(row), profile(asset)) if asset.get('frame_profile_m') else None
        why = list(asset.get('unavailable', []))
        if size + 1e-10 >= SIZE_TOL:
            why.append('size')
        if form is None or form + 1e-10 >= FORM_TOL:
            why.append('layout or sash')
        if 'family' in row and row['family'] != asset.get('family'):
            why.append('family')
        if p_error is None or p_error + 1e-10 >= PROFILE_TOL:
            why.append('profile')
        result = dict(id=asset['id'], score_mm=1000*(size+(form if form is not None else 1)),
                      size_delta_mm=1000*size, form_delta_mm=None if form is None else 1000*form,
                      profile_delta_mm=None if p_error is None else 1000*p_error, reasons=why)
        if not why and not physical(asset):
            why.append('physical D322 readback')
        reasons.append(result)
    reasons.sort(key=lambda x: (x['score_mm'], x['id']))
    valid = [c for c in reasons if not c['reasons']]
    if len(valid) > 1 and abs(valid[0]['score_mm']-valid[1]['score_mm']) < 1e-6:
        raise ValueError(f"ambiguous catalogue candidates: {valid[0]['id']}, {valid[1]['id']}")
    return dict(route='library' if valid else 'windowgen', asset=valid[0]['id'] if valid else None,
                candidates=reasons)


def lower_profile(source, sample):
    """Recover a unique closed ~30 mm support profile; do not infer missing topology."""
    eligible = []
    for loop in source:
        if len(loop) < 4 or loop[0] != loop[-1]:
            continue
        y,z = zip(*loop)
        if -.003 < max(z) < .003 and .026 < max(z)-min(z) < .034 and max(y)-min(y) > .015:
            eligible.append(loop)
    if len(eligible) != 1 or not sample or not all(sample):
        return dict(status='drawing_required', request=REQUEST)
    contour = eligible[0]
    gap=section_gap_mm(contour,sample)
    if gap is None:
        return dict(status='drawing_required', request=REQUEST)
    return dict(status='awaiting_decision', profile_m=contour, gap_mm=gap)


def section_gap_mm(support, frame):
    """Minimum signed vertical gap over nonzero shared depth of closed polylines."""
    support_depth=[p[0] for p in support]
    gaps=[]
    def at(loop,x):
        z=[]
        for (a,u),(b,v) in zip(loop,loop[1:]):
            if min(a,b)<=x<=max(a,b):
                z.extend((u,v) if a==b else (u+(v-u)*(x-a)/(b-a),))
        return z
    for loop in frame:
        depth=[p[0] for p in loop]
        lo,hi=max(min(depth),min(support_depth)),min(max(depth),max(support_depth))
        if hi-lo<=.0001:
            continue
        for x in sorted(set([lo,hi]+[x for x in depth+support_depth if lo<x<hi])):
            a,b=at(support,x),at(loop,x)
            if not a or not b:
                return None
            gaps.append(min(b)-max(a))
    return None if not gaps else 1000*min(gaps)


def cut_below(lines, datum):
    """Section below the confirmed frame datum; cap only an unambiguous pair of cut ends."""
    clipped = set()
    for a,b in lines:
        a,b = sorted((tuple(a),tuple(b)),key=lambda p:p[1])
        if a[1] > datum:
            continue
        if b[1] > datum:
            y=a[0]+(b[0]-a[0])*(datum-a[1])/(b[1]-a[1])
            b=(round(y,5),datum)
        if a!=b:
            clipped.add(tuple(sorted((a,b))))
    degree=Counter(p for line in clipped for p in line)
    ends=sorted(p for p,n in degree.items() if n==1)
    if len(ends)==2 and all(p[1]==datum for p in ends):
        clipped.add(tuple(ends))
        degree.update(ends)
    if not clipped or any(n!=2 for n in degree.values()):
        return None
    return sorted(clipped)


def reseat_pane(points, light, face, depth):
    """Position a measured, planar v003 pane; preserve corner order and UV indices."""
    if len(points)!=4 or any(len(p)!=3 for p in points):
        raise ValueError('expected four native pane vertices')
    xyz=[[number(x,'glass coordinate') for x in v] for v in points]
    x0,z0,x1,z1=[number(x,'clear-light coordinate') for x in light]
    if not x0<x1 or not z0<z1 or number(depth,'frame depth')<=0:
        raise ValueError('nonpositive native light or frame depth')
    x,y,z=zip(*xyz)
    if (max(y)-min(y)>1e-6 or len({(a,c) for a,_,c in xyz})!=4 or
            distance((min(x),min(z),max(x),max(z)),light)>1e-5):
        raise ValueError('v003 pane does not match the measured unseated light')
    mid=number(face,'frame face')+depth/2
    return [(x0-.0175 if a<(x0+x1)/2 else x1+.0175,mid,
             z0-.0175 if c<(z0+z1)/2 else z1+.0175) for a,_,c in xyz]


def sha(path):
    with Path(path).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def read(path):
    return read_bound(path)[0]


def read_bound(path):
    from tools.windows.generate import unique_object
    data=Path(path).read_bytes()
    payload=json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique_object,
                       parse_constant=lambda token: number(token, 'JSON numeric constant'))
    return payload,sha256(data).hexdigest()


def write(path, record):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)


def verify(hashes):
    for p, digest in hashes.items():
        if not Path(p).is_file() or sha(p) != digest:
            raise ValueError(f'input missing or stale: {p}')


def adapt(body, openings, source, window_types):
    """Join accepted OpenCode body measurements to explicit source-window observations."""
    report,report_hash = read_bound(openings)
    if report.get('schema') == 'agr-window-sample-input/1':
        bound = {str(body): report['body_sha256'], str(source): report['source_sha256'], str(openings):report_hash}
        verify(bound)
        return report['openings'], bound
    if report.get('schema') == 'agr-body-measurement/1':
        if window_types is None:
            raise ValueError('body-plan report requires a source-observation sidecar (--window-types)')
        observations,observation_hash=read_bound(window_types)
        if observations.get('schema')!='agr-window-source-observations/1':
            raise ValueError('unsupported source-observation sidecar')
        if report['unmatched_windows'] or report['unmatched_wall_openings']:
            raise ValueError('body-plan has unmatched references or wall openings; resolve them upstream')
        bound={str(openings):observations['openings_sha256'], str(body):observations['body_sha256'],
               str(source):observations['source_sha256'], str(window_types):observation_hash}
        if observations['openings_sha256']!=report_hash:
            raise ValueError('body-plan bytes differ from source-observation binding')
        verify(bound)
        by_name={r['source_name']:r for r in observations['windows']}
        measured=report['openings']
        if (len(by_name)!=len(observations['windows']) or len(measured)!=len(by_name) or
                {r['window'] for r in measured}!=set(by_name)):
            raise ValueError('body-plan and source observations name different openings')
        return [dict(by_name[r['window']], opening_width_m=r['width_m'],
                     opening_bottom_m=r['bottom_m'], opening_top_m=r['top_m'], reveal_m=r['reveal_m'])
                for r in measured], bound
    if window_types is None:
        raise ValueError('unsupported openings report: supply --window-types for OpenCode measurements')
    typed,type_hash = read_bound(window_types)
    decision_file = window_types.parent / 'window-task.json'
    decision,decision_hash = read_bound(decision_file)
    if decision.get('decision') != 'Стены приняты' or typed.get('units') != 'metres':
        raise ValueError('accepted body / metre observations required')
    bound = {str(body): decision['hashes']['scene'], str(source): decision['hashes']['working_scene'],
             str(openings): decision['hashes']['evidence'], str(window_types): type_hash,
             str(decision_file): decision_hash}
    if decision['hashes']['evidence']!=report_hash:
        raise ValueError('input openings differ from the accepted body evidence')
    verify(bound)
    for f in ('source_sha256', 'selection_sha256', 'plan_sha256'):
        if not report[f] or report[f] != typed[f]:
            raise ValueError(f'stale source window observations: {f}')
    if typed['geometry_sha256'] != decision['hashes']['geometry']:
        raise ValueError('window observations are not bound to the accepted body measurement geometry')
    rows = {o['window']: o for o in report['openings']}
    types = {t['id']: t for t in typed['types']}
    instances = typed['instances']
    if (len(rows) != len(report['openings']) or len(types) != len(typed['types']) or
            len(rows) != len(instances) or set(rows) != {r['source_name'] for r in instances}):
        raise ValueError('opening inventory differs from source windows')
    result = []
    for i in instances:
        m, t = rows[i['source_name']], types[i['type_id']]
        for k in ('ring', 'side', 's0', 's1'):
            if m[k] != i[k]:
                raise ValueError(f"{i['source_name']}: mismatched placement {k}")
        result.append(dict(t, **{k: v for k,v in i.items()},
                           opening_width_m=m['s1']-m['s0'], opening_bottom_m=m['bottom_m'],
                           opening_top_m=m['top_m'], reveal_m=m['reveal_m']))
    return result, bound


def append_part(dest, piece, offset):
    begin = len(dest['verts'])
    dest['verts'].extend([[a+b for a,b in zip(p, offset, strict=True)] for p in piece['verts']])
    dest['faces'].extend([[i+begin for i in f] for f in piece['faces']])
    dest['mat_ids'].extend(piece['mat_ids'])


def entry(row):
    return {k: row[k] for k in ('id','width_m','height_m','panes_m','frame_profile_m')} | {'role':'window'}


def generator(row, standard):
    """Use the same build_type as agr window-generate, including measured nested sashes."""
    from tools.windows.generate import core
    expected = []
    e = entry(row)
    outer = [s or p for p,s in zip(rects(row), sashes(row), strict=True)]
    def build(data):
        m = core.build_type(data, standard, {'variant':'vpm','infill_overlap_m':.0175})
        if m['status'] != 'ok' or m['dropped_fields'] or m['clamped_infill_edges']:
            raise ValueError(f"{row['id']}: cannot honor source profile and D322: {m['why']}, {m.get('clamped_infill_edges')}")
        return m
    base = build(dict(e, panes_m=outer))
    parts = {'frame': core.part_mesh(base, 'frame'), 'glass': {'verts':[], 'faces':[], 'mat_ids':[]}}
    for i,(pane,sash) in enumerate(zip(rects(row), sashes(row), strict=True)):
        if sash is None:
            face = base['faces'][base['parts']['glass'][i]]
            append_part(parts['glass'], {'verts':[base['verts'][j] for j in face], 'faces':[[0,1,2,3]],
                                        'mat_ids':[10]}, (0,0,0))
            expected.append((base['fields'][i][1], base['depth_m']/2))
            continue
        x,z,x1,z1 = sash
        a,b,c,d = pane
        front, depth = (number(row[k][i], k) for k in ('sash_front_m','sash_depth_m'))
        sides = [a-x,x1-c]
        if abs(sides[0]-sides[1]) >= PROFILE_TOL or front < 0 or depth <= 0:
            raise ValueError(f"{row['id']}: unsupported sash profile")
        p = dict(face_m=sum(sides)/2, face_bottom_m=b-z, face_top_m=z1-d,
                 depth_m=depth, impost_m=e['frame_profile_m']['impost_m'])
        ring = build(dict(e,width_m=x1-x,height_m=z1-z,panes_m=[[a-x,b-z,c-x,d-z]],frame_profile_m=p))
        for part in parts:
            append_part(parts[part],core.part_mesh(ring,part),(x,front,z))
        expected.append(([v+[x,z][j%2] for j,v in enumerate(ring['fields'][0][1])], front+depth/2))
    if any(distance(a,b) >= PROFILE_TOL for (a,_),b in zip(expected,rects(row),strict=True)):
        raise ValueError(f"{row['id']}: generator changed source clear-light outline")
    return {'parts':parts, 'fields':expected}


def installed_catalogue(root, lib):
    source = root / 'catalogue.json' if root else ROOT/'library/windows/catalogue.json'
    result = []
    catalogue,digest=read_bound(source)
    files = {str(source): digest}
    if catalogue.get('library')!='windows' or len(catalogue['assets'])!=len({a['id'] for a in catalogue['assets']}):
        raise ValueError('unsupported or duplicate catalogue inventory')
    for asset in catalogue['assets']:
        if asset['id'] not in lib['by_id']:
            raise ValueError(f"unmapped catalogue ID: {asset['id']}")
        record = lib['by_id'][asset['id']]
        from tools.windows.generate import core
        family, p = core.family_of(record, lib['standard'])
        variant = asset.get('variants',{}).get('vpm')
        why = []
        if record.get('role') != 'window' or not record.get('panes_m'):
            why.append('unsupported variant or role')
        if asset.get('status') != 'ready' or asset.get('confirmation') != 'confirmed':
            why.append('not confirmed and ready')
        path = (root/variant['path']).resolve() if root and variant else None
        if path is None or not path.is_relative_to(root) or not path.is_file():
            why.append('native asset unavailable')
        try:
            profile({'frame_profile_m':p})
        except ValueError:
            p = None
        result.append(dict(record, family=family, frame_profile_m=p,
                           path=str(path) if path else None, variant=variant, unavailable=why))
    return result, files


def source_family(row, standard):
    known=standard['families']
    if row.get('family') is not None:
        if row['family'] not in known:
            raise ValueError(f"{row['source_name']}: unmapped source family {row['family']}")
        return row['family']
    depth=profile(row)[-1]
    possible=[k for k,p in known.items() if abs(p['depth_m']-depth)<PROFILE_TOL]
    return possible[0] if len(possible)==1 else 'source-profile'


def _native(stage, packet, blender, name):
    from dt_ai.core.blender_runner import BlenderRunError, run_blender
    cmd, receipt = stage/f'{name}-input.json', stage/f'{name}.json'
    log = stage/f'{name}.log'
    write(cmd, packet)
    try:
        return run_blender(Path(__file__).with_name('samples_blender.py'), (cmd,receipt),
                           executable=blender, output_json=receipt, log_path=log)
    except BlenderRunError as exc:
        tail = '\n'.join(log.read_text(encoding='utf-8',errors='replace').splitlines()[-22:]) if log.is_file() else ''
        raise RuntimeError(f'{name}: {exc.envelope["message"]}\n{tail}') from exc


def _publish(out, hashes, work):
    out = Path(out).absolute()
    if out.exists() or out.is_symlink() or out.resolve() != out:
        raise ValueError('out must be a new, unaliased version directory')
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.window-samples-', dir=out.parent))
    try:
        result = work(stage)
        verify(hashes)
        rename_new(stage,out)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return dict(result, out=str(out), image=str(out/result['images'][0]))


def _resumed(version):
    """Return a verified pending version unchanged (restart, retry or repeated proposal)."""
    from tools.windows.samples_state import state
    binding = state(version)
    record = read(Path(version)/'decision.json')
    return dict(record, out=binding['version'], image=str(Path(binding['version'])/record['images'][0]),
                resumed=True, decision_sha256=binding['decision_sha256'], binding=binding)


def _pending_proposal(job, out, bound, source, body, supersede):
    """A pending version of this job stays active: resume it, or require the operator's supersede."""
    from tools.windows.samples_state import pending_head, state
    head = pending_head(Path(out).absolute().parent, job)
    if head is None:
        return None
    version, record, digest = head
    if supersede == digest:
        return digest
    if supersede is not None:
        raise ValueError(f'--supersede {supersede} does not name the pending head {version} ({digest})')
    binding = state(version)  # a broken pending job fails closed; it is never silently replaced
    if (record['source'], record['body']) == (str(source), str(body)) and all(
            record['inputs'].get(k) == h for k, h in bound.items()):
        return _resumed(version)
    changed = sorted(k for k, h in bound.items() if record['inputs'].get(k) != h)
    raise ValueError(f'job {job} has pending window samples {version} (decision.json {digest}, '
                     f"revision {binding['pending_revision']}); a competing proposal with different inputs "
                     f'{changed} needs an explicit operator decision: --supersede {digest}')


def create(job, body, openings, out, *, source=None, window_types=None, catalogue_root=None, blender=None,
           supersede=None):
    from tools.windows.generate import core
    from tools.windows.samples_sheet import sheets
    job = str(job)
    body=Path(body)
    body=body/'body.blend' if body.is_dir() else body
    if source is None:
        sidecar=Path(window_types or openings).resolve(strict=True)
        name=read(sidecar).get('source_scene')
        if not isinstance(name,str) or not name.strip():
            raise ValueError('supply --source or bind source_scene in the report/sidecar')
        source=sidecar.parent / name
    body,openings,source = [Path(x).resolve(strict=True) for x in (body,openings,source)]
    if len({body,openings,source}) != 3 or any(a.samefile(b) for a,b in ((body,source),(body,openings),(source,openings))):
        raise ValueError('body, source and openings must be different files')
    rows, hashes = adapt(body,openings,source,Path(window_types).resolve(strict=True) if window_types else None)
    target = Path(out).absolute()
    if (target.exists() or target.is_symlink() or target.resolve() != target) and not (
            target.is_dir() and (target/'decision.json').is_file()):  # an existing version: guard below
        raise ValueError('out must be a new, unaliased version directory')
    supersedes = _pending_proposal(job, out, hashes, source, body, supersede)
    if isinstance(supersedes, dict):
        return supersedes
    groups = group_types(rows)
    for row in rows:
        validate_placement(row)
    ids = []
    libdir = ROOT/'library/windows'
    lib = core.load_library(str(libdir))
    for path in ('standard.json','window_types.json','confirmations.json'):
        hashes[str(libdir/path)] = sha(libdir/path)
    configured=catalogue_root or os.environ.get('AGR_WINDOW_CATALOGUE_ROOT')
    selected = Path(configured) if configured else DEFAULT_CATALOGUE
    inventory = selected/'catalogue.json'
    if inventory.is_file():
        root = selected.resolve(strict=True)
    elif configured:
        # An explicitly requested installation must still fail rather than silently falling back.
        raise ValueError(f'каталог не подключён: {inventory}')
    else:
        root = None
    candidates, library_hashes = installed_catalogue(root,lib)
    hashes.update(library_hashes)
    for i,g in enumerate(groups,1):
        tid = g.get('id') or f'W-{i:03}'
        if not ID.fullmatch(tid) or tid in ids:
            raise ValueError(f'duplicate or invalid type ID: {tid}')
        ids.append(tid)
        g['id'] = tid
        g['family'] = source_family(g,lib['standard'])

    def work(stage):
        samples = []
        for g in groups:
            audits = {}
            def physical(asset):
                path, variant = asset['path'], asset['variant']
                verify({path:variant['sha256']})
                hashes[path] = variant['sha256']
                audit = _native(stage,dict(action='audit', asset=asset, row=g),blender,
                                f"audit-{g['id']}-{asset['id']}")
                audits[asset['id']] = audit
                return audit['status'] == 'pass'
            picked = choose(g,candidates,physical)
            # The bundled inventory supplies diagnostics, not an installed native catalogue.
            picked['catalogue_checked'] = root is not None
            asset = next((a for a in candidates if a['id']==picked['asset']),None)
            geo = dict(asset=asset, fields=audits[asset['id']]['fields']) if asset else generator(g,lib['standard'])
            samples.append(dict(row=g, geometry=geo, choice=picked, physical=audits))
        native = _native(stage,dict(action='create',body=str(body),source=str(source),samples=samples),blender,'native')
        images = sheets(stage,native['samples'])
        rec = dict(schema=FORMAT, job=job, stage='window-samples', status='awaiting_decision', decision=None,
                   sheet_sha256=sha(stage/images[0]), reply_options=['accept','revise','defer'], path='deviation',
                   inputs=hashes, source=str(source), body=str(body), images=images,
                   samples=native['samples'], opening_count=len(rows), repetition=False)
        if supersedes:
            rec['supersedes'] = supersedes
        rec['artifacts'] = {f.name:sha(f) for f in stage.iterdir() if f.is_file()}
        write(stage/'decision.json',rec)
        return rec
    return _publish(out,hashes,work)


def _stale_revision(job, version, out, record_hash, supersede):
    """Revise only the job's pending head; a stale version forks it only by the operator's supersede."""
    from tools.windows.samples_state import pending_head
    heads = {}
    for folder in {Path(out).absolute().parent, Path(version).absolute().parent}:
        if (head := pending_head(folder, job)) is not None:
            heads[head[0]] = head[2]
    stale = {v: d for v, d in heads.items() if d != record_hash}
    if len(stale) > 1:
        raise ValueError(f'ambiguous pending heads for job {job}: {sorted(map(str, stale))}')
    if not stale:
        if supersede is not None:
            raise ValueError(f'--supersede {supersede} names no pending head to replace; '
                             f'{version} is the pending head of job {job}')
        return None
    (head, digest), = stale.items()
    if supersede == digest:
        return digest
    raise ValueError(f'{version} is not the pending head of job {job}: pending head {head} '
                     f'(decision.json {digest}) carries a newer revision; revising the older version '
                     f'needs an explicit operator decision: --supersede {digest}'
                     + ('' if supersede is None else f' (got {supersede})'))


def revise(job, sample, remark, out, *, from_version=None, blender=None, supersede=None):
    from tools.windows.samples_sheet import sheets
    from tools.windows.samples_state import pending_versions, scenario_file, state
    version = Path(from_version or job).resolve(strict=True)
    if Path(out).resolve().is_relative_to(version):
        raise ValueError('revision must be a new sibling/version, never inside the prior version')
    record,record_hash = read_bound(version/'decision.json')
    if (record['schema'] != FORMAT or (from_version is not None and record['job'] != str(job))
            or record['status'] != 'awaiting_decision'
            or record['repetition'] is not False or not ID.fullmatch(sample) or not remark.strip()):
        raise ValueError('invalid pending sample revision request')
    if not any(s['id']==sample for s in record['samples']):
        raise ValueError('unknown sample: '+sample)
    if 'нижн' not in remark.lower() and 'bottom' not in remark.lower():
        raise ValueError('unsupported remark: only lower junction (нижнее примыкание) is implemented')
    if any(Path(name).name != name or '/' in name or '\\' in name for name in record['artifacts']):
        raise ValueError('invalid previous artifact path')
    state(version, expect_sha256=record_hash)  # itemized fail-closed check of model bytes and chain
    for done, (rec, _) in pending_versions(Path(out).absolute().parent, record['job']).items():
        r = rec.get('revision') or {}
        if (r.get('parent_sha256'), r.get('sample'), r.get('remark')) == (record_hash, sample, remark):
            return _resumed(done)  # restart/retry resumes the same pending revision, no new Blender run
    supersedes = _stale_revision(record['job'], version, out, record_hash, supersede)
    # Repository scenario files may move with HEAD; they are drift, not model inputs of this revision.
    hashes = {p: h for p, h in record['inputs'].items() if not scenario_file(p)}
    hashes |= {str(version/f):h for f,h in record['artifacts'].items()}
    hashes[str(version/'decision.json')] = record_hash
    verify(hashes)

    def work(stage):
        native = _native(stage,dict(action='revise', version=str(version), source=record['source'],
                                    sample=next(s for s in record['samples'] if s['id']==sample)),blender,'revision')
        for name in record['artifacts']:
            # Carry other sample receipts and images byte for byte; combined scenes are version-local.
            old = version/name
            if old.is_file() and not (stage/name).exists():
                shutil.copyfile(old,stage/name)
        images=sheets(stage,native['samples'],revision=True)
        rec = dict(record, revision=dict(sample=sample,remark=remark,parent=str(version),
                                         parent_sha256=hashes[str(version/'decision.json')],
                                         result=native['result']), images=images, sheet_sha256=sha(stage/images[0]))
        if supersedes:
            rec['supersedes'] = supersedes
        rec['samples'] = [native['samples'][0] if s['id']==sample else s for s in record['samples']]
        rec['artifacts'] = {f.name:sha(f) for f in stage.iterdir() if f.is_file()}
        write(stage/'decision.json',rec)
        return rec
    return _publish(out,hashes,work)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == 'state':
        from tools.windows.samples_state import main as state_main
        return state_main(args[1:])
    mode = args.pop(0) if args and args[0] in ('revise','repeat') else 'create'
    p = argparse.ArgumentParser(prog='agr window-samples'+(' '+mode if mode!='create' else ''),
                                description='Blender review only (no Max). Create, revise or refuse repetition.')
    p.add_argument('job')
    if mode=='repeat':
        p.add_argument('--decision')
    else:
        p.add_argument('--out',required=True)
        p.add_argument('--blender')
        if mode=='create':
            p.add_argument('--body',required=True)
            p.add_argument('--openings',required=True)
            p.add_argument('--source')
            p.add_argument('--window-types')
            p.add_argument('--catalogue-root')
        else:
            p.add_argument('--sample',required=True)
            p.add_argument('--remark',required=True)
            p.add_argument('--from-version')
        p.add_argument('--supersede', help='decision.json SHA-256 of the pending head the operator replaces')
    opts = vars(p.parse_args(args))
    try:
        if mode=='repeat':
            raise ValueError('decision required; repetition is not implemented in this review command')
        result: dict = (revise if mode=='revise' else create)(**opts)
        from tools.windows.samples_sheet import choice_label
        display: dict = {k:result[k] for k in ('schema','status','out','image','repetition','sheet_sha256')}
        display['images']=[str(Path(result['out'])/f) for f in result['images']]
        display['choices'] = {}
        for sample in result['samples']:
            choice = sample['choice']
            display['choices'][sample['id']] = dict(
                route=choice['route'], asset=choice.get('asset'),
                catalogue_checked=choice.get('catalogue_checked'), label=choice_label(choice))
        if 'revision' in result:
            display['revision_status']=result['revision']['result']['status']
        if result.get('resumed'):
            display['resumed']=True
            display['decision_sha256']=result['decision_sha256']
        print(json.dumps(display,ensure_ascii=True))
        return 0
    except (ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
        print(f'ERROR: {exc}',file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
