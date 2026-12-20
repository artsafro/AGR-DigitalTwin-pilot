"""The default pytest basetemp is short and outside the repository (#1035, [D063]).

new-case: regression tests for the per-worktree pytest basetemp default.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from basetemp_default import MAX_BASETEMP_LEN, default_basetemp

ROOT = Path(__file__).resolve().parents[1]
HEADER_RE = re.compile(r"^basetemp: (?P<path>.+?) \((?P<source>default|--basetemp)\)$", re.M)


def _inside(path, root):
    try:
        Path(path).resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _child_header(*extra, addopts=None):
    """Run a fresh pytest that only collects (no basetemp is created or wiped)."""
    env = {k: v for k, v in os.environ.items() if k not in {"PYTEST_ADDOPTS", "PYTEST_DEBUG_TEMPROOT"}}
    if addopts is not None:
        env["PYTEST_ADDOPTS"] = addopts
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--co", "-p", "no:cacheprovider", *extra, "tests/test_pytest_basetemp_default.py"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert out.returncode == 0, out.stdout[-2000:] + out.stderr[-2000:]
    found = HEADER_RE.findall(out.stdout)
    assert len(found) == 1, out.stdout[:2000]
    return (*found[0], out.stdout + out.stderr)


@pytest.mark.parametrize("windows", [True, False])
def test_default_is_outside_repo_and_short(windows):
    # A Windows drive string is relative on POSIX. Resolve the simulated checkout
    # outside the working directory so the two roots are distinct on both hosts.
    root = ROOT if not windows or os.name == "nt" else Path("/tmp/simulated-checkout")
    path = default_basetemp(root, windows=windows)
    assert not _inside(path, root)
    assert len(str(path)) <= MAX_BASETEMP_LEN
    assert "pytest-of-" not in str(path)
    if windows:
        assert str(path).replace("\\", "/").casefold().startswith("c:/x/t-")


def test_default_is_per_worktree_and_stable(tmp_path):
    a, b = tmp_path / "wt-a", tmp_path / "wt-b"
    a.mkdir()
    b.mkdir()
    assert default_basetemp(a, windows=True) == default_basetemp(a, windows=True)
    assert default_basetemp(a, windows=True) != default_basetemp(b, windows=True)
    # path aliases of one worktree map to one basetemp
    assert default_basetemp(a / "." / ".." / "wt-a", windows=True) == default_basetemp(a, windows=True)


@pytest.mark.parametrize("extra", [0, 1, 2])
def test_length_limit_is_inclusive(tmp_path, extra):
    # temproot sized so that the result is exactly MAX_BASETEMP_LEN + extra chars
    stem = default_basetemp(tmp_path, windows=True, temproot="C:/").name
    temproot = "C:/" + "r" * (MAX_BASETEMP_LEN + extra - len("C:/") - len(stem) - 1)
    if extra == 0:
        assert len(str(default_basetemp(tmp_path, windows=True, temproot=temproot))) == MAX_BASETEMP_LEN
    else:
        with pytest.raises(ValueError, match="longer than"):
            default_basetemp(tmp_path, windows=True, temproot=temproot)


def test_default_inside_repo_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="inside the repository"):
        default_basetemp(tmp_path, windows=False, temproot=tmp_path / "sub")


def test_plain_run_uses_default_basetemp():
    path, source, _ = _child_header()
    assert source == "default"
    assert Path(path).parent.name.startswith(default_basetemp(ROOT).name + "-")
    assert Path(path).parent.parent == default_basetemp(ROOT).parent
    assert not _inside(path, ROOT)
    assert len(path) <= MAX_BASETEMP_LEN


def test_explicit_basetemp_overrides_default(tmp_path):
    want = tmp_path / "explicit"
    path, source, _ = _child_header(f"--basetemp={want}")
    assert source == "--basetemp"
    assert Path(path) == want
    assert not want.exists()  # collection only: nothing created


# The User env on the user's machine; shlex eats the backslashes -> drive-relative C:Users...
MANGLED_ADDOPTS = "--basetemp=C:\\Users\\artsafro\\AppData\\Local\\Temp\\pytest_tmp"


@pytest.mark.skipif(os.name == "nt" and ROOT.drive.upper() != "C:", reason="C:name is cwd-relative only on drive C:")
@pytest.mark.parametrize(
    "extra, addopts",
    [((), MANGLED_ADDOPTS), (("--basetemp=tmp/bt",), None), ((f"--basetemp={ROOT / 'src'}",), None)],
    ids=["mangled-user-addopts", "relative-in-repo", "absolute-source-dir"],
)
def test_in_repo_basetemp_is_replaced_by_default(extra, addopts):
    path, source, output = _child_header(*extra, addopts=addopts)
    assert source == "default"
    assert Path(path).parent.name.startswith(default_basetemp(ROOT).name + "-")
    assert Path(path).parent.parent == default_basetemp(ROOT).parent
    assert "is inside the repository" in output
    assert not list(ROOT.glob("Users*pytest_tmp"))

def test_two_pytest_invocations_do_not_share_worker_directories():
    first, second = _child_header()[0], _child_header()[0]
    assert first != second
    assert not Path(first).parent.exists() and not Path(second).parent.exists()
