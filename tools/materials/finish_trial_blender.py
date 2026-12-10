"""new-case: apply and reopen a world-metric rectangle-mask trial in native Blender."""
import hashlib
import json
import math
import sys
from pathlib import Path

if __name__ == '__main__':
    _base, _request, _out = (Path(p) for p in sys.argv[sys.argv.index('--') + 1:])
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
    from dt_ai.parts.gate1_host import require_host_write

    require_host_write(_base, _request, outputs=(_out, *(_out / name for name in (
        'trial.blend', 'before.png', 'after.png', 'native.json'))))

import bpy
from mathutils import Vector

BODY = 'SM_Body_Main'
PLANE_TOL_M = 0.0006


def load(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    return bpy.context.scene


def geometry_signature(scene):
    def mesh_record(mesh):
        return (
            [tuple(v.co) for v in mesh.vertices], [tuple(e.vertices) for e in mesh.edges],
            [tuple(p.vertices) for p in mesh.polygons], [p.use_smooth for p in mesh.polygons],
            [(layer.name, [tuple(uv.vector) for uv in layer.uv]) for layer in mesh.uv_layers],
        )

    records = [(o.name, o.type, [list(row) for row in o.matrix_world],
                mesh_record(o.data) if o.type == 'MESH' else None)
               for o in sorted(scene.objects, key=lambda o: o.name)]
    return hashlib.sha256(json.dumps(records).encode()).hexdigest()


def material_inventory(scene):
    return {o.name: ([slot.material.name if slot.material else None for slot in o.material_slots],
                     [p.material_index for p in o.data.polygons])
            for o in scene.objects if o.type == 'MESH'}


def overlap_area(points, bounds):
    """Clip one projected triangle to the registered rectangle, then measure area."""
    for axis, limit, sign in ((0, bounds[0], 1), (0, bounds[1], -1),
                              (1, bounds[2], 1), (1, bounds[3], -1)):
        result = []
        for a, b in zip(points, points[1:] + points[:1]):
            da, db = sign * (a[axis] - limit), sign * (b[axis] - limit)
            if (da >= 0) != (db >= 0):
                t = da / (da - db)
                result.append(tuple(x + t * (y - x) for x, y in zip(a, b)))
            if db >= 0:
                result.append(b)
        points = result
    if len(points) < 3:
        return 0.0
    x0, z0 = points[0]
    return abs(sum((x-x0)*(w-z0) - (z-z0)*(u-x0)
                   for (x, z), (u, w) in zip(points[1:], points[2:]))) / 2


def region_faces(body, normal, tangent, depth, bounds, m_per_unit):
    mesh = body.data
    mesh.calc_loop_triangles()
    matrix = body.matrix_world
    normal_matrix = matrix.to_3x3().inverted().transposed()
    world = [m_per_unit * (matrix @ vertex.co) for vertex in mesh.vertices]
    eligible = {face.index for face in mesh.polygons
                if (normal_matrix @ face.normal).normalized().dot(normal) >= 0.999
                and all(abs(world[i].dot(normal) - depth) <= PLANE_TOL_M for i in face.vertices)}
    areas = {}
    for tri in mesh.loop_triangles:
        if tri.polygon_index in eligible:
            points = [(world[i].dot(tangent), world[i].z) for i in tri.vertices]
            areas[tri.polygon_index] = areas.get(tri.polygon_index, 0.0) + overlap_area(points, bounds)
    return sorted(i for i, area in areas.items() if area > PLANE_TOL_M ** 2)


def trial_material(original, tangent, bounds, m_per_unit, trial):
    material = original.copy() if original else bpy.data.materials.new('Local finish trial')
    material.name = 'Local finish trial'
    material.use_nodes = True
    tree = material.node_tree
    output = tree.get_output_node('ALL')
    if output is None or len(output.inputs['Surface'].links) != 1:
        raise ValueError('unsupported original surface shader')
    surface = output.inputs['Surface']
    original_shader = surface.links[0].from_socket

    def bind(value, socket):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value

    def node(kind, name=None):
        result = tree.nodes.new(kind)
        if name:
            result.name = name
            if result.name != name:
                raise ValueError(f'original material already contains reserved node {name}')
        return result

    def constant(name, value):
        result = node('ShaderNodeValue', name).outputs[0]
        result.default_value = value
        return result

    def op(operation, a, b=0):
        result = node('ShaderNodeMath')
        result.operation = operation
        bind(a, result.inputs[0])
        bind(b, result.inputs[1])
        return result.outputs[0]

    u0, u1, z0, z1 = bounds
    position = node('ShaderNodeNewGeometry').outputs['Position']
    dot = node('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    bind(position, dot.inputs[0])
    dot.inputs[1].default_value = tangent
    z_axis = node('ShaderNodeSeparateXYZ')
    bind(position, z_axis.inputs[0])
    unit = constant('AGR metres per scene unit', m_per_unit)
    u = op('SUBTRACT', op('MULTIPLY', dot.outputs['Value'], unit), u0)
    z = op('SUBTRACT', op('MULTIPLY', z_axis.outputs['Z'], unit), z0)
    width = constant('AGR tile width m', trial['tile_mm'][0] / 1000)
    height = constant('AGR tile height m', trial['tile_mm'][1] / 1000)
    joint = constant('AGR trial joint m', trial['joint_mm'] / 1000)
    phase = constant('AGR trial alternate phase', trial['alternate_phase_fraction'])
    pitch_u, pitch_z = op('ADD', width, joint), op('ADD', height, joint)
    course = op('FLOOR', op('DIVIDE', z, pitch_z))
    shift = op('MULTIPLY', op('FLOORED_MODULO', course, 2), op('MULTIPLY', pitch_u, phase))
    local_u = op('FLOORED_MODULO', op('ADD', u, shift), pitch_u)
    local_z = op('FLOORED_MODULO', z, pitch_z)
    is_tile = op('MULTIPLY', op('LESS_THAN', local_u, width), op('LESS_THAN', local_z, height))
    color = node('ShaderNodeMixRGB')
    bind(is_tile, color.inputs[0])
    color.inputs[1].default_value = (0.12, 0.10, 0.095, 1)
    srgb = [channel / 255 for channel in trial['color_srgb']]
    color.inputs[2].default_value = (*[x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
                                      for x in srgb], 1)
    finish = node('ShaderNodeBsdfPrincipled')
    finish.inputs['Roughness'].default_value = 0.83
    bind(color.outputs[0], finish.inputs['Base Color'])
    in_u = op('MULTIPLY', op('GREATER_THAN', u, 0), op('LESS_THAN', u, u1-u0))
    in_z = op('MULTIPLY', op('GREATER_THAN', z, 0), op('LESS_THAN', z, z1-z0))
    mix = node('ShaderNodeMixShader')
    bind(op('MULTIPLY', in_u, in_z), mix.inputs[0])
    bind(original_shader, mix.inputs[1])
    bind(finish.outputs[0], mix.inputs[2])
    bind(mix.outputs[0], surface)
    return material


def render_review(scene, path, center, normal, tangent, span, m_per_unit):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 8
    scene.cycles.seed = 19
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 2
    scene.render.resolution_x = scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.use_border = scene.render.use_stamp = False
    scene.render.use_compositing = scene.render.use_sequencer = False
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    for obj in scene.objects:
        if obj.type == 'LIGHT':
            obj.hide_render = True
    scene.world = bpy.data.worlds.new('Finish trial daylight')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.65
    sun = bpy.data.objects.new('Finish trial sun', bpy.data.lights.new('Finish trial sun', 'SUN'))
    scene.collection.objects.link(sun)
    sun.data.energy = 2
    sun.rotation_euler = (-(normal + 0.4 * tangent + Vector((0, 0, 0.95)))).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new('Finish trial review', bpy.data.cameras.new('Finish trial review'))
    scene.collection.objects.link(camera)
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = span / m_per_unit
    offset = normal + 0.12 * tangent + Vector((0, 0, 0.04))
    camera.location = center + offset * (max(4, span) / m_per_unit)
    camera.rotation_euler = (-offset).to_track_quat('-Z', 'Y').to_euler()
    camera.data.clip_end = 1000 / m_per_unit
    scene.camera = camera
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return {'center_scene_units': list(center), 'location_scene_units': list(camera.location),
            'rotation_rad': list(camera.rotation_euler), 'ortho_span_m': span, 'resolution': [720, 720]}


def run(base, request, out):
    packet = json.loads(request.read_bytes())
    scene = load(base)
    body = scene.objects[BODY]
    if body.type != 'MESH' or body.data.users != 1 or body.modifiers or body.data.shape_keys:
        raise ValueError('expected an unshared static body mesh')
    if any(slot.link != 'DATA' for slot in body.material_slots):
        raise ValueError('object-linked body materials are unsupported')
    m_per_unit = scene.unit_settings.scale_length
    if scene.unit_settings.system == 'NONE' or not math.isfinite(m_per_unit) or m_per_unit <= 0:
        raise ValueError('scene must have explicit physical units')
    region, trial = packet['region'], packet['trial']
    normal = Vector((*region['normal_xy'], 0))
    tangent = Vector((-normal.y, normal.x, 0))
    bounds = region['bounds_m']
    depth = region['depth_m']
    ids = region_faces(body, normal, tangent, depth, bounds, m_per_unit)
    if ids != region['face_indices']:
        raise ValueError(f'confirmed faces do not equal native exterior overlaps: measured {ids}')
    geometry = geometry_signature(scene)
    inventory = material_inventory(scene)
    slots, indices = inventory[BODY]
    u0, u1, z0, z1 = bounds
    center = (depth * normal + (u0+u1)/2 * tangent + Vector((0, 0, (z0+z1)/2))) / m_per_unit
    view_args = (center, normal, tangent, 1.2 * max(u1-u0, z1-z0), m_per_unit)
    per_slot = {}
    for i in ids:
        face = body.data.polygons[i]
        old = indices[i]
        if old not in per_slot:
            original = bpy.data.materials[slots[old]] if old < len(slots) and slots[old] else None
            if not slots and not len(body.data.materials):
                body.data.materials.append(None)
            body.data.materials.append(trial_material(original, tangent, bounds, m_per_unit, trial))
            per_slot[old] = len(body.data.materials) - 1
        face.material_index = per_slot[old]
    candidate = out / 'trial.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(candidate), compress=True, relative_remap=True)
    scene = load(candidate)
    now = material_inventory(scene)
    new_slots, new_indices = now[BODY]
    changed = [i for i, (old, new) in enumerate(zip(indices, new_indices)) if old != new]
    actual_geometry = geometry_signature(scene)
    if (actual_geometry != geometry or changed != ids or slots != new_slots[:len(slots)]
            or {n: v for n, v in now.items() if n != BODY} != {n: v for n, v in inventory.items() if n != BODY}):
        raise ValueError('reopened scene differs outside the requested material assignment')
    if region_faces(scene.objects[BODY], normal, tangent, depth, bounds, m_per_unit) != ids:
        raise ValueError('reopened exterior face binding changed')
    parameters = []
    for material_name in sorted({new_slots[new_indices[i]] for i in ids}):
        nodes = bpy.data.materials[material_name].node_tree.nodes
        width, height, joint, phase, unit = [nodes[name].outputs[0].default_value for name in (
            'AGR tile width m', 'AGR tile height m', 'AGR trial joint m', 'AGR trial alternate phase',
            'AGR metres per scene unit')]
        values = [width * 1000, height * 1000, joint * 1000, phase, unit]
        expected = [*trial['tile_mm'], trial['joint_mm'], trial['alternate_phase_fraction'], m_per_unit]
        if not all(math.isclose(a, b, rel_tol=1e-6) for a, b in zip(values, expected)):
            raise ValueError('reopened physical scale/phase mismatch')
        parameters.append(values)
    width, height, joint, phase, _ = parameters[0]
    after_view = render_review(scene, out / 'after.png', *view_args)
    before_view = render_review(load(base), out / 'before.png', *view_args)
    if before_view != after_view:
        raise ValueError('before/after viewpoints differ')
    (out / 'native.json').write_text(json.dumps({
        'object': BODY, 'changed_face_indices': changed, 'body_polygon_count': len(indices),
        'geometry_and_uv_unchanged': True, 'geometry_sha256': actual_geometry,
        'other_mesh_objects_unchanged': len(now) - 1, 'neighbour_face_slots_unchanged': len(indices) - len(changed),
        'tile_mm': [width, height], 'pitch_mm': [width+joint, height+joint],
        'joint_mm': joint, 'alternate_phase_fraction': phase, 'm_per_scene_unit': m_per_unit,
        'same_review_view': before_view, 'blender_version': bpy.app.version_string,
    }, indent=2), encoding='utf-8')


if __name__ == '__main__':
    run(*(Path(arg) for arg in sys.argv[sys.argv.index('--')+1:]))
