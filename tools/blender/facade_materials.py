"""Pattern: new-case. Optional facade atlas writer and isolated FBX material probe for Blender."""

import base64
import hashlib
import json
import sys
from pathlib import Path

import bpy

SOCKETS = {"diffuse": "Base Color", "metallic": "Metallic", "roughness": "Roughness"}


def load_maps(source):
    layout = json.loads(source.with_name("layout.json").read_bytes())
    if (
        layout["schema"] != "agr-facade-texture/1"
        or layout["mesh_sha256"] != hashlib.sha256(source.read_bytes()).hexdigest()
    ):
        raise ValueError("mismatched facade layout")
    images = {}
    for name in SOCKETS:
        path = source.with_name(name + ".png")
        if hashlib.sha256(path.read_bytes()).hexdigest() != layout["maps"][name]["sha256"]:
            raise ValueError(f"changed {name} PNG")
        image = bpy.data.images.load(str(path))
        if name != "diffuse":
            image.colorspace_settings.name = "Non-Color"
        image.pack()
        images[name] = image
    return images


def attach(material, images):
    material.use_nodes = True
    tree = material.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    for i, (name, socket) in enumerate(SOCKETS.items()):
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = images[name]
        tex.location = (-500, 300 - 320 * i)
        tree.links.new(tex.outputs["Color"], shader.inputs[socket])


def set_uv(mesh, charts):
    uv = mesh.uv_layers.new(name="UV")
    for face, chart in zip(mesh.polygons, charts, strict=True):
        for loop, pair in zip(face.loop_indices, chart, strict=True):
            uv.data[loop].uv = pair


def _channels(material, embedded):
    result = {}
    if not material or not material.node_tree:
        return result
    shader = next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if shader:
        for name, socket in SOCKETS.items():
            links = shader.inputs[socket].links
            tex = links[0].from_node if links else None
            if not tex or tex.type != "TEX_IMAGE" or not tex.image or not tex.image.packed_file:
                continue
            blob = tex.image.packed_file.data
            digest = hashlib.sha256(blob).hexdigest()
            if digest not in embedded:
                embedded[digest] = base64.b64encode(blob).decode("ascii")
            # Mesh UVs alone cannot prove registration: FBX may carry an extra UV transform.
            # This exporter writes the active UV layer directly, with no mapping node.
            if tex.inputs["Vector"].is_linked or links[0].from_socket.name != "Color":
                result.setdefault("unsupported_mapping", []).append(name)
            else:
                result[name] = digest
    return result


def inspect(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "FINISHED" not in bpy.ops.import_scene.fbx(filepath=str(path), use_image_search=False, use_anim=False):
        raise ValueError("FBX import failed")
    meshes = {}
    embedded = {}
    found = {}
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        data = obj.data
        uv = data.uv_layers.active
        labels = []
        for p in data.polygons:
            slot = data.materials[p.material_index] if p.material_index < len(data.materials) else None
            if slot and slot.name not in found:
                found[slot.name] = _channels(slot, embedded)
            labels.append(slot.name if slot else None)
        meshes[obj.name] = dict(
            vertices=[list(obj.matrix_world @ v.co) for v in data.vertices],
            polygons=[list(p.vertices) for p in data.polygons],
            materials=labels,
            channels=len(data.uv_layers),
            polygon_uv=[[list(uv.data[i].uv) for i in p.loop_indices] for p in data.polygons] if uv else [],
        )
    return dict(version=bpy.app.version_string, meshes=meshes, bindings=found, embedded=embedded)


if __name__ == "__main__":
    print(
        "AGR_READBACK " + json.dumps(inspect(Path(sys.argv[-1])), allow_nan=False, separators=(",", ":")),
        flush=True,
    )
