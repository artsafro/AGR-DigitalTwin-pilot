"""Pattern: new-case. Opt-in, disposable local build intermediates and stage costs.

Only deterministic computations belong here. Callers still admit the job, validate
inputs and publish new outputs. A cache directory must be local and trusted.
"""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
import hashlib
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
    return time.perf_counter_ns(), time.process_time_ns()


def _elapsed(start):
    wall, cpu = _stamp()
    return dict(
        wall_ms=(wall - start[0]) / 1e6,
        cpu_ms=(cpu - start[1]) / 1e6,
        process_peak_rss_bytes=_peak_bytes(),
    )


def _encode(value):
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


class BuildRun:
    """A run owns measurements, never an approval or a cached delivery verdict."""

    def __init__(self, command, target, cache_dir=None, profile_run=False):
        self.start = _stamp()
        self.command = command
        self.active = profile_run or cache_dir is not None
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
            self.cache.mkdir(parents=True, exist_ok=True)
            if self.cache.resolve() != self.cache:
                raise ValueError("cache path changed")
            path = self.cache / (key + ".entry")
            if path.is_symlink() or (
                path.exists() and (not path.is_file() or path.stat().st_nlink != 1)
            ):
                raise ValueError("expected a regular, unlinked cache entry")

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
            # Same-key writers produce identical content. Readers only see complete entries.
            fd, temp = tempfile.mkstemp(dir=self.cache)
            try:
                with os.fdopen(fd, "wb") as tmp:
                    tmp.write(checksum(payload))
                    tmp.write(payload)
                os.replace(temp, path)
            finally:
                Path(temp).unlink(missing_ok=True)
            return result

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
