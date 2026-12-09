"""Two adjacent outward quads and a facing-inward decoy behind them."""
import sys

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
vertices = [(0, 0, 0), (2, 0, 0), (4, 0, 0), (0, 0, 2), (2, 0, 2), (4, 0, 2),
            (0, 0.2, 0), (2, 0.2, 0), (0, 0.2, 2), (2, 0.2, 2)]
mesh = bpy.data.meshes.new('body')
mesh.from_pydata(vertices, [], [(0, 1, 4, 3), (1, 2, 5, 4), (6, 8, 9, 7)])
mesh.uv_layers.new(name='Existing UV')
body = bpy.data.objects.new('SM_Body_Main', mesh)
scene.collection.objects.link(body)
original = bpy.data.materials.new('Original')
original.diffuse_color = (0.2, 0.5, 0.3, 1)
mesh.materials.append(original)
other = bpy.data.objects.new('Neighbour sharing original material', mesh.copy())
other.location.x = -4
scene.collection.objects.link(other)
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
