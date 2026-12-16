"""Read world geometry in metres without trusting names, template IDs, or target IDs."""
import math
from pathlib import Path
import re
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from body_chain_blender import open_meshes, triangles, write  # noqa: E402


def material_id(material):
    if material is None:
        return None
    value = material.get("agr_id")
    if value is None:
        match = re.fullmatch(r"AGR_Review_(\d+)", material.name)
        value = int(match[1]) if match else None
    return value if type(value) is int and 1 <= value <= 35 else None


def read_source(path, output):
    if path.suffix.lower() == ".blend":
        objects = open_meshes(path)
    elif path.suffix.lower() == ".fbx":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if bpy.ops.import_scene.fbx(filepath=str(path), use_custom_props=False) != {"FINISHED"}:
            raise ValueError("FBX import failed")
        objects = {obj.name: obj for obj in bpy.context.scene.objects if obj.type == "MESH"}
    else:
        raise ValueError("expected BLEND or FBX")
    scene = bpy.context.scene
    factor = scene.unit_settings.scale_length
    if not objects or not math.isfinite(factor) or factor <= 0:
        raise ValueError("empty model or invalid scene scale")
    if any(obj.instance_type != "NONE" for obj in scene.objects):
        raise ValueError("resolve scene instances before measuring")
    rows = []
    for name, obj in sorted(objects.items()):
        faces = np.asarray(triangles(obj)) * factor
        slots = obj.material_slots
        ids = [material_id(slots[t.material_index].material) if t.material_index < len(slots) else None
               for t in obj.data.loop_triangles]
        rows.append(dict(source=name, triangles_m=faces.tolist(), materials=ids))
    write(output, dict(units="m", meshes=rows))


if __name__ == "__main__":
    read_source(*map(Path, sys.argv[sys.argv.index("--") + 1:]))
