"""new-case: AGR Tools 0.8 (#908) package logic, stdlib only; owned by branch D (improve/issue-908-package).

Pure logic for `qa.package`, `export.zip`, `export.ground_fbx` and `export.geojson_write`; no pymxs. Reports,
preview hashes and never-overwrite paths come from edit_core.py (passed in as `edit`).

* qa.package — runs the pilot validator `tools/qa/validate_package.py --json` (with `--scene` by default) in the
  project interpreter and turns its stage table into an edit report (read-only: preview only).
* export.zip — member lists from the exact name grammar per address (lab L04: GeoAGR Archivate All picked members
  by substring, mixed addresses and lost `_Light`, GeoAGR.ms:66246-66307); in-process ZIP, new file only, binary
  limits (D015), the validator run on every archive written.
* export.ground_fbx — classification by the geometry suffix grammar (docs/domain/geometry.md:39-44): Ground,
  GroundGlass, GroundEl, GroundElGlass, Flora -> `{code4}_{Address}_Ground.fbx`; OKS `SM_{Address}_{NNN}_*` ->
  `{code4}_{Address}_{NN}.fbx`. The file name comes from the address field, never from the first selected object
  (GeoAGR.ms:66617-66622).
0.9 rework (#979, branch E3): export.zip writes into a new run folder `Сборка_<time>` with ГОТОВО.txt / ОШИБКА.txt
(AGR_Arxiv 1.5 contract, docs only: README.txt f16fca2a..., Инструкция.md 3399a62c...); unsafe member names are refused
before any write (AGR Zipper v2.1 AGR_Zipper.zip 2bdd7ff2..., T06); qa.package compares the OKS and Ground passports
(AGR Checker AGR_Checker.zip 0c1e5f74..., T04) and shows the per-defect codes of the validator.
No GeoAGR or team-script code is reproduced (#853).
"""
import json
import os
import re
import subprocess
import zipfile
from contextlib import ExitStack, contextmanager

MIB = 1024 * 1024
# D015 binary units; standards/NPM_STANDARD.yaml archive.max_bytes, VPM_STANDARD.yaml archive.oks/ground_max_bytes
LIMITS = {'npm': 1024 * MIB, 'vpm_oks': 500 * MIB, 'vpm_ground': 1024 * MIB}
ADDRESS = r'[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*'
_ADDRESS = re.compile('^' + ADDRESS + '$')
CODE = re.compile(r'^[0-9]{4}$')
NPM_FBX = re.compile(r'^(?P<code>[0-9]{4})_(?P<address>' + ADDRESS + r')_(?P<part>0[1-9]|1[0-9]|20|Ground)\.fbx$')
VPM_FILE = re.compile(r'^SM_(?P<stem>' + ADDRESS + r')(?P<ext>\.fbx|\.geojson)$')
VPM_TEX = re.compile(r'^T_(?P<stem>' + ADDRESS + r')_(?:Diffuse|ERM|Normal)_[0-9]+\.[0-9]{4}\.png$')
GROUND_UDIM_FILES = ('ground-udim.json', 'ground-udim.md')
_GROUND_MAP_TYPES = ('Diffuse', 'ERM', 'Normal')
OKS_INDEX = re.compile(r'^(?P<address>' + ADDRESS + r')_(?P<index>[0-9]{3})$')
TRAILING_NUMBER = re.compile(r'^(?P<address>' + ADDRESS + r')_(?P<number>[0-9]+)$')
GROUND_ROLES = {'GroundElGlass': 'groundel', 'GroundGlass': 'ground', 'GroundEl': 'groundel',
                'Ground': 'ground', 'Flora': 'flora'}  # longest first; provenance roles [D333]
GROUND_SUFFIXES = tuple(GROUND_ROLES)
OKS_MESH = re.compile(r'^SM_(?P<address>' + ADDRESS + r')_(?P<index>00[1-9]|01[0-9]|020)_(?P<suffix>Main|MainGlass)$')
GROUND_MESH = re.compile(r'^SM_(?P<address>' + ADDRESS + r')_(?P<suffix>' + '|'.join(GROUND_SUFFIXES) + r')$')
NEAR_ORIGIN_M = 100.0  # NPM sits in MSK coordinates: a pivot this close to 0,0,0 is a placement error (lab L04)
# FBX settings of the NPM export (lab L04: GeoAGR's are right except Triangulate, GeoAGR.ms:66578-66605)
GROUND_FBX_PARAMS = (('Animation', False), ('Cameras', False), ('Lights', False), ('ASCII', False),
                     ('FileVersion', 'FBX201400'), ('EmbedTextures', True), ('Triangulate', True),
                     ('SmoothingGroups', True), ('SmoothMeshExport', False), ('ConvertUnit', 'm'),
                     ('UpAxis', 'Y'), ('ScaleFactor', 1.0), ('Preserveinstances', False), ('GeomAsBone', False))
TOOLS = ('qa.package', 'export.zip', 'export.ground_fbx', 'export.geojson_write')


# ---- validator (qa.package engine) -------------------------------------------------------------------------
def validator_argv(python, root, target, profile=None, scene=True):
    argv = [str(python), os.path.join(str(root), 'tools', 'qa', 'validate_package.py'), str(target), '--json']
    if profile is not None:
        if profile not in ('npm', 'vpm'):
            raise ValueError('unsupported profile: ' + repr(profile))
        argv += ['--profile', profile]
    if scene:
        argv.append('--scene')
    return argv


def subprocess_runner(argv, timeout=3600):
    """Run the validator; (exit code, stdout text). The validator exits 0/1/2; anything else is an error."""
    proc = subprocess.run(argv, capture_output=True, timeout=timeout)
    out = proc.stdout.decode('utf-8', errors='replace')
    if proc.returncode not in (0, 1, 2) or not out.strip():
        detail = proc.stderr.decode('utf-8', errors='replace')[-2000:]
        raise RuntimeError('validator failed (exit {}): {}'.format(proc.returncode, detail.strip() or 'no output'))
    return proc.returncode, out


def stage_table(validator_json):
    """Compact stage table V001..V017 of one validator report: id, check, gate, status, non-pass findings."""
    rep = json.loads(validator_json) if isinstance(validator_json, str) else validator_json
    if not isinstance(rep, dict) or not isinstance(rep.get('stages'), list) or 'exit_code' not in rep:
        raise ValueError('validator report without stages/exit_code')
    stages = []
    for s in rep['stages']:
        bad = ['{}: {}: {}'.format(f['status'], f['name'], f['observed']) for f in s.get('findings', [])
               if f.get('status') != 'pass']
        codes = sorted({(f.get('data') or {}).get('code') for f in s.get('findings', [])
                        if f.get('status') == 'fail'} - {None})
        open_codes = sorted({(f.get('data') or {}).get('code') for f in s.get('findings', [])
                             if f.get('status') in ('not_run', 'review')} - {None})
        stages.append({'id': s['id'], 'check': s['check'], 'gate': s['gate'], 'status': s['status'],
                       'non_pass': bad[:8], 'codes': codes, 'open_codes': open_codes})
    return {'target': rep.get('target'), 'profile': rep.get('profile'), 'exit_code': int(rep['exit_code']),
            'stages': stages, 'notes': list(rep.get('notes', []))[:20]}


def validate(target, runner, python, root, profile=None, scene=True):
    code, out = runner(validator_argv(python, root, target, profile, scene))
    full_report = json.loads(out)
    table = stage_table(full_report)
    if table['exit_code'] != code:
        raise RuntimeError('validator exit {} != report exit_code {}'.format(code, table['exit_code']))
    # Retain the complete ValidationReport, not the lossy UI table, for archive rechecks.
    table['validation_report'] = full_report
    return table


def stage_findings(edit, table):
    """Edit-report findings of one validator table: one per failed stage (review/not_run stay in the table)."""
    out = []
    for s in table['stages']:
        if s['status'] == 'fail':
            codes = ' [{}]'.format(', '.join(s['codes'])) if s.get('codes') else ''
            detail = s['check'] + codes + ': ' + '; '.join(f for f in s['non_pass'] if f.startswith('fail'))
            out.append(edit.finding(s['id'], (), detail[:1000]))
    return out


def worst_exit(tables):
    codes = {t['exit_code'] for t in tables}
    return 1 if 1 in codes else 2 if 2 in codes else 0


def qa_targets(path):
    """A file is checked as is; a folder means every top-level *.zip in it (sorted)."""
    path = os.fspath(path)
    if os.path.isfile(path):
        return [path]
    if not os.path.isdir(path):
        raise ValueError('qa.package: no such file or folder: ' + path)
    zips = sorted(os.path.join(path, n) for n in os.listdir(path)
                  if n.lower().endswith('.zip') and os.path.isfile(os.path.join(path, n)))
    if not zips:
        raise ValueError('qa.package: no ZIP in ' + path)
    return zips


def _file_state(paths):
    out = []
    for p in paths:
        st = os.stat(p)
        out.append([os.path.basename(p), int(st.st_size), int(st.st_mtime_ns)])
    return out


# Fields an OKS passport and its Ground passport must share (AGR Checker idea, T04/agr_checker: the pilot validator
# checks one target at a time and never compared them).
CROSS_KEYS = ('address', 'okrug', 'rajon', 'developer', 'designer', 'cadNum', 'ZU_area', 'h_relief', 'act_AGR')


def zip_passport(path):
    """(properties, None) of `SM_<a>[_Ground].geojson` inside `SM_<a>[_Ground].zip`, or (None, reason); never raises."""
    stem = os.path.splitext(os.path.basename(path))[0]
    try:
        with zipfile.ZipFile(path) as z:
            info = z.getinfo(stem + '.geojson')
            if info.flag_bits & 0x1:
                return None, 'encrypted GeoJSON'
            doc = json.loads(z.read(info).decode('utf-8'))
        props = doc['features'][0]['properties']
        if not isinstance(props, dict):
            raise TypeError('properties is not an object')
        return props, None
    except KeyError as exc:
        return None, 'no {} in the archive ({})'.format(stem + '.geojson', exc)
    except (zipfile.BadZipFile, OSError, RuntimeError, EOFError, ValueError, TypeError, IndexError) as exc:
        return None, 'unreadable GeoJSON: {}'.format(exc)


def cross_passports(paths, *, unpaired=None):
    """{zip basename: [(code, detail)]}: OKS `SM_<a>.zip` vs Ground `SM_<a>_Ground.zip` on CROSS_KEYS.

    A compared clean pair has no findings; a mismatch (`geojson_cross`) or unreadable passport
    (`geojson_cross_unread`) is a finding on both archives. Eligible names without a partner are not
    compared and are appended to `unpaired` when supplied (reported as `cross_unpaired` by qa_package)."""
    by_name = {os.path.basename(p): p for p in paths}
    out = {}
    paired = set()
    for name, p in sorted(by_name.items()):
        m = re.match(r'^(SM_' + ADDRESS + r')_Ground\.zip$', name)
        if not m or m.group(1) + '.zip' not in by_name:
            continue
        oks_name = m.group(1) + '.zip'
        paired.update((oks_name, name))
        oks, why_o = zip_passport(by_name[oks_name])
        ground, why_g = zip_passport(p)
        if oks is None or ground is None:
            for failed, why in ((oks_name, why_o), (name, why_g)):
                if why:
                    detail = 'OKS/Ground passports not compared: {}: {}'.format(failed, why)
                    for n in (oks_name, name):
                        out.setdefault(n, []).append(('geojson_cross_unread', detail))
            continue
        diff = [k for k in CROSS_KEYS if oks.get(k) != ground.get(k)]
        if diff:
            detail = '; '.join('{}: {!r} (OKS) != {!r} (Ground)'.format(k, oks.get(k), ground.get(k)) for k in diff)
            for n in (oks_name, name):
                out.setdefault(n, []).append(('geojson_cross', detail[:900]))
    if unpaired is not None:
        unpaired.extend(n for n in sorted(by_name.keys() - paired) if re.fullmatch(r'SM_' + ADDRESS + r'\.zip', n))
    return out


def _counterpart(path):
    """The other archive of an OKS/Ground pair beside a single checked ZIP (read for the cross check only)."""
    folder, name = os.path.split(os.path.abspath(path))
    ground = re.fullmatch(r'(SM_' + ADDRESS + r')_Ground\.zip', name)
    if ground:
        other = os.path.join(folder, ground.group(1) + '.zip')
    elif re.fullmatch(r'SM_' + ADDRESS + r'\.zip', name):
        other = os.path.join(folder, name[:-4] + '_Ground.zip')
    else:
        return None
    return other if os.path.isfile(other) else None


def _build_manifest():
    """build_manifest.py next to this file (#1423), loaded by path like the other sibling cores."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'agr_tools_build_manifest', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_manifest.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cross_masters(paths):
    """{zip basename: [(code, detail)]}: the build manifests of the checked packages must name ONE master revision
    per role (#1423: a VPM rebuilt from an edited master next to a stale NPM is refused; [D328]: the OKS master and
    the Ground source are different roles, never a conflict). Packages without a readable manifest are judged by the
    validator (V001 build manifest), not here."""
    bm = _build_manifest()
    by_role = {}
    for p in paths:
        mp = bm.manifest_path(p)
        shas = bm.manifest_masters(mp) if os.path.isfile(mp) else None
        for role, sha in (shas or {}).items():
            by_role.setdefault(role, {})[os.path.basename(p)] = sha
    out = {}
    for role, masters in sorted(by_role.items()):
        if len(set(masters.values())) < 2:
            continue
        detail = 'packages name different role {} master revisions: '.format(role) + ', '.join(
            '{} -> {}'.format(n, s[:12]) for n, s in sorted(masters.items()))
        for n in masters:
            out.setdefault(n, []).append(('manifest_cross_master', detail[:900]))
    return out


def qa_package(edit, path, runner, python, root, profile=None, scene=True, options=None):
    """Read-only report: one object per checked file (handle = 1-based ordinal).

    For OKS/Ground passports, a compared clean pair has no cross finding; a mismatch or unreadable
    passport adds a finding and makes the plan fail. No partner means not compared (`cross_unpaired`,
    informational only). `cross_checked` lists the neighbour included for a single target, not proof
    of a successful comparison. Failed validator stages and master mismatches (#1423) also add findings."""
    targets = qa_targets(path)
    pair = [p for p in (_counterpart(targets[0]),) if p] if len(targets) == 1 else []
    unpaired = []
    cross = cross_passports(targets + pair, unpaired=unpaired)
    for n, rows in cross_masters(targets + pair).items():
        cross.setdefault(n, []).extend(rows)
    tables, objects = [], []
    for i, t in enumerate(targets, 1):
        table = validate(t, runner, python, root, profile, scene)
        tables.append({k: v for k, v in table.items() if k != 'validation_report'})
        more = [edit.finding(c, (), d) for c, d in cross.get(os.path.basename(t), [])]
        objects.append(edit.entry(i, os.path.basename(t), stage_findings(edit, table) + more))
    state = {'path': os.path.abspath(os.fspath(path)), 'files': _file_state(targets + pair)}
    target_names = [os.path.basename(t) for t in targets]
    exit_code = 1 if any(cross.get(n) for n in target_names) else worst_exit(tables)
    extra = {'options': dict(options or {}), 'scene': bool(scene), 'exit_code': exit_code,
             'reports': tables, 'cross_checked': sorted(os.path.basename(p) for p in pair),
             'cross_unpaired': sorted(set(unpaired).intersection(target_names))}
    return edit.report('qa.package', 'preview', objects=objects, done=target_names,
                       state_hash=edit.fingerprint(state), extra=extra)


# ---- export.zip: member lists by exact grammar ---------------------------------------------------------------
def _vpm_set(stem):
    """VPM set stem (after SM_) -> (address, role, index) with role vpm_oks / vpm_ground, or None (not a set)."""
    if stem.endswith('_Light'):
        return None
    if stem.endswith('_Ground'):
        address = stem[:-len('_Ground')]
        return (address, 'vpm_ground', None) if _ADDRESS.match(address) else None
    m = OKS_INDEX.match(stem)
    if m:
        return m.group('address'), 'vpm_oks', m.group('index')
    return stem, 'vpm_oks', None


def classify_folder(names):
    """Exact-grammar classification of a delivery folder listing.

    Returns {'npm': {(code, address): {'Ground': name, '01': name, ...}},
             'vpm': {stem: {'address', 'role', 'index', 'fbx', 'light', 'geojson', 'png': [...]}},
             'other': [names]}. Each name lands in at most one place."""
    npm, vpm, other, loose = {}, {}, [], []
    for n in sorted(names):
        m = NPM_FBX.match(n)
        if m:
            npm.setdefault((m.group('code'), m.group('address')), {})[m.group('part')] = n
            continue
        m = VPM_FILE.match(n)
        if m and m.group('ext') == '.fbx' and not m.group('stem').endswith('_Light'):
            info = _vpm_set(m.group('stem'))
            if info:
                address, role, index = info
                vpm.setdefault(m.group('stem'), {'address': address, 'role': role, 'index': index, 'fbx': n,
                                                 'light': None, 'geojson': None, 'png': []})
                continue
        loose.append(n)
    for n in loose:
        m = VPM_FILE.match(n)
        t = VPM_TEX.match(n)
        if m and m.group('ext') == '.fbx' and m.group('stem')[:-len('_Light')] in vpm:
            vpm[m.group('stem')[:-len('_Light')]]['light'] = n
        elif m and m.group('ext') == '.geojson' and m.group('stem') in vpm:
            vpm[m.group('stem')]['geojson'] = n
        elif t and t.group('stem') in vpm:
            vpm[t.group('stem')]['png'].append(n)
        else:
            other.append(n)
    return {'npm': npm, 'vpm': vpm, 'other': other}


def delivery_address(cls, address=None):
    """The one address of this run: given, else the unique address that has a Ground FBX (NPM or VPM), else the
    unique address of the VPM OKS sets. Several -> ValueError (mixed addresses are refused, never merged)."""
    if address is not None:
        if not isinstance(address, str) or not _ADDRESS.match(address):
            raise ValueError('invalid address: ' + repr(address))
        return address
    grounds = {a for (_, a), parts in cls['npm'].items() if 'Ground' in parts}
    grounds |= {s['address'] for s in cls['vpm'].values() if s['role'] == 'vpm_ground'}
    if len(grounds) > 1:
        raise ValueError('mixed addresses in one folder: {}; pass options.address'.format(sorted(grounds)))
    if grounds:
        return grounds.pop()
    oks = {s['address'] for s in cls['vpm'].values()}
    if len(oks) == 1:
        return oks.pop()
    raise ValueError('no delivery address: {} candidates; pass options.address'.format(sorted(oks) or 'no'))


def _member_rows(folder, names):
    rows = []
    for n in names:
        st = os.stat(os.path.join(folder, n))
        rows.append({'name': n, 'bytes': int(st.st_size), 'mtime_ns': int(st.st_mtime_ns)})
    return rows


MEMBER_CODES = ('member_nul', 'member_absolute', 'member_traversal', 'member_nested', 'member_empty')
RUN_PREFIX = 'Сборка_'  # AGR_Arxiv 1.5 contract (Инструкция.md «Как собрать проект»): each run a new folder
MARK_OK, MARK_FAIL = 'ГОТОВО.txt', 'ОШИБКА.txt'  # ГОТОВО only after a successful run; ОШИБКА: never a result
RUN_REPORT = 'report.json'


def member_problem(name):
    """(code, reason) why `name` cannot be a member of a flat delivery ZIP, or None.

    AGR Zipper v2.1 (T06/agr_zipper_2506, measured) judged members by basename only: `../x`, `C:/abs`, a NUL name
    (zipfile cuts it) and nested VPM folders all passed. Here such a name is refused before anything is written."""
    if not isinstance(name, str) or not name.strip():
        return 'member_empty', 'empty member name'
    if any(ord(c) < 32 for c in name):
        return 'member_nul', 'control character (NUL) in the name {!r}'.format(name)
    if re.match(r'^[A-Za-z]:', name) or name.startswith(('/', '\\')) or os.path.isabs(name):
        return 'member_absolute', 'absolute path {!r}'.format(name)
    parts = re.split(r'[/\\]', name)
    if '..' in parts or name in ('.', '..'):
        return 'member_traversal', 'path escapes the archive {!r}'.format(name)
    if len(parts) > 1:
        return 'member_nested', 'member in a folder {!r}: delivery ZIPs are flat'.format(name)
    return None


def _listing(folder):
    """(files, folders) directly in `folder`; nothing below it is ever read."""
    files, dirs = [], []
    for n in os.listdir(folder):
        (dirs if os.path.isdir(os.path.join(folder, n)) else files).append(n)
    return sorted(files), sorted(dirs)


def zip_plan(folder, address=None, limits=None):
    """Archives to write for one address, plus skipped items with reasons. No file is touched.

    Sub-folders (nested VPM sets, earlier `Сборка_*` runs) and unsafe names are reported, never packed."""
    folder = os.path.abspath(os.fspath(folder))
    if not os.path.isdir(folder):
        raise ValueError('export.zip: no such folder: ' + folder)
    limits = dict(LIMITS, **(limits or {}))
    files, dirs = _listing(folder)
    skipped = [(n, 'folder: never packed (delivery ZIPs are flat; nested VPM folders are refused)') for n in dirs]
    names = []
    for n in files:
        bad = member_problem(n)
        if bad:
            skipped.append((n, bad[1]))
        else:
            names.append(n)
    cls = classify_folder(names)
    addr = delivery_address(cls, address)
    archives = []

    codes = sorted(c for (c, a) in cls['npm'] if a == addr)
    for (code, a), parts in sorted(cls['npm'].items()):
        if a != addr:
            skipped += [(n, 'address {} is not the delivery address {}'.format(a, addr)) for n in sorted(parts.values())]
    if len(codes) > 1:
        for code in codes:
            skipped += [(n, 'mixed territory codes {} for {}'.format(codes, addr))
                        for n in sorted(cls['npm'][(code, addr)].values())]
    elif codes:
        code = codes[0]
        parts = cls['npm'][(code, addr)]
        oks = sorted(p for p in parts if p != 'Ground')
        problems = []
        if 'Ground' not in parts:
            problems.append('Ground FBX {}_{}_Ground.fbx missing'.format(code, addr))
        if not oks:
            problems.append('no OKS FBX {}_{}_01.fbx'.format(code, addr))
        elif oks != ['{:02d}'.format(i) for i in range(1, len(oks) + 1)]:
            problems.append('OKS parts not 01..{:02d} without gaps: {}'.format(len(oks), oks))
        members = ([parts['Ground']] if 'Ground' in parts else []) + [parts[p] for p in oks]
        archives.append(_archive('{}_{}.zip'.format(code, addr), 'npm', folder, members, limits['npm'], problems))

    for stem, s in sorted(cls['vpm'].items()):
        own = [s['fbx']] + ([s['light']] if s['light'] else []) + ([s['geojson']] if s['geojson'] else []) + s['png']
        if s['address'] != addr:
            m = TRAILING_NUMBER.match(stem)
            if m and m.group('address') == addr:
                why = 'SM_{} is not SM_{}[_NNN]: the OKS index has 3 digits'.format(stem, addr)
            else:
                why = 'address {} is not the delivery address {}'.format(s['address'], addr)
            skipped += [(n, why) for n in own]
            continue
        problems = []
        if not s['geojson']:
            problems.append('GeoJSON SM_{}.geojson missing'.format(stem))
        if len(s['png']) < 3:
            problems.append('{} PNG T_{}_* (Diffuse, ERM, Normal needed)'.format(len(s['png']), stem))
        archives.append(_archive('SM_{}.zip'.format(stem), s['role'], folder, own, limits[s['role']], problems))
    skipped += [(n, 'not in the delivery grammar of {}'.format(addr)) for n in cls['other']]
    return {'folder': folder, 'address': addr, 'archives': archives,
            'skipped': [{'item': n, 'reason': r} for n, r in sorted(skipped)]}


def _archive(name, role, folder, members, limit, problems):
    rows = _member_rows(folder, members)
    total = sum(r['bytes'] for r in rows)
    return {'name': name, 'role': role, 'members': rows, 'bytes_in': total, 'limit': int(limit),
            'problems': list(problems)}


def size_status(n, limit):
    """`<=` binary limit: the limit itself passes, limit + 1 fails (D015, lab L04)."""
    return 'pass' if int(n) <= int(limit) else 'fail'


def zip_preview(edit, folder, address=None, limits=None, options=None):
    plan = zip_plan(folder, address, limits)
    objects = [edit.entry(i, a['name'], [edit.finding('archive', (), p) for p in a['problems']])
               for i, a in enumerate(plan['archives'], 1)]
    state = {'plan': plan}
    out = (options or {}).get('out')
    extra = {'options': dict(options or {}), 'folder': plan['folder'], 'address': plan['address'],
             'archives': plan['archives'], 'run_parent': os.path.abspath(out) if out else plan['folder']}
    done = [a['name'] for a in plan['archives'] if not a['problems']]
    skipped = [edit.skipped(a['name'], '; '.join(a['problems'])) for a in plan['archives'] if a['problems']]
    skipped += [edit.skipped(s['item'], s['reason']) for s in plan['skipped']]
    return edit.report('export.zip', 'preview', objects=objects, done=done, skipped_=skipped,
                       state_hash=edit.fingerprint(state), extra=extra)


def check_members(archive):
    """Every member name of one archive is flat and safe; ValueError before anything is written."""
    for m in archive['members']:
        bad = member_problem(m['name'])
        if bad:
            raise ValueError('{}: {}: {}'.format(archive['name'], bad[0], bad[1]))


def run_folder(parent, stamp=None):
    """A new `Сборка_<YYYYMMDD_HHMMSS>[_N]` folder in `parent` (exclusive mkdir: an existing one is never reused)."""
    import datetime
    parent = os.path.abspath(os.fspath(parent))
    if not os.path.isdir(parent):
        raise ValueError('export.zip: no such output folder: ' + parent)
    stamp = stamp or datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    for i in range(1, 1000):
        path = os.path.join(parent, RUN_PREFIX + stamp + ('' if i == 1 else '_{}'.format(i)))
        try:
            os.mkdir(path)
            return path
        except FileExistsError:
            continue
    raise RuntimeError('export.zip: no free run folder name in ' + parent)


def _marker(run, ok, lines):
    """ГОТОВО.txt only when the run succeeded, else ОШИБКА.txt (AGR_Arxiv contract); exclusive create, UTF-8."""
    name = MARK_OK if ok else MARK_FAIL
    with open(os.path.join(run, name), 'x', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    return name


def delivery_receipt(target):
    """Identity of the final delivered ZIP or Max scene, not of its members/staging copy (#1645).

    This is byte identity only; it never grants geometry or manual acceptance.
    """
    import hashlib
    target = os.fspath(target)
    if os.path.splitext(target)[1].lower() not in ('.zip', '.max'):
        raise ValueError('unsupported delivered file: ' + target)
    if any(c in os.path.basename(target) for c in '\r\n'):
        raise ValueError('delivered filename must be one line')
    value, size = hashlib.sha256(), 0
    with open(target, 'rb') as fh:
        before = os.fstat(fh.fileno())
        for chunk in iter(lambda: fh.read(1024 * 1024), b''):
            value.update(chunk)
            size += len(chunk)
        after = os.fstat(fh.fileno())
    now = os.stat(target)
    signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
    if not size or size != before.st_size or signature(before) != signature(after) or signature(after) != signature(now):
        raise ValueError('empty or changed delivered file: ' + target)
    delivered = {'file': os.path.basename(target), 'sha256': value.hexdigest(), 'size': size}
    line = 'delivered: {file} sha256={sha256} size={size}'.format(**delivered)
    return {'delivered': delivered, 'summary_ru': 'Передан файл (контроль байтов, не приёмка модели):\n' + line}


def check_delivery_receipt(target, receipt):
    """Re-hash the delivered file; refuse partial/malformed/stale receipts, never refresh them."""
    if not isinstance(receipt, dict) or set(receipt) != {'file', 'sha256', 'size'}:
        raise ValueError('partial or unmapped delivered receipt: ' + repr(receipt))
    if (not isinstance(receipt['file'], str) or not receipt['file']
            or not isinstance(receipt['sha256'], str) or re.fullmatch(r'[0-9a-f]{64}', receipt['sha256']) is None
            or type(receipt['size']) is not int or receipt['size'] <= 0):
        raise ValueError('invalid delivered receipt: ' + repr(receipt))
    actual = delivery_receipt(target)
    if actual['delivered'] != receipt:
        raise ValueError('delivered file differs from report: {} expected {}; actual {}'.format(
            os.path.basename(target), receipt, actual['delivered']))
    return actual


def _publish(partial, target):
    """Publish a finished `.partial` under its final name without ever replacing an existing file."""
    try:
        os.link(partial, target)  # fails if the target appeared meanwhile: no clobber
    except OSError:
        if os.path.lexists(target) or os.name != 'nt':
            raise
        os.rename(partial, target)  # Windows rename is atomic no-replace (POSIX rename is forbidden here)


def write_delivery_report(target, body):
    """`<target>.delivery.json` beside the delivered file (#1645, #1682): the one receipt writer.

    `body` must carry the `delivered` receipt of `delivery_receipt(target)`; packers add their report
    fields (status, files, ...). Written to an exclusive `.partial`, then published no-clobber, so a
    reader never sees a half-written report and an existing report is never replaced.
    """
    if not isinstance(body, dict) or not isinstance(body.get('delivered'), dict):
        raise ValueError('delivery report needs the delivered receipt')
    path = os.fspath(target) + '.delivery.json'
    partial = path + '.partial'
    if os.path.lexists(path):
        raise FileExistsError('delivery report {} already exists; choose a new version'.format(path))
    owned = False
    try:
        with open(partial, 'x', encoding='utf-8') as fh:
            owned = True
            json.dump(body, fh, ensure_ascii=False, indent=2)
        _publish(partial, path)
        return path
    finally:
        if owned and os.path.exists(partial):
            os.unlink(partial)


def _shipped_core(name):
    # The installed runtime path-loads package_core without a package or sibling sys.path.
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'agr_tools_' + name, os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ground_face_slots(data, stem):
    """Read (tile, delivery slot) pairs from the binary FBX polygon, UV and material layers."""
    import math
    import struct
    import zlib
    fbx = _shipped_core('handoff_core')
    tile_codec = _shipped_core('udimtile_core')
    if len(data) < 27 or not data.startswith(fbx._FBX_MAGIC):
        raise ValueError('binary FBX 7.x required for Ground UDIM readback')
    version = struct.unpack_from('<I', data, 23)[0]
    if not 7000 <= version < 8000:
        raise ValueError(f'unsupported binary FBX version {version}')

    def children(n):
        return list(fbx._fbx_nodes(data, n[3], n[4], version))

    def props(n):
        return fbx._fbx_props(data, n[2], n[3], n[1])

    def unique(nodes, key):
        found = [n for n in nodes if n[0] == key]
        if len(found) != 1:
            raise ValueError(f'FBX requires exactly one {key}; found {len(found)}')
        return found[0]

    def value(nodes, key):
        v = props(unique(nodes, key))
        if len(v) != 1:
            raise ValueError(f'FBX requires one {key} property')
        return v[0]

    def array(nodes, key):
        v = value(nodes, key)
        if not isinstance(v, list) or not v:
            raise ValueError(f'empty or invalid FBX {key} array')
        return v

    def label(p, kind):
        return p[1].split(b'\x00', 1)[0].decode('utf-8').removeprefix(kind + '::')

    try:
        top = list(fbx._fbx_nodes(data, 27, len(data), version))
        objects, links = {}, {}
        for obj in children(unique(top, 'Objects')):
            if obj[0] not in ('Model', 'Geometry', 'Material'):
                continue
            p = props(obj)
            if (len(p) != 3 or type(p[0]) is not int or not p[0] or p[0] in objects
                    or not isinstance(p[1], bytes) or not isinstance(p[2], bytes)):
                raise ValueError(f'invalid or duplicate FBX {obj[0]}: {p!r}')
            objects[p[0]] = obj, p
        for link in children(unique(top, 'Connections')):
            p = props(link)
            if link[0] != 'C' or not p or p[0] not in (b'OO', b'OP') or len(p) != (3 if p[0] == b'OO' else 4):
                raise ValueError(f'unsupported FBX connection: {p!r}')
            if type(p[1]) is not int or type(p[2]) is not int:
                raise ValueError(f'invalid FBX connection: {p!r}')
            if p[0] == b'OO' and p[1] in objects:
                links.setdefault(p[2], []).append(p[1])

        pairs, used = set(), set()
        for mid, (model, p) in objects.items():
            if model[0] != 'Model' or p[2] == b'Null':
                continue
            name = label(p, 'Model')
            attached = links.get(mid, ())
            geoms = [i for i in attached if objects[i][0][0] == 'Geometry']
            if p[2] != b'Mesh' or len(geoms) != 1 or objects[geoms[0]][1][2] != b'Mesh':
                raise ValueError(f'{name}: unsupported model or geometry binding')
            used.add(geoms[0])
            if name in (f'SM_{stem}Glass', f'SM_{stem}ElGlass') or re.fullmatch(
                    r'UCX_SM_' + re.escape(stem) + r'_[0-9]{3}', name):
                continue  # glass and collision have no Ground map set
            geom = children(objects[geoms[0]][0])
            uv_node, mat_node = (unique(geom, k) for k in ('LayerElementUV', 'LayerElementMaterial'))
            # Check explicit layer references when present; never read a stale/unselected layer.
            layers = [n for n in geom if n[0] == 'Layer']
            for kind, node in (('LayerElementUV', uv_node), ('LayerElementMaterial', mat_node)):
                refs = [value(children(e), 'TypedIndex') for layer in layers for e in children(layer)
                        if e[0] == 'LayerElement' and value(children(e), 'Type') == kind.encode('ascii')]
                if layers and refs != props(node):
                    raise ValueError(f'{name}: unmapped FBX layer {kind}: {refs}')
            uv, mat = children(uv_node), children(mat_node)
            indices = array(geom, 'PolygonVertexIndex')
            verts = array(geom, 'Vertices')
            count = len(verts) // 3
            if len(verts) % 3 or any(not math.isfinite(v) for v in verts):
                raise ValueError(f'{name}: partial or nonfinite FBX vertices')
            if indices[-1] >= 0 or any(type(i) is not int or not -count <= i < count for i in indices):
                raise ValueError(f'{name}: partial or unmapped FBX polygon indices')

            uvs = array(uv, 'UV')
            if len(uvs) % 2 or any(not math.isfinite(v) for v in uvs):
                raise ValueError(f'{name}: partial or nonfinite FBX UVs')
            mapping, reference = (value(uv, k) for k in ('MappingInformationType', 'ReferenceInformationType'))
            if mapping == b'ByPolygonVertex':
                n_uv = len(indices)
            elif mapping in (b'ByVertex', b'ByVertice'):
                n_uv = count
            else:
                raise ValueError(f'{name}: unsupported FBX UV mapping {mapping!r}')
            if reference == b'IndexToDirect':
                uv_indices = array(uv, 'UVIndex')
                if len(uv_indices) != n_uv or any(type(i) is not int or not 0 <= i < len(uvs)//2 for i in uv_indices):
                    raise ValueError(f'{name}: partial or unmapped FBX UVIndex')
            elif reference == b'Direct' and len(uvs) == 2 * n_uv:
                uv_indices = range(n_uv)
            else:
                raise ValueError(f'{name}: partial or unsupported FBX UV reference {reference!r}')

            materials = [label(objects[i][1], 'Material') for i in attached if objects[i][0][0] == 'Material']
            if len(set(materials)) != len(materials):
                raise ValueError(f'{name}: duplicate FBX material connections: {materials}')
            assignments = array(mat, 'Materials')
            mapping_mat, ref_mat = (value(mat, k) for k in ('MappingInformationType', 'ReferenceInformationType'))
            if ref_mat != b'IndexToDirect' or mapping_mat not in (b'AllSame', b'ByPolygon'):
                raise ValueError(f'{name}: unsupported FBX material layout {mapping_mat!r}/{ref_mat!r}')
            if len(assignments) != (1 if mapping_mat == b'AllSame' else sum(i < 0 for i in indices)):
                raise ValueError(f'{name}: partial material assignment')
            slot_by_index = {}
            for i in set(assignments):
                if type(i) is not int or not 0 <= i < len(materials):
                    raise ValueError(f'{name}: unmapped FBX material slot {i}')
                m = re.fullmatch(r'M_' + re.escape(stem) + r'_([1-9][0-9]*)', materials[i])
                if not m:
                    raise ValueError(f'{name}: unmapped Ground material: {materials[i]}')
                slot_by_index[i] = int(m[1])
            face, face_idx = [], 0
            for corner, index in enumerate(indices):
                uv_index = uv_indices[corner if mapping == b'ByPolygonVertex' else (~index if index < 0 else index)]
                face.append((uvs[2 * uv_index], uvs[2 * uv_index + 1]))
                if index < 0:
                    try:
                        tile = tile_codec.face_tile(face)
                    except ValueError as exc:
                        raise ValueError(f'{name} face {face_idx}: {exc}') from exc
                    if not 1001 <= tile <= 1100:
                        raise ValueError(f'{name} face {face_idx}: unsupported Ground UDIM {tile}')
                    pairs.add((tile, slot_by_index[assignments[0 if mapping_mat == b'AllSame' else face_idx]]))
                    face, face_idx = [], face_idx + 1
        orphaned = [label(p, 'Geometry') for i, (n, p) in objects.items() if n[0] == 'Geometry' and i not in used]
        if orphaned or not pairs:
            raise ValueError(f'empty Ground UDIM readback or unbound FBX geometry: {orphaned}')
        return sorted(pairs)
    except (struct.error, zlib.error) as exc:
        raise ValueError(f'truncated or unreadable Ground FBX: {exc}') from exc


def ground_udim_paths(target):
    """Reserved sidecar paths for a canonical Ground VPM archive (one package per output directory)."""
    parent, name = os.path.split(target)
    m = re.fullmatch(r'SM_(' + ADDRESS + r')\.zip', name)
    info = _vpm_set(m[1]) if m else None
    return tuple(os.path.join(parent, n) for n in GROUND_UDIM_FILES) if info and info[1] == 'vpm_ground' else ()


def _ground_udim_payload(packed, stem, archive_sha):
    """Use only verified ZIP members, never a source-side OBJ table or a separate readback receipt."""
    import hashlib
    master = f'SM_{stem}.fbx'
    if master not in packed.namelist():
        raise ValueError('missing Ground FBX: ' + master)
    data = packed.read(master)
    try:
        pairs = _ground_face_slots(data, stem)
    except ValueError as exc:
        raise ValueError(f'{master}: {exc}') from exc
    rows = [{'udim': tile, 'slot': slot, 'material': f'M_{stem}_{slot}',
             'maps': {kind: f'T_{stem}_{kind}_{slot}.{tile}.png' for kind in _GROUND_MAP_TYPES}}
            for tile, slot in pairs]
    expected = {n for row in rows for n in row['maps'].values()}
    actual = {n for n in packed.namelist() if n.lower().endswith('.png')}
    if expected != actual:
        raise ValueError(f'{master}: Ground UDIM maps differ; missing {sorted(expected - actual)}; '
                         f'unmapped {sorted(actual - expected)}')
    report = {'schema': 'ground-udim-package/1', 'archive': f'SM_{stem}.zip', 'archive_sha256': archive_sha,
              'fbx': master, 'fbx_sha256': hashlib.sha256(data).hexdigest(), 'tiles': rows}
    md = [f'# Ground UDIM — `{report["archive"]}`', '', f'ZIP SHA-256: `{archive_sha}`',
          f'FBX SHA-256: `{report["fbx_sha256"]}` (`{master}`)', '',
          '| UDIM | Slot | Material | Diffuse | ERM | Normal |', '| --- | --- | --- | --- | --- | --- |']
    for row in rows:
        maps = ' | '.join(f'`{row["maps"][k]}`' for k in _GROUND_MAP_TYPES)
        md.append(f'| {row["udim"]} | {row["slot"]} | `{row["material"]}` | {maps} |')
    return json.dumps(report, indent=2) + '\n', '\n'.join(md) + '\n'


def _file_identity(stat):
    return stat.st_dev, stat.st_ino


def _file_signature(stat):
    return _file_identity(stat), stat.st_size, stat.st_mtime_ns


def _remove_partial(path, identity):
    try:
        if _file_identity(os.lstat(path)) == identity:
            os.unlink(path)
    except FileNotFoundError:
        pass  # Windows no-replace rename can consume the partial


def open_package_zip(target):
    """Open the shared delivery ZIP writer on an already private staging target."""
    return zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, allowZip64=True)


def npm_site_layout_path(target):
    """External UV layout owned by this NPM ZIP, not by the source folder."""
    return os.fspath(target) + '.uv-layout.json'


def _write_zip(folder, archive, target, expected_sha256=None, *, npm_layout=None):
    """New ZIP via an exclusive `.partial` beside the target, then a no-clobber link; no temp file is left.
    Member names are checked first: an unsafe one is refused before the `.partial` exists.
    Optional expected_sha256 binds exact member names to export-check snapshots; all
    supplied hashes must match before staging, and staged bytes are rechecked before publication.
    Optional npm_layout is (canonical Ground member, bound layout); published beside the ZIP, not inside it."""
    check_members(archive)
    expected_sha256 = {} if expected_sha256 is None else dict(expected_sha256)
    names = {m['name'] for m in archive['members']}
    for name, sha in expected_sha256.items():
        if name not in names:
            raise ValueError('unmapped expected SHA-256 member: ' + str(name))
        if not isinstance(sha, str) or re.fullmatch(r'[0-9a-f]{64}', sha) is None:
            raise ValueError('invalid expected SHA-256 for member: ' + name)
    if os.path.exists(target):
        raise FileExistsError('refusing to overwrite: ' + target)
    partial = target + '.partial'
    sidecars = ground_udim_paths(target)
    is_ground = archive.get('role') == 'vpm_ground' or ground_udim_paths(archive['name'])
    if (is_ground or sidecars) and (not sidecars or archive['name'] != os.path.basename(target)):
        raise ValueError('Ground VPM needs its canonical archive name: ' + archive['name'])
    site_sidecars = []
    if npm_layout is not None:
        member, layout = npm_layout
        if (archive['role'] != 'npm' or member not in names or member != archive['name'][:-4] + '_Ground.fbx'
                or member not in expected_sha256 or layout.get('fbx_sha256') != expected_sha256[member]):
            raise ValueError(f'{member}: site UV layout must bind the NPM ZIP Ground member hash')
        site_sidecars.append((npm_site_layout_path(target),
                              json.dumps(layout, ensure_ascii=False, indent=2, sort_keys=True) + '\n'))
        for path, _ in site_sidecars:
            for candidate in (path, path + '.partial'):
                if os.path.lexists(candidate):
                    raise FileExistsError('output already exists: ' + candidate)
    for path in sidecars:
        for candidate in (path, path + '.partial'):
            if os.path.lexists(candidate):
                raise FileExistsError('refusing to overwrite: ' + candidate)
        if os.path.basename(path).casefold() in {n.casefold() for n in names}:
            raise ValueError('Ground UDIM table is outside the ZIP: ' + path)
    import hashlib
    def digest(stream):
        value = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
        return value.hexdigest()
    if not archive['members']:
        raise ValueError('empty archive members')
    fingerprints, identities = {}, set()
    for member in archive['members']:
        name = member['name']
        source = os.path.join(folder, name)
        if name.casefold() in fingerprints:
            raise ValueError('duplicated archive member: ' + name)
        stat = os.stat(source)
        identity = (stat.st_dev, stat.st_ino) if stat.st_ino else os.path.normcase(os.path.realpath(source))
        if identity in identities:
            raise ValueError('duplicated input file: ' + name)
        identities.add(identity)
        if not os.path.isfile(source) or not stat.st_size:
            raise ValueError('empty or unsupported input file: ' + name)
        with open(source, 'rb') as stream:
            fingerprints[name.casefold()] = digest(stream)
        if name in expected_sha256 and fingerprints[name.casefold()] != expected_sha256[name]:
            raise ValueError(name + ': FBX bytes changed between the export_meta check and the ZIP; nothing written')
    identity = None
    try:
        with open(partial, 'xb') as fh:
            identity = _file_identity(os.fstat(fh.fileno()))
            with open_package_zip(fh) as z:
                for m in archive['members']:
                    z.write(os.path.join(folder, m['name']), arcname=m['name'])
            fh.flush()
            packed_stat = os.fstat(fh.fileno())
        signature = _file_signature(packed_stat)
        size = packed_stat.st_size
        if size_status(size, archive['limit']) != 'pass':
            return None, size
        with open(partial, 'rb') as staged:
            if _file_signature(os.fstat(staged.fileno())) != signature:
                raise ValueError('staged ZIP changed during packaging: ' + partial)
            outputs = list(site_sidecars)
            with zipfile.ZipFile(staged) as packed:
                if sidecars:
                    staged.seek(0)
                    payload = _ground_udim_payload(packed, archive['name'][3:-4], digest(staged))
                    outputs.extend(zip(sidecars, payload))
                for member in archive['members']:
                    name = member['name']
                    with open(os.path.join(folder, name), 'rb') as stream, packed.open(name) as archived:
                        if digest(stream) != fingerprints[name.casefold()] or digest(archived) != fingerprints[name.casefold()]:
                            raise ValueError('input changed during packaging: ' + name)
        with ExitStack() as cleanup, ExitStack() as rollback:
            if outputs:
                table_signatures = {}
                for path, content in outputs:
                    with open(path + '.partial', 'x', encoding='utf-8', newline='\n') as fh:
                        cleanup.callback(_remove_partial, path + '.partial', _file_identity(os.fstat(fh.fileno())))
                        fh.write(content)
                        fh.flush()
                        table_signatures[path] = _file_signature(os.fstat(fh.fileno()))
                for path, _ in outputs:
                    if _file_signature(os.lstat(path + '.partial')) != table_signatures[path]:
                        raise ValueError('staged Ground sidecar changed: ' + path)
                    _publish(path + '.partial', path)
                    rollback.callback(_remove_partial, path, table_signatures[path][0])
                cleanup.close()
            if _file_signature(os.lstat(partial)) != signature:
                raise ValueError('staged ZIP changed during packaging: ' + partial)
            _publish(partial, target)  # ZIP is the last publication; a refused table leaves no ZIP
            rollback.pop_all()
        return target, size
    finally:
        if identity is not None:
            _remove_partial(partial, identity)


@contextmanager
def job_vpm_archive(folder, stem, textures, geojson, report, expected_sha256=None):
    """Stage one job's files exclusively. Keep its ZIP and inputs only after report publication."""
    import shutil
    from pathlib import Path

    folder, report = Path(folder).absolute(), Path(report)
    if member_problem(stem + '.zip'):
        raise ValueError('invalid OKS archive name')
    target = folder.parent / (stem + '.zip')
    gpath = folder / (stem + '.geojson')
    partial = str(report) + '.partial'
    for path in (target, str(target) + '.partial', gpath, report):
        if os.path.lexists(path):
            raise FileExistsError('refusing to overwrite: ' + os.fspath(path))
    members = {p.name for p in folder.iterdir()}
    # These older recipes cannot validate in-package export records. Never ship them or ignore a binding.
    if any(name.casefold() == 'export_meta.json' or name.casefold().endswith('.fbx.export_meta.json')
           for name in members):
        raise ValueError('in-package export metadata requires agr package-vpm')
    if stem + '.fbx' not in members:
        raise ValueError('missing OKS FBX')
    for path in [*(folder / name for name in members), *textures]:
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError('empty or unsupported input file: ' + str(path))

    def own(stack, stream):
        stack.callback(_remove_partial, stream.name, _file_identity(os.fstat(stream.fileno())))

    with ExitStack() as cleanup, ExitStack() as rollback:
        with open(partial, 'x', encoding='utf-8') as stream:
            own(cleanup, stream)
            for source in textures:
                dest = folder / source.name
                with source.open('rb') as src, dest.open('xb') as dst:
                    own(rollback, dst)
                    shutil.copyfileobj(src, dst)
                # Preserve ZIP timestamps without copying a read-only flag onto staged files.
                st = source.stat()
                os.utime(dest, ns=(st.st_atime_ns, st.st_mtime_ns))
                members.add(dest.name)
            if geojson is not None:
                with gpath.open('x', encoding='utf-8') as dst:
                    own(rollback, dst)
                    dst.write(geojson)
                members.add(gpath.name)
            write_oks_archive(folder, stem, members, 'vpm_oks', expected_sha256)
            rollback.callback(_remove_partial, target, _file_identity(target.lstat()))
            yield sorted(members), stream
            stream.flush()
            signature = _file_signature(os.fstat(stream.fileno()))
        if _file_signature(os.lstat(partial)) != signature:
            raise ValueError('staged report changed: ' + partial)
        _publish(partial, report)
        rollback.pop_all()


def write_oks_archive(folder, stem, members, profile, expected_sha256=None):
    """Explicit job selection, including diagnostic single-FBX NPM. Never a delivery pass."""
    name = stem + '.zip'
    if member_problem(name) or profile not in ('vpm_oks', 'npm'):
        raise ValueError('invalid OKS archive name or profile')
    target = os.path.join(os.path.dirname(os.path.abspath(folder)), name)
    archive = {'name': name, 'members': [{'name': f} for f in sorted(members)], 'limit': LIMITS[profile]}
    written, size = _write_zip(folder, archive, target, expected_sha256=expected_sha256)
    if written is None:
        raise ValueError('oversize OKS archive: {} bytes'.format(size))
    return written


def zip_apply(edit, preview, validate_fn=None, limits=None, stamp=None):
    """Write the archives of the unaltered, still current preview into a NEW run folder `Сборка_<time>` (never into
    the delivery folder, never over an existing ZIP) and run the validator on each one written. ГОТОВО.txt only when
    every automatic check passed; only V015-V017 may await Artem's manual acceptance [D323].
    Missing validation or any other open/failed check writes ОШИБКА.txt (binary AGR_Arxiv contract)."""
    plan = preview['plan']
    current = zip_plan(plan['folder'], plan['options'].get('address'), limits)
    edit.require_current(preview, {'plan': current})
    for a in current['archives']:
        check_members(a)  # refusal before anything is written
    run = run_folder(plan['run_parent'], stamp)
    objects, done, skipped, reports, failed = [], [], [], [], []
    pending = set()
    receipts = []
    try:
        for i, a in enumerate(current['archives'], 1):
            if a['problems']:
                skipped.append(edit.skipped(a['name'], '; '.join(a['problems'])))
                objects.append(edit.entry(i, a['name'], [edit.finding('archive', (), p) for p in a['problems']]))
                failed.append('{}: {}'.format(a['name'], '; '.join(a['problems'])))
                continue
            expected = None
            if a['role'] == 'npm':
                folder = current['folder']
                try:
                    # runtime._load_core loads this file by path, without a package
                    # or a sibling sys.path entry. Resolve the shipped owner likewise.
                    import importlib.util
                    spec = importlib.util.spec_from_file_location(
                        'agr_tools_export_meta', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'export_meta.py'))
                    if spec is None or spec.loader is None:
                        raise ImportError('cannot load sibling export_meta.py')
                    meta = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(meta)
                    excluded = {m['name'] for other in current['archives'] if other['role'] != 'npm'
                                for m in other['members']}
                    records = meta.export_records(folder, excluded_files=excluded, profile='npm')
                    def in_archive(name):
                        match = NPM_FBX.fullmatch(name)
                        return match is not None and '{}_{}.zip'.format(
                            match.group('code'), match.group('address')) == a['name']
                    binding, problems = meta.export_binding(
                        folder, a['members'], records, excluded_files=excluded, include_file=in_archive)
                except Exception as exc:
                    binding = {'members': []}
                    problems = ['{}: export metadata unavailable or invalid: {}'.format(
                        ', '.join(m['name'] for m in a['members']), exc)]
                if problems:
                    skipped.append(edit.skipped(a['name'], '; '.join(problems)))
                    objects.append(edit.entry(i, a['name'], [edit.finding('export_binding', (), p) for p in problems]))
                    failed.append('{}: {}'.format(a['name'], '; '.join(problems)))
                    continue
                expected = {r['name']: r['recorded_sha256'] for r in binding['members']}
            target, size = _write_zip(current['folder'], a, os.path.join(run, a['name']), expected_sha256=expected)
            findings = []
            if target is None:
                findings.append(edit.finding('size', (), '{} B > {} B (binary limit, D015); not written'.format(
                    size, a['limit'])))
                skipped.append(edit.skipped(a['name'], 'over the size limit; not written'))
                failed.append('{}: {} B over the limit {} B'.format(a['name'], size, a['limit']))
            else:
                done.append(a['name'])
                receipt = delivery_receipt(target)
                write_delivery_report(target, receipt)
                receipts.append(receipt)
                if validate_fn is not None:
                    table = validate_fn(target)
                    check_delivery_receipt(target, receipt['delivered'])
                    if (not isinstance(table, dict) or type(table.get('exit_code')) is not int
                            or table['exit_code'] not in (0, 1, 2)):
                        raise ValueError('invalid validator result for ' + a['name'])
                    if not isinstance(table.get('stages'), list) or any(
                            not isinstance(s, dict) or not {'id', 'status', 'check', 'gate'} <= set(s)
                            for s in table['stages']):
                        raise ValueError('partial validator stages for ' + a['name'])
                    # Embedded Max stays stdlib-only; pin these profile inventories to
                    # DELIVERY_VALIDATOR.yaml in the contract regression.
                    profile = 'npm' if re.match(r'^[0-9]{4}_', a['name']) else 'vpm'
                    numbers = ((1, 2, 3, 4, 5, 6, 12, 14, 15, 17) if profile == 'npm'
                               else (1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17))
                    expected = {'V{:03d}'.format(n) for n in numbers}
                    ids = [s['id'] for s in table['stages']]
                    if (any(not isinstance(sid, str) for sid in ids)
                            or len(ids) != len(expected) or set(ids) != expected):
                        missing = sorted(expected - {sid for sid in ids if isinstance(sid, str)})
                        raise ValueError('invalid validator stage inventory for {}: missing {}; '
                                         'expected exactly {}'.format(a['name'], ', '.join(missing),
                                                                      ', '.join(sorted(expected))))
                    full_report = table.get('validation_report')
                    if not isinstance(full_report, dict) or not full_report:
                        raise ValueError('missing validation_report for ' + a['name'])
                    try:
                        stored_table = stage_table(full_report)
                    except (KeyError, TypeError, ValueError) as exc:
                        raise ValueError('invalid validation_report for ' + a['name']) from exc
                    if (stored_table['profile'] != profile or table.get('profile') != profile
                            or stored_table['exit_code'] != table['exit_code']
                            or stored_table['stages'] != table['stages']):
                        raise ValueError('validation_report disagrees with validator table for ' + a['name'])
                    if full_report.get('target_sha256') != receipt['delivered']['sha256']:
                        raise ValueError('delivered file hash differs from validation_report for ' + a['name'])
                    with open(target + '.validation.json', 'x', encoding='utf-8') as fh:
                        json.dump(full_report, fh, ensure_ascii=False, indent=2, allow_nan=False)
                    reports.append({k: v for k, v in table.items() if k != 'validation_report'})
                    findings += stage_findings(edit, table)
                    open_stages = [s for s in table['stages'] if s['status'] != 'pass']
                    manual_only = bool(open_stages) and all(
                        s['id'] in ('V015', 'V016', 'V017') and s['gate'] == 'manual_review'
                        and s['status'] in ('review', 'not_run') for s in open_stages)
                    # [D323]: technical readiness is not Artem's manual acceptance.
                    if manual_only and table['exit_code'] in (0, 2):
                        pending.update(s['id'] for s in open_stages)
                    elif table['exit_code'] != 0 or open_stages or not table['stages']:
                        reasons = ['{} [{}]'.format(s['id'], ', '.join(s.get('codes', []) + s.get('open_codes', [])))
                                   for s in table['stages'] if s['status'] != 'pass']
                        failed.append('{}: validator exit {} ({})'.format(
                            a['name'], table['exit_code'], '; '.join(reasons)))
                else:
                    failed.append('{}: validator not run (validate_fn=None)'.format(a['name']))
            objects.append(edit.entry(i, a['name'], findings))
        if not current['archives']:
            failed.append('no archive in the plan')
        skipped += [edit.skipped(s['item'], s['reason']) for s in current['skipped']]
        ok = not failed
        extra = {'folder': current['folder'], 'address': current['address'], 'reports': reports,
                 'delivered': [r['delivered'] for r in receipts],
                 'summary_ru': '\n'.join(r['summary_ru'] for r in receipts),
                 'exit_code': worst_exit(reports) if reports else None, 'run_folder': run,
                 'marker': MARK_OK if ok else MARK_FAIL}
        rep = edit.report('export.zip', 'apply', objects=objects, done=done, skipped_=skipped, extra=extra)
        with open(os.path.join(run, RUN_REPORT), 'x', encoding='utf-8') as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=1)
    except Exception as exc:
        _marker(run, False, ['export.zip: ОШИБКА', 'run stopped: {}'.format(exc)] + failed)
        raise
    _marker(run, ok, ['export.zip: ' + ('ГОТОВО' if ok else 'ОШИБКА'), 'address: ' + current['address']]
            + ['written: ' + n for n in done] + [r['summary_ru'] for r in receipts] + failed
            + (['ждут ручной приёмки Артёма: ' + ', '.join(sorted(pending))] if ok and pending else []))
    return rep


# ---- export.ground_fbx: NPM FBX split by the suffix grammar --------------------------------------------------
def role_of(name):
    """Provenance role shared by package manifests [D333]. File grouping remains Ground [D097].

    The existing suffix vocabulary also covers texture, collision and Light names; exact tokens only.
    GroundEl/Flora keep independent sources even inside the combined Ground FBX.
    """
    stem = os.path.splitext(os.path.basename(os.fspath(name)))[0]
    tokens = stem.split('_')
    if tokens[0] == 'T' and len(tokens) >= 4:
        suffix = tokens[-3]
    else:
        if len(tokens) > 1 and tokens[-1] == 'Light':
            tokens.pop()
        if len(tokens) > 1 and tokens[0] == 'UCX' and tokens[-1].isdigit():
            tokens.pop()
        suffix = tokens[-1]
    return GROUND_ROLES.get(suffix, 'oks')


def classify_mesh(name):
    """('ground', address, suffix) | ('oks', address, NNN) | None. Suffix grammar of docs/domain/geometry.md:39-44;
    Flora belongs to the Ground file (D097), unlike GeoAGR's lowercase 'ground' substring test (GeoAGR.ms:66611)."""
    m = GROUND_MESH.match(name)
    if m:
        return 'ground', m.group('address'), m.group('suffix')
    m = OKS_MESH.match(name)
    if m:
        return 'oks', m.group('address'), m.group('index')
    return None


def ground_plan(nodes, code, address=None, folder=None, exists=os.path.exists):
    """FBX files of one NPM delivery from node facts; no file is touched.

    nodes: [{'handle', 'name', 'geometry': bool, 'material': class name or None, 'pivot_m': distance of the pivot
    to 0,0,0 in metres, 'hidden': bool}]. Returns {'files': [{'name', 'role', 'nodes', 'handles', 'target'}],
    'findings': {handle: [(code, detail)]}, 'skipped': [(name, reason)], 'address', 'code'}.
    Mixed addresses raise (never merged); the file name comes from the address field, not from a selected object."""
    if not isinstance(code, str) or not CODE.match(code):
        raise ValueError('territory code must be 4 digits (options.code or AGR_CODE): ' + repr(code))
    findings, skipped, groups, addresses = {}, [], {'ground': [], 'oks': {}}, set()
    for n in sorted(nodes, key=lambda x: x['name']):
        h, name = n['handle'], n['name']
        if name.startswith('UCX_'):
            skipped.append((name, 'UCX is not exported to NPM'))
            continue
        cls = classify_mesh(name)
        if cls is None:
            skipped.append((name, 'not SM_{Address}_{Ground|GroundGlass|GroundEl|GroundElGlass|Flora} '
                                  'or SM_{Address}_{001..020}_{Main|MainGlass}'))
            continue
        role, addr, key = cls
        if address is not None and addr != address:
            skipped.append((name, 'address {} is not the delivery address {}'.format(addr, address)))
            continue
        addresses.add(addr)
        bad = []
        if not n.get('geometry'):
            bad.append(('not_geometry', 'not a geometry object'))
        if n.get('hidden'):
            bad.append(('hidden', 'hidden: unhide it yourself (the tool never unhides)'))
        if n.get('material') not in (None, 'Standardmaterial', 'StandardMaterial', 'Standard'):
            bad.append(('material', 'material {} is not Standard'.format(n.get('material'))))
        pivot = n.get('pivot_m')
        if not isinstance(pivot, (int, float)) or pivot <= NEAR_ORIGIN_M:
            bad.append(('placement', 'pivot {} m from 0,0,0: NPM needs MSK coordinates (> {} m)'.format(
                pivot, NEAR_ORIGIN_M)))
        if bad:
            findings[h] = bad
        if role == 'ground':
            groups['ground'].append(n)
        else:
            groups['oks'].setdefault(key, []).append(n)
    if len(addresses) > 1:
        raise ValueError('mixed addresses {}: pass options.address'.format(sorted(addresses)))
    if not addresses:
        raise ValueError('no Ground or OKS mesh in the NPM grammar among the nodes')
    addr = addresses.pop()
    files = []
    if groups['ground']:
        files.append(('{}_{}_Ground.fbx'.format(code, addr), 'ground', groups['ground']))
    oks = sorted(groups['oks'])
    if len(oks) > 20:
        raise ValueError('more than 20 OKS ({}): NPM allows parts 01..20'.format(len(oks)))
    for i, index in enumerate(oks, 1):
        files.append(('{}_{}_{:02d}.fbx'.format(code, addr, i), 'oks', groups['oks'][index]))
    out = []
    for name, role, group in files:
        target = os.path.join(folder, name) if folder else name
        out.append({'name': name, 'role': role, 'nodes': sorted(n['name'] for n in group),
                    'handles': sorted(int(n['handle']) for n in group), 'target': target,
                    'exists': bool(folder) and exists(target)})
    return {'files': out, 'findings': findings, 'skipped': skipped, 'address': addr, 'code': code}


def ground_report(edit, mode, plan, nodes, state=None, done=(), extra_findings=None, extra=None):
    """Edit report of the NPM FBX split: one object per node (guards), skipped nodes/files, done files."""
    objects = []
    for n in sorted(nodes, key=lambda x: int(x['handle'])):
        items = [edit.finding(c, (), d) for c, d in plan['findings'].get(n['handle'], [])]
        items += [edit.finding(c, (), d) for c, d in (extra_findings or {}).get(n['name'], [])]
        objects.append(edit.entry(n['handle'], n['name'], items))
    skipped = [edit.skipped(n, r) for n, r in plan['skipped']]
    skipped += [edit.skipped(f['name'], 'exists; refusing to overwrite') for f in plan['files'] if f['exists']]
    ambiguous = []
    if mode == 'preview':
        done = [f['name'] for f in plan['files'] if not f['exists']]
    info = {'address': plan['address'], 'code': plan['code'],
            'files': [{k: f[k] for k in ('name', 'role', 'nodes', 'target')} for f in plan['files']]}
    info.update(extra or {})
    return edit.report('export.ground_fbx', mode, objects=objects, done=list(done), skipped_=skipped,
                       ambiguous=ambiguous, state_hash=None if mode == 'apply' else edit.fingerprint(state),
                       extra=info)

# ---- export.geojson_write: the VPM GeoJSON passport -----------------------------------------------------------
# GeoAGR Create/Save/Load (GeoAGR.ms:64642-64644) are disabled buttons without any handler: nothing to port.
# Value convention (issue #1107 / D220): `okrug` is the standard Moscow administrative-okrug abbreviation
# (e.g. «ЮАО»; the regulation's own example is «СВАО»), not the full name. Both fields pass through from
# `options.properties`; the writer never converts units, never abbreviates/expands a value and never invents one.
# `ZU_area` unit is hectares (reg p.53 table 1 row 10 «Площадь участка, га», <=4 decimals); the customer's ELV
# file writes 10386.0000 (m²) in the same field — an outlier; ha per [D223] (docs/domain/conflicts.md #48).
PROPERTY_KEYS = ('address', 'okrug', 'rajon', 'name', 'developer', 'designer', 'cadNum', 'FNO_code', 'FNO_name',
                 'ZU_area', 'h_relief', 'h_otn', 'h_abs', 's_obsh', 's_naz', 's_podz', 'spp_gns', 'act_AGR',
                 'imageBase64', 'other')  # standards/VPM_STANDARD.yaml geojson.properties_keys
OKS_MAY_BE_EMPTY = ('other', 'act_AGR')
GROUND_NULLABLE = ('FNO_name', 'FNO_code', 'h_otn', 'h_abs', 's_obsh', 's_naz', 's_podz', 'spp_gns', 'other')
METRIC_PROPERTIES = ('ZU_area', 'h_relief', 'h_otn', 'h_abs', 's_obsh', 's_naz', 's_podz', 'spp_gns')
VPM_MESH = re.compile(r'^SM_(?P<address>' + ADDRESS + r')_(?P<suffix>Main|MainGlass|GroundElGlass|GroundGlass|'
                      r'GroundEl|Ground|Flora)$')
GLASS_SUFFIXES = ('MainGlass', 'GroundGlass', 'GroundElGlass')
COORD_DECIMALS = 3


def jpeg_size(data):
    """(width, height) of a baseline/progressive JPEG from its SOF marker, stdlib only; ValueError otherwise."""
    if not isinstance(data, (bytes, bytearray)) or data[:2] != b'\xff\xd8':
        raise ValueError('not a JPEG (no SOI marker)')
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise ValueError('broken JPEG marker at byte {}'.format(i))
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = int.from_bytes(data[i + 2:i + 4], 'big')
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if i + 9 > len(data):
                break
            return int.from_bytes(data[i + 7:i + 9], 'big'), int.from_bytes(data[i + 5:i + 7], 'big')
        i += 2 + length
    raise ValueError('JPEG without a frame header')


def preview_image(data):
    """(base64 text, findings) of the 256x256 JPG preview (reg p.54); the tool never resizes (GeoAGR shelled out to
    ImageMagick `magick`, GeoAGR.ms:64859)."""
    import base64
    try:
        size = jpeg_size(data)
    except ValueError as exc:
        return None, [('image', 'picture: {} (a 256x256 JPG is needed)'.format(exc))]
    if size != (256, 256):
        return None, [('image', 'picture is {}x{}; a 256x256 JPG is needed'.format(*size))]
    return base64.b64encode(bytes(data)).decode('ascii'), []


def geojson_stem(names):
    """(stem, ground, address, glass mesh names) from the VPM mesh names: OKS `SM_{A}_Main*` -> SM_{A},
    Ground family -> SM_{A}_Ground. One address and one role per GeoJSON; anything else raises."""
    roles, addresses, glass, other = set(), set(), [], []
    for n in names:
        m = VPM_MESH.match(n)
        if not m:
            if not n.startswith('UCX_'):
                other.append(n)
            continue
        addresses.add(m.group('address'))
        roles.add('oks' if m.group('suffix').startswith('Main') else 'ground')
        if m.group('suffix') in GLASS_SUFFIXES:
            glass.append(n)
    if len(addresses) != 1:
        raise ValueError('one address per GeoJSON, got {}'.format(sorted(addresses) or 'none'))
    if len(roles) != 1:
        raise ValueError('OKS and Ground meshes together: one GeoJSON per OKS / per Ground (select one set)')
    address, ground = addresses.pop(), roles.pop() == 'ground'
    return ('SM_{}_Ground'.format(address) if ground else 'SM_{}'.format(address)), ground, address, sorted(glass)


def pivot_coordinates(pivot_report):
    """MSK-77 insertion point [x, y] (3 decimals) from the export.pivot_place preview (branch A): its common pivot
    `plan.pivot_value` = [centre X, centre Y, floor]. A stub/failed preview is an error, never a guessed point."""
    import math
    if not isinstance(pivot_report, dict) or pivot_report.get('status') == 'not_implemented':
        raise ValueError('export.pivot_place is not implemented yet (#908 branch A): the GeoJSON point needs its pivot')
    plan = pivot_report.get('plan') or {}
    value = plan.get('pivot_value')
    if pivot_report.get('status') != 'pass' or not isinstance(value, list) or len(value) != 3:
        raise ValueError('export.pivot_place preview without a pivot: {}'.format(pivot_report.get('status')))
    x, y = float(value[0]), float(value[1])
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError('non-finite pivot')
    return [round(x, COORD_DECIMALS), round(y, COORD_DECIMALS)], plan.get('floor')


def glasses_entry(materials):
    """`Glasses`: [] without glass, else ONE object keyed by glass material name (conflict #13). Values come from the
    glass material (diffuse colour, opacity, IOR, glossiness); identical glass is one material."""
    if not materials:
        return []
    out = {}
    for m in sorted(materials, key=lambda x: x['name']):
        rgb = [int(round(max(0.0, min(255.0, float(c))))) for c in m['diffuse']]
        out[m['name']] = {'color_RGB': {'Red': rgb[0], 'Green': rgb[1], 'Blue': rgb[2]},
                          'transparency': round(max(0.0, min(100.0, float(m['opacity']))) / 100.0, 3),
                          'refraction': round(max(1.0, min(3.0, float(m.get('ior') or 1.5))), 3),
                          'roughness': round(1.0 - max(0.0, min(100.0, float(m.get('glossiness', 0.0)))) / 100.0, 3),
                          'metallicity': 0.0}
    return [out]


def property_findings(properties, ground):
    """Missing/empty mandatory values are findings (never invented); unknown keys are an error."""
    import math
    if not isinstance(properties, dict):
        raise ValueError('options.properties must be an object of the App.3 keys')
    unknown = sorted(set(properties) - set(PROPERTY_KEYS))
    if unknown or 'imageBase64' in properties:
        raise ValueError('unknown or reserved property keys: {}'.format(unknown or ['imageBase64']))
    may_be_empty = GROUND_NULLABLE if ground else OKS_MAY_BE_EMPTY
    out = []
    for key in PROPERTY_KEYS:
        if key == 'imageBase64':
            continue
        value = properties.get(key)
        if value in (None, '') and key not in may_be_empty:
            out.append(('property', '{} is empty: a mandatory value (ask the customer, never invent it)'.format(key)))
        elif value not in (None, '') and key in METRIC_PROPERTIES and type(value) not in (float, int):
            out.append(('property', key + ' must be a JSON number in App.3 units'))
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError(key + ' must be finite')
    return out


def geojson_document(properties, image_b64, coordinates, glasses, ground):
    """The UTF-8 bytes of the passport: FeatureCollection / ObjectFeature / Point, exact App.3 key order."""
    may_be_empty = GROUND_NULLABLE if ground else OKS_MAY_BE_EMPTY
    props = {}
    for key in PROPERTY_KEYS:
        if key == 'imageBase64':
            props[key] = image_b64 or ''
        else:
            value = properties.get(key)
            props[key] = '' if value is None and key in may_be_empty else value
    doc = {'type': 'FeatureCollection', 'features': [{'type': 'ObjectFeature', 'properties': props,
           'geometry': {'type': 'Point', 'coordinates': list(coordinates)}, 'Glasses': glasses}]}
    return json.dumps(doc, ensure_ascii=False, indent=1, allow_nan=False).encode('utf-8')


def geojson_plan(names, properties, image_bytes, pivot_report, glass_materials, folder, exists=os.path.exists):
    stem, ground, address, glass_meshes = geojson_stem(names)
    findings = property_findings(properties, ground)
    if image_bytes is None:
        image_b64, more = None, [('image', 'no picture: options.image must name a 256x256 JPG')]
    else:
        image_b64, more = preview_image(image_bytes)
    findings += more
    coords, floor = pivot_coordinates(pivot_report)
    if glass_meshes and not glass_materials:
        findings.append(('glass', 'glass meshes {} without a material'.format(glass_meshes)))
    glasses = glasses_entry(glass_materials)
    target = os.path.join(folder, stem + '.geojson')
    data = geojson_document(properties, image_b64, coords, glasses, ground)
    return {'stem': stem, 'ground': ground, 'address': address, 'target': target, 'exists': exists(target),
            'coordinates': coords, 'floor': floor, 'glass_meshes': glass_meshes,
            'glass_materials': sorted(m['name'] for m in glass_materials), 'findings': findings, 'data': data}