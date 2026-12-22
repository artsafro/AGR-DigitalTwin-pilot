"""Pattern: new-case. Adapt staged sources to world-space review parts."""
from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from dt_ai.core.io import file_sha256, read_json
from dt_ai.geometry import twin_review as twin
from dt_ai.intake import facade


def _fbx(path, kinds, info):
    from twinqa.scene import readback

    report = readback(path, blender=os.environ.get("AGR_SCENE_BLENDER"))
    units = report["fbx_units"]
    scale = units["unit_scale_factor"]
    if (report["readback_ok"] is not True or report.get("error") or report["source"] != str(path.resolve())
            or units.get("error") or type(scale) not in (int, float) or scale not in (1., 100.)):
        raise ValueError("incomplete FBX readback or ambiguous units")
    info.update(unit_scale_factor=scale, scope="render meshes excluding UCX")
    for item in report["meshes"]:
        name = item["name"]
        if name.upper().startswith("UCX_"):
            continue
        g = item["face_geometry"]
        if len(g["polygons"]) != item["polygons"]:
            raise ValueError("incomplete FBX face readback")
        yield name, twin.mesh(kinds.get(name, "unclassified"), g["vertices"], g["polygons"],
                              [m or "unassigned" for m in g["polygon_material"]])


def _parts(spec, files):
    if not isinstance(spec, dict) or spec.keys() - {"file", "selection", "ids", "kinds"}:
        raise ValueError("invalid source descriptor")
    path = files.pin(spec["file"], (".json", ".dwg", ".dxf", ".rvt", ".ifc", ".fbx"))
    suffix = path.suffix.lower()
    info = dict(format=suffix[1:], path=spec["file"]["path"])
    if ("selection" in spec) != (suffix not in (".json", ".fbx")) or ("kinds" in spec and suffix != ".fbx"):
        raise ValueError("CAD/BIM needs a selection. Only FBX accepts declared kinds")
    kinds, ids = spec.get("kinds", {}), spec.get("ids", {})
    if suffix == ".fbx":
        rows = _fbx(path, kinds, info)
    elif suffix == ".json":
        data = read_json(path.read_bytes())
        info.update(scope=data["schema"])
        if data["units"] != "m":
            raise ValueError("expected metres")
        if data["schema"] == "agr-building/1":
            rows = twin.panels(data["measurements"], data["parameters"].get("materials"))
        elif data["schema"] == "agr-review-mesh/1":
            rows = ((p["id"], twin.mesh(p["kind"], p["vertices"], p["faces"], p["materials"]))
                    for p in data["parts"])
        else:
            raise ValueError("unsupported snapshot schema")
    else:
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "measurement"
            if spec["selection"] == "auto":
                if suffix not in (".ifc", ".rvt"):
                    raise ValueError("automatic exterior selection requires IFC or RVT")
                proposal = Path(tmp) / "proposal"
                proposed = facade.run(path, proposal, recognize=True)
                selection = proposal / "selection.json"
                if not read_json(selection.read_bytes())["panels"]:
                    raise ValueError("no closed-plan exterior found. Supply a measured panel selection")
                info.update(selection_sha256=file_sha256(selection), proposal=proposed["recognition"])
            else:
                selection = files.pin(spec["selection"])
            report = facade.run(path, out, selection, measure=True)
            if info.get("selection_sha256", report["request_sha256"]) != report["request_sha256"]:
                raise ValueError("selection changed during measurement")
            info.update(scope="selected panels only")
            if "converter" in report:
                info["converter"] = {k: v for k, v in report["converter"].items() if k != "notes"}
            rows = twin.panels(read_json((out / "panels.json").read_bytes()), report["parameters"].get("materials"))
    seen, result = set(), {}
    for source, part in rows:
        name = twin.label(ids.get(twin.label(source), source))
        if source in seen or name in result:
            raise ValueError("duplicate source or mapped ID")
        seen.add(source)
        result[name] = part
    if not result or (ids.keys() | kinds.keys()) - seen:
        raise ValueError("empty source or unmapped input label")
    info["components"] = len(result)
    return result, info


def review(request, files, render):
    common = {"reference", "candidate", "frame", "tolerance_mm", "matching", "facade_depth_mm"}
    revision = "working" in request
    allowed = {"working", "parametric", "dependencies"} if revision else {"library", "alignment", "assemblies"}
    if request.keys() - (common | allowed):
        raise ValueError("unsupported review parameters")
    frame = twin.label(request["frame"])
    matching = request.get("matching", "id")
    if matching not in ("id", "spatial"):
        raise ValueError("expected matching id or spatial")
    if matching == "spatial" and any("ids" in request[k] for k in ("reference", "candidate")):
        raise ValueError("spatial matching requires original IDs, omit ids on both sides")
    if revision and (matching != "id" or any("ids" in request[k] for k in ("reference", "candidate", "working"))):
        raise ValueError("revision requires stable original IDs in one shared frame")
    sources = {}
    reference, sources["reference"] = _parts(request["reference"], files)
    candidate, sources["candidate"] = _parts(request["candidate"], files)
    depth = request.get("facade_depth_mm", 0)
    if revision:
        from dt_ai.geometry.twin_revision import plan
        working, sources["working"] = _parts(request["working"], files)
        data = read_json(files.pin(request["working"]["file"]).read_bytes())
        if data["schema"] != "agr-review-mesh/1":
            raise ValueError("working must be a review mesh snapshot")
        if any(type(p.get("locked", False)) is not bool for p in data["parts"]):
            raise ValueError("expected boolean locked")
        locks = {p["id"] for p in data["parts"] if p.get("locked")}
        if request.get("parametric", {}) is None:
            raise ValueError("expected parametric rules")
        scene_edges = {p["id"]: p["depends_on"] for p in data["parts"] if "depends_on" in p}
        result, html = plan(reference, candidate, working, request["tolerance_mm"], locks, depth, render,
                            surfaces={p["id"]: p["repeat_udim"] for p in data["parts"] if "repeat_udim" in p},
                            parametric=request.get("parametric"), dependencies=(scene_edges, request.get("dependencies", {})))
        result.update(frame=frame, units="m", sources=sources, scene_sha256=data.get("scene_sha256"))
        return result, html
    library = reference
    if "library" in request:
        library, sources["library"] = _parts(request["library"], files)
    result, html = twin.compare(reference, candidate, library, request["tolerance_mm"], render,
                                matching=matching, alignment=request.get("alignment", "none"),
                                assemblies=request.get("assemblies", False), facade_depth_mm=depth)
    result.update(frame=frame, units="m", sources=sources, library="supplied" if "library" in request else "reference")
    return result, html
