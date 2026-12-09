"""New-case: one versioned Forma GLB to Blender-derived draft FBX command."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from dt_ai.core.blender_runner import BlenderRunError, run_blender, temporary_workspace


def _unique(entries):
    result = {}
    for key, value in entries:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f'nonfinite JSON value: {value}')


def strict_json(data):
    return json.loads(data, object_pairs_hook=_unique, parse_constant=_invalid_constant)


def glb_triangles(data, materials):
    """Limit this route to named static, opaque, self-contained triangle parts."""
    if len(data) < 28 or struct.unpack_from('<4sII', data) != (b'glTF', 2, len(data)):
        raise ValueError('not a complete GLB 2.0 container')
    size, kind = struct.unpack_from('<I4s', data, 12)
    pos = 20 + size
    if kind != b'JSON' or size % 4 or pos + 8 > len(data):
        raise ValueError('invalid GLB JSON chunk')
    size_bin, kind_bin = struct.unpack_from('<I4s', data, pos)
    if kind_bin != b'BIN\0' or size_bin % 4 or pos + 8 + size_bin != len(data):
        raise ValueError('invalid GLB BIN chunk')
    doc = strict_json(data[20:pos])
    unsupported = set(doc) & {'animations', 'skins', 'cameras', 'images', 'textures',
                               'extensions', 'extensionsUsed', 'extensionsRequired'}
    if unsupported or len(doc['buffers']) != 1 or 'uri' in doc['buffers'][0]:
        raise ValueError(f'unsupported GLB features: {sorted(unsupported) or "external/multiple buffers"}')
    nodes, meshes = doc['nodes'], doc['meshes']
    active = doc['scenes'][doc['scene']]['nodes']
    if (not meshes or sorted(active) != list(range(len(nodes)))
            or any(set(node) - {'mesh', 'name', 'translation', 'rotation', 'scale', 'matrix'} for node in nodes)
            or sorted(node['mesh'] for node in nodes) != list(range(len(meshes)))):
        raise ValueError('expected one flat, active, unique node per GLB mesh')
    names = [row['name'] for row in doc['materials']]
    if len(set(names)) != len(names) or not all(isinstance(n, str) and n.strip() for n in names):
        raise ValueError('expected unique named GLB materials')
    used, count = set(), 0
    for mesh in meshes:
        if not mesh['primitives']:
            raise ValueError('empty GLB mesh')
        for prim in mesh['primitives']:
            if (set(prim) - {'mode', 'indices', 'attributes', 'material'} or prim.get('mode', 4) != 4
                    or set(prim['attributes']) - {'POSITION', 'NORMAL', 'TEXCOORD_0'}):
                raise ValueError('unsupported GLB primitive: expected static indexed triangles')
            index, material = prim['indices'], prim.get('material')
            if type(material) is not int or not 0 <= material < len(names):
                raise ValueError(f'unmapped GLB material slot: {material!r}')
            used.add(names[material])
            if type(index) is not int or not 0 <= index < len(doc['accessors']):
                raise ValueError('invalid GLB index accessor')
            accessor = doc['accessors'][index]
            n = accessor['count']
            if type(n) is not int or n < 3 or n % 3 or accessor['type'] != 'SCALAR':
                raise ValueError('invalid triangle index count')
            count += n // 3
    if used != materials.keys():
        raise ValueError(f'unmapped materials: {sorted(used - materials.keys())}; unused keys: {sorted(materials.keys() - used)}')
    return count


def handoff(source, mapping, output, *, blender=None):
    source, mapping, output = (Path(p).absolute() for p in (source, mapping, output))
    supplied = (source, mapping, output)
    for i, path in enumerate(supplied):
        for other in supplied[:i]:
            if path.resolve() == other.resolve() or (path.exists() and other.exists() and path.samefile(other)):
                raise ValueError(f'path alias: {path} and {other}')
    if output.exists() or output.is_symlink():
        raise ValueError(f'output exists: {output}')
    if source.suffix.lower() != '.glb' or not output.parent.is_dir():
        raise ValueError('expected a GLB and a new output directory under an existing parent')
    raw_map, raw_glb = mapping.read_bytes(), source.read_bytes()
    spec = strict_json(raw_map)
    if (not isinstance(spec, dict) or spec.get('schema') != 'forma-maf-handoff/1'
            or set(spec) != {'schema', 'source_sha256', 'project', 'scheme_ref', 'materials'}):
        raise ValueError('invalid handoff manifest fields/schema')
    digest = sha256(raw_glb).hexdigest()
    if spec['source_sha256'] != digest:
        raise ValueError('source_sha256 does not match the GLB snapshot')
    materials = spec['materials']
    if (not isinstance(materials, dict) or not materials
            or any(not k.strip() or not isinstance(v, str)
                   or not re.fullmatch(r'MAF_ID[0-9]{2,5}_[a-z][a-z0-9_]{0,43}', v) for k, v in materials.items())
            or any(not isinstance(spec[k], str) or not spec[k].strip() for k in ('project', 'scheme_ref'))):
        raise ValueError('invalid project material scheme')
    id_tokens = [v.split('_', 2)[1] for v in set(materials.values())]
    if len({int(v[2:]) for v in id_tokens}) != len(id_tokens) or any(int(v[2:]) == 0 for v in id_tokens):
        raise ValueError('ambiguous or zero project material ID')
    expected = glb_triangles(raw_glb, materials)
    with temporary_workspace('forma-maf-', directory=output.parent) as stage:
        glb = stage / 'input.glb'
        cfg = stage / 'input.json'
        fbx = stage / 'model.fbx'
        geometry = stage / 'readback.npz'
        report = stage / 'native.json'
        log = stage / 'blender.log'
        glb.write_bytes(raw_glb)
        cfg.write_text(json.dumps({'materials': materials, 'triangles': expected}), encoding='utf-8')
        try:
            result = run_blender(Path(__file__).with_name('forma_maf_native.py'), (glb, cfg, fbx, report, geometry),
                                 output_json=report, outputs=(fbx, geometry), executable=blender, log_path=log)
        except BlenderRunError as exc:
            detail = log.read_text(encoding='utf-8', errors='replace')[-2800:] if log.exists() else str(exc)
            raise ValueError(f'native handoff failed:\n{detail}') from exc
        if (not isinstance(result, dict) or result.get('schema') != 'forma-maf-readback/1'
                or result.get('status') != 'pass' or type(result.get('manual_fixes')) is not int
                or result['manual_fixes'] != 0 or result.get('drop_list') != []
                or not isinstance(result.get('readback'), dict) or result['readback'].get('triangles') != expected):
            raise ValueError('missing successful native handoff receipt')
        if mapping.read_bytes() != raw_map or source.read_bytes() != raw_glb:
            raise ValueError('GLB or material manifest changed during handoff')
        fbx_bytes = fbx.read_bytes()
        geometry_bytes = geometry.read_bytes()
        result.update(project=spec['project'], scheme_ref=spec['scheme_ref'], source_sha256=digest,
                      manifest_sha256=sha256(raw_map).hexdigest(), fbx_sha256=sha256(fbx_bytes).hexdigest(),
                      readback_sha256=sha256(geometry_bytes).hexdigest())
        # Fresh explicit directory and exclusive child paths: do not overwrite even
        # if another writer races after preflight. Publish success receipt last.
        try:
            output.mkdir(exist_ok=False)
        except FileExistsError as exc:
            raise ValueError(f'output exists: {output}') from exc
        for name, data in [('model.fbx', fbx_bytes), ('readback.npz', geometry_bytes), ('blender.log', log.read_bytes()),
                           ('report.json', (json.dumps(result, indent=2, allow_nan=False) + '\n').encode())]:
            with (output / name).open('xb') as stream:
                stream.write(data)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('glb')
    parser.add_argument('project_manifest')
    parser.add_argument('new_output_directory')
    parser.add_argument('--blender')
    args = parser.parse_args(argv)
    try:
        handoff(args.glb, args.project_manifest, args.new_output_directory, blender=args.blender)
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        parser.exit(1, f'forma-maf-handoff: {exc}\n')
    print(Path(args.new_output_directory) / 'report.json')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
