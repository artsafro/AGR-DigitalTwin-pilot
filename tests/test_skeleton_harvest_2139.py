"""#2139 weekly skeleton harvest: the plan-section and recess helpers live in the body core, jobs call them.

Pattern: n/a | new-case: owner + call-site checks for a hook helper promoted into tools/methods/body/contours.py.

Before: `section` (jobs/garibaldi22/body-training-1619/hooks/floor_from_dump.py) and `pockets_of`
(.../hooks/envelope_check.py) were imported by jobs/POLY63-A/hooks/{zones_from_types,pockets_self}.py through a
sys.path into another job. After: one owner `tools/methods/body/contours.py` (`section_segments`, `pockets_of`);
the G22 and POLY63-A hooks call it.
"""
import importlib.util
import math
import re
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "tools" / "methods" / "body" / "contours.py"
G22 = ROOT / "jobs" / "garibaldi22" / "body-training-1619" / "hooks"
P63A = ROOT / "jobs" / "POLY63-A" / "hooks"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


core = _load(CORE, "contours_2139")


def _owner_file(fn):
    return Path(fn.__code__.co_filename).resolve()


# ----- behaviour of the shared helpers (values pinned from the job copies before the move) -----

def test_section_segments_cuts_a_crossing_triangle():
    tri = np.array([[[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 0.0, 2.0]]])
    segs = core.section_segments(tri, 1.0)
    assert len(segs) == 1
    (a, b) = segs[0]
    assert sorted([a, b]) == sorted([(1.0, 0.0), (0.0, 0.0)])


def test_section_segments_skips_triangles_off_the_plane_and_degenerate_cuts():
    above = [[0, 0, 2.0], [1, 0, 3.0], [0, 1, 2.5]]
    below = [[0, 0, -2.0], [1, 0, -3.0], [0, 1, -2.5]]
    flat_on_plane = [[0, 0, 1.0], [1, 0, 1.0], [0, 1, 1.0]]  # no sign change -> no segment
    assert core.section_segments(np.array([above, below, flat_on_plane], dtype=float), 1.0) == []


def test_section_segments_matches_brute_force_on_random_triangles():
    rng = np.random.default_rng(2139)
    tris = rng.uniform(-5, 5, size=(400, 3, 3))
    segs = core.section_segments(tris, 0.0)
    n_cross = sum(1 for t in tris if t[:, 2].min() < 0 < t[:, 2].max())
    assert len(segs) == n_cross
    for a, b in segs:
        assert all(math.isfinite(c) for c in (*a, *b))


def test_pockets_of_finds_a_deep_recess_and_ignores_a_plain_box():
    box = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
    assert core.pockets_of(box, 3.0) == []
    notch = Polygon([(0, 0), (10, 0), (10, 10), (6, 10), (6, 8), (4, 8), (4, 10), (0, 10)])
    rows = core.pockets_of(notch, 3.0)
    assert len(rows) == 1
    g, depth, mouth = rows[0]
    assert abs(g.area - 4.0) < 1e-6 and depth == 2.0 and mouth == 1.998  # mouth = boundary minus the 1 mm contour band


# ----- the jobs call the owner, no cross-job import is left -----

def test_g22_hooks_call_the_core():
    ffd = _load(G22 / "floor_from_dump.py", "ffd_2139")
    env = _load(G22 / "envelope_check.py", "env_2139")
    assert _owner_file(ffd.section) == CORE.resolve()
    assert _owner_file(env.pockets_of) == CORE.resolve()


def test_poly63a_hooks_call_the_core():
    zft = _load(P63A / "zones_from_types.py", "zft_2139")
    pks = _load(P63A / "pockets_self.py", "pks_2139")
    assert _owner_file(zft.section) == CORE.resolve()
    assert _owner_file(pks.pockets_of) == CORE.resolve()


def test_no_job_hook_imports_another_jobs_body_hooks():
    pat = re.compile(r"garibaldi22[\"',\s/\\]+body-training-1619")  # \s: the path may wrap onto the next line
    offenders = [str(p.relative_to(ROOT)) for p in (ROOT / "jobs").glob("**/hooks/*.py")
                 if "garibaldi22" not in p.parts and pat.search(p.read_text(encoding="utf-8"))]
    assert offenders == []


def test_no_local_copy_left_in_the_jobs():
    for p in (G22 / "floor_from_dump.py", G22 / "envelope_check.py", P63A / "zones_from_types.py",
              P63A / "pockets_self.py"):
        src = p.read_text(encoding="utf-8")
        assert not re.search(r"^def (section|pockets_of)\(", src, re.M), p.name
