"""new-case: OBSERVE replay of #215, with independent close-up and canonical ZIP-name controls."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PREV = 'fdffd79b369f71bff8ce7bfbe459a0e2a10439af'
PAST = 'docs/research/autoresearch-delivery-package-r215'
DRIVE = Path('G:/Мой диск/AGR-evidence/215-moskovsky-markings-union')
SOURCE = Path('C:/x/ar205/in/W/0000_MoskovskySosh1200.zip')
MEMBER = '0000_MoskovskySosh1200_Ground.fbx'
BLENDER = Path('C:/Program Files/Blender Foundation/Blender 5.1/blender.exe')
PINS = {
    SOURCE: 'ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d',
    BLENDER: '1e6624af112b3c936f4b038b025ebd2bf00ae72c4b62881a6787166d71c58fa5',
    DRIVE / 'SHA256SUMS.txt': 'adc1abf00232e4325c56e7e816bbed0d3bf64c9681de2b1ed6abaa107247f8c1',
    **{DRIVE / 'W' / tag / MEMBER: digest for tag, digest in {
        'N': '8b900017b0574158a5a1939f2e0b0563b2961d949abd2a38056e21f4df4a1be4',
        'U': '9522e603f8fdb15a83311161588d1ead15465a2faebf4d4c9b251f1d0ef678c6',
        'D': 'e684d5031a799410648aab8ace07c3dfcc4da4074a165e0b5e01fc5b7e8b0b21',
    }.items()},
}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf8', newline='\n')


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


def snapshot():
    actual = {path: sha(path) for path in PINS}
    if actual != PINS:
        raise RuntimeError(f'input hash drift: {[str(p) for p in PINS if actual[p] != PINS[p]]}')
    return {str(path): digest for path, digest in actual.items()}


def draw(worker, current, reference, out):
    # Blender-only entrypoint; reuse #215 selector, surface and camera helpers at exact Git blob.
    import bpy
    from mathutils import Vector

    ns = {'__file__': str(worker), '__name__': 'r215_worker'}
    text = worker.read_text(encoding='utf8').rstrip()
    if not text.endswith('\nmain()'):
        raise RuntimeError('unexpected #215 worker entrypoint')
    exec(compile(text.removesuffix('\nmain()'), str(worker), 'exec'), ns)
    gobj, is_marking, mat_name = (ns[key] for key in ('ground_obj', 'is_marking', 'mat_name'))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(reference))
    g = gobj()
    v, tris, polys = ns['world_tris'](g)
    top = []
    for i, (tri, pi) in enumerate(zip(tris, polys, strict=True)):
        if not is_marking(mat_name(g, g.data.polygons[pi])):
            continue
        a, b, c = (Vector(v[j]) for j in tri)
        cross = (b-a).cross(c-a)
        if cross.z > 0:
            top.append((cross.length, -i, (a+b+c)/3))
    area2, idx, anchor = max(top, key=lambda r: r[:2])
    far_pos, far_target = map(Vector, ns['cams_for']([g])['top'])
    views = {'wide_default': (far_pos, far_target, 0.05, 100000.0),
             'wide_near': (far_pos, far_target, (far_pos-far_target).length/2, 100000.0)}
    for name, delta in [('close_top', (0,0,6)), ('close_oblique', (4,-4,4))]:
        delta = Vector(delta)
        views[name] = (anchor+delta, anchor, delta.length/2, delta.length*1.5)
    g.name = 'R216_REFERENCE'
    if current == reference:
        surface = {'identity': True, 'max_out_vertex_to_ref_surface_m': 0,
                   'max_ref_vertex_to_out_surface_m': 0}
    else:
        bpy.ops.import_scene.fbx(filepath=str(current))
        native = gobj()
        surface = ns['surface_stats'](native, g)
        surface['max_ref_vertex_to_out_surface_m'] = ns['surface_stats'](g, native)[
            'max_out_vertex_to_ref_surface_m']
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(current))
    g = gobj()
    for obj in ns['meshes']():
        obj.hide_render = obj != g
    marked = [p for p in g.data.polygons if is_marking(mat_name(g,p))]
    s = bpy.context.scene
    s.render.engine = 'BLENDER_WORKBENCH'
    sh = s.display.shading
    sh.light, sh.color_type, sh.show_backface_culling = 'FLAT', 'MATERIAL', False
    for mat in bpy.data.materials:
        base = mat.name.split('.')[0]
        h = hashlib.sha256(base.encode()).digest()
        mat.diffuse_color = (1, 1, 1, 1) if is_marking(base) else (*(x/400 for x in h[:3]), 1)
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 1200, 900, 100
    s.render.image_settings.file_format = 'PNG'
    cam = bpy.data.objects.new('R216', bpy.data.cameras.new('R216'))
    s.collection.objects.link(cam)
    cam.data.lens = 35
    s.camera = cam
    for name, (loc, tgt, near, far) in views.items():
        cam.location = loc
        cam.rotation_euler = (tgt-loc).to_track_quat('-Z','Y').to_euler()
        cam.data.clip_start, cam.data.clip_end = near, far
        s.render.filepath = str(out / f'{name}.png')
        bpy.ops.render.render(write_still=True)
    dump(out/'readback.json', {'surface': surface, 'vertices': len(g.data.vertices),
         'marking_faces': len(marked), 'marking_vertices': len({i for p in marked for i in p.vertices}),
         'anchor_triangle': -idx, 'anchor_area_m2': area2/2, 'blender': bpy.app.version_string,
         'views': {name: [list(loc), list(tgt), near, far] for name,(loc,tgt,near,far) in views.items()}})


def subprocess_log(command, out, timeout):
    with out.open('wb') as log, out.with_suffix('.err').open('wb') as err:
        return subprocess.run(command, cwd=ROOT, stdout=log, stderr=err, timeout=timeout).returncode


def visual(out, fbx, receipts, started):
    import numpy as np
    from PIL import Image

    worker = out/'worker.txt'
    worker.write_bytes(git('show', f'{PREV}:{PAST}/blender_r215.py'))
    receipts['reused_worker_sha256'] = sha(worker)
    for rnd in range(1,4):
        paths = {}
        for tag, src in fbx.items():
            dest = out/f'{rnd}-{tag}'
            dest.mkdir()
            left = 120 - (time.monotonic()-started)
            if left <= 0:
                return 'budget_stop'
            code = subprocess_log([str(BLENDER), '-b', '--factory-startup', '--disable-autoexec',
                                   '-noaudio', '--python-exit-code', '1', '--python', str(Path(__file__)),
                                   '--', 'draw', str(worker), str(src), str(fbx['O']), str(dest)], dest/'blender.log', left)
            if code != 0:
                raise RuntimeError(f'Blender renderer {tag}/{rnd} rc={code}; see {dest}')
            paths[tag] = dest
        counts = {}
        for tag, base in [('N','O'), ('U','N'), ('D','N')]:
            diff = {}
            for file in sorted(paths[tag].glob('*.png')):
                with Image.open(file) as im, Image.open(paths[base]/file.name) as ref:
                    a, b = (np.asarray(i.convert('RGB'), dtype=np.int16) for i in (im,ref))
                if a.shape != (900,1200,3) or b.shape != a.shape:
                    raise RuntimeError(f'unexpected image shape: {file}')
                changed = int((np.abs(a-b).max(axis=2)>8).sum())
                diff[file.stem] = {'changed': changed, 'pct': changed/(900*1200)*100}
            if set(diff) != {'wide_default','wide_near','close_top','close_oblique'}:
                raise RuntimeError(f'incomplete sheet {tag}: {diff.keys()}')
            counts[f'{base}-{tag}'] = diff
        receipts['rounds'].append({'diff': counts, 'readback': {t:load(p/'readback.json') for t,p in paths.items()}})
        dump(out/'progress.json', receipts)
    return 'complete'


def official(out, fbx, receipts, started):
    # Exact historic ZIP builder, but with canonical basenames and independent member parity.
    blob = git('show', f'{PREV}:{PAST}/run.py')
    ns = {'__file__':str(out/'historic'/'run.py'), '__name__':'r215_runner'}
    exec(compile(blob, str(ns['__file__']), 'exec'), ns)
    receipts['reused_runner_sha256'] = hashlib.sha256(blob).hexdigest()
    targets = {}
    with zipfile.ZipFile(SOURCE) as src:
        source_members = {i.filename: hashlib.sha256(src.read(i)).hexdigest() for i in src.infolist()}
    receipts['members_original'] = source_members
    for tag in 'NUD':
        dest = out/tag/SOURCE.name
        dest.parent.mkdir()
        ns['build_zip'](SOURCE, MEMBER, fbx[tag], dest)
        with zipfile.ZipFile(dest) as archive:
            got = {i.filename: hashlib.sha256(archive.read(i)).hexdigest() for i in archive.infolist()}
        expected = source_members | {MEMBER:sha(fbx[tag])}
        if got != expected or got[MEMBER] == source_members[MEMBER]:
            raise RuntimeError(f'member parity {tag}')
        targets[tag] = dest
    receipts['archives'] = {tag: sha(path) for tag,path in targets.items()}
    for rnd in range(1,4):
        result = {}
        for tag in 'NUD':
            left = 650-(time.monotonic()-started)
            if left < 45:
                return 'budget_stop'
            report = out/f'{rnd}-{tag}.json'
            rc = subprocess_log(['uv','run','--offline','--locked','agr','validate',str(targets[tag]),
                                 '--scene','--profile','npm','--json'], report,left)
            raw = load(report)
            if rc not in (0,1,2) or raw.get('target_sha256') != receipts['archives'][tag] or raw.get('code_commit') != receipts['head']:
                raise RuntimeError(f'validator receipt refused: {report}, rc={rc}, seen={raw.get("code_commit")}')
            stage = {s['id']:s['status'] for s in raw['stages']}
            if not set(ns['VSTAGES'])-{'V007'} <= stage.keys():
                raise RuntimeError(f'incomplete NPM stage inventory: {report}')
            result[tag] = {'rc':rc,'stages':stage,'m1':sum(stage.get(v)=='fail' for v in ns['VSTAGES']),
                           'findings':{s['id']:[(f['name'],f['status'],f.get('observed')) for f in s['findings'] if f['status']=='fail']
                                       for s in raw['stages'] if s['id'] in ns['VSTAGES']}}
            receipts['partial_round'] = result
            dump(out/'progress.json',receipts)
        receipts['rounds'].append(result)
        del receipts['partial_round']
        if rnd == 1 and 3*(time.monotonic()-started) > 650:
            return 'budget_stop'
    receipts['medians'] = {tag:statistics.median(r[tag]['m1'] for r in receipts['rounds']) for tag in 'NUD'}
    receipts['paired_delta'] = {tag:[r[tag]['m1']-r['N']['m1'] for r in receipts['rounds']] for tag in 'UD'}
    if receipts['archives'] != {tag:sha(path) for tag,path in targets.items()}:
        raise RuntimeError('candidate ZIP changed during validation')
    return 'complete'


def main():
    mode, location = sys.argv[1:]
    out = Path(location).resolve()
    before = snapshot()
    head = git('rev-parse','HEAD').decode().strip()
    if git('diff','HEAD','--',str(Path(__file__).relative_to(ROOT))):
        raise RuntimeError('runner must match measured HEAD')
    out.mkdir(parents=True,exist_ok=False)
    fbx = {}
    for tag in 'ONUD':
        dest = out/'fbx'/tag/MEMBER
        dest.parent.mkdir(parents=True)
        if tag == 'O':
            with zipfile.ZipFile(SOURCE) as archive:
                dest.write_bytes(archive.read(MEMBER))
        else:
            shutil.copyfile(DRIVE/'W'/tag/MEMBER,dest)
            if sha(dest) != PINS[DRIVE/'W'/tag/MEMBER]:
                raise RuntimeError(f'copied hash mismatch: {tag}')
        fbx[tag] = dest
    fbx_shas = {tag:sha(path) for tag,path in fbx.items()}
    rec = {'mode':mode,'head':head,'runner_sha256':sha(Path(__file__)),'inputs':before,'ground':fbx_shas,'rounds':[]}
    started = time.monotonic()
    try:
        rec['status'] = {'visual':visual,'official':official}[mode](out,fbx,rec,started)
    except subprocess.TimeoutExpired as error:
        rec['status'] = 'budget_stop'
        rec['error'] = str(error)
    finally:
        rec['wall_s'] = time.monotonic()-started
        rec['input_parity'] = before == snapshot() and fbx_shas == {tag:sha(path) for tag,path in fbx.items()}
        dump(out/'receipt.json',rec)
    if not rec['input_parity'] or head != git('rev-parse','HEAD').decode().strip():
        raise RuntimeError('replay provenance drift')
    print(mode,rec['status'],len(rec['rounds']),round(rec['wall_s'],3))


if __name__ == '__main__':
    if '--' in sys.argv:
        mode, *args = sys.argv[sys.argv.index('--')+1:]
        if mode != 'draw':
            raise SystemExit('unknown Blender mode')
        draw(*map(Path,args))
    else:
        main()
