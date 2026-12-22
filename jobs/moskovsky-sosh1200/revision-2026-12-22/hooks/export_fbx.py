"""Hook at export: Max FBX -> delivery FBX with the delivered material names, embedded maps and opacity.

Pattern: n/a | new-case: same exporter and settings as the delivered archive (assemble_site_npm.py).
usage: blender -b -P export_fbx.py -- IN.fbx TEXTURES OUT.fbx
"""
import sys
from pathlib import Path

import bpy

src, tex, out = sys.argv[sys.argv.index("--") + 1:]
assert not Path(out).exists()
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.fbx(filepath=src)
S = "77_17_0000000_12991_"
for n in ("Ground", "GroundEl", "Flora"):
    m = bpy.data.materials[f"M_{S}{n}_1"]; m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); b = nt.nodes.new("ShaderNodeBsdfPrincipled"); o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(b.outputs[0], o.inputs[0]); b.inputs["Roughness"].default_value = 1.0
    for k, s in (("d", "Base Color"), ("o", "Alpha")):
        p = Path(tex) / f"T_{S}{n}_{k}_1.png"
        if p.exists():
            i = bpy.data.images.load(str(p)); i.name = p.stem; t = nt.nodes.new("ShaderNodeTexImage"); t.image = i; nt.links.new(t.outputs["Color"], b.inputs[s])
            if k == "o":
                i.colorspace_settings.name = "Non-Color"
for i in list(bpy.data.images):
    if not i.users:
        bpy.data.images.remove(i)
for o in bpy.data.objects:
    if o.type == "MESH":
        o.data.uv_layers[0].name = "UVMap"
        for c in list(o.data.color_attributes):  # added by the Max exporter, not in the delivered file (SINTEZ 4.1.1)
            o.data.color_attributes.remove(c)
bpy.ops.export_scene.fbx(filepath=out, use_selection=False, object_types={"MESH"}, apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS", global_scale=1.0, bake_anim=False, use_triangles=True, path_mode="COPY", embed_textures=True, axis_forward="Y", axis_up="Z", use_custom_props=False)
print("X exported", Path(out).stat().st_size)
