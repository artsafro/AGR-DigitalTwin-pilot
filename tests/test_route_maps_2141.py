"""UCX ownership and reader documentation contracts; no native DCC execution.

Pattern: n/a | new-case: UCX route-map ownership regression (#2141).
"""
import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT / "docs/architecture"
sys.path.insert(0, str(ROOT / "tools/architecture"))
import route_map  # noqa: E402

BUILDER = "src/dt_ai/geometry/ucx_build.py"
GAPS = "adapters/max/agr_tools/ucx10_core.py"
VATUTINO = "jobs/VATUTINO-SITE/assemble_delivery.py:25"
KPP1 = "jobs/KPP1/scripts/vpm_ucx.py:50"
PSU = "jobs/PSU275/scripts/vpm_ucx.py:45"


def _context(cmap, cid):
    return next(row for row in cmap["contexts"] if row["id"] == cid)


@pytest.mark.parametrize("name,target,other", [("vpm-oks", "Main", "Ground"), ("ground", "Ground", "Main")])
def test_ucx_route_renders_canonical_builder_and_profile_scope(name, target, other):
    maps = route_map.load_context_maps(ROOT)
    route = "ground-route" if name == "ground" else "vpm-route"
    events = route_map.load_routes(ROOT)[route]
    cmap = maps[route_map.ROUTE_MAP_OF[route]]
    builder = _context(cmap, "ucx-build")
    canonical = _context(maps["contexts"], "ucx-build")
    for field in ("owner", "owner_ru", "functions"):
        assert builder[field] == canonical[field]
    assert builder["owner"] == BUILDER
    assert [func["name"] for func in builder["functions"]] == ["build"]
    assert target in builder["ru"] and other not in builder["ru"]
    stage = next(row for row in events["stages"] if row["id"] == "ucx")
    assert {"D440", "D441"}.intersection(stage["rules"]) == ({"D440", "D441"} if target == "Main" else set())
    rendered = route_map.owners_markdown(events, cmap, maps)
    assert rendered == (ARCH / f"{name}-route-owners.md").read_text(encoding="utf-8")
    builder_row = next(line for line in rendered.splitlines() if line.startswith(f"| {builder['ru']} |"))
    for term in (BUILDER, "tools/blender/ucx_build.py", "section-boxes", "kernel-boxes", "ucx_variants.py", "ucx_seat.py"):
        assert term in builder_row
    assert "Только Main: по умолчанию section-boxes" in builder_row
    assert "V010" in rendered and "fbx_readback.py" in rendered


def test_gap_reference_preserves_local_ledgers_and_unique_counts():
    maps = route_map.load_context_maps(ROOT)
    ground = _context(maps["ground-contexts"], "ucx")
    vpm = _context(maps["vpm-contexts"], "ucx")
    assert ground["ref"] == "vpm-oks-contexts.yaml#ucx"
    assert ground["owner"] == vpm["owner"] == GAPS
    assert ground["owner_ru"] == vpm["owner_ru"]
    assert all(term in vpm["owner_ru"] for term in ("ucx_core.py", "convexity", "_convex_hull", "V010"))
    assert ground["functions"] == vpm["functions"]
    assert [func["name"] for func in vpm["functions"]] == ["piece", "separation", "plan"]
    assert ground["grid"] == "3/3" and "OBJ сборщика не подключён" in ground["isolated_ru"]
    assert [(row["at"], row["status"]) for row in ground["duplicates"]] == [(VATUTINO, "historical")]
    assert [(row["at"], row["status"]) for row in vpm["duplicates"]] == [(KPP1, "own-duty"), (PSU, "own-duty")]
    assert not any(row.get("duplicates") for name in ("ground-route", "vpm-route")
                   for row in route_map.load_routes(ROOT)[name]["local_contexts"] if row["id"] == "ucx")
    guard = route_map.duplicate_guard
    rows = guard.rows_of(maps)
    raw_rows = guard.rows_of(guard.load_maps(ROOT))
    for at in (VATUTINO, KPP1, PSU):
        assert sum(row.owner == GAPS and row.at == at for row in rows) == 1
        assert [row for row in raw_rows if row.at == at] == [row for row in rows if row.at == at]
        # The generated ledger is a repository-wide roll-up by owner, not a local declaration.
        for name in ("ground", "vpm-oks"):
            assert (ARCH / f"{name}-route-owners.md").read_text(encoding="utf-8").count(f"`{at}`") == 1


def test_ucx_dump_documentation_distinguishes_baked_probe_from_ordinary_import():
    dump, readback = (ast.parse((ROOT / "tools/blender" / name).read_text(encoding="utf-8"))
                      for name in ("ucx_mesh_dump.py", "fbx_readback.py"))

    def bake_args(tree):
        return [next((ast.literal_eval(kw.value) for kw in call.keywords
                      if kw.arg == "bake_space_transform"), None)
                for call in ast.walk(tree)
                if isinstance(call, ast.Call) and ast.unparse(call.func) == "bpy.ops.import_scene.fbx"]

    readback_functions = {node.name: node for node in readback.body if isinstance(node, ast.FunctionDef)}
    assert bake_args(dump) == [True]
    assert bake_args(readback_functions["baked_transforms"]) == [True]
    assert bake_args(readback_functions["structural_readback"]) == [None]
    assert bake_args(readback_functions["uv_input_readback"]) == [None]
    doc = ast.get_docstring(dump) or ""
    assert "bake_space_transform=True" in doc
    assert "baked probe" in doc and "not its ordinary import" in doc
