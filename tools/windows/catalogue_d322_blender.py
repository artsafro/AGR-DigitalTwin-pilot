"""new-case: separate physical catalogue version for D322, preserving v003 (#2288).

Blender worker takes an independent, hash-bound native section audit of v003.
Only glass geometry changes; every other original variant is copied unchanged.
"""

from pathlib import Path
import shutil
import sys

import bpy

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.windows.samples import read, reseat_pane, sha, verify, write


class IncompatibleLights(ValueError):
    """D322 cannot be applied without changing the existing frame subdivision."""


def reseat(source,dest,observed,meta):
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    scene=bpy.context.scene
    if set(scene.objects.keys())!=set(meta['objects']) or scene.unit_settings.scale_length!=1:
        raise ValueError(f'{source}: incompatible native object inventory or units')
    changes={}
    rectangles=[]
    for p in observed['panels']:
        if p['role']!='glass':
            continue
        obj=scene.objects[p['owner']]
        poly=obj.data.polygons[p['face']]
        slot=obj.material_slots[poly.material_index].material
        if obj.modifiers or obj.data.shape_keys or slot.get('agr_material_id')!=10:
            raise ValueError(f'{source}: unsupported glass {obj.name}:{poly.index}')
        transform,local=obj.matrix_world,obj.matrix_world.inverted()
        current=[tuple(transform @ obj.data.vertices[i].co) for i in poly.vertices]
        light=[v/1000 for v in p['light_mm']]
        points=reseat_pane(current,light,observed['frame_face_y_mm']/1000, observed['frame_depth_mm']/1000)
        key=obj.name,poly.index
        changes[key]=(obj,poly,points,local)
        rectangles.append([min(x for x,y,z in points),min(z for x,y,z in points),
                           max(x for x,y,z in points),max(z for x,y,z in points)])
    for i,a in enumerate(rectangles):
        if any(min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1])
               for b in rectangles[:i]):
            raise IncompatibleLights('17.5 mm D322 covers cross another pane; no frame redesign authorized')
    physical={(ob.name,p.index) for ob in scene.objects for p in ob.data.polygons
              if ob.data.materials[p.material_index].get('agr_material_id')==10}
    if physical!=set(changes):
        raise ValueError(f'{source}: native glass inventory changed')
    from mathutils import Vector
    for ob,poly,points,local in changes.values():
        for i,xyz in zip(poly.vertices,points,strict=True):
            if sum(i in f.vertices for f in ob.data.polygons)!=1:
                raise ValueError(f'{source}: shared glass vertex cannot be resized independently')
            ob.data.vertices[i].co=local @ Vector(xyz)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(dest),check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=str(dest),load_ui=False)
    for (name,face),(_,_,expected,_) in changes.items():
        ob=bpy.context.scene.objects[name]
        plane=[ob.matrix_world @ ob.data.vertices[i].co for i in ob.data.polygons[face].vertices]
        if max(abs(x-y) for p,q in zip(plane,expected,strict=True) for x,y in zip(p,q,strict=True))>=.00001:
            raise ValueError(f'{dest}: reopened D322 geometry differs')
    return len(physical)


def build(source, measured, out):
    catalogue_path=source/'catalogue.json'
    catalogue=read(catalogue_path)
    report=read(measured)
    pinned=ROOT/'library/windows/catalogue.json'
    if (catalogue['library']!='windows' or report['catalogue_sha256']!=sha(pinned) or
            read(pinned)['assets']!=catalogue['assets']):
        raise ValueError('native observations do not bind to the frozen catalogue')
    rows={r['id']:r for r in report['assets']}
    if set(rows)!={a['id'] for a in catalogue['assets']} or len(rows)!=len(report['assets']):
        raise ValueError('native audit has a different asset inventory')
    if out.exists() or out.is_relative_to(source) or source.is_relative_to(out):
        raise ValueError('use a new library version outside of the original')
    inputs={str(p):sha(p) for p in (measured,catalogue_path,pinned)}
    for a in catalogue['assets']:
        m=rows[a['id']]['variants']
        if set(m)!=set(a['variants']):
            raise ValueError('variant inventory differs: '+a['id'])
        for k,v in a['variants'].items():
            p=(source/v['path']).resolve()
            if not p.is_relative_to(source) or v['sha256']!=m[k]['sha256'] or m[k]['status']=='measurement_error':
                raise ValueError('native measurement stale or incomplete: '+a['id'])
            inputs[str(p)]=v['sha256']
    verify(inputs)
    out.mkdir(parents=True,exist_ok=False)
    changed,quarantined=[],[]
    for asset in catalogue['assets']:
        # Attempt the VPM before copying the NPM; a newly quarantined asset
        # must not leak a stale ready variant into the new release.
        for k,v in sorted(asset['variants'].items(),reverse=True):
            old,new=(root/v['path'] for root in (source,out))
            new.parent.mkdir(parents=True,exist_ok=True)
            m=rows[asset['id']]['variants'][k]
            if m['status']=='differs_d322':
                try:
                    num=reseat(old,new,m,v)
                except IncompatibleLights as exc:
                    asset.update(status='quarantine',reason=[str(exc)],variants={})
                    quarantined.append(dict(id=asset['id'],reason=str(exc)))
                    break
                changed.append(dict(id=asset['id'],panes=num,previous_sha256=v['sha256'],new_sha256=sha(new)))
                v['sha256']=sha(new)
            else:
                shutil.copyfile(old,new)
                if sha(new)!=v['sha256']:
                    raise ValueError('unchanged variant copy differs: '+asset['id'])
    from tools.library.build_windows_blender import showcase
    catalogue['version']='v004'
    catalogue['showcase']=showcase(catalogue['assets'],out)
    catalogue['inputs']=[*read(pinned)['inputs'], *[
        {'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p)} for p in
        (Path(__file__),ROOT/'tools/windows/samples.py')]]
    verify(inputs)
    write(out/'catalogue.json', catalogue)
    write(out/'d322-migration.json',dict(source_catalogue_sha256=inputs[str(catalogue_path)],
         audit_sha256=inputs[str(measured)], changed=changed, glass_cover_mm=17.5,
         quarantined=quarantined,
         unchanged_variant_count=sum(len(a['variants']) for a in catalogue['assets'])-len(changed)))
    with (out/'SHA256SUMS.txt').open('x',encoding='utf-8') as stream:
        for p in sorted(out.rglob('*')):
            if p.is_file() and p.name!='SHA256SUMS.txt':
                stream.write(f'{sha(p)}  {p.relative_to(out).as_posix()}\n')


if __name__=='__main__':
    build(*(Path(p).resolve() for p in sys.argv[sys.argv.index('--')+1:]))
