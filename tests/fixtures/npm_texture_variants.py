"""Pattern: new-case. Blender integration fixtures for re-importing three deliberately changed FBXs."""

import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from dt_ai.parts.gate1_host import require_host_write

source = Path(sys.argv[-1])
for label in ("mapping", "tiny", "swatch"):
    path = source.with_name(label + ".fbx")
    require_host_write(source, outputs=(path,))
    assert not path.exists()
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False)
    if label == "tiny":
        for uv in bpy.data.objects["window_0_0"].data.uv_layers.active.data:
            uv.uv[0] -= 0.009 / 256
    else:
        tree = bpy.data.materials["ID_01"].node_tree
        bsdf = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
        texture = bsdf.inputs["Base Color"].links[0].from_node
        if label == "mapping":
            mapping = tree.nodes.new("ShaderNodeMapping")
            coords = tree.nodes.new("ShaderNodeTexCoord")
            tree.links.new(coords.outputs["UV"], mapping.inputs["Vector"])
            mapping.inputs["Location"].default_value = (0.25, 0, 0)
            tree.links.new(mapping.outputs["Vector"], texture.inputs["Vector"])
        else:
            scratch = source.with_name("rectangle.png")
            require_host_write(source, outputs=(scratch,))
            assert not scratch.exists()
            image = bpy.data.images.new("rectangle", 128, 64)
            image.filepath_raw = str(scratch)
            image.file_format = "PNG"
            image.save()
            texture.image = bpy.data.images.load(str(scratch))
    bpy.ops.export_scene.fbx(
        filepath=str(path),
        object_types={"MESH"},
        use_mesh_modifiers=False,
        path_mode="COPY",
        embed_textures=True,
        bake_anim=False,
    )
