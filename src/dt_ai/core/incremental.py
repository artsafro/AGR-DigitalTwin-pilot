"""Pattern: new-case. Opt-in, disposable local build intermediates and stage costs.

Only deterministic computations belong here. Callers still admit the job, validate
inputs and publish new outputs. A cache directory must be local and trusted.
"""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
import hashlib
import importlib.util
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time

from dt_ai.core.io import digest, read_json
from dt_ai.core.run_record import atomic_json


class AttemptsLocked(RuntimeError):
    """A job touched by this build is blocked by the pipeline attempts limit (#128)."""


def attempt_errors(root, *paths):
    """Check each job once, including symlink destinations and manifest dependencies."""
    jobs = Path(os.path.abspath(root / "jobs"))
    names = set()
    for path in paths:
        if path is None:
            continue
        for candidate in (Path(os.path.abspath(path)), Path(path).resolve()):
            if candidate != jobs and candidate.is_relative_to(jobs):
                names.add(candidate.relative_to(jobs).parts[0])
    gate_path = root / "tools" / "git-hooks" / "pipeline_gate.py"
    if not names or not gate_path.is_file():
        return []
    spec = importlib.util.spec_from_file_location("pipeline_gate", gate_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return [error for name in sorted(names) for error in module.run_errors(root, name)]


def require_unlocked(root, *paths):
    errors = attempt_errors(root, *paths)
    if errors:
        raise AttemptsLocked("\n".join(f"ERROR: pipeline_gate: {e}" for e in errors))


def check_bundle_output(root, output, *, building):
    """Check existing writer destinations, including links inside a reused output."""
    require_unlocked(root, output)
    files = ["report.json", "report.html", "dcc-roundtrip.json"]
    if building:
        files.extend(["development_bundle.zip", "build-manifest.json", "changes.json",
                      "layout.json", "build-profile.json"])

    def check(path):
        if path.is_symlink() or path.is_junction():
            require_unlocked(root, path)
            raise ValueError(f"linked output: {path}")
        if path.is_file() and path.stat().st_nlink > 1:
            raise ValueError(f"linked output: {path}")

    for name in files:
        check(output / name)
    if building:
        # The Blender bridge, texture writer and logs use these fixed directories.
        # Check the parent before listing any files and never follow linked children.
        for name in ("logs", "logs/npm", "logs/vpm", "npm", "vpm"):
            folder = output / name
            check(folder)
            if name != "logs" and folder.is_dir():
                for member in folder.iterdir():
                    check(member)


def add_options(parser):
    parser.add_argument(
        "--profile-run",
        action="store_true",
        help="write build-profile.json beside results",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        help="reuse checked intermediates in a separate local directory (includes profile)",
    )


def _peak_bytes():
    """Process high-water mark, not an allocation delta or the sum of child processes."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            # PROCESS_MEMORY_COUNTERS starts with two DWORDs, then eight SIZE_T fields.
            class Counters(ctypes.Structure):
                _fields_ = [
                    ("size", wintypes.DWORD),
                    ("faults", wintypes.DWORD),
                    ("peak", ctypes.c_size_t),
                    ("rest", ctypes.c_size_t * 7),
                ]

            data = Counters()
            if ctypes.windll.psapi.GetProcessMemoryInfo(
                wintypes.HANDLE(-1), ctypes.byref(data), ctypes.sizeof(data)
            ):
                return data.peak
        else:
            import resource

            return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
                1 if sys.platform == "darwin" else 1024
            )
    except (ImportError, OSError, AttributeError):
        pass
    return None


def _stamp():
    return time.perf_counter_ns(), time.process_time_ns(), _peak_bytes()


def _elapsed(start):
    wall, cpu, peak = _stamp()
    return dict(
        wall_ms=(wall - start[0]) / 1e6,
        cpu_ms=(cpu - start[1]) / 1e6,
        process_peak_rss_bytes=peak,
        peak_growth_bytes=peak - start[2]
        if peak is not None and start[2] is not None
        else None,
    )


def _encode(value):
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


class BuildRun:
    """A run owns measurements, never an approval or a cached delivery verdict."""

    def __init__(self, command, target, cache_dir=None, profile_run=False):
        self.command = command
        self.active = profile_run or cache_dir is not None
        self.start = _stamp() if self.active else None
        self.stages = []
        self.outputs = (target,)
        self.cache = None
        self.code = {}
        self.versions = (
            [sys.version, platform.system(), platform.machine(), os.getenv("AGR_JOB")]
            if cache_dir is not None
            else []
        )
        if cache_dir is not None:
            for name in ("numpy", "Pillow", "shapely"):
                try:
                    self.versions.append(metadata.version(name))
                except metadata.PackageNotFoundError:
                    self.versions.append(None)
            cache_dir = Path(cache_dir)
            directory, output = cache_dir.resolve(), target.resolve()
            if directory.is_relative_to(output) or output.is_relative_to(directory):
                raise ValueError("cache and output directories must be separate")
            self.cache = directory / "agr-cache-v1"
            if cache_dir.is_symlink() or self.cache.is_symlink():
                raise ValueError("cache must be a local directory without links")
            self.outputs = (target, cache_dir)

    def check_inputs(self, paths):
        """dt build can reuse an output directory. Only replace its own previous profile."""
        if not self.active:
            return
        profile = self.outputs[0] / "build-profile.json"
        inputs = {p.resolve() for p in paths}
        if self.cache and any(p.is_relative_to(self.cache) for p in inputs):
            raise ValueError("cache contains build inputs")
        if profile.is_symlink() or profile.resolve() in inputs:
            raise ValueError("build-profile.json conflicts with a link or input")
        if profile.exists():
            try:
                old = read_json(profile.read_bytes())
            except ValueError:
                old = None
            if not (
                isinstance(old, dict)
                and old.get("schema") == "agr-build-profile/1"
                and old.get("command") == self.command
                and profile.stat().st_nlink == 1
            ):
                raise ValueError("refusing to replace unrelated build-profile.json")

    @contextmanager
    def stage(self, name, item=None):
        row = {"stage": name, "state": "run"}
        if not self.active:
            yield row
            return
        if item is not None:
            row["item"] = item
        self.stages.append(row)
        start = _stamp()
        try:
            yield row
        finally:
            row.update(_elapsed(start))

    def _key(self, stage, inputs, owners):
        for path in (__file__, *owners):
            if path not in self.code:
                self.code[path] = digest(Path(path).read_bytes())
        code = [self.code[p] for p in (__file__, *owners)]
        return digest(_encode([stage, self.versions, code, inputs]))

    def cached(self, stage, item, inputs, owners, produce, *, binary=False):
        """Bind the entry checksum to both the computation key and the payload."""
        with self.stage(stage, item) as row:
            if self.cache is None:
                return produce()
            key = self._key(stage, inputs, owners)
            row["key"] = key
            path = self._entry(key)

            def checksum(data):
                h = hashlib.sha256(key.encode())
                h.update(data)
                return h.digest()

            try:
                raw = path.read_bytes()
            except FileNotFoundError:
                row["state"] = "miss"
            else:
                payload = raw[32:]
                if checksum(payload) == raw[:32]:
                    row.update(state="hit", bytes=len(payload))
                    return payload if binary else read_json(payload)
                row["state"] = "invalid"
            result = produce()
            payload = result if binary else _encode(result)
            row["bytes"] = len(payload)
            self._store(key, checksum(payload) + payload)
            return result

    def _entry(self, key):
        if self.cache.resolve() != self.cache:
            raise ValueError("cache path changed")
        path = self.cache / (key + ".entry")
        if path.is_symlink() or (
            path.exists() and (not path.is_file() or path.stat().st_nlink != 1)
        ):
            raise ValueError("expected a regular, unlinked cache entry")
        return path

    def _store(self, key, content):
        # Readers only see complete entries, even with concurrent writers.
        path = self._entry(key)
        self.cache.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.cache)
        try:
            with os.fdopen(fd, "wb") as tmp:
                tmp.write(content)
            os.replace(temp, path)
        finally:
            Path(temp).unlink(missing_ok=True)

    def report(self):
        return dict(
            schema="agr-build-profile/1",
            command=self.command,
            delivery_passed=False,
            **_elapsed(self.start),
            counts=dict(Counter(r["state"] for r in self.stages)),
            stages=self.stages,
        )

    def finish(self, folder):
        if self.active:
            atomic_json(folder / "build-profile.json", self.report())
