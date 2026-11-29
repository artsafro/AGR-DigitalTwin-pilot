"""Unit witnesses for the #183 mesh-visibility harness (synthetic; no scoring)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from collections import Counter
from pathlib import Path

import pytest

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("meshvis183", HERE / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

BOXES = [  # mm; az=0 viewer at +x
    (1000, 0, 0, 1200, 4000, 3000),     # wall
    (0, 1000, 1000, 500, 2000, 2000),   # behind wall (PV hides)
    (0, 5000, 1000, 500, 6000, 2000),   # free
]


def test_pv_replica_matches_pinned_face_points():
    mod = run.load_baseline()
    for az in run.FACES:
        recs = [run.project(b, az) for b in BOXES]
        flags = run.pv_keep(recs, mod.OCCLUDE_MM)
        assert Counter(run.point(r) for r, k in zip(recs, flags) if k) == Counter(mod.face_points(BOXES, az, visible=True))
    assert run.pv_keep([run.project(b, 0) for b in BOXES], mod.OCCLUDE_MM) == [True, False, True]


def test_mesh_points_restores_and_drops_vs_pv():
    tagged = [("walls_ext", 0, BOXES[0]), ("openings", 0, BOXES[1]), ("generic", 0, BOXES[2])]
    hits = {"walls_ext": {"0": [5, 0, 0, 0]}, "openings": {"0": [3, 0, 0, 0]}, "generic": {"0": [0, 0, 0, 0]}}
    points, trace = run.mesh_points(tagged, hits, 0, [True, False, True])
    assert points == [run.point(run.project(BOXES[0], 0)), run.point(run.project(BOXES[1], 0))]
    assert trace == {"dropped.generic": 1, "hidden.vs_pv": 1, "kept": 1, "kept.vs_pv": 1, "restored.openings": 1}


def test_fbx_preflight_fails_closed(tmp_path):
    (tmp_path / run.FBX_REL).mkdir(parents=True)
    for g in run.FBX:
        (tmp_path / run.FBX_REL / f"{g}.fbx").write_bytes(b"x")
    with pytest.raises(ValueError, match="FBX hash preflight"):
        run.fbx_preflight(tmp_path)


@pytest.mark.skipif(not Path(run.BLENDER).exists(), reason="Blender 4.4 not installed")
def test_sidecar_synthetic_witnesses(tmp_path):
    out = tmp_path / "self.json"
    subprocess.run([run.BLENDER, "-b", "--factory-startup", "--python", str(run.SIDECAR), "--", "--selftest",
                    "--out", str(out)], check=True, capture_output=True)
    hits = json.loads(out.read_text(encoding="utf-8"))["hits"]
    assert hits["behind_solid"] == 0 and hits["behind_big"] == 0      # occluded -> hidden
    assert hits["behind_hole"] > 0                                      # seen through one holed object (PV hides)
    assert hits["sliver"] == 20                                         # one 50 mm column x 1 m
    assert hits["edge_on"] == 0 and hits["beside_edge_on"] > 0          # ray-parallel polygon blocks nothing
