"""new-case: bounded, read-only FBX source-ID geometry for cold intake (#2317).

Called by fbx_structure.py with its source indexer and no-clobber publisher.
This is a deliberately limited static geometry readback, not an FBX importer.
"""
import hashlib
import json
import math
import re
import stat
import struct
import zlib
from collections import Counter
from time import perf_counter


# Exclusive caps: reaching a cap is a refusal, not an implicit truncation.
ID_CAP = 32
VERTEX_CAP = 250_000
CORNER_CAP = 750_000
SOURCE_BYTE_CAP = 512 * 1024**2
INDEX_BYTE_CAP = 64 * 1024**2
CHAIN_CAP = 64
ZERO = (0, 0, 0)
ONE = (1, 1, 1)
TRS = {"Lcl Translation": ZERO, "Lcl Rotation": ZERO, "Lcl Scaling": ONE}
DEFAULT_ONLY = {
    "QuaternionInterpolate": (0,), "RotationOrder": (0,), "RotationSpaceForLimitOnly": (0,),
    "RotationActive": (0,), "ScalingActive": (0,), "TranslationActive": (0,),
    "RotationOffset": ZERO, "RotationPivot": ZERO, "ScalingOffset": ZERO, "ScalingPivot": ZERO,
    "PreRotation": ZERO, "PostRotation": ZERO, "GeometricTranslation": ZERO,
    "GeometricRotation": ZERO, "GeometricScaling": ONE,
    **{f"{kind}{side}{axis}": (0,) for kind in ("Translation", "Rotation", "Scaling")
       for side in ("Min", "Max") for axis in "XYZ"},
}
AUXILIARY = {
    "AxisLen", "Visibility", "Visibility Inheritance", "Show", "DefaultAttributeIndex", "Freeze",
    "LODBox", "NegativePercentShapeSupport", "LookAtProperty", "UpVectorProperty",
    # Inactive limit records; active flags and connected targets are independently refused.
    *(f"{kind}{side}" for kind in ("Translation", "Rotation", "Scaling") for side in ("Min", "Max")),
    *(f"{kind}{axis}" for kind in ("RotationStiffness", "MinDampRange", "MaxDampRange",
                                   "MinDampStrength", "MaxDampStrength", "PreferedAngle") for axis in "XYZ"),
}
AXES = ("UpAxis", "FrontAxis", "CoordAxis")


class Omitted(ValueError):
    """The selected row falls outside this reader's geometry contract."""


def records(context, node):
    if node["props_end"] == node["end_offset"]:
        return ()
    return context["children"](node)


def properties(context, node):
    blocks = []
    for child in records(context, node):
        if child["name"] == "Properties60":
            raise Omitted("unsupported Properties60 block")
        if child["name"] == "Properties70":
            if child["num_props"]:
                raise Omitted("invalid Properties70 block")
            blocks.append(child)
    if len(blocks) > 1:
        raise Omitted("duplicate Properties70 block")
    result = {}
    if blocks:
        for record in records(context, blocks[0]):
            fields = context["props"](record)
            if (record["name"] != "P" or record["props_end"] != record["end_offset"]
                    or [code for code, _ in fields[:4]] != ["S"] * 4):
                raise Omitted("unsupported property record")
            name = fields[0][1]
            if name in result:
                raise Omitted(f"duplicate property {name}")
            result[name] = tuple(value for _, value in fields[4:])
    return result


def frame(context):
    settings = context["sections"].get("GlobalSettings")
    if settings is None:
        raise ValueError("missing FBX GlobalSettings")
    raw = properties(context, settings)
    axes = {}
    for name in (*AXES, *(f"{axis}Sign" for axis in AXES)):
        values = raw.get(name, ())
        if len(values) != 1 or type(values[0]) is not int:
            raise ValueError(f"missing or invalid FBX axis property {name}")
        axes[name] = values[0]
    if ({axes[axis] for axis in AXES} != {0, 1, 2}
            or any(axes[f"{axis}Sign"] not in (-1, 1) for axis in AXES)):
        raise ValueError("invalid FBX axis permutation or signs")
    unit = numeric(raw.get("UnitScaleFactor", ()), "UnitScaleFactor", 1)[0]
    if unit / 100 <= 0:
        raise ValueError("FBX UnitScaleFactor must give positive metres per unit")
    return {"space": "fbx_world", "coordinate_order": "file_xyz", "coordinate_unit": "m",
            "axes": axes, "centimetres_per_file_unit": unit, "metres_per_file_unit": unit / 100}


def template(context):
    definitions = context["sections"].get("Definitions")
    if definitions is None:
        return {}
    models = [n for n in records(context, definitions) if n["name"] == "ObjectType"
              and context["props"](n) == [("S", "Model")]]
    if len(models) > 1:
        raise ValueError("ambiguous FBX Model definitions")
    if not models:
        return {}
    templates = [n for n in records(context, models[0]) if n["name"] == "PropertyTemplate"]
    if len(templates) > 1 or (templates and context["props"](templates[0]) != [("S", "FbxNode")]):
        raise ValueError("unsupported FBX Model property template")
    return properties(context, templates[0]) if templates else {}


def numeric(values, label, size):
    if (len(values) != size or any(type(v) not in (int, float) or not math.isfinite(v) for v in values)):
        raise Omitted(f"invalid or non-finite {label}")
    return values


def model_transform(props, *, ancestor):
    for name, value in props.items():
        if name in DEFAULT_ONLY:
            expected = DEFAULT_ONLY[name]
            if numeric(value, name, len(expected)) != expected:
                raise Omitted(f"unsupported non-default {name}")
        elif name not in TRS and name not in AUXILIARY and name != "InheritType":
            raise Omitted(f"unsupported Model property {name}")
    inherit = props.get("InheritType", (0,))
    if len(inherit) != 1 or type(inherit[0]) is not int or inherit[0] not in (0, 1, 2):
        raise Omitted("unsupported InheritType")
    tr, rot, scale = (numeric(props.get(key, default), key, 3) for key, default in TRS.items())
    if ancestor and scale != ONE:
        raise Omitted("unsupported ancestor Lcl Scaling")
    if any(x <= 0 for x in scale):
        raise Omitted("unsupported non-positive Lcl Scaling")
    # With unit ancestor scales the supported inheritance modes all reduce to
    # composition of rigid ancestors and the leaf's T * Rz * Ry * Rx * S.
    rx, ry, rz = map(math.radians, rot)
    cx, cy, cz = map(math.cos, (rx, ry, rz))
    sx, sy, sz = map(math.sin, (rx, ry, rz))
    return tr, (cx, cy, cz, sx, sy, sz), scale


def apply_transform(point, transform):
    (tx, ty, tz), (cx, cy, cz, sx, sy, sz), (kx, ky, kz) = transform
    x, y, z = point
    x, y, z = x * kx, y * ky, z * kz
    y, z = cx * y - sx * z, sx * y + cx * z
    x, z = cy * x + sy * z, -sy * x + cy * z
    return cz * x - sz * y + tx, sz * x + cz * y + ty, z + tz


def check_links(context, key):
    if links := context["extra_links"].get(key):
        raise Omitted(f"unsupported connections at ID {key}: {', '.join(sorted(links))}")


def transforms(context, model, defaults):
    chain = []
    while model:
        if len(chain) + 1 >= CHAIN_CAP:
            raise Omitted(f"transform chain reaches the {CHAIN_CAP}-node cap")
        check_links(context, model)
        ancestor = bool(chain)
        if ancestor and context["models"][model][1] != "Null":
            raise Omitted(f"unsupported ancestor Model type at ID {model}")
        try:
            model_node = context["model_nodes"][model]
            if any(node["name"] not in {"Version", "Properties70", "Shading", "Culling", "MultiLayer", "MultiTake"}
                   for node in records(context, model_node)):
                raise Omitted("unsupported Model child record")
            values = defaults | properties(context, model_node)
            chain.append(model_transform(values, ancestor=ancestor))
        except Omitted as exc:
            raise Omitted(f"Model {model}: {exc}") from exc
        model = context["parents"][model]
    return chain


def array_payload(data, span):
    code, count, compressed, start, end = span
    expected = count * struct.calcsize("<" + code)
    payload = memoryview(data)[start:end]
    if not compressed:
        return payload
    if len(payload) > expected + 65_536:
        raise Omitted("oversized compressed array")
    decoder = zlib.decompressobj()
    try:
        decoded = decoder.decompress(payload, expected + 1)
    except zlib.error as exc:
        raise Omitted("invalid compressed array") from exc
    if len(decoded) != expected or not decoder.eof or decoder.unconsumed_tail or decoder.unused_data:
        raise Omitted("invalid compressed array length or trailing bytes")
    return decoded


def polygons(data, span, vertices):
    faces = []
    face = []
    used = set()
    for (value,) in struct.iter_unpack("<i", array_payload(data, span)):
        index = ~value if value < 0 else value
        if not 0 <= index < vertices:
            raise Omitted(f"polygon vertex index {index} is out of range")
        if index in used:
            raise Omitted(f"repeated vertex index {index} in polygon")
        used.add(index)
        face.append(index)
        if value < 0:
            if len(face) < 3:
                raise Omitted("polygon has fewer than three corners")
            faces.append(face)
            face = []
            used.clear()
    if face:
        raise Omitted("unterminated polygon")
    return faces


def measure_row(data, context, row, defaults, multiplier):
    model = int(row["model_id"])
    geometry = int(row["geometry_id"])
    check_links(context, geometry)
    chain = transforms(context, model, defaults)
    spans = context["geometry_arrays"][geometry]
    span = spans["Vertices"]
    verts = []
    for point in struct.iter_unpack("<" + span[0] * 3, array_payload(data, span)):
        if not all(map(math.isfinite, point)):
            raise Omitted("non-finite source vertex")
        for step in chain:
            point = apply_transform(point, step)
        world = tuple(value * multiplier for value in point)
        if not all(map(math.isfinite, world)):
            raise Omitted("non-finite world vertex")
        verts.append(world)
    faces = polygons(data, spans["PolygonVertexIndex"], len(verts))
    return row | {"status": "measured", "vertices_m": verts, "polygons": faces}


def strict_dict(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate index key: {key}")
        result[key] = value
    return result


def invalid_constant(token):
    raise ValueError(f"invalid index number: {token}")


def open_snapshot(path, cap, stamp):
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError(f"not a regular input file: {path}")
    before = stamp(path)
    if before[2] >= cap:
        raise ValueError(f"input reaches the {cap}-byte cap: {path}")
    with path.open("rb") as handle:
        data = handle.read(before[2] + 1)
    if len(data) != before[2] or stamp(path) != before:
        raise ValueError(f"input changed while reading: {path}")
    return data, before, hashlib.sha256(data).hexdigest()


def verify_snapshot(path, before, sha, stamp):
    if stamp(path) != before:
        raise ValueError(f"input changed during geometry measurement: {path}")
    digest = hashlib.sha256()
    remaining = before[2] + 1
    with path.open("rb") as handle:
        while remaining and (chunk := handle.read(min(remaining, 1024**2))):
            digest.update(chunk)
            remaining -= len(chunk)
    if remaining != 1 or digest.hexdigest() != sha or stamp(path) != before:
        raise ValueError(f"input changed during geometry measurement: {path}")


def select_receipt(data, index, source_sha, ids, index_facts):
    if not isinstance(index, dict) or index.get("format") != "fbx_source_mesh_index/1":
        raise ValueError("expected fbx_source_mesh_index/1 index")
    identity = index.get("source")
    if (not isinstance(identity, dict) or identity.get("sha256") != source_sha
            or type(identity.get("bytes")) is not int or identity["bytes"] != len(data)):
        raise ValueError("index source SHA-256 or byte count does not match FBX")
    coverage = index.get("coverage")
    limit = coverage.get("limit") if isinstance(coverage, dict) else None
    if type(limit) is not int or limit < 1:
        raise ValueError("invalid index row limit")
    context = {}
    actual = index_facts(data, limit, capture=context)
    actual["units"] = context["units"]
    for key in ("fbx_version", "coverage", "objects", "geometry_payloads_validated", "unlinked_mesh_geometries", "units"):
        if json.dumps(actual[key], sort_keys=True) != json.dumps(index.get(key), sort_keys=True, allow_nan=False):
            raise ValueError(f"index {key} disagrees with source FBX")
    by_id = {r["model_id"]: r for r in actual["objects"]}
    if unknown := [key for key in ids if key not in by_id]:
        raise ValueError(f"Model IDs not present in returned index rows: {', '.join(unknown)}")
    wanted = [by_id[key] for key in ids]
    if (sum(row["declared_vertex_count"] for row in wanted) >= VERTEX_CAP
            or sum(row["declared_polygon_index_count"] for row in wanted) >= CORNER_CAP):
        raise ValueError(f"selection reaches the {VERTEX_CAP}-vertex or {CORNER_CAP}-corner cap")
    return actual, context, wanted


def run(source, index_path, output, ids, *, index_facts, stamp, publish):
    started = perf_counter()
    if not 1 <= len(ids) < ID_CAP:
        raise ValueError(f"--measure-index requires 1–{ID_CAP - 1} --model-id values")
    for key in ids:
        if not re.fullmatch(r"-?[1-9][0-9]{0,18}", key) or not -(2**63) <= int(key) < 2**63:
            raise ValueError(f"invalid FBX Model ID {key!r}")
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate --model-id value")
    source, index_path, output = (p.absolute() for p in (source, index_path, output))
    if source.samefile(index_path):
        raise ValueError("source and index are the same file")
    if output.is_symlink() or output.exists() or any(output.resolve() == p.resolve() for p in (source, index_path)):
        raise FileExistsError(f"output must be a new path distinct from both inputs: {output}")
    raw_index, index_stamp, index_sha = open_snapshot(index_path, INDEX_BYTE_CAP, stamp)
    index = json.loads(raw_index.decode("utf-8"), object_pairs_hook=strict_dict, parse_constant=invalid_constant)
    data, source_stamp, source_sha = open_snapshot(source, SOURCE_BYTE_CAP, stamp)
    actual, context, wanted = select_receipt(data, index, source_sha, ids, index_facts)
    coordinate_frame = frame(context)
    defaults = template(context)
    multiplier = coordinate_frame["metres_per_file_unit"]
    rows = []
    total = actual["coverage"]["total"]
    reasons = Counter(not_selected=total - len(ids))
    for row in wanted:
        try:
            rows.append(measure_row(data, context, row, defaults, multiplier))
        except Omitted as exc:
            rows.append(row | {"status": "omitted", "reason": str(exc)})
            reasons["selected_unmeasured"] += 1
    measured = len(ids) - reasons["selected_unmeasured"]
    status = "measured" if measured == len(ids) else "partial" if measured else "unmeasured"
    facts = {
        "format": "fbx_selected_geometry/1", "status": status, "fbx_version": actual["fbx_version"],
        "source": {"path": str(source), "sha256": source_sha, "bytes": len(data)},
        "index": {"path": str(index_path), "sha256": index_sha, "returned": len(actual["objects"])},
        "frame": coordinate_frame, "coverage": {"total": total, "selected": len(ids), "measured": measured,
            "omitted": total - measured, "omitted_by_reason": dict(reasons)},
        "objects": rows, "measurement_seconds_before_publish": perf_counter() - started,
    }
    payload = json.dumps(facts, ensure_ascii=False, allow_nan=False, separators=(",", ": ")).encode("utf-8")
    # A competing hard link also changes the input ctime on POSIX. Report the
    # destination collision first. The final publish still uses exclusive creation.
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    verify_snapshot(source, source_stamp, source_sha, stamp)
    verify_snapshot(index_path, index_stamp, index_sha, stamp)
    publish(output, payload, replace=False)
    tag = "FBX_SELECTED_GEOMETRY_OK" if status == "measured" else "FBX_SELECTED_GEOMETRY_INCOMPLETE"
    print(tag, f"status={status} selected={len(ids)} total={total} measured={measured} omitted={total - measured}",
          f"elapsed_seconds={perf_counter() - started:.6f}", flush=True)
    return 0 if status == "measured" else 2
