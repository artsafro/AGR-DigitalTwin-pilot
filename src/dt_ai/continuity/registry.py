"""Select existing AGR tools and bind the current job. Never execute catalogue strings."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from adapters.max.agr_tools import passport_core
from dt_ai.placement import engine, scene


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def local(root: Path, name: str) -> Path:
    path = root / name
    if (Path(name).is_absolute() or ".." in Path(name).parts or path.resolve() != path
            or not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError("expected an unaliased project file")
    return path


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate input field")
    return result


def project(root, *, content=False):
    passport = local(root, "passport.json").read_bytes()
    doc = passport_core.loads(passport)
    if doc["project_id"] != root.name:
        raise ValueError("passport belongs to another project")
    source = local(root, doc["source"]["path"])
    raw = source.read_bytes() if content else None
    if raw is not None:
        source_hash = digest(raw)
    else:
        with source.open("rb") as stream:
            source_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    pins = dict(project=root.name, passport=digest(passport), source=source_hash)
    return doc, source, raw, pins


def suggest(root, scenario, stage, bindings=None):
    """Only the active core MCP inventory can supply a command. Display arguments, never run them."""
    from dt_ai.cli import core_mcp

    _, source, _, pins = project(root)
    if bindings is not None and not isinstance(bindings, dict):
        raise ValueError("expected a command binding object")
    catalog = json.loads(core_mcp.CATALOG.read_bytes())
    tools = core_mcp.load_commands(core_mcp.CATALOG)
    steps = [s for row in catalog["scenarios"] if row["id"] == scenario and row["status"] == "contracted"
             for s in row["stages"] if s["id"] == stage and s["status"] == "available"]
    if len(steps) != 1:
        raise ValueError("unknown or unavailable scenario stage")
    values = {"{project}": root.name, "{workspace}": str(root), "{source}": str(source),
              "{source_sha256}": pins["source"]}

    def expand(value):
        if isinstance(value, list):
            return [expand(v) for v in value]
        if isinstance(value, dict):
            return {k: expand(v) for k, v in value.items()}
        if isinstance(value, str):
            if value.startswith("{workspace}/"):
                relative = value[len("{workspace}/"):]
                path = root / relative
                if not path.resolve().is_relative_to(root) or path != path.resolve():
                    raise ValueError("invalid project path")
                return str(path)
            if value.startswith("{"):
                return values[value]
        return value

    result = {}
    for name in steps[0]["commands"]:
        entry = catalog["commands"][name]
        tool = entry["mcp_name"]
        if entry.get("access") != "agent" or tool not in tools:
            continue
        command = tools[tool]
        args = expand((bindings or {}).get(name, {}))
        schema = command.tool.inputSchema
        if not isinstance(args, dict):
            raise ValueError("expected named argument bindings")
        if name == "scene-prepare" and source.suffix.lower() in (".blend", ".fbx"):
            args.setdefault("source", str(source))
        for key, value in (("job", root.name), ("scenario", scenario)):
            if key in schema["properties"] and args.setdefault(key, value) != value:
                raise ValueError(f"wrong {key}")
        for key in ("source", "openings", "contour_schedule", "manifest", "request", "body", "plan", "out", "scene", "receipt",
                    "model", "approval", "master", "split", "decision", "catalogue_root", "window_types"):
            if key in args:
                for item in args[key] if isinstance(args[key], list) else [args[key]]:
                    path = Path(item)
                    if name == "stage-bootstrap" and key == "source":
                        # This path is relative to AGR_INTAKE_ROOT, outside the job contract.
                        if path.is_absolute() or ".." in path.parts or path.parts[:1] != ("inputs",):
                            raise ValueError("expected a staged inputs/ path")
                        continue
                    if path != path.resolve() or not path.is_relative_to(root) or path == root:
                        raise ValueError("use a project-relative path template")
                    if key == "out" and path.exists():
                        raise ValueError("preview needs a new output path")
        missing = sorted(set(schema.get("required", [])) - args.keys())
        result[name] = dict(tool=tool, missing=missing, description=entry["description"])
        if not missing:
            result[name]["argv"] = ["agr", *core_mcp._arguments(command, args)]
    if set(bindings or {}) - result.keys():
        raise ValueError("binding outside agent stage")
    return dict(mode="suggest_only", inputs=pins, commands=result)


def load(root):
    doc, _, raw, pins = project(root, content=True)
    norm = doc["normalization"]
    if norm["units"] != "m" or norm["up_axis"] != "Z" or norm["scale"] != 1:
        raise ValueError("expected normalized Z-up metres")
    data = json.loads(raw, object_pairs_hook=_unique)
    json.dumps(data, allow_nan=False)
    if not isinstance(data, dict):
        raise ValueError("expected an object")
    if data["project_id"] != root.name or type(data["seed"]) is not int:
        raise ValueError("placement needs matching project and integer seed")
    if set(data) - {"project_id", "points", "ground", "library", "seed", "label_map", "facts"}:
        raise ValueError("unsupported placement parameters")
    if not data["points"] or not data["library"]:
        raise ValueError("expected points and library")
    ground = data["ground"]
    args = dict(points=data["points"], ground_vertices=ground["vertices"],
                ground_triangles=ground["triangles"], library=data["library"], seed=data["seed"],
                label_map=data.get("label_map"))
    plan = None
    if "facts" in data:
        facts = data["facts"]
        for obj in args["library"]:
            item = facts[obj["id"]]
            if any(item[k] != obj[k] for k in ("bbox_min", "bbox_max")):
                raise ValueError("library bounds differ from measured facts")
            if obj["kind"] == "maf":
                indices = [f["index"] for f in item["bottom_faces"]]
                if (len(indices) != len(set(indices)) or any(type(i) is not int or i < 0 for i in indices)
                        or [f["points"] for f in item["bottom_faces"]] != obj["bottom_faces"]):
                    raise ValueError("bottom face identity mismatch")
        plan = dict(facts=facts, offset=norm["origin_m"])
    return pins, args, plan


def place(args):
    scene.validate_points(args["points"])
    report = engine.place(**args)
    reasons = scene.stop_reasons(report)
    if reasons:
        raise scene.PlacementStopped(reasons)
    return report
