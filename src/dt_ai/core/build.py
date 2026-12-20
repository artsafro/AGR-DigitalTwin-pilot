from functools import partial
import math
from pathlib import Path

from PIL import Image

from dt_ai import __version__
from dt_ai.core.blender_runner import run_blender as headless_blender
from dt_ai.core.io import digest, json_bytes, read_json, write_json
from dt_ai.core.incremental import BuildRun, check_bundle_output, require_unlocked
from dt_ai.core.models import BuildJob
from dt_ai.core.profiles import load_profiles
from dt_ai.geometry.uv import tile_quad
from dt_ai.materials import textures
from dt_ai.materials.textures import channel_image, channel_inputs, padded_content, png
from dt_ai.publish.bundle import package


def run_blender(executable: str, root: Path, request: dict, work: Path):
    work.mkdir(parents=True, exist_ok=True)
    request_path = work / "request.json"
    write_json(request_path, request)
    return headless_blender(root / "adapters/blender/bridge.py", [str(request_path.resolve())],
                            executable=executable, output_json=Path(request["result"]),
                            log_path=work / "blender.log", timeout=180)


def _texture(kind, size, padding, ingredients):
    return png(padded_content(channel_image(kind, size, ingredients), padding))


def _atlas(size, cols, cell, pad, recipes):
    atlas = Image.new("RGB", (size, size))
    for index, recipe in enumerate(recipes):
        patch = padded_content(channel_image("Diffuse", cell, recipe), pad)
        atlas.paste(patch, ((index % cols) * cell, (index // cols) * cell))
    return png(atlas)


def prepare_materials(job: BuildJob, profiles, *, run=None):
    """Produce synthetic maps and their tile allocation without touching surface geometry."""
    if not job.project.synthetic:
        raise ValueError("This vertical slice builds synthetic fixtures only; real-project publication is not implemented")
    if any(m.status != "approved" for m in job.registry.materials):
        raise ValueError("All materials must be approved before build")
    source_hash = profiles["NPM_STANDARD.yaml"]["source"]["sha256"]
    if source_hash != job.project.standards_sha256:
        raise ValueError("Job source PDF hash mismatch")
    for key in ("NPM", "VPM"):
        if job.project.profile_versions[key] != profiles[f"{key}_STANDARD.yaml"]["version"]:
            raise ValueError("Job profile version mismatch")
    npm = profiles["NPM_STANDARD.yaml"]
    vpm = profiles["VPM_STANDARD.yaml"]
    materials = sorted(job.registry.materials, key=lambda m: m.id)
    atlas_size = 512  # Engineering fixture choice, not a customer rule.
    cols = math.ceil(math.sqrt(len(materials)))
    cell = atlas_size // cols
    pad = npm["textures"]["island_padding_px_min"]
    if cell <= pad * 2:
        raise ValueError("Too many materials for the fixture atlas")
    recipes = []
    owners = (__file__, textures.__file__)

    def generate(path, inputs, producer):
        if run is None:
            return producer()
        return run.cached("material", path, inputs, owners, producer, binary=True)

    layout = {"schema_version": "1.0.0", "synthetic": True, "materials": {}, "surfaces": []}
    assets = {}
    address = job.project.address_token
    npm_path = f"npm/T_{address}_001_Main_d_1.png"
    size = min(vpm["textures"]["allowed_square_sizes_px"])
    padding = vpm["textures"]["padding_px_min"][size]
    for index, material in enumerate(materials):
        x, y = (index % cols) * cell, (index // cols) * cell
        channels = channel_inputs(material)
        recipes.append(channels["Diffuse"])
        rect = [x + pad, y + pad, x + cell - pad, y + cell - pad]
        tile = 1001 + index
        paths = {}
        for kind, ingredients in channels.items():
            path = f"vpm/T_{address}_{kind}_1.{tile}.png"
            inputs = (kind, size, padding, ingredients)
            assets[path] = generate(path, inputs, partial(_texture, *inputs))
            paths[kind] = path
        layout["materials"][material.id] = {"npm_rect_px": rect, "npm_texture": npm_path,
            "atlas_size": atlas_size, "npm_padding": pad, "tile": tile,
            "slot": 1, "vpm_size": size, "vpm_padding": padding, "textures": paths}
    atlas_inputs = (atlas_size, cols, cell, pad, recipes)
    assets[npm_path] = generate(npm_path, atlas_inputs, partial(_atlas, *atlas_inputs))
    return assets, layout


def assign_uv(job, layout):
    """Apply the fixture atlas and tile allocation to a validated surface set."""
    if layout["surfaces"]:
        raise ValueError("expected an unassigned layout")
    for surface in job.master.surfaces:
        m = layout["materials"][surface.material_id]
        x0, y0, x1, y1 = m["npm_rect_px"]
        atlas_size, size, padding = m["atlas_size"], m["vpm_size"], m["vpm_padding"]
        npm_uv = [[x0 / atlas_size, 1 - y1 / atlas_size], [x1 / atlas_size, 1 - y1 / atlas_size],
                  [x1 / atlas_size, 1 - y0 / atlas_size], [x0 / atlas_size, 1 - y0 / atlas_size]]
        layout["surfaces"].append({"id": surface.id, "material_id": surface.material_id,
            "vertices": surface.vertices, "npm_uv": npm_uv,
            "vpm_uv": tile_quad(m["tile"], size, padding), "tile": m["tile"], "slot": 1})
    return layout


def prepare_assets(job: BuildJob, profiles, *, run=None):
    assets, layout = prepare_materials(job, profiles, run=run)
    return assets, assign_uv(job, layout)


def build(root: Path, job_path: Path, output: Path, blender: str | None = None, *,
          cache_dir=None, profile_run=False):
    run = BuildRun("dt build", output, cache_dir, profile_run)
    archive = build_bundle(root, job_path, output, blender, run=run)
    run.finish(output)
    return archive


def build_bundle(root, job_path, output, blender, *, run):
    job = BuildJob.model_validate(read_json(job_path.read_bytes()))
    # Input hashes are relative to the job file, and must be supplied, not invented.
    from dt_ai.core.io import inside
    sources = {name: inside(job_path.parent, name) for name in job.project.inputs}
    inputs = [job_path, *sources.values()]
    declared = [job_path.parent / name for name in sources]
    require_unlocked(root, *declared, *inputs, *run.outputs)
    for name, expected in job.project.inputs.items():
        source = sources[name]
        if not source.is_file() or digest(source.read_bytes()) != expected:
            raise ValueError(f"Input hash mismatch: {name}")
    run.check_inputs(inputs)
    profiles = load_profiles(root)
    require_unlocked(root, *declared, *inputs, *run.outputs)
    assets, layout = prepare_assets(job, profiles, run=run)
    require_unlocked(root, *declared, *inputs, *run.outputs)
    return _write_bundle(root, job, output, blender, run, assets, layout)


def _write_bundle(root, job, output, blender, run, assets, layout, *, reuse_export=None, bridge=None):
    """One writer for both the original development command and the preview coordinator."""
    check_bundle_output(root, output, building=True)
    output.mkdir(parents=True, exist_ok=True)
    for name, data in assets.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
    dcc = {}
    if blender:
        for profile in ("npm", "vpm"):
            folder = output / profile
            fbx = folder / f"SM_{job.project.address_token}_{profile}.fbx"
            request = {"operation": "export", "profile": profile, "layout": layout,
                       "address": job.project.address_token, "fbx": str(fbx.resolve()),
                       "blend": str((folder / f"synthetic_{profile}.blend").resolve()),
                       "atlas": str((output / next(p for p in assets if p.startswith("npm/"))).resolve()),
                       "result": str((folder / "export-result.json").resolve())}
            with run.stage("blender-export", profile):
                produce = partial(bridge or run_blender, blender, root, request, output / "logs" / profile)
                if reuse_export is None:
                    dcc[profile], content = produce(), fbx.read_bytes()
                else:
                    dcc[profile], content = reuse_export(request, assets, produce)
            assets[fbx.relative_to(output).as_posix()] = content
    assets["job.json"] = json_bytes(job.model_dump())
    assets["layout.json"] = json_bytes(layout)
    hashes = {p: digest(data) for p, data in sorted(assets.items())}
    previous_path = output / "build-manifest.json"
    previous = read_json(previous_path.read_bytes()).get("files", {}) if previous_path.exists() else {}
    changes = {"changed": sorted(p for p in hashes if hashes[p] != previous.get(p)),
               "unchanged": sorted(p for p in hashes if hashes[p] == previous.get(p)),
               "removed": sorted(set(previous) - set(hashes))}
    manifest = {"schema_version": "1.0.0", "kind": "synthetic_development_bundle", "synthetic": True,
                "generator_version": __version__, "source_sha256": job.project.standards_sha256,
                "files": hashes, "dcc": dcc, "delivery_ready": False}
    assets["bundle-manifest.json"] = json_bytes(manifest)
    with run.stage("package"):
        package(assets, output / "development_bundle.zip")
    write_json(previous_path, manifest)
    write_json(output / "changes.json", changes)
    write_json(output / "layout.json", layout)
    return output / "development_bundle.zip"
