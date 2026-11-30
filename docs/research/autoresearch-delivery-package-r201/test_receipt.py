"""Round 201 receipt outcome rule on synthetic run dirs (no Blender, no fixtures)."""
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("receipt_r201", Path(__file__).with_name("receipt.py"))
receipt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receipt)


def _write(d: Path, tag: str, topo_local: bool, clear_left: int, drift: bool = False):
    sha = "a" * 64
    for r in (1, 2, 3):
        stages = [{"id": "V004", "status": "fail", "findings": [{"name": "topology defects", "status": "fail",
                                                                 "observed": "x"}]}]
        (d / f"official_{tag}_r{r}.json").write_text(json.dumps({"target_sha256": sha, "stages": stages}))
        total = 500 + (r if drift else 0)
        mesh = {"name": "M", "polygons": 10, "components": 2,
                "total": {"duplicates_and_self_intersections": total}, "official_total": total, "parity": True,
                "intra_self_intersections": 450 if topo_local else 0, "inter_self_intersections": 50 if topo_local else 500,
                "inter_share": 0.1, "best_component_local_total": 50 if topo_local else 500, "fails_v004_limit": True,
                "component_local_can_pass": topo_local}
        (d / f"decompose_{tag}_r{r}.json").write_text(json.dumps(
            {"zip_sha256": sha, "wall_s": 1.0, "members": [{"member": "a.fbx", "meshes": [mesh]}]}))
        (d / f"clearance_{tag}_r{r}.json").write_text(json.dumps(
            {"zip_sha256": sha, "wall_s": 1.0, "members": [{"member": "a.fbx", "official_status": "fail",
                                                            "parity": True, "left_after_best_per_piece": clear_left}]}))
    with (d / "series.log").open("a") as f:
        for r in (1, 2, 3):
            f.write(f"official_{tag}_r{r} rc=1 wall_ms=1000\n")


@pytest.mark.parametrize("topo_local,clear_left,drift,want", [
    (False, 7, False, "confirmed"), (True, 7, False, "refuted"), (False, 0, False, "refuted"),
    (False, 7, True, "inconclusive")])
def test_outcome(tmp_path, topo_local, clear_left, drift, want):
    for tag in receipt.TAGS:
        _write(tmp_path, tag, topo_local, clear_left, drift)
    rc = receipt.main(tmp_path, tmp_path / "out.json")
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert out["summary"]["H201"] == want
    assert rc == (1 if drift else 0)


def test_budget_stop_single_run_is_inconclusive(tmp_path):
    for tag in receipt.TAGS:
        _write(tmp_path, tag, False, 7)
    for kind in ("decompose", "clearance"):
        for r in (2, 3):
            (tmp_path / f"{kind}_starvpm_r{r}.json").unlink()
    receipt.main(tmp_path, tmp_path / "out.json")
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert out["summary"]["per_archive"] == {"starnpm": "confirmed", "starvpm": "inconclusive", "ac08npm": "confirmed"}
    assert out["archives"]["starvpm"]["topology"]["runs"] == 1
    assert out["summary"]["H201"] == "inconclusive"
