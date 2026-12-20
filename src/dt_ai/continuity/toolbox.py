"""Reuse verified synthetic material recipes. Standalone replay emits PNG previews only."""
from __future__ import annotations

import argparse
import base64
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from dt_ai.continuity.reuse import PreviewRun
from dt_ai.core import build
from dt_ai.core.io import digest, json_bytes, read_json
from dt_ai.core.publication import rename_new

TOOL = ".agr-tool.json"
SAMPLE = ".agr-trial.json"
SHAPE = ".agr-shape.json"
BUILD = ".agr-build.json"
HASH = re.compile("[0-9a-f]{64}")
TARGET = re.compile(r"(?:npm/T_\{address\}_001_Main_d_1|vpm/T_\{address\}_(?:Diffuse|ERM|Normal)_1\.\d+)\.png")
DAMAGED = (OSError, ValueError, TypeError, KeyError, RecursionError)


def _read(path, suffix):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected regular toolbox file")
    raw = path.read_bytes()
    if path.name != digest(raw) + suffix:
        raise ValueError("toolbox checksum mismatch")
    doc = read_json(raw)
    if not isinstance(doc, dict) or doc["schema"] != 1 or not HASH.fullmatch(doc["version"]):
        raise ValueError("unexpected tool version")
    return doc


def _steps(doc):
    outputs = {}
    for step in doc["steps"]:
        target, key = step["target"], step["key"]
        data = base64.b64decode(step["png"], validate=True)
        if (not TARGET.fullmatch(target) or target in outputs or not HASH.fullmatch(key)
                or digest(data) != step["sha256"] or not data.startswith(b"\x89PNG\r\n\x1a\n")):
            raise ValueError("invalid material step")
        outputs[target] = key, data
    if not outputs:
        raise ValueError("empty material recipe")
    return outputs


def replay(recipe, address, output):
    """Bind a new project token to the sealed maps, without a Blender scene or a journal."""
    if not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,119}", address):
        raise ValueError("invalid address token")
    outputs = _steps(_read(recipe, TOOL))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)/"maps"
        for target, (_, data) in outputs.items():
            dest = stage/target.replace("{address}", address)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        rename_new(stage, output)
    return len(outputs)


class Toolbox:
    """One Studio invocation. The local library is trusted, checksums detect accidental damage."""

    def __init__(self, path, version, job, output):
        self.root = Path(path).absolute()
        if (self.root.resolve() != self.root or (self.root.exists() and not self.root.is_dir())
                or any(self.root.is_relative_to(p) or p.is_relative_to(self.root) for p in (job, output))):
            raise ValueError("use a separate physical toolbox directory")
        self.run = PreviewRun(job, self.root, version)
        self.version = version
        self.sample = self.selection = None
        self.policy = None
        self.strategy = None
        self.bypass = False
        self.hits = self.misses = self.damaged = 0
        self.used = set()
        self.index = {}
        for path in sorted(self.root.glob("*"+TOOL)):
            try:
                doc = _read(path, TOOL)
                if doc["version"] == version:
                    for key, data in _steps(doc).values():
                        self.index[key] = path.name, data
            except DAMAGED:
                self.damaged += 1

    def automatic(self, job, spec):
        """Admission hint only. Actual reuse still requires the full verified export key."""
        shape = spec if spec is not None else job.master.model_dump()
        self.shape = digest(json_bytes([job.project.address_token, shape,
                                        sorted(m.id for m in job.registry.materials)]))
        marker = dict(schema=1, version=self.version, shape=self.shape)
        file = self.root/(digest(json_bytes(marker))+SHAPE)
        known = False
        if file.exists():
            try:
                known = _read(file, SHAPE) == marker
            except DAMAGED:
                self.damaged += 1
        self.bypass = bool(self.index) and not known
        self.policy = dict(export="bypass" if self.bypass else "lookup" if known else "seed")

    def build_timings(self, workload):
        times = {"direct": [], "linked": []}
        directory = self.root/("build-"+workload)
        if directory.resolve() != directory:
            raise ValueError("unsafe strategy history")
        for path in directory.glob("*"+BUILD):
            try:
                doc = _read(path, BUILD)
                if doc["version"] != self.version:
                    continue
                mode, ns = doc["mode"], doc["elapsed_ns"]
                if doc["workload"] != workload or mode not in times or type(ns) is not int or ns <= 0:
                    raise ValueError("invalid build timing")
                times[mode].append(ns)
            except DAMAGED:
                self.damaged += 1
        return times

    def history(self, bucket):
        samples = []
        for path in sorted(self.root.glob("*"+SAMPLE)):
            try:
                doc = _read(path, SAMPLE)
                if doc["version"] == self.version and doc["bucket"] == bucket:
                    if type(doc["equal"]) is not bool or not all(
                            isinstance(doc[k], list) and len(doc[k]) == 3
                            and all(type(t) is int and t > 0 for t in doc[k]) for k in ("scalar", "batch")):
                        raise ValueError("invalid measurement")
                    samples.append(doc)
            except DAMAGED:
                self.damaged += 1
        return samples

    def cached(self, stage, path, inputs, owners, producer, *, binary):
        key = digest(json_bytes([self.version, inputs]))
        if key in self.index:
            name, data = self.index[key]
            self.used.add(name)
            self.hits += 1
            return data
        self.misses += 1
        return producer()

    def _save(self, suffix, *, directory=None, **fields):
        raw = json_bytes(dict(schema=1, version=self.version, **fields))
        directory = directory or self.root
        if directory.resolve() != directory:
            raise ValueError("unsafe toolbox destination")
        dest = directory/(digest(raw)+suffix)
        directory.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=directory) as tmp:
            pending = Path(tmp)/"entry"
            pending.write_bytes(raw)
            try:
                rename_new(pending, dest)
            except FileExistsError:
                _read(dest, suffix)
        return dest.name

    def learn(self, job, profiles, maps, export):
        if (not export["fbx"] or export["reused"]
                or export["checks"] != dict.fromkeys(("C001", "C002", "C003", "C004"), "pass")):
            return None
        steps = []

        class Record:
            # Revisit the exact dependency graph without calling a single producer.
            def cached(_, stage, path, inputs, owners, producer, *, binary):
                data = base64.b64decode(maps[path], validate=True)
                target = path.replace("T_"+job.project.address_token+"_", "T_{address}_", 1)
                steps.append(dict(key=digest(json_bytes([self.version, inputs])),
                                  target=target, png=maps[path], sha256=digest(data)))
                return data

        build.prepare_materials(job, profiles, run=Record())
        _steps({"steps": steps})
        tool = self._save(TOOL, steps=steps)
        if self.policy:
            self._save(SHAPE, shape=self.shape)
        if self.sample:
            self._save(SAMPLE, **self.sample)
        if self.strategy:
            choice = self.policy["strategy"]
            workload = choice["workload"]
            mode = choice["selected"]
            # A paused or concurrent build can fill the remaining slots after selection.
            guard = self.root / f".sample-{workload}-{mode}"
            try:
                guard.mkdir()
            except FileExistsError:
                return tool  # Timings are optional. Leave the competing writer alone.
            try:
                if len(self.build_timings(workload)[mode]) < 9:
                    self._save(BUILD, directory=self.root/("build-"+workload), workload=workload,
                               mode=mode, elapsed_ns=choice["elapsed_ns"])
            finally:
                guard.rmdir()
        return tool

    def report(self):
        return dict(**self.run.metrics(), policy=self.policy, reused_maps=self.hits, generated_maps=self.misses, tools=sorted(self.used),
                    damaged=self.damaged, geometry=self.selection)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("recipe", type=Path)
    p.add_argument("address")
    p.add_argument("output", type=Path)
    a = p.parse_args()
    try:
        print(f"{replay(a.recipe, a.address, a.output)} preview maps")
    except DAMAGED as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
