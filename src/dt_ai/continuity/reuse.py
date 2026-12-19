"""Verified preview intermediates on a trusted local disk. Never cache QA decisions."""
from __future__ import annotations

import base64
from collections import Counter
import json
from pathlib import Path
import re

from dt_ai.core import blender_runner, build
from dt_ai.core.incremental import BuildRun
from dt_ai.core.io import digest, file_sha256, read_json


class PreviewRun(BuildRun):
    """Defer shared writes until the coordinator accepts the corresponding result."""

    def __init__(self, job, directory, version):
        root = Path(directory).absolute()
        if root != root.resolve() or (root.exists() and not root.is_dir()):
            raise ValueError("expected a physical local toolbox directory")
        super().__init__("preview", job, root)
        self.versions.extend(["verified-preview/1", version])
        self.pending = {}

    def _store(self, key, content):
        self.pending[key] = content

    def publish(self):
        for key, content in self.pending.items():
            super()._store(key, content)
        self.pending.clear()

    def checkpoint(self):
        # Preserve unpublished panel results in the private revision journal for handoff.
        return {key: base64.b64encode(data).decode("ascii") for key, data in self.pending.items()}

    def restore(self, pending):
        for key, data in pending.items():
            if not re.fullmatch("[a-f0-9]{64}", key):
                raise ValueError("invalid pending panel key")
            self.pending[key] = base64.b64decode(data, validate=True)

    def metrics(self):
        panels = Counter(r["state"] for r in self.stages if r["stage"] == "panel")
        exports = {r["item"]: r["state"] for r in self.stages if r["stage"] == "fbx"}
        return dict(panels=dict(panels), fbx=exports)


def blender_stamp(executable):
    path = Path(blender_runner.blender_executable(executable)).resolve(strict=True)
    stat = path.stat()
    return path, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def blender_id(executable):
    """Hash once per invocation. Refuse replacement or in-place edits during the run."""
    stamp = blender_stamp(executable)
    path = stamp[0]
    identity = digest(json.dumps([str(path), file_sha256(path)]).encode())
    if stamp != blender_stamp(executable):
        raise ValueError("Blender changed during fingerprinting")
    return identity, stamp


def export(run, identity, request, assets, produce):
    """Key exactly what the bridge reads. NPM embeds its atlas, VPM binds maps externally."""
    profile = request["profile"]
    surfaces = [(s["vertices"], s[profile+"_uv"]) for s in request["layout"]["surfaces"]]
    atlas = digest(next(data for name, data in assets.items() if name.startswith("npm/")
                        and name.endswith(".png"))) if profile == "npm" else None
    inputs = [identity, profile, request["address"], surfaces, atlas]

    def encode():
        metadata = produce()
        return json.dumps(metadata, allow_nan=False).encode() + b"\n" + Path(request["fbx"]).read_bytes()

    raw = run.cached("fbx", profile, inputs, (__file__, build.__file__, blender_runner.__file__),
                     encode, binary=True)
    header, content = raw.split(b"\n", 1)
    metadata = read_json(header)
    if (metadata["fbx_sha256"] != digest(content) or metadata["profile"] != profile
            or metadata["operation"] != "export"):
        raise ValueError("inconsistent FBX export metadata")
    return metadata, content
