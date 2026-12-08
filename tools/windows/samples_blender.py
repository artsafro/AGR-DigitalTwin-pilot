"""new-case: native readback, shared camera and section for a VPM first piece (#2288)."""
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tools.windows.samples import REQUEST, cut_below, distance, number, profile, read, section_gap_mm, write

EPS = .0001
FRAME = (0.13,.16,.18,1)
PANE = (.22,.48,.62,1)
WALL = (.59,.62,.62,1)
BOTTOM = (.42,.33,.23,1)
MATERIALS = {1:FRAME,4:FRAME,5:WALL,10:PANE,100:BOTTOM}


def pose(r):
    axes = [Vector((*[number(v,k) for v in r[k]],0)) for k in ('tangent_xy','inward_xy')]
    if any(abs(d.length-1)>EPS for d in axes) or axes[0].cross(axes[1]).z < 1-EPS:
        raise ValueError(f"{r['id']}: axes not orthonormal (right, inward, up)")
    pose = Matrix((*axes,Vector((0,0,1)))).transposed().to_4x4()
    pose.translation = [number(v,'origin_xyz') for v in r['origin_xyz']]
    return pose


def open_scene(path):
    bpy.ops.wm.open_mainfile(filepath=path,load_ui=False)
    s = bpy.context.scene
    if abs(s.unit_settings.scale_length-1)>EPS:
        raise ValueError('source and body must share metre coordinates')
    return [o for o in s.objects if o.type=='MESH']


def part(name, data, collection):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(data['verts'], [], data['faces'])
    if mesh.validate() or len(mesh.polygons)!=len(data['mat_ids']):
        raise ValueError('invalid mesh: '+name)
    keys = sorted(set(data['mat_ids']))
    for k in keys:
        mat = bpy.data.materials.get(f'Sample {k}') or bpy.data.materials.new(f'Sample {k}')
        mat.diffuse_color = MATERIALS[k]  # deliberate refusal for unmapped slots
        mesh.materials.append(mat)
    for face, key in zip(mesh.polygons,data['mat_ids'],strict=True):
        face.material_index = keys.index(key)
    ob = bpy.data.objects.new(name,mesh)
    collection.objects.link(ob)
    return ob


def native_objects(asset):
    expected = asset['variant']['objects']
    with bpy.data.libraries.load(asset['path'],link=False) as (source,loaded):
        if set(source.objects)!=set(expected):
            raise ValueError('catalogue object inventory differs: '+asset['id'])
        loaded.objects = list(expected)
    found = {}
    for ob in loaded.objects:
        role = ob.name.rsplit('_',1)[-1]
        if role not in ('frame','glass') or role in found or ob.type!='MESH' or ob.modifiers:
            raise ValueError('unsupported native catalogue object: '+ob.name)
        for face in ob.data.polygons:
            mat = ob.data.materials[face.material_index]
            if mat is None or mat.get('agr_material_id') not in MATERIALS:
                raise ValueError('unmapped native catalogue material: '+ob.name)
        found[role] = ob
    if set(found)!={'frame','glass'}:
        raise ValueError('missing native catalogue frame/glass pair')
    return found


def envelope(points):
    return [(min(p[i] for p in points),max(p[i] for p in points)) for i in range(len(points[0]))]


def readback(row, objects, expected, into_local):
    frame,glass = (objects[k] for k in ('frame','glass'))
    def points(ob):
        mat = into_local @ ob.matrix_world
        return [mat @ v.co for v in ob.data.vertices]
    fpts,gpts = points(frame),points(glass)
    fbox = envelope(fpts)
    width,height = row['width_m'],row['height_m']
    if max(abs(fbox[0][0]),abs(fbox[2][0]),abs(fbox[0][1]-width),abs(fbox[2][1]-height)) >= .001:
        raise ValueError('physical frame outline differs from type')
    if fbox[1][0] < -.001:
        raise ValueError('physical frame protrudes forward of source datum')
    tree = BVHTree.FromPolygons(fpts,[p.vertices[:] for p in frame.data.polygons])
    def first_hit(x,z,reverse=False):
        y,sign=(fbox[1][1]+.1,-1) if reverse else (-.1,1)
        return tree.ray_cast(Vector((x,y,z)),Vector((0,sign,0)), fbox[1][1]+.2)[0]
    faces = [[gpts[i] for i in f.vertices] for f in glass.data.polygons]
    if len(faces)!=len(expected):
        raise ValueError('native pane count differs')
    glazing = []
    for (x0,z0,x1,z1),mid in expected:
        cx,cz = (x0+x1)/2,(z0+z1)/2
        matches = [i for i,p in enumerate(faces)
                   if min(v.x for v in p)<cx<max(v.x for v in p) and min(v.z for v in p)<cz<max(v.z for v in p)]
        if len(matches)!=1:
            raise ValueError('missing or ambiguous native pane')
        pts = faces.pop(matches[0])
        if len(pts)!=4 or any(abs(p.y-mid)>=EPS for p in pts):
            raise ValueError(f'glass depth must be at real frame mid-depth ({mid*1000:.3f} mm)')
        box = envelope(pts)
        cover = [x0-box[0][0], z0-box[2][0], box[0][1]-x1, box[2][1]-z1]
        edge_frame=[]
        for x,z,dx,dz in ((x0,cz,1,0),(cx,z0,0,1),(x1,cz,-1,0),(cx,z1,0,-1)):
            front=first_hit(x-dx*EPS,z-dz*EPS)
            back=first_hit(x-dx*EPS,z-dz*EPS,True)
            if first_hit(x+dx*EPS,z+dz*EPS) is not None or front is None or back is None:
                raise ValueError('native clear-light boundary is not the reported boundary')
            if abs((front.y+back.y)/2-pts[0].y)>=EPS:
                raise ValueError('native glass is not at local frame mid-depth')
            edge_frame.append([1000*front.y,1000*back.y])
        if any(not .015+EPS<c<.020-EPS for c in cover):
            raise ValueError(f'physical D322 glass overlap outside bounds: {[1000*c for c in cover]} mm')
        glazing.append(dict(depth_mm=1000*pts[0].y, cover_mm=[1000*c for c in cover],
                            local_frame_ranges_mm=edge_frame))
    return dict(frame_depth_mm=1000*(fbox[1][1]-fbox[1][0]), glass=glazing, frame_bounds=fbox)


def audit(packet):
    try:
        objects = native_objects(packet['asset'])
        row = packet['row']
        # Fixed lights only: stepped sashes cannot be asserted from the library metadata.
        frame = objects['frame']
        limits = envelope([frame.matrix_world @ p.co for p in frame.data.vertices])
        ylo,yhi = limits[1]
        if abs(yhi-ylo-profile(row)[-1])>=.002:
            raise ValueError(f'physical frame depth mismatch: {1000*(yhi-ylo):.3f} mm')
        fields = [(p,(ylo+yhi)/2) for p in row['panes_m']]
        report = readback(row,objects,fields,Matrix.Identity(4))
        return dict(status='pass', fields=fields, measurement=report)
    except ValueError as exc:
        return dict(status='fail',reason=str(exc))


def local_mesh(ob, mat):
    obj = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    transform = mat @ obj.matrix_world
    me = obj.to_mesh()
    try:
        me.calc_loop_triangles()
        verts = [tuple(transform @ v.co) for v in me.vertices]
        triangles = [tuple(t.vertices) for t in me.loop_triangles]
    finally:
        obj.to_mesh_clear()
    return verts,triangles


def local_context(objects, r):
    mat = pose(r).inverted()
    for ob in objects:
        transform = mat @ ob.matrix_world
        box = envelope([transform @ Vector(p) for p in ob.bound_box])
        span = [(-.6,r['width_m']+.6),(-r['front_setback_m']-.2,.7),(-.5,r['height_m']+.5)]
        if any(b < lo or a > hi for (a,b),(lo,hi) in zip(box,span,strict=True)):
            continue
        yield ob,local_mesh(ob,mat)


def components(mesh):
    pts,faces = mesh
    root = list(range(len(pts)))
    def find(i):
        while i!=root[i]:
            root[i]=root[root[i]]
            i=root[i]
        return i
    for a,b,c in faces:
        root[find(b)] = find(a)
        root[find(c)] = find(a)
    groups = defaultdict(list)
    for f in faces:
        groups[find(f[0])].append(f)
    return list(groups.values())


def cut_segments(mesh, x, faces=None):
    pts,triangles = mesh
    lines=set()
    for f in triangles if faces is None else faces:
        a,b,c = (pts[i] for i in f)
        hits=[]
        for p,q in ((a,b),(b,c),(c,a)):
            if min(p[0],q[0]) <= x < max(p[0],q[0]):
                t=(x-p[0])/(q[0]-p[0])
                hits.append(tuple(round(p[i]+(q[i]-p[i])*t,5) for i in (1,2)))
        if len(hits)==2 and hits[0]!=hits[1]:
            lines.add(tuple(sorted(hits)))
    return sorted(lines)


def closed_loops(lines):
    graph = defaultdict(set)
    for a,b in lines:
        graph[a].add(b)
        graph[b].add(a)
    loops=[]
    while graph:
        start=min(graph)
        pending=[start]
        component=set()
        while pending:
            p=pending.pop()
            if p not in component:
                component.add(p)
                pending.extend(graph[p]-component)
        if all(len(graph[p])==2 for p in component):
            chain=[start,min(graph[start])]
            while chain[-1]!=start:
                chain.append(next(iter(graph[chain[-1]]-{chain[-2]})))
            loops.append(chain)
        for p in component:
            del graph[p]
    return loops


def section(ctx, cut):
    return {ob.name:lines for ob,mesh in ctx if (lines:=cut_segments(mesh,cut))}


def support_component(ctx, row, cut):
    """Find the detached lower profile by geometry, not by node naming."""
    found=[]
    for ob,mesh in ctx:
        pts,_=mesh
        for faces in components(mesh):
            indices=sorted({i for f in faces for i in f})
            x,y,z=envelope([pts[i] for i in indices])
            if (x[0]+.01 < cut < x[1]-.01 and x[1]-x[0]>=row['opening_width_m']-.005
                    and -.10<z[0]<-.015 and abs(z[1])<.003 and y[0]<-.02 and y[1]<.01):
                loops=closed_loops(cut_segments(mesh,cut,faces))
                if len(loops)!=1:
                    continue
                remap={v:i for i,v in enumerate(indices)}
                found.append(dict(profile=loops[0], extents_m=[x,y,z], source_object=ob.name,
                                  geometry=dict(verts=[pts[i] for i in indices],
                                                faces=[[remap[i] for i in f] for f in faces],
                                                mat_ids=[100]*len(faces))))
    if len(found)>1:
        raise ValueError(f"{row['id']}: lower support is ambiguous")
    return found[0] if found else None


def camera(row,out,colour='OBJECT'):
    scene=bpy.context.scene
    scene.render.engine='BLENDER_WORKBENCH'
    scene.render.image_settings.file_format='PNG'
    scene.render.resolution_x,scene.render.resolution_y=960,600
    scene.render.resolution_percentage=100
    scene.render.use_file_extension=True
    scene.render.film_transparent=False
    scene.render.use_stamp=False
    scene.display.shading.light='STUDIO'
    scene.display.shading.studio_light='paint.sl'
    scene.display.shading.color_type=colour
    scene.display.shading.background_type='VIEWPORT'
    scene.display.shading.background_color=(.68,.72,.75)
    scene.display.shading.show_shadows=False
    scene.display.shading.show_cavity=True
    scene.display.shading.show_specular_highlight=False
    scene.view_settings.view_transform='Standard'
    scene.view_settings.exposure=0
    scene.view_settings.gamma=1
    scene.view_settings.use_curve_mapping=False
    scene.view_settings.use_white_balance=False
    position=pose(row)
    centre=position @ Vector((row['width_m']/2,0,row['height_m']/2))
    cam=bpy.data.objects.new('Window samples review camera',bpy.data.cameras.new('Window samples review camera'))
    scene.collection.objects.link(cam)
    offset=position.to_3x3() @ Vector((.08,-4,.15))
    cam.location=centre+offset
    cam.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
    cam.data.type='ORTHO'
    cam.data.ortho_scale=max(row['width_m']+.5, (row['height_m']+.42)*960/600)
    cam.data.clip_end=5.5
    scene.camera=cam
    scene.render.filepath=str(out)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam,do_unlink=True)


def show(objects, chosen, selected=None, bottom=None):
    for ob in objects:
        ob.hide_render=ob not in chosen
        if ob in chosen:
            for coll in ob.users_collection:
                coll.hide_render=False
            ob.color = BOTTOM if ob in (bottom or ()) else (FRAME if ob==selected else WALL)


def glass_colors(ob,row):
    # Use a transient copy and a vertex-mapped role split for inspection only.
    copy=ob.copy()
    copy.data=ob.data.copy()
    bpy.context.scene.collection.objects.link(copy)
    ob.hide_render=True
    copy.data.materials.clear()
    for name,c in [('Review source frame',FRAME),('Review source pane',PANE)]:
        mat=bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.diffuse_color=c
        copy.data.materials.append(mat)
    trans=pose(row).inverted() @ ob.matrix_world
    # Bake preview-only positions, preserving the coordinate frame of the original.
    for poly in copy.data.polygons:
        xyz=[trans @ copy.data.vertices[j].co for j in poly.vertices]
        cx=sum(v.x for v in xyz)/len(xyz)
        cz=sum(v.z for v in xyz)/len(xyz)
        poly.material_index=int(max(v.y for v in xyz)-min(v.y for v in xyz)<.001 and
                                any(x0<cx<x1 and z0<cz<z1 for x0,z0,x1,z1 in row['panes_m']))
    return copy


def fingerprint(objects):
    """Content and pose fingerprint, independent of Blender file serialization."""
    return {o.name:hashlib.sha256(json.dumps([[[float(p) for p in r] for r in o.matrix_world],
            [list(v.co) for v in o.data.vertices],[[list(f.vertices),f.material_index] for f in o.data.polygons],
            [(m.name,list(m.diffuse_color)) if m else None for m in o.data.materials],
            [(uv.name,[list(x.uv) for x in uv.data]) for uv in o.data.uv_layers]],
            allow_nan=False,separators=(',',':')).encode()).hexdigest() for o in objects}


def prepare_source(objects,row,stage):
    ctx=list(local_context(objects,row))
    selected=next(o for o,_ in ctx if o.name==row['source_name'])
    cut=(row['panes_m'][0][0]+row['panes_m'][0][2])/2
    src=section(ctx,cut)
    support=support_component(ctx,row,cut)
    if support:
        p=support['profile']
        src['measured source bottom']=list(zip(p,p[1:]))
    # Leave every source member intersecting the opening available to the section.
    # Hide unrelated windows only in the facade view for the one-sample comparison.
    local = {o for o,_ in ctx}
    for ob in local-{selected}:
        # Review materials live only in this in-memory source copy.
        if ob.data.users>1:
            ob.data=ob.data.copy()
        role = 'Review pane' if ob.name==row.get('source_glass_name') else 'Review walls'
        mat=bpy.data.materials.get(role) or bpy.data.materials.new(role)
        mat.diffuse_color=PANE if role=='Review pane' else WALL
        ob.data.materials.clear()
        ob.data.materials.append(mat)
    show(objects, local, selected)
    colored=glass_colors(selected,row)
    camera(row,stage/f"{row['id']}-source.png",'MATERIAL')
    bpy.data.objects.remove(colored,do_unlink=True)
    return cut,src,support


def build_one(s,source_data,objects,stage):
    r=s['row']; tid=r['id']; matrix=pose(r)
    coll=bpy.data.collections.new(f'Sample {tid}')
    bpy.context.scene.collection.children.link(coll)
    geometry=s['geometry']
    if 'asset' in geometry:
        new=native_objects(geometry['asset'])
        for role,ob in new.items():
            ob.name=f'{tid}_{role}'
            coll.objects.link(ob)
            ob.matrix_world=matrix @ ob.matrix_world
    else:
        new={k:part(f'{tid}_{k}',data,coll) for k,data in geometry['parts'].items()}
        for ob in new.values():
            ob.matrix_world=matrix
    cut,src,support=source_data
    if support:
        new['bottom']=part(f'{tid}_bottom',support['geometry'],coll)
        new['bottom'].matrix_world=matrix
    bpy.context.view_layer.update()
    readback_report=readback(r,new,geometry['fields'],matrix.inverted())
    body=list(local_context(objects,r))
    measured=section(body,cut)
    if not measured or not src:
        raise ValueError(f'{tid}: accepted body does not intersect source section')
    x0,x1=readback_report['frame_bounds'][0]
    z0,z1=readback_report['frame_bounds'][2]
    w=number(r['opening_width_m'],'opening_width_m')
    bottom=number(r['opening_bottom_m'],'opening_bottom_m')-matrix.translation.z
    top=number(r['opening_top_m'],'opening_top_m')-matrix.translation.z
    left=(r['width_m']-w)/2+r.get('opening_offset_m',0)
    right=left+w
    y_back=number(r['reveal_m'],'reveal_m')-number(r['front_setback_m'],'front_setback_m')
    if w<=0 or top<=bottom or not 0<r['front_setback_m']:
        raise ValueError(f'{tid}: invalid opening/reveal dimensions')
    bare_gap=1000*(z0-bottom)
    if support:
        bottom=max(bottom,max(z for _,z in support['profile']))
    sample_lines=section(list(local_context(new.values(),r)),cut)
    return dict(id=tid,row=r,member_names=list(r['instances']),objects={k:o.name for k,o in new.items()},
                object_hashes=fingerprint(new.values()),source_section=src,sample_section=measured|sample_lines,
                cut_u_m=cut, native=readback_report, fields=geometry['fields'],
                gaps_mm={k:1000*v for k,v in dict(left=x0-left,right=right-x1,bottom=z0-bottom,top=top-z1).items()},
                bare_reveal_bottom_gap_mm=bare_gap,
                reveal_back_to_frame_mm=-1000*y_back, bottom=support and {k:v for k,v in support.items() if k!='geometry'},
                choice=s['choice'] | {'physical':s['physical']})


def sample_preview(row, info, body, stage, *, revision=False):
    mesh=[o for o in bpy.context.scene.objects if o.type=='MESH']
    new={k:bpy.context.scene.objects[name] for k,name in info['objects'].items()}
    show(mesh,set(body)|set(new.values()),new['frame'],[o for k,o in new.items() if k in ('bottom','junction')])
    new['glass'].color=PANE
    camera(row,stage/f"{row['id']}-{'revised' if revision else 'sample'}.png")


def save(stage):
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(stage/'samples.blend'), check_existing=False)


def integral_junction(ctx,row,cut):
    """Recover native geometry under the reference frame datum, never extrude a guessed width."""
    plausible=[]
    for ob,mesh in ctx:
        pts,_=mesh
        for faces in components(mesh):
            idx=sorted({i for f in faces for i in f})
            x,y,z=envelope([pts[i] for i in idx])
            if (abs(y[0])<.003 and y[1]>profile(row)[-1]+.015 and
                    -.15<z[0]<-.025 and .005<z[1]<row['height_m']+.06 and
                    -.04<x[0]<.04 and row['width_m']-.04<x[1]<row['width_m']+.04):
                plausible.append((ob.name,pts,idx,faces))
    if len(plausible)!=1:
        return None, f'{len(plausible)} components cross the frame bottom datum'
    owner,pts,idx,faces=plausible[0]
    source_section=cut_below(cut_segments((pts,faces),cut),0)
    if source_section is None or len(closed_loops(source_section))!=1:
        return None,'native source section below the frame datum is open or ambiguous'
    bm=bmesh.new()
    try:
        verts={i:bm.verts.new(pts[i]) for i in idx}
        for f in faces:
            bm.faces.new([verts[i] for i in f])
        bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.00002)
        # Intersect at the observed frame underside and retain the source solid
        # under it. The top closing cap is at the mating plane, not a new shape.
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
                             dist=.00002,plane_co=(0,0,0),plane_no=(0,0,1),clear_outer=True)
        rim=[e for e in bm.edges if e.is_boundary]
        if not rim or any(abs(v.co.z)>.00003 for e in rim for v in e.verts):
            box=envelope([tuple(v.co) for e in rim for v in e.verts]) if rim else []
            return None,f'source bottom is open away from the observed mating plane: {box!r}'
        bmesh.ops.holes_fill(bm,edges=rim,sides=0)
        if any(not e.is_manifold for e in bm.edges):
            return None,'source bottom does not form a closed native solid'
        bm.verts.index_update()
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        preview=[tuple(v.co) for v in bm.verts]
        polygons=[[v.index for v in f.verts] for f in bm.faces]
        triangles=[tuple(l.vert.index for l in f) for f in bm.calc_loop_triangles()]
        loops=closed_loops(cut_segments((preview,triangles),cut))
        if len(loops)!=1:
            return None,'mating section is ambiguous after clipping native topology'
        if any(distance(a,b)>.00005 for a,b in zip(envelope(loops[0]),
                envelope(closed_loops(source_section)[0]),strict=True)):
            return None,'rebuilt profile differs from the observed section'
        return dict(owner=owner,profile=loops[0],geometry=dict(verts=preview,faces=polygons,
                    mat_ids=[100]*len(polygons))),None
    finally:
        bm.free()


def create(packet,stage):
    source=open_scene(packet['source'])
    data=[prepare_source(source,s['row'],stage) for s in packet['samples']]
    body=open_scene(packet['body'])
    initial=fingerprint(body)
    result=[build_one(s,data[i],body,stage) for i,s in enumerate(packet['samples'])]
    save(stage)
    mesh=open_scene(str(stage/'samples.blend'))
    by_name={ob.name:ob for ob in mesh}
    if fingerprint([by_name[n] for n in initial])!=initial or set(by_name)!=set(initial)|{
            n for s in result for n in s['objects'].values()}:
        raise ValueError('saved sample scene changed accepted body or sample inventory')
    for s in result:
        new={k:by_name[n] for k,n in s['objects'].items()}
        if fingerprint(new.values())!=s['object_hashes']:
            raise ValueError(f"{s['id']}: sample changed on native reopen")
        sample_preview(s['row'],s,[by_name[n] for n in initial],stage)
    return dict(samples=result,body_object_hashes=initial)


def revise(packet,stage):
    s=packet['sample']
    row=s['row']; tid=s['id']; cut=s['cut_u_m']
    src=open_scene(packet['source'])
    ctx=list(local_context(src,row))
    sec=section(ctx,cut)
    # A source-profile revision is admitted only when exactly one closed support
    # section is identifiable. No geometry is created from unavailable dimensions.
    observed,reason=integral_junction(ctx,row,cut)
    obj_names=s['objects']
    base=Path(packet['version'])
    objects=open_scene(str(base/'samples.blend'))
    original=fingerprint(objects)
    new={k:bpy.context.scene.objects[n] for k,n in obj_names.items()}
    frame_mesh=local_mesh(new['frame'],pose(row).inverted())
    frame_loops=closed_loops(cut_segments(frame_mesh,cut))
    lower_loops=[p for p in frame_loops if min(z for _,z in p)<.002]
    result=dict(status='drawing_required',request=REQUEST)
    s=dict(s,source_section=sec)
    if observed and lower_loops:
        p=observed['profile']
        # Full section includes the rear flashing tip, which can be deeper
        # than the 30 mm support datum. Measure the actual mating-zone gap.
        sy,sz=envelope(p)
        gap=section_gap_mm(p,lower_loops)
        if gap is not None and gap>=-.1 and abs(sz[1])<.0001 and 'junction' not in new:
            coll=new['frame'].users_collection[0]
            ob=part(f'{tid}_junction',observed['geometry'],coll)
            ob.matrix_world=pose(row)
            new['junction']=ob
            bpy.context.view_layer.update()
            result=dict(status='awaiting_decision', gap_mm=gap, profile_m=p,
                        source_object=observed['owner'], depth_mm=1000*(sy[1]-sy[0]),
                        height_mm=1000*(sz[1]-sz[0]))
            s.update(objects={k:o.name for k,o in new.items()},object_hashes=fingerprint(new.values()))
            samples=section(list(local_context(new.values(),row)),cut)
            s['sample_section']={n:v for n,v in s['sample_section'].items() if n not in obj_names.values()}|samples
            save(stage)
            objects=open_scene(str(stage/'samples.blend'))
    if result['status']=='drawing_required':
        import shutil
        shutil.copyfile(base/'samples.blend',stage/'samples.blend')
        result['reason']=reason or 'no proven source contact at the frame datum'
    after=fingerprint(objects)
    target=set(obj_names.values())|set(s['objects'].values())
    untouched={n:h for n,h in original.items() if n not in target}
    if {n:h for n,h in after.items() if n not in target}!=untouched:
        raise ValueError('revision changed non-target geometry or transforms')
    if {n:after[n] for n in s['objects'].values()}!=s['object_hashes']:
        raise ValueError('revised sample differs on native reopen')
    result['untouched_object_hashes']=untouched
    # Ensure all body positions remain, excluding sample collections only.
    body=[o for o in objects if not any(c.name.startswith('Sample ') for c in o.users_collection)]
    sample_preview(row,s,body,stage,revision=True)
    s['revision']=result
    return dict(samples=[s],result=result)


if __name__=='__main__':
    if bpy.app.version<(5,1,2):
        raise RuntimeError('Blender 5.1.2 or newer required')
    inp,out=map(Path,sys.argv[sys.argv.index('--')+1:])
    request=read(inp)
    action=request['action']
    payload=audit(request) if action=='audit' else {'create':create,'revise':revise}[action](request,out.parent)
    write(out,payload)
