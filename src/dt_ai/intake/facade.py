"""Pattern: new-case. Read-only facade source adapter and diagnostic mesh publication."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from dt_ai.core.incremental import BuildRun, add_options
from dt_ai.core.publication import rename_new
from dt_ai.parts.gate1 import require_bound_write

ROOT = Path(__file__).resolve().parents[3]


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _read(path):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError(f"duplicate JSON key in {path.name}")
        return dict(pairs)

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def _convert(path, temp, report):
    """External programs only see the private copy. Tool locations come from the environment."""
    kind = path.suffix.lower()
    if kind == ".dwg":
        root = Path(os.environ["DT_CADCRAFT"]).resolve(strict=True)
        apps = temp / "apps"
        apps.mkdir()
        (apps / "cadcraft").symlink_to(root / "app", target_is_directory=True)
        module = root / "tests/tools/cli/headless/cad.mjs"
        target = temp / "drawing.dxf"
        cmd = ["node", ROOT / "tools/source/cadcraft_convert.mjs", module, path, target, "dxf2018"]
        run = subprocess.run(
            cmd, env=dict(os.environ, CADCRAFT_APPS=str(apps)), capture_output=True, check=True, timeout=120
        )
        report["converter"] = dict(
            tool="CadCraft", module_sha256=_digest(module), notes=run.stdout.decode(errors="replace")[:4000]
        )
    elif kind == ".rvt":
        exe = Path(os.environ["AGR_RVT_IFC"]).resolve(strict=True)
        target, diagnostics = temp / "model.ifc", temp / "diagnostics.json"
        subprocess.run(
            [exe, path, "-o", target, "--diagnostics", diagnostics],
            capture_output=True,
            check=True,
            timeout=300,
        )
        data = _read(diagnostics)
        if data["schema_version"] != 1 or not data["exported"]["building_elements_with_geometry"]:
            raise ValueError("unsupported RVT diagnostics or no geometry")
        report["converter"] = dict(
            tool="rvt-ifc",
            binary_sha256=_digest(exe),
            revit_version=data["input"]["revit_version"],
            support=data["input"]["release_support"]["status"],
            warnings=data["warnings"],
            unsupported=data["unsupported_features"],
            skipped=data["skipped"],
            exported=data["exported"],
        )
    else:
        return path
    report["derivative_sha256"] = _digest(target)
    return target


def _panels(path, request, report, recognize):
    if path.suffix.lower() == ".dxf":
        import ezdxf
        from tools.methods.body.facade_openings_from_dxf import panels_from_layers, propose_layers

        try:
            doc = ezdxf.readfile(path)
        except ezdxf.DXFError as exc:
            raise ValueError(f"invalid DXF: {exc}") from exc
        counts = Counter(e.dxf.layer for e in doc.modelspace())
        report["inventory"] = dict(layers=dict(counts), insunits=doc.units)
        if recognize:
            return propose_layers(doc, report)
        return panels_from_layers(doc, request) if request else []
    from dt_ai.intake.facade_ifc import read_panels

    return read_panels(path, request, report, recognize)


def run(source, target, request=None, *, measure=False, recognize=False, cache_dir=None, profile_run=False):
    from dt_ai.geometry.facade import build, grid

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if target.exists() or target.is_symlink():
        raise ValueError("choose a fresh output directory")
    kind = source.suffix.lower()
    if kind not in {".dwg", ".dxf", ".rvt", ".ifc"}:
        raise ValueError("expected DWG, DXF, RVT or IFC")
    if recognize and (request or measure):
        raise ValueError("recognition is a separate read-only step")
    if measure and not request:
        raise ValueError("--measure needs a request")
    generate = request is not None and not measure
    if cache_dir is not None and not generate:
        raise ValueError("--cache-dir requires a generation request")
    run_info = BuildRun("facade", target, cache_dir, profile_run)
    if generate:
        require_bound_write(source, request, outputs=run_info.outputs)
    source_hash = _digest(source)
    report = dict(
        source=source.name,
        source_sha256=source_hash,
        delivery_passed=False,
        status="review" if generate else "measured" if measure else "inventory",
    )
    cfg = None
    snapshot = None
    if request:
        report["request_sha256"] = _digest(request)
        cfg = _read(request)
        if isinstance(cfg, dict) and "schema" in cfg:
            if (
                cfg.get("schema") != "agr-building/1"
                or set(cfg) != {"schema", "parameters", "measurements", "units", "storeys", "spaces"}
                or cfg["units"] != "m"
                or not isinstance(cfg["measurements"], list)
            ):
                raise ValueError("invalid building model")
            snapshot = cfg
            cfg = cfg["parameters"]
        required = {"panels", "sha256"}
        if generate:
            required.update(("materials", "windows"))
        optional = {"drop_layers"} if kind in (".dwg", ".dxf") else set()
        optional.update(("mesh_origin_m", "panel_windows", "variant", "projections", "compact"))
        if measure:
            optional.update(("materials", "windows"))
        if not isinstance(cfg, dict) or set(cfg) - optional != required or cfg["sha256"] != source_hash:
            raise ValueError("invalid request or source hash mismatch")
        if (
            not isinstance(cfg["panels"], dict)
            or not cfg["panels"]
            or not all(k.strip() for k in cfg["panels"])
        ):
            raise ValueError("name at least one panel")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder)
        copy = temp / ("source" + kind)
        shutil.copyfile(source, copy)
        with run_info.stage("convert"):
            path = _convert(copy, temp, report)
        with run_info.stage("measure"):
            panels = _panels(path, cfg, report, recognize)
        result = temp / "result"
        result.mkdir()
        outputs = {"report": report}
        if recognize:
            report.update(status="proposed", selected_count=len(panels))
            outputs["selection"] = dict(sha256=source_hash, panels=panels)
        if cfg:
            if snapshot is not None:
                # JSON object order is arbitrary. Restore the measured order for stable mesh names.
                order = snapshot["measurements"]
                if not all(isinstance(m, dict) and isinstance(m.get("id"), str) for m in order):
                    raise ValueError("invalid panel measurement")
                rank = {m["id"]: i for i, m in enumerate(order)}
                panels.sort(key=lambda p: rank.get(p["id"], len(order)))
            building = dict(
                schema="agr-building/1",
                parameters=cfg,
                units="m",
                measurements=panels,
                storeys=report["inventory"].get("storeys", []),
                spaces=report["inventory"].get("spaces", []),
            )
            if snapshot is not None and snapshot != building:
                raise ValueError("building measurements changed, repeat measurement")
            if not panels or len(panels) != len(cfg["panels"]):
                raise ValueError("incomplete panel selection")
            if measure:
                for panel in panels:
                    grid(panel)
            outputs["panels"] = panels
            outputs["building"] = building
            report["parameters"] = cfg
        if generate:
            standard = ROOT / "library/windows/standard.json"
            report["standard_sha256"] = _digest(standard)
            mesh, checks = build(panels, cfg, _read(standard), run=run_info)
            outputs["mesh"] = mesh
            report.update(checks=checks, window_status="draft", window_variant=cfg.get("variant", "vpm"))
            if _digest(standard) != report["standard_sha256"]:
                raise ValueError("window standard changed during generation")
        for name, payload in outputs.items():
            (result / f"{name}.json").write_text(
                json.dumps(payload, allow_nan=False, indent=2), encoding="utf-8"
            )
        if (
            _digest(source) != source_hash
            or _digest(copy) != source_hash
            or request
            and _digest(request) != report["request_sha256"]
        ):
            raise ValueError("inputs changed during measurement")
        if generate:
            require_bound_write(source, request, outputs=run_info.outputs)
        run_info.finish(result)
        rename_new(result, target)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--request", type=Path, help="build selected panels instead of inventory only")
    parser.add_argument("--measure", action="store_true", help="write the schedule without a mesh")
    parser.add_argument("--recognize", action="store_true", help="propose facade selections for review")
    add_options(parser)
    args = parser.parse_args(argv)
    try:
        report = run(**vars(args))
    except (
        OSError,
        ImportError,
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        OverflowError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"facade: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": report["status"], "source_sha256": report["source_sha256"]}))
    return 0
