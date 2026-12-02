"""R242 read-only UCX benchmark trace; see the companion frozen contract."""

from __future__ import annotations

import hashlib
import itertools
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
from twinqa import scene
from twinqa.profiles import load_profiles

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "methods"))
from methods_metrics import ucx_check, ucx_meshes  # noqa: E402

BANK = Path("C:/x/ev_t_5a655922/r241/in")
CASES = {
    "mashi": ("SM_MashiPoryvaevoj_34_001.fbx", "52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd"),
    "skolkovo": ("SM_BolshoyBulvar_64.fbx", "aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014"),
    "kpp1_v005": ("SM_Kpp_1.fbx", "20f64ed4d5dc5d34ac2a146a8c3bf860747b29b347b567539bbab5cb4f308398"),
    "ac08_v010": ("SM_Nku_1.fbx", "ca4715a446db660d2c82766d4be8547fac954c4fab1363ef171bde4b99a4277b"),
    "tow02_v005": ("SM_Vyatskaya_Vl_47_49_013_Main.fbx", "ff8994dc4b7c05560eedd2b5af0827c03a919ba513b71ef8f60d2788fe28080a"),
}
INTER = "UCX intersections"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def common_point(left, right, eps):
    """Find a point inside both raw-vertex convex envelopes by > eps (not SAT).

    An intersection with the planes shifted inward by 2*eps, if nonempty, has a
    vertex at three independent tight constraints. Derive supporting planes from
    raw vertex triples (not triangulation/normal winding); verify every constraint.
    """
    origin = np.asarray(left[0], dtype=float)
    planes = []
    for points in (left, right):
        pts = np.asarray(points, dtype=float) - origin
        for i, j, k in itertools.combinations(range(len(pts)), 3):
            normal = np.cross(pts[j] - pts[i], pts[k] - pts[i])
            norm = np.linalg.norm(normal)
            if norm < 1e-12:
                continue
            normal /= norm
            signed = (pts - pts[i]) @ normal
            if signed.max() <= 1e-9:
                pass
            elif signed.min() >= -1e-9:
                normal = -normal
            else:
                continue
            offset = float((pts @ normal).max())
            row = np.r_[normal, offset]
            if not any(np.allclose(row, old, rtol=0, atol=1e-9) for old in planes):
                planes.append(row)
    if len(planes) < 4:
        return None
    normals, offsets = np.asarray(planes)[:, :3], np.asarray(planes)[:, 3]
    idx = np.array(list(itertools.combinations(range(len(planes)), 3)))
    keep = np.abs(np.linalg.det(normals[idx])) > 1e-10
    idx = idx[keep]
    rhs = offsets[idx] - 2 * eps
    vertices = np.linalg.solve(normals[idx], rhs[..., None])[..., 0]
    margins = np.min(offsets[None, :] - vertices @ normals.T, axis=1)
    valid = vertices[margins > eps]
    if not len(valid):
        return None
    centre = valid.mean(axis=0)
    return {"point_m": (centre + origin).tolist(), "clearance_mm": float(min(offsets - normals @ centre) * 1000)}


def trace(meshes, score):
    make_piece, separation = scene._ucx_piece, scene.sat_separation
    raw = {m["name"]: m["hull"]["verts"] for m in meshes if m.get("hull")}
    seen, signed, overlaps = {}, [], []

    def remember(mesh):
        piece = make_piece(mesh)
        if piece["hull"] is not None:
            seen[id(piece["hull"])] = (piece["hull"], piece["name"])
        return piece

    def measure(left, right):
        gap = separation(left, right)
        signed.append(gap)
        if gap < -scene.OVERLAP_EPS_M:
            names = sorted((seen[id(left)][1], seen[id(right)][1]))
            overlaps.append({"pair": names, "sat_depth_mm": -gap * 1000,
                             "common_interior": common_point(*(raw[n] for n in names), scene.OVERLAP_EPS_M)})
        return gap

    with patch.object(scene, "sat_separation", measure), patch.object(scene, "_ucx_piece", remember):
        result = score()
    return result, {"sat_pairs": len(signed), "minimum_signed_sat_mm": min(signed) * 1000 if signed else None,
                    "overlaps": sorted(overlaps, key=lambda x: x["pair"])}


def cube(name, x):
    tris = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
            (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return {"name": name, "hull": {"verts": [(x + (i >> 2), (i >> 1) & 1, i & 1) for i in range(8)], "tris": tris}}


def controls():
    rows = {}
    for label, gap_mm, expected in [("gap", 4, "pass"), ("touch", 0, "pass"), ("overlap", -2.3, "fail")]:
        meshes = [cube("left", 0), cube("right", 1 + gap_mm / 1000)]

        def score():
            return {f.name: f.status for f in scene._ucx_pair_findings(meshes, label)}

        base = score()
        actual, details = trace(meshes, score)
        witness = common_point(*(m["hull"]["verts"] for m in meshes), scene.OVERLAP_EPS_M)
        if (base != actual or actual[INTER] != expected or details["sat_pairs"] != 1
                or abs(details["minimum_signed_sat_mm"] - gap_mm) > 0.01
                or bool(witness) != (expected == "fail")):
            raise RuntimeError(f"control failed: {label} {actual} {details} {witness}")
        rows[label] = {"checks": actual, "common_interior": witness, **details}
    return rows


def run(out):
    started = time.monotonic()
    src = {k: BANK / k / name for k, (name, _) in CASES.items()}
    for k, p in src.items():
        if sha(p) != CASES[k][1]:
            raise ValueError(f"digest mismatch: {p}")
    blender = scene.find_blender()
    if not blender:
        raise RuntimeError("Blender 5.1.2 unavailable")
    version = subprocess.run([blender, "--version"], check=True, capture_output=True, text=True,
                             timeout=30).stdout.splitlines()[0]
    if version != "Blender 5.1.2":
        raise RuntimeError(f"unexpected Blender: {version}")
    out.mkdir(parents=True, exist_ok=False)
    local = {}
    for key, p in src.items():
        dst = out / "in" / key / p.name
        dst.parent.mkdir(parents=True)
        shutil.copyfile(p, dst)
        if sha(dst) != CASES[key][1]:
            raise ValueError(f"copy digest mismatch: {dst}")
        local[key] = dst
    receipt = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), "blender": version,
               "inputs": {k: {"source": str(p), "sha256": CASES[k][1]} for k, p in src.items()},
               "eps_m": scene.OVERLAP_EPS_M, "controls": controls(), "runs": [], "status": "inconclusive"}

    def save():
        receipt["wall_s"] = round(time.monotonic() - started, 2)
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    profile = load_profiles().profile("vpm")
    try:
        for i in range(3):
            trial = {}
            receipt["runs"].append(trial)
            for key, p in local.items():
                remaining = int(900 - (time.monotonic() - started))
                if remaining <= 0:
                    raise TimeoutError("15-minute budget exhausted")
                start = time.monotonic()
                rb = scene.readback(p, blender, timeout=min(600, remaining))
                if not rb.get("readback_ok"):
                    raise RuntimeError(f"{key}: {rb.get('error', 'readback unsuccessful')}")
                base = ucx_check(rb, profile)
                traced, details = trace(ucx_meshes(rb), lambda: ucx_check(rb, profile))
                trial[key] = {"as_is": base["status"], "traced": traced["status"], "checks": base["checks"],
                              "exact_parity": base == traced, "pieces": base["pieces"], **details,
                              "wall_s": round(time.monotonic() - start, 2)}
                print(i + 1, key, base["status"], len(details["overlaps"]), trial[key]["wall_s"], flush=True)
                save()
                if time.monotonic() - started >= 900:
                    raise TimeoutError("15-minute budget exhausted")
        got = receipt["runs"]
        counts = {arm: [sum(r[arm] != "pass" for r in trial.values()) for trial in got] for arm in ("as_is", "traced")}
        receipt["metric"] = {arm: {"counts": v, "median": statistics.median(v), "range": [min(v), max(v)]}
                             for arm, v in counts.items()}
        receipt["paired_deltas"] = [b - a for a, b in zip(counts["as_is"], counts["traced"], strict=True)]
        mashi = [trial["mashi"]["overlaps"] for trial in got]
        calibration = (all(row["exact_parity"] for trial in got for row in trial.values())
                       and all(trial[k]["checks"][INTER] == "pass" and trial[k]["sat_pairs"] > 0
                               and not trial[k]["overlaps"] for trial in got for k in ("skolkovo", "kpp1_v005")))
        if calibration and counts["as_is"] == [5, 5, 5] and mashi[0] == mashi[1] == mashi[2]:
            if len(mashi[0]) == 8 and all(trial["mashi"]["as_is"] == "fail" and
                                         trial["mashi"]["checks"][INTER] == "fail" for trial in got):
                if all(r["sat_depth_mm"] > 1 and r["common_interior"] for r in mashi[0]):
                    receipt["status"] = "confirmed"
                elif all(r["sat_depth_mm"] <= 1 and not r["common_interior"] for r in mashi[0]):
                    receipt["status"] = "refuted"
    except (RuntimeError, TimeoutError) as err:
        receipt["stop_reason"] = str(err)
    finally:
        for k, p in src.items():
            receipt["inputs"][k].update(source_after=sha(p), copy_after=sha(local[k]))
        if any(x["sha256"] != x["source_after"] or x["sha256"] != x["copy_after"] for x in receipt["inputs"].values()):
            receipt["status"] = "inconclusive"
            receipt["stop_reason"] = "input parity failed"
        save()
    print(receipt.get("metric"), receipt["status"], receipt.get("stop_reason"))
    return 0 if receipt["status"] != "inconclusive" else 1


if __name__ == "__main__":
    raise SystemExit(run(Path(sys.argv[1])))
