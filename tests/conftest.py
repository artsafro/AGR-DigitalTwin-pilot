import hashlib
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

import pytest

from dt_ai.core.io import read_json
from dt_ai.core.models import BuildJob

import exit_guard
from basetemp_default import default_basetemp, is_inside

_BASETEMP_SOURCE = pytest.StashKey[str]()


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    """Use a short basetemp outside the repo unless ``--basetemp`` is given (#1035, [D063]).

    A given basetemp inside the repository (e.g. the shlex-mangled ``C:Users...pytest_tmp`` from a
    backslash ``PYTEST_ADDOPTS``) is replaced by the default, with a warning.
    """
    # Register main's hard-exit protection even when an explicit basetemp returns early.
    if not config.pluginmanager.has_plugin("exit_guard"):
        config.pluginmanager.register(exit_guard, "exit_guard")
    given = config.option.basetemp
    if given and not is_inside(given, config.rootpath):
        config.stash[_BASETEMP_SOURCE] = "--basetemp"
        return
    path = default_basetemp(config.rootpath)
    path.parent.mkdir(parents=True, exist_ok=True)  # pytest creates only the leaf
    # pytest empties an explicit basetemp on first use. Two invocations in one
    # checkout must never erase each other's xdist worker directories.
    session = tempfile.TemporaryDirectory(dir=path.parent, prefix=path.name + "-", ignore_cleanup_errors=True)
    config.add_cleanup(session.cleanup)
    path = Path(session.name) / "p"
    config.option.basetemp = str(path)
    config.stash[_BASETEMP_SOURCE] = "default"
    if given:
        config.issue_config_time_warning(
            pytest.PytestConfigWarning(f"--basetemp {given!r} is inside the repository; using {path} (#1035)"),
            stacklevel=2,
        )


def pytest_report_header(config):
    return f"basetemp: {config.option.basetemp} ({config.stash.get(_BASETEMP_SOURCE, '--basetemp')})"


@pytest.fixture
def root():
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def job(root):
    return BuildJob.model_validate(read_json((root / "jobs/SYNTH-001/project.json").read_bytes()))


def _writer_evidence(sandbox, root):
    from PIL import Image

    job = sandbox / "jobs" / "test-writer"
    gate = job / "gate1"
    gate.mkdir(parents=True)
    parts = (root / "jobs/COD-20207/parts.json").read_bytes()
    request = b'{"scenario":"ground-vpm","stage":"surfaces","goal":"model"}'
    (job / "parts.json").write_bytes(parts)
    (gate / "request.json").write_bytes(request)
    image = gate / "first-fragment.png"
    Image.new("RGB", (1, 1)).save(image)
    (sandbox / "schemas").mkdir()
    for name in ("Gate1Confirmation", "PartsList"):
        schema = f"schemas/{name}.schema.json"
        (sandbox / schema).write_bytes((root / schema).read_bytes())
    parts_sha, sheet_sha = (hashlib.sha256(p).hexdigest() for p in (parts, image.read_bytes()))
    ref = "https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2276#issuecomment-100"
    record = dict(schema="agr-gate1-confirmation/1", parts_list_sha256=parts_sha, sheet_sha256=sheet_sha,
                  stage="gate1", decision="accept", deferred_groups=[], text="Принимаю", who="artsafro",
                  when="2026-12-04T10:00:00+01:00", source="board", status="project", project_ref=ref)
    (gate / "confirmation.json").write_text(json.dumps(record), encoding="utf-8")
    return job


@pytest.fixture
def admitted_writer_fixture(tmp_path_factory, monkeypatch, root):
    """Provide real Gate 1 evidence in a disposable fixture checkout."""
    from dt_ai.parts import gate1

    sandbox = tmp_path_factory.mktemp("gate1-evidence")
    job = _writer_evidence(sandbox, root)
    monkeypatch.setattr(gate1, "ROOT", sandbox)
    monkeypatch.setenv("AGR_JOB", job.name)
    # Child Python entry points consume the same real evidence in the disposable checkout.
    (sandbox / "sitecustomize.py").write_text(
        f"from pathlib import Path\nfrom dt_ai.parts import gate1\ngate1.ROOT = Path({str(sandbox)!r})\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, [str(sandbox), str(root / "src"), os.environ.get("PYTHONPATH")])))
    assert gate1.gate1_confirmed(job)
    return sandbox


@pytest.fixture(scope="module")
def admitted_writer_native(tmp_path_factory):
    """Real headless DCC admission in a copied checkout, not in repository jobs/."""
    root = Path(__file__).resolve().parents[1]
    sandbox = tmp_path_factory.mktemp("gate1-native")
    job = _writer_evidence(sandbox, root)
    for directory in ("src/dt_ai", "src/twinqa", "adapters/max/agr_tools"):
        shutil.copytree(root / directory, sandbox / directory, ignore=shutil.ignore_patterns("__pycache__"))

    def copy(relative):
        target = sandbox / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / relative, target)
        return target

    for file in ("pyproject.toml", "uv.lock"):
        copy(file)
    return copy, {"AGR_JOB": job.name, "UV_PROJECT_ENVIRONMENT": str(Path(sys.executable).parents[1])}


@pytest.fixture
def admitted_writer_inprocess_dcc(admitted_writer_fixture, monkeypatch):
    """In-process fake DCC tests use the owner directly, without spawning uv."""
    from dt_ai.parts import gate1, gate1_host

    monkeypatch.setattr(gate1_host, "require_host_write", gate1.require_bound_write)
    return admitted_writer_fixture


@pytest.fixture
def admit_fake_max(admitted_writer_fixture, monkeypatch):
    """Use real job admission at the fake Max subprocess seam."""
    from dt_ai.parts import gate1

    def bind(runtime):
        monkeypatch.setattr(runtime, "_require_gate1", lambda *p, outputs=(), live_scene=False:
                            gate1.require_bound_write(*p, outputs=outputs))

    return bind


@pytest.fixture
def measure_process_time():
    """Return a perf-lane timer: one warm-up run, then the median CPU time of `repeats` runs.

    ``time.process_time()`` (CPU time of this process) is the gate; wall-clock time is
    returned only for reporting. Callers assert on the median CPU time, not on wall time.
    """
    def _measure(fn, warmup=1, repeats=5):
        for _ in range(warmup):
            fn()
        cpu = []
        wall_start = time.perf_counter()
        for _ in range(repeats):
            start = time.process_time()
            fn()
            cpu.append(time.process_time() - start)
        return statistics.median(cpu), time.perf_counter() - wall_start

    return _measure


@pytest.fixture(scope="module")
def native_checkout(admitted_writer_native):
    """Stage the real tools beside module-local Gate 1 evidence, outside the user's checkout."""
    copy, env = admitted_writer_native
    root = Path(__file__).resolve().parents[1]
    sandbox = copy("schemas/ExportMeta.schema.json").parents[1]
    for directory in ("tools", "standards", "schemas", "adapters/blender", "library/scene_layers"):
        shutil.copytree(root / directory, sandbox / directory, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".venv"))
    return sandbox, env


@pytest.fixture
def native_writer(native_checkout, monkeypatch):
    """Bind only the requesting synthetic test and its child processes."""
    sandbox, env = native_checkout
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(sandbox / "src"), str(sandbox)]))
    return sandbox


@pytest.fixture
def staged_writer_root(native_writer, monkeypatch, request):
    """Run an opted-in module's repository-relative scripts in the admitted checkout."""
    monkeypatch.setattr(request.module, "ROOT", native_writer)
