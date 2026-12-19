"""Opt-in Blender batch with independent writer and reader lifetimes."""
from __future__ import annotations

from contextlib import ExitStack
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
import time
from uuid import uuid4

from dt_ai.continuity import reuse
from dt_ai.core.blender_runner import bridge_process
from dt_ai.core.io import file_sha256, read_json


class BlenderSession:
    """Serialize calls, never reuse a failed process and never accept an unrelated response."""

    def __init__(self, root, executable, logs, timeout=180):
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("expected a positive finite timeout")
        self.script = Path(root).resolve()/"adapters/blender/bridge.py"
        self.executable = executable
        self.logs = Path(logs).resolve()
        self.timeout = timeout
        self.calls = []
        self.starts = 0
        self._processes = {}
        self._lock = Lock()
        self._stack = None

    def __enter__(self):
        if self._stack is not None:
            raise RuntimeError("session already open")
        self._identity = (reuse.blender_stamp(self.executable), file_sha256(self.script))
        self._stack = ExitStack()
        return self

    def __exit__(self, *exc):
        with self._lock:
            self._reset()
            self._stack = None

    def _reset(self):
        self._stack.close()
        self._processes.clear()

    def call(self, executable, root, request, work):
        with self._lock:
            if self._stack is None:
                raise RuntimeError("Blender session is closed")
            try:
                return self._call(executable, root, request, Path(work))
            except BaseException:
                self._reset()
                raise

    def _call(self, executable, root, request, work):
        start = time.monotonic()
        role = request["operation"]
        if role not in ("export", "audit") or self.script != Path(root).resolve()/"adapters/blender/bridge.py":
            raise ValueError("unexpected bridge or role")
        if (reuse.blender_stamp(executable), file_sha256(self.script)) != self._identity:
            raise ValueError("Blender or bridge changed during session")
        cold = role not in self._processes
        if cold:
            log = self.logs/f"{role}-{uuid4().hex}.log"
            proc = self._stack.enter_context(bridge_process(self.script, self.executable, role, log))
            self._processes[role] = proc, log
            self.starts += 1
        proc, log = self._processes[role]
        work.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=work) as directory:
            path = Path(directory).resolve()/"request.json"
            token = uuid4().hex
            path.write_text(json.dumps(dict(request, token=token), allow_nan=False), encoding="utf-8")
            reply = path.with_name("reply.json")
            proc.stdin.write((json.dumps(str(path))+"\n").encode())
            proc.stdin.flush()
            while not reply.is_file():
                if proc.poll() is not None:
                    raise RuntimeError(f"Blender {role} exited {proc.returncode}, see {log}")
                if time.monotonic()-start > self.timeout:
                    proc.kill()
                    raise TimeoutError(f"Blender {role} exceeded {self.timeout} seconds, see {log}")
                time.sleep(.005)
            envelope = read_json(reply.read_bytes())
            data = envelope["result"]
            operation = "export" if role == "export" else "import_from_bundle"
            if (envelope["token"] != token or data["operation"] != operation
                    or data["fbx_sha256"] != file_sha256(Path(request["fbx"]))
                    or (role == "export" and data["profile"] != request["profile"])):
                raise ValueError("mismatched Blender response")
            self.calls.append(dict(role=role, pid=proc.pid, cold=cold, seconds=time.monotonic()-start))
            return data
