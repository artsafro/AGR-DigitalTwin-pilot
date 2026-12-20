"""Read-only component survey. Pass a native model directly to component_review.run for review."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from dt_ai.geometry import components, recognition
from dt_ai.intake.body_chain import _hashes, _read, _sha, _unchanged
from dt_ai.intake.facade import _convert
from dt_ai.intake.scene_prepare import ROOT, _prepare_blender

SCRIPT = ROOT / "tools/methods/body/component_source_blender.py"


def native(source, measurements, standard, library, side=None, blender=None, tolerance_mm=recognition.SEARCH_MM):
    if side is None:
        sides = {r["side"] for r in measurements["openings"]}
        if len(sides) != 1:
            raise ValueError("specify one measured side")
        side, = sides
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "source.json"
        _prepare_blender(SCRIPT, [source, path], blender, path, 180)
        return recognition.recognize(_read(path), measurements, side, standard, library, tolerance_mm=tolerance_mm)


def _bim(source, library, output):
    """Check declared sizes against hosted openings. No layout inference from IFC names."""
    import ifcopenshell.geom
    import numpy as np
    import shapely as sh
    from dt_ai.geometry.facade import axes
    from dt_ai.intake.facade_ifc import _solid, _opening, _panel, measurement_settings, open_model

    model, scale = open_model(source)
    settings = measurement_settings()
    hosts = {}
    inventory = components._inventory(library)
    rows, seen = [], set()
    for kind, entity in (("window", "IfcWindow"), ("door", "IfcDoor")):
        for obj in model.by_type(entity):
            if not obj.GlobalId or obj.GlobalId in seen:
                raise ValueError("missing or duplicate filling identity")
            seen.add(obj.GlobalId)
            row = dict(source=obj.GlobalId, kind=kind)
            rows.append(row)
            if len(obj.FillsVoids) != 1:
                row.update(status="unresolved", reason="missing or shared opening")
                continue
            opening = obj.FillsVoids[0].RelatingOpeningElement
            if len(opening.VoidsElements) != 1 or len(opening.HasFillings) != 1:
                row.update(status="unresolved", reason="ambiguous host or filling")
                continue
            host = opening.VoidsElements[0].RelatingBuildingElement
            row.update(host=host.GlobalId, opening=opening.GlobalId)
            try:
                if not host.is_a("IfcWall"):
                    raise ValueError("non-wall host")
                if host.id() not in hosts:
                    shape = ifcopenshell.geom.create_shape(settings, host)
                    points = np.asarray(shape.geometry.verts).reshape(-1, 3)
                    box = sh.minimum_rotated_rectangle(sh.MultiPoint(points[:, :2]))
                    if box.geom_type != "Polygon" or not np.isfinite(points).all():
                        raise ValueError("missing wall bounds")
                    edges = np.diff(box.exterior.coords, axis=0)
                    x, y = max(edges, key=np.linalg.norm)
                    outward = (np.array([y, -x]) / np.hypot(x, y)).tolist()
                    basis = axes(outward)
                    low, high, *_ = _solid(settings, host, scale, basis, wall=True)
                    hosts[host.id()] = (basis, low, high[1]-low[1])
                    # Record wall QA separately. It cannot certify or invalidate a measured filling.
                    try:
                        _panel(settings, host, scale, {"outward": outward})
                    except (ValueError, RuntimeError) as exc:
                        output.setdefault("host_warnings", {})[host.GlobalId] = str(exc)
                op = _opening(settings, opening, scale, *hosts[host.id()])
                if not op or op.get("fill_id") != obj.GlobalId:
                    raise ValueError("unverified opening relation")
                a, b, c, d = op["rect_m"]
                w, h = c-a, d-b
                row.update(opening_width_m=round(w, 7), opening_height_m=round(h, 7))
                declared = (obj.OverallWidth, obj.OverallHeight)
                if None in declared or min(w, h) <= 0:
                    raise ValueError("missing overall dimensions")
                dims = np.array(declared) * scale
                if not np.isfinite(dims).all() or min(dims) <= 0 or max(abs(dims - [w, h])) >= .001:
                    raise ValueError("overall size differs from opening bounds")
            except (ValueError, RuntimeError, AttributeError) as exc:
                row.update(status="unresolved", reason=str(exc))
                continue
            recipe = dict(kind=kind, width_m=round(float(dims[0]), 7), height_m=round(float(dims[1]), 7))
            row.update(recipe=recipe, missing=["frame profile", "division", "seating"],
                       **recognition.rank(recipe, inventory, tolerance_mm=output["tolerance_mm"]))
    if not rows:
        raise ValueError("no IFC window or door fillings")
    output.update(unit_m=scale, observations=rows, status="survey_only",
                  counts=dict(Counter(r["status"] for r in rows)))


def survey(source, library, measurements=None, *, side=None, blender=None, tolerance_mm=recognition.SEARCH_MM):
    tolerance_mm = recognition.tolerance(tolerance_mm)
    inputs = [source, library] + ([measurements] if measurements is not None else [])
    pins = _hashes(inputs)
    old = _read(library)
    output = dict(schema="agr-component-survey/1", source_sha256=pins[source],
                  library_sha256=pins[library], delivery_passed=False)
    suffix = source.suffix.lower()
    if suffix in (".ifc", ".rvt"):
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            staged = tmp / ("source" + suffix)
            shutil.copyfile(source, staged)
            if _sha(staged) != pins[source]:
                raise ValueError("source changed during copy")
            output["tolerance_mm"] = tolerance_mm
            _bim(_convert(staged, tmp, output), old, output)
    elif suffix in (".blend", ".fbx"):
        if measurements is None:
            raise ValueError("native survey needs body measurements")
        standard = ROOT / "library/windows/standard.json"
        pins[standard] = _sha(standard)
        result = native(source, _read(measurements), _read(standard), old, side, blender, tolerance_mm)
        status = "survey_only" if result["missing_materials"] or result["deviations"] else "proposal_only"
        output.update(**result, status=status, measurements_sha256=pins[measurements],
                      standard_sha256=pins[standard], counts=dict(Counter(
                          match["status"] for match in result["matches"].values())))
    else:
        raise ValueError("expected a BLEND, FBX, RVT or IFC source")
    _unchanged(pins)
    return output


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--library", type=Path, required=True)
    p.add_argument("--measurements", type=Path)
    p.add_argument("--side", type=int)
    p.add_argument("--blender")
    p.add_argument("--tolerance-mm", type=float, default=recognition.SEARCH_MM,
                   help="Advisory match and surface deviation limit in mm. Never permits replacement.")
    args = p.parse_args(argv)
    try:
        result = survey(**vars(args))
    except (OSError, ValueError, RuntimeError, ImportError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps(dict(status="refused", reason=str(exc)), ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
