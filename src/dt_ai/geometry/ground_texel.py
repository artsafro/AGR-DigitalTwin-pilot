"""Pattern: new-case. Ground relief NPM texel preflight for #2431.

Measure every supplied triangle on one declared square map, including seams.
Select relief only (GND-08). No automatic skirt/Flora exclusions, map inference,
checker verdict or model approval. An exact upper edge is legal under D097 but
has no headroom for export roundoff. Only edit unpacked UVs on a separate copy.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
from pathlib import Path

import numpy as np

from dt_ai.geometry import ground_cake
from dt_ai.ops.texel_density_readout import density_bands


def _check_side(texture_size: int):
    if type(texture_size) is not int or not 0 < texture_size <= 2**53:
        raise ValueError("expected a positive integer square texture side in pixels")


def ground_arrays(mesh: dict, texture_size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Validated world vertices, triangular indices and per-corner UVs."""
    _check_side(texture_size)
    if not isinstance(mesh, dict):
        raise ValueError("expected a Ground mesh")
    arrays = []
    for key, shape in (("verts", (3,)), ("faces", (3,)), ("uv", (3, 2))):
        # Validate before casting. Mixed bool/int lists would lose their types.
        raw = np.asarray(mesh.get(key), dtype=object)
        allowed = (int,) if key == "faces" else (int, float)
        if (raw.shape[1:] != shape or not len(raw)
                or any(type(x) not in allowed or (type(x) is int and abs(x) > 2**53) for x in raw.flat)):
            raise ValueError(f"invalid triangular Ground {key}")
        array = raw.astype(np.int64 if key == "faces" else float)
        if not np.isfinite(array).all():
            raise ValueError(f"non-finite Ground {key}")
        arrays.append(array)
    verts, faces, uv = arrays
    if len(faces) != len(uv) or faces.min() < 0 or faces.max() >= len(verts):
        raise ValueError("incomplete UVs or invalid vertex indices")
    return verts, faces, uv


def check_mesh(mesh: dict, texture_size: int) -> dict:
    """Read Ground JSON in world metres. Face indices are zero-based."""
    verts, faces, uv = ground_arrays(mesh, texture_size)
    band = density_bands()["NPM"]
    lo, hi = band["min"], band["max"]
    with np.errstate(over="raise", invalid="raise"):
        try:
            density = ground_cake.texel_density(verts, faces, uv, texture_size)
        except FloatingPointError as exc:
            raise ValueError("unrepresentable texel density") from exc
    valid = np.isfinite(density)
    findings = []
    for index in np.flatnonzero(~valid | (density < lo) | (density >= hi)):
        value = float(density[index]) if valid[index] else None
        if value is None:
            reason = "degenerate"
        elif value == hi:
            reason = "upper_edge_risk"
        else:
            reason = "below_min" if value < lo else "above_max"
        findings.append(dict(face=int(index), reason=reason, px_m=value))
    return dict(ok=not findings, standards_ok=all(f["reason"] == "upper_edge_risk" for f in findings),
                triangles=len(faces), findings=findings, texture_size=texture_size, band=dict(band),
                min_px_m=float(density[valid].min()) if valid.any() else None,
                max_px_m=float(density[valid].max()) if valid.any() else None)


def check_fbx(path: Path, texture_size: int, *, model: str, blender: str | None = None) -> dict:
    """Reopen a named triangular relief mesh in factory Blender. Never mutate the FBX."""
    from dt_ai.core.blender_runner import BlenderRunError
    from twinqa.scene import _texture_side_px, readback

    _check_side(texture_size)
    path = Path(path).absolute()
    if path.suffix.lower() != ".fbx" or not path.is_file() or not isinstance(model, str) or not model.strip():
        raise ValueError("a Ground FBX and explicit relief model name are required")

    def digest():
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    before = digest()
    try:
        report = readback(path, blender=blender)
        if (report["readback_ok"] is not True or report.get("error")
                or report["source"] != str(path.resolve()) or digest() != before):
            raise ValueError("incomplete or stale FBX readback")
        units = report["fbx_units"]
        scale = units["unit_scale_factor"]
        if units.get("error") or type(scale) not in (int, float) or scale not in (1., 100.):
            raise ValueError("unsupported or missing FBX units")
        selected = [m for m in report["meshes"] if m["name"] == model]
        if len(selected) != 1 or model.upper().startswith("UCX_"):
            raise ValueError("expected exactly one matching render mesh")
        mesh = selected[0]
        if type(mesh["uv_channels"]) is not int or mesh["uv_channels"] != 1:
            raise ValueError("expected one UV layer on the relief mesh")
        geometry = mesh["face_geometry"]
        measured = check_mesh(dict(verts=geometry["vertices"], faces=geometry["polygons"],
                                   uv=geometry["polygon_uv"]), texture_size)
        for field in ("polygons", "triangles"):
            if type(mesh[field]) is not int or mesh[field] != measured["triangles"]:
                raise ValueError("incomplete or non-triangular relief readback")
        # The caller declares one size. Refuse a conflicting or ambiguous map
        # on the selected relief; ignore unrelated materials elsewhere in the FBX.
        slots = geometry["polygon_material"]
        if not isinstance(slots, list) or len(slots) != measured["triangles"]:
            raise ValueError("incomplete relief material assignments")
        assigned = set(slots) - {None}
        materials = [m for m in report["materials"] if m["name"] in assigned]
        if len(materials) != len(assigned) or {m["name"] for m in materials} != assigned:
            raise ValueError("unknown or ambiguous relief material")
        side_source = "declared"
        if any(m["maps"] for m in materials):
            if None in slots or any(
                _texture_side_px(dict(materials=[m], images=report["images"])) != texture_size
                for m in materials
            ):
                raise ValueError("FBX diffuse size missing, ambiguous or different from declared side")
            side_source = "declared and checked against bound diffuse images"
        return dict(measured, source_sha256=before, model=model, blender=report["blender"],
                    texture_size_source=side_source, scope="all triangles in selected mesh")
    except (BlenderRunError, KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError(f"Ground FBX readback failed: {exc}") from exc


def require_relief_levels(mesh: dict) -> None:
    """The level -1 skirt is outside the scope of both relief repair paths."""
    if "level" in mesh:
        levels = mesh["level"]
        if (not isinstance(levels, list) or len(levels) != len(mesh["faces"])
                or any(type(i) is not int or i < 0 for i in levels)):
            raise ValueError("expected nonnegative relief levels only")


def repair_unpacked_uv(mesh: dict, texture_size: int) -> tuple[dict, dict]:
    """Preview density correction before UV packing. Never apply to baked or assigned atlas UVs.

    Reuse the continuous chart scaler. Refuse partial charts or failed rechecks
    and return an independent copy of the original on rollback. The caller must
    still pack the charts and check padding and materials after this operation.
    """
    before = check_mesh(mesh, texture_size)
    if mesh.keys() - {"verts", "faces", "mat", "slots", "level", "report", "uv"}:
        raise ValueError("unsupported metadata for unpacked UV correction")
    require_relief_levels(mesh)
    clone = deepcopy(mesh)
    receipt = dict(before=before, after=before, changed_faces=[], rolled_back=False)
    if before["ok"]:
        return clone, receipt
    band = before["band"]
    try:
        uv, changed = ground_cake.fix_density(
            *ground_arrays(mesh, texture_size), texture_size, band["min"],
            np.nextafter(band["max"], 0.), (band["min"] + band["max"]) / 2,
        )
        candidate = dict(clone, uv=uv.tolist())
        candidate.pop("report", None)  # previous observations describe the old UVs
        after = check_mesh(candidate, texture_size)
        if not after["ok"]:
            raise ValueError("rechecked density outside the working band")
    except (ValueError, FloatingPointError) as exc:
        return clone, dict(receipt, rolled_back=True, reason=str(exc))
    return candidate, dict(receipt, after=after, changed_faces=changed.tolist())
