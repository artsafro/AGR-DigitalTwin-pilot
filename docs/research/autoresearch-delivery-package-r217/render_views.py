"""Blender script (#217): render one FBX from the cameras in renders.json, UCX hidden, workbench solid.

blender -b --factory-startup --python render_views.py -- <fbx> <renders.json> <side vpm|npm> <out_dir>
"""
import json, sys
import bpy
from mathutils import Matrix, Vector

fbx, cams, side, out = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx)
for ob in bpy.context.scene.objects:
    if ob.name.startswith('UCX_'):
        ob.hide_render = True
scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
shading = scene.display.shading
shading.light, shading.color_type, shading.single_color = 'STUDIO', 'SINGLE', (0.8, 0.8, 0.8)
shading.show_cavity = False
scene.render.film_transparent = True
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.resolution_percentage = 100
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = 'ORTHO'
cam.data.clip_end = 10000.0
views = json.load(open(cams, encoding='utf-8'))[side]['views']
for name, v in views.items():
    if 'right' not in v:
        continue
    right, up = Vector(v['right']).normalized(), Vector(v['up']).normalized()
    back = right.cross(up).normalized()
    rot = Matrix((right, up, back)).transposed()
    cam.matrix_world = Matrix.Translation(Vector(v['center']) + back * 500.0) @ rot.to_4x4()
    cam.data.ortho_scale = v['ortho_scale']
    scene.render.resolution_x, scene.render.resolution_y = v['res']
    scene.render.filepath = f'{out}/{name}.png'
    bpy.ops.render.render(write_still=True)
print('R217_DONE', len(views))
