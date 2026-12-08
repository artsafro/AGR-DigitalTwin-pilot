"""Reveals & openings metric (#2230): synthetic facades with recessed windows.

new-case: tests/test_reveals_metric_2230.py - synthetic controls of docs/research/reveals-training-2230/reveals_metric.py.
"""

from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "docs/research/reveals-training-2230/reveals_metric.py"
SPEC = importlib.util.spec_from_file_location("reveals_metric", SCRIPT)
rm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rm)

CW, CH, NX, NZ, DEPTH, BD = 2.0, 3.0, 4, 3, 0.20, 8.0
WIN = (0.5, 1.5, 0.9, 2.4)  # window rect inside a cell: x0, x1, z0, z1


def quad(label, *pts):
    return {"label": label, "v": [list(p) for p in pts]}


def _wall_rect(x0, x1, z0, z1, y=0.0, label="WALL"):
    # facade plane y = 0, outward normal -y: vertices ordered so (b-a)x(c-a) points -y
    return quad(label, (x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1))


def build(depth=DEPTH, skip=(), through=(), flush=(), reveal_label="REVEAL", no_side=None, invent=(),
          depths=None):
    """Building NX x NZ cells on facade y=0 (outside y<0), closed box to y=BD.

    Every cell holds one window recessed by `depth` with 4 reveal faces and a closure (label WINDOW).
    through: cells without closure; flush: cells with the window filled flush by wall; no_side: (cell, side)
    without that reveal face; invent: cells of a plain wall where a 0.2 m recess is added in the candidate."""
    faces = []
    W, H = CW * NX, CH * NZ
    for i in range(NX):
        for k in range(NZ):
            cx, cz = i * CW, k * CH
            x0, x1, z0, z1 = cx + WIN[0], cx + WIN[1], cz + WIN[2], cz + WIN[3]
            cell = (i, k)
            if cell in skip or cell in flush:
                faces.append(_wall_rect(cx, cx + CW, cz, cz + CH))
                continue
            dep = (depths or {}).get(cell, depth)
            faces += [_wall_rect(cx, cx + CW, cz, z0), _wall_rect(cx, cx + CW, z1, cz + CH),
                      _wall_rect(cx, x0, z0, z1), _wall_rect(x1, cx + CW, z0, z1)]
            sides = {
                # left reveal at x=x0 facing +x
                "left": quad(reveal_label, (x0, 0, z0), (x0, dep, z0), (x0, dep, z1), (x0, 0, z1)),
                "right": quad(reveal_label, (x1, 0, z0), (x1, 0, z1), (x1, dep, z1), (x1, dep, z0)),
                "bottom": quad(reveal_label, (x0, 0, z0), (x1, 0, z0), (x1, dep, z0), (x0, dep, z0)),
                "top": quad(reveal_label, (x0, 0, z1), (x0, dep, z1), (x1, dep, z1), (x1, 0, z1)),
            }
            for name, f in sides.items():
                if no_side == (cell, name):
                    continue
                faces.append(f)
            if cell not in through:
                faces.append(quad("WINDOW", (x0, dep, z0), (x1, dep, z0), (x1, dep, z1), (x0, dep, z1)))
    # rest of the closed box (outward normals)
    faces.append(quad("WALL", (W, BD, 0), (0, BD, 0), (0, BD, H), (W, BD, H)))  # back, normal +y
    faces.append(quad("WALL", (0, BD, 0), (0, 0, 0), (0, 0, H), (0, BD, H)))  # left side, normal -x
    faces.append(quad("WALL", (W, 0, 0), (W, BD, 0), (W, BD, H), (W, 0, H)))  # right side, normal +x
    faces.append(quad("ROOF", (0, 0, H), (W, 0, H), (W, BD, H), (0, BD, H)))
    faces.append(quad("FLOOR", (0, 0, 0), (0, BD, 0), (W, BD, 0), (W, 0, 0)))
    return {"source": "synthetic", "objects": [{"name": "SM_Test"}], "faces": faces}


def test_fixture_normals_point_out():
    fp = build()
    n, _ = rm.normal_area([tuple(v) for v in fp["faces"][0]["v"]])
    assert n[1] < -0.99


def test_detect_openings_on_etalon():
    ops = rm.detect_openings(build())
    assert len(ops) == NX * NZ
    for o in ops:
        assert abs(o["depth"] - DEPTH) < 1e-3
        assert sorted(o["sides"]) == ["bottom", "left", "right", "top"]
        assert o["closure_label"] == "WINDOW" and o["reveal_label"] == "REVEAL" and o["facade_label"] == "WALL"


def test_etalon_scores_one():
    ref = build()
    r = rm.score(ref, ref)
    assert r["score"] == 1.0 and r["parts"]["openings"] == NX * NZ


def _with_split_facade():
    fp = build()
    # The first cell's bottom, top and right wall strips have distinct finishes.
    for index, label in ((0, "BASE"), (1, "LINTEL"), (3, "PIER")):
        fp["faces"][index]["label"] = label
    return fp


def test_etalon_ignores_out_of_band_facade_label():
    ref = _with_split_facade()
    # A small foreground patch covers just the left outside ray. It has the reveal
    # label, but at 0.85 m in front of the closure it is not a facade sample.
    ref["faces"].append(_wall_rect(0.39, 0.45, 1.62, 1.68, y=-0.65, label="REVEAL"))

    openings = rm.detect_openings(ref)
    assert len(openings) == NX * NZ
    target = next(o for o in openings if o["rect"] == list(WIN))
    assert target["reveal_label"] == "REVEAL" and target["facade_label"] == "PIER"

    result = rm.score(ref, ref)
    scored = next(o for o in result["openings"] if o["id"] == target["id"])
    assert scored["own_id_required"] and scored["id_fail"] is None
    assert scored["facade_label"] == "PIER"
    assert result["parts"]["id_ok"] == NX * NZ and result["parts"]["invented"] == 0


@pytest.mark.parametrize(("recess", "collision"), [
    (0.02, False), (0.03, True), (0.04, True), (0.79, True), (0.81, False),
])
def test_candidate_facade_label_at_recess_band_edges(recess, collision):
    ref, cand = _with_split_facade(), _with_split_facade()
    # Replace just the left wall strip, seen by the first outside ray. Its label
    # wins the vote exactly when the strip qualifies as a facade sample.
    cand["faces"][2] = _wall_rect(0, WIN[0], WIN[2], WIN[3], y=DEPTH - recess, label="REVEAL")
    scored = next(o for o in rm.score(ref, cand)["openings"] if o["rect"] == list(WIN))
    assert scored["own_id_required"] and scored["closure"] == "ok" and not scored["missing_sides"]
    assert scored["id_fail"] == ("reveal label REVEAL = facade label" if collision else None)
    assert scored["pass"] is not collision


def test_red_through_hole():
    r = rm.score(build(), build(through={(1, 1)}))
    bad = [o for o in r["openings"] if not o["pass"]]
    assert len(bad) == 1 and bad[0]["closure"] == "through"
    assert r["parts"]["through"] == 1 and r["score"] == pytest.approx((NX * NZ - 1) / (NX * NZ), abs=1e-4)


def test_red_missing_reveal_side():
    r = rm.score(build(), build(no_side=((2, 0), "left")))
    bad = [o for o in r["openings"] if not o["pass"]]
    assert len(bad) == 1 and bad[0]["missing_sides"] == ["left"] and bad[0]["closure"] == "ok"
    assert r["parts"]["sides_ok"] == NX * NZ - 1


def test_red_merged_reveal_id():
    r = rm.score(build(), build(reveal_label="WALL"))
    assert r["parts"]["id_ok"] == 0 and r["score"] == 0.0
    assert all(o["id_fail"] == "reveal label WALL = facade label" for o in r["openings"])


def test_merged_id_not_required_when_etalon_merges():
    # per-project split: the etalon itself carries reveals in the facade ID -> no own-ID requirement
    ref = build(reveal_label="WALL")
    assert rm.score(ref, build(reveal_label="WALL"))["score"] == 1.0


def test_depth_tolerance():
    ok = rm.score(build(), build(depth=DEPTH + 0.015))
    bad = rm.score(build(), build(depth=DEPTH + 0.05))
    assert ok["score"] == 1.0
    assert bad["score"] == 0.0 and bad["openings"][0]["closure"] == "wrong_depth"


def test_flush_fill_is_false_positive():
    r = rm.score(build(), build(flush={(0, 2)}))
    assert r["parts"]["flush"] == 1
    assert [o["closure"] for o in r["openings"] if not o["pass"]] == ["flush"]


def test_invented_recess_counts_against():
    ref = build(skip={(3, 2)})
    r = rm.score(ref, build())
    assert r["parts"]["invented"] == 1
    assert r["score"] == pytest.approx((NX * NZ - 1) / (NX * NZ), abs=1e-4)


def test_frame_offset_is_aligned_and_reported():
    cand = build()
    for f in cand["faces"]:
        f["v"] = [[v[0] + 61.9, v[1] - 3.0, v[2]] for v in f["v"]]
    r = rm.score(build(), cand)
    assert r["score"] == 1.0 and r["shift"] == [-61.9, 3.0, 0.0]


def _with_parapet(fp, cell=(1, 1)):
    # glass parapet in the facade plane covering the lower 3/4 of a recessed window (ELV/Vyatskaya case):
    # 3 of 5 closure rays stop at the facade plane, the 0.75 rays see the window behind
    cx, cz = cell[0] * CW, cell[1] * CH
    x0, x1, z0, z1 = cx + WIN[0], cx + WIN[1], cz + WIN[2], cz + WIN[3]
    fp["faces"].append(_wall_rect(x0, x1, z0, z0 + 0.6 * (z1 - z0), y=0.0, label="PARAPET"))
    return fp


def test_red_etalon_self_score_with_facade_plane_closure():
    # calibration on ELV 0.533 / Vyatskaya 0.893: an etalon must score 1.0 against itself
    ref = _with_parapet(build())
    drops = []
    ops = rm.detect_openings(ref, drops=drops)
    assert len(ops) == NX * NZ - 1
    assert [d["reason"] for d in drops] == ["closure_in_facade_plane"]
    r = rm.score(ref, _with_parapet(build()))
    assert r["score"] == 1.0 and r["parts"]["ref_dropped"] == 1


def test_red_score_probes_closure_with_detection_reach(monkeypatch):
    # the closure ray reach must be the one detection used (the facade recess), not the closure depth:
    # Vyatskaya self-score had 10 wrong_depth from that mismatch
    ref = build()
    ops = rm.detect_openings(ref)
    assert all("recess" in o for o in ops)
    for o in ops:
        o["recess"] = 0.5
    seen = []
    real = rm.probe_closure

    def spy(mesh, az, s, rect, reach):
        seen.append(reach)
        return real(mesh, az, s, rect, reach)

    monkeypatch.setattr(rm, "probe_closure", spy)
    rm.score(ref, ref, ref_openings=ops)
    assert len(seen) >= len(ops) and all(x == 0.5 for x in seen[:len(ops)])


@pytest.mark.parametrize("bad", ["empty", "nan", "inf", "no_openings", "truncated", "unlabelled", "unsupported"])
def test_fail_closed_inputs(bad):
    fp = build()
    message = None
    if bad == "empty":
        fp["faces"] = []
    elif bad == "nan":
        fp["faces"][0]["v"][0][0] = math.nan
    elif bad == "inf":
        fp["faces"][0]["v"][0][2] = math.inf
    elif bad == "no_openings":
        fp = build(skip={(i, k) for i in range(NX) for k in range(NZ)})
    elif bad == "truncated":
        message = f"face {len(fp['faces'])} has fewer than 3 vertices"
        fp["faces"].append({"label": "STALE", "v": [[0, 0, 0], [1, 0, 0]]})
    elif bad == "unlabelled":
        message = f"face {len(fp['faces']) - 1} has no material label"
        del fp["faces"][-1]["label"]
    else:
        fp = [fp]
    with pytest.raises(rm.MetricError, match=message):
        rm.score(fp, build())


def test_cli_fresh_process_and_output_guard(tmp_path):
    ref, cand = tmp_path / "ref.json", tmp_path / "cand.json"
    ref.write_text(json.dumps(build()), encoding="utf-8")
    cand.write_text(json.dumps(build(through={(0, 0)})), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPT), "score", str(ref), str(cand), str(out)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    res = json.loads(out.read_text(encoding="utf-8"))
    through = [o for o in res["openings"] if o["closure"] == "through"]
    assert res["parts"]["through"] == len(through) == 1 and not through[0]["pass"]
    # output path aliasing an input: nonzero, input untouched
    before = cand.read_bytes()
    p = subprocess.run([sys.executable, str(SCRIPT), "score", str(ref), str(cand), str(tmp_path / "." / "cand.json")],
                       capture_output=True, text=True)
    assert p.returncode != 0 and cand.read_bytes() == before
    alias = tmp_path / "alias.json"
    alias.hardlink_to(cand)
    p = subprocess.run([sys.executable, str(SCRIPT), "score", str(ref), str(cand), str(alias)],
                       capture_output=True, text=True)
    assert p.returncode != 0 and alias.samefile(cand) and cand.read_bytes() == before
    # existing output is not overwritten
    receipt = out.read_bytes()
    p = subprocess.run([sys.executable, str(SCRIPT), "score", str(ref), str(cand), str(out)],
                       capture_output=True, text=True)
    assert p.returncode != 0 and out.read_bytes() == receipt
    # A pre-existing partial belongs to another attempt and must not be clobbered.
    out = tmp_path / "fresh.json"
    partial = tmp_path / "fresh.json.partial"
    partial.write_bytes(b"other attempt")
    p = subprocess.run([sys.executable, str(SCRIPT), "score", str(ref), str(cand), str(out)],
                       capture_output=True, text=True)
    assert p.returncode != 0 and not out.exists() and partial.read_bytes() == b"other attempt"
