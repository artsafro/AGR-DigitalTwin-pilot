"""#2141: AI Council map fixes (week of 2026-11-30) - UCX construction, shared gap ref, FBX dump docstring.

Documentation/map contracts only; no runtime behavior, import flag, validator or DCC changes. Pins:
- `contexts.yaml#ucx-build` = `src/dt_ai/geometry/ucx_build.py::build` via `tools/blender/ucx_build.py` [D329] [D330]
  [D440] [D441]: Main `section-boxes` default (ucx_variants + ucx_seat), selectable `kernel-boxes`, Ground
  `build_ground` without the OKS default; distinct from `ucx10_core.plan` gap work and V010 acceptance; never the
  Max panel builder `ucx_core.build`. Every mapped function exists in the owner.
- `ground-contexts.yaml#ucx` takes owner/owner_ru/functions from `vpm-oks-contexts.yaml#ucx` via `ref:` and keeps its
  layout, handoff limitation and Vatutino history local; no duplicate row is inherited or counted twice.
- `ucx10_core` uses only hull helpers of `ucx_core.py` (not its panel builders); the map says so.
- `tools/blender/ucx_mesh_dump.py` docstring: bake_space_transform=True like the `baked_transforms` probe of
  `fbx_readback.py`, not its ordinary import; import calls themselves unchanged.

Pattern: n/a | new-case: architecture map and docstring regression test (#2141).
"""
import ast
import copy
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "architecture"))
import duplicate_guard as guard  # noqa: E402
import mini_yaml  # noqa: E402
import route_map  # noqa: E402

UCX10 = "adapters/max/agr_tools/ucx10_core.py"


def _raw_maps():
    return {name: mini_yaml.load(ROOT / rel) for name, rel in route_map.context_maps().items()}


def _ctx(cmap, cid):
    found = [c for c in cmap["contexts"] if c["id"] == cid]
    assert len(found) == 1, cid
    return found[0]


def _defs(rel):
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    return {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


@pytest.fixture(scope="module")
def resolved():
    return route_map.load_context_maps(ROOT)


# ---- AC 1: UCX construction ownership
def test_ucx_build_context_names_real_cli_path_and_roles(resolved):
    ctx = _ctx(resolved["contexts"], "ucx-build")
    assert ctx["owner"] == "src/dt_ai/geometry/ucx_build.py"
    names = [f["name"] for f in ctx["functions"]]
    assert names == ["build", "build_sections", "build_main", "build_ground"]
    assert set(names) <= _defs(ctx["owner"])  # every mapped function exists in the owner
    text = ctx["owner_ru"]
    for token in ("D329", "D330", "D440", "D441", "src/dt_ai/geometry/ucx_command.py", "tools/blender/ucx_build.py",
                  "section-boxes", "kernel-boxes", "tools/methods/ucx/ucx_variants.py::section_boxes",
                  "src/dt_ai/geometry/ucx_seat.py::seat_boxes", "build_ground", "OKS-дефолт к Ground не относится",
                  "ucx10_core.plan", "V010", "adapters/max/agr_tools/ucx_core.py::build"):
        assert token in text, token
    assert "СРЕDА" not in text and "-> build_main;" not in text  # the stale build_main-only wording is gone
    assert "только для Main" in next(f["contract"] for f in ctx["functions"] if f["name"] == "build")
    # the named dependencies exist in code
    assert "section_boxes" in _defs("tools/methods/ucx/ucx_variants.py")
    assert "seat_boxes" in _defs("src/dt_ai/geometry/ucx_seat.py")
    src = (ROOT / "src/dt_ai/geometry/ucx_build.py").read_text(encoding="utf-8")
    assert 'DEFAULT_MAIN_METHOD = "section-boxes"' in src
    assert '"method= is for the Main target only"' in src  # Ground never takes the OKS default


def test_vpm_and_ground_ucx_reference_canonical_builder_without_oks_default_on_ground(resolved):
    for name in ("vpm-contexts", "ground-contexts"):
        text = _ctx(resolved[name], "ucx")["owner_ru"]
        for token in ("contexts.yaml#ucx-build", "src/dt_ai/geometry/ucx_build.py::build",
                      "tools/blender/ucx_build.py", "section-boxes", "kernel-boxes", "build_ground",
                      "OKS-дефолт к Ground не относится", "V010", "plan"):
            assert token in text, (name, token)
    # the referenced id exists exactly once in contexts.yaml
    _ctx(resolved["contexts"], "ucx-build")


# ---- AC 2: one gap source, local ledgers, ucx_core distinction
def test_ground_ucx_resolves_shared_contract_and_keeps_local_fields():
    raw = _raw_maps()
    g = _ctx(raw["ground-contexts"], "ucx")
    src = _ctx(raw["vpm-contexts"], "ucx")
    assert g["ref"] == "vpm-oks-contexts.yaml#ucx"
    assert "owner_ru" not in g and "functions" not in g
    assert g["owner"] == src["owner"] == UCX10  # raw copy kept for duplicate_guard only; must equal the source
    assert g["grid"] == "3/3" and "OBJ сборщика не подключён" in g["isolated_ru"]
    assert g["ru"] != src["ru"]

    probe = copy.deepcopy(raw)  # mutate the source: owner fields follow it, local fields do not
    s = _ctx(probe["vpm-contexts"], "ucx")
    s.update(owner="synthetic/gap_owner.py", owner_ru="синтетика",
             functions=[{"name": "synthetic_plan", "contract": "a -> b"}], grid="9/9", isolated_ru="src only")
    out = route_map.resolve_context(g, probe)
    assert out["owner"] == "synthetic/gap_owner.py" and out["owner_ru"] == "синтетика"
    assert [f["name"] for f in out["functions"]] == ["synthetic_plan"]
    assert out["grid"] == "3/3" and out["isolated_ru"] == g["isolated_ru"] and out["ru"] == g["ru"]
    assert [d["at"] for d in out["duplicates"]] == ["jobs/VATUTINO-SITE/assemble_delivery.py:25"]


def test_ucx_duplicate_ledgers_not_inherited_or_counted_twice(resolved):
    v = [d["at"] for d in _ctx(resolved["vpm-contexts"], "ucx")["duplicates"]]
    g = [d["at"] for d in _ctx(resolved["ground-contexts"], "ucx")["duplicates"]]
    assert v == ["jobs/KPP1/scripts/vpm_ucx.py:50", "jobs/PSU275/scripts/vpm_ucx.py:45"]
    assert g == ["jobs/VATUTINO-SITE/assemble_delivery.py:25"]
    for label, maps in (("raw", guard.load_maps(ROOT)), ("resolved", resolved)):
        rows = [(r.map, r.at) for r in guard.rows_of(maps) if r.owner == UCX10]
        assert rows == [("vpm-contexts", v[0]), ("vpm-contexts", v[1]), ("ground-contexts", g[0])], label
        assert len(rows) == len(set(r[1] for r in rows)), label


def test_ref_without_local_duplicates_would_inherit_source_ledger():
    """Witness for why Ground keeps its own `duplicates`: dropping it would inherit (and double-count) VPM rows."""
    raw = _raw_maps()
    g = {k: v for k, v in _ctx(raw["ground-contexts"], "ucx").items() if k != "duplicates"}
    out = route_map.resolve_context(g, raw)
    assert [d["at"] for d in out["duplicates"]] == [d["at"] for d in _ctx(raw["vpm-contexts"], "ucx")["duplicates"]]


@pytest.mark.parametrize("ref", ["", "vpm-oks-contexts.yaml#", "vpm-oks-contexts.yaml#no-such-id",
                                 "nope.yaml#ucx", "../vpm-oks-contexts.yaml#ucx"])
def test_bad_ref_fails_closed(ref):
    raw = _raw_maps()
    g = dict(_ctx(raw["ground-contexts"], "ucx"), ref=ref)
    with pytest.raises(route_map.SchemaError):
        route_map.resolve_context(g, raw)


def test_gap_context_separates_hull_helpers_from_max_panel_builders(resolved):
    ctx = _ctx(resolved["vpm-contexts"], "ucx")
    assert ctx["owner"] == UCX10
    assert {"piece", "separation", "plan"} <= {f["name"] for f in ctx["functions"]} <= _defs(UCX10)
    text = ctx["owner_ru"]
    for token in ("adapters/max/agr_tools/ucx_core.py", "_hull_core", "convexity", "accept_hull_volume",
                  "не дубль", "панельные построители", "не вызывает"):
        assert token in text, token
    # code facts behind the wording: ucx10_core reaches ucx_core only through _hull_core helpers
    src10 = (ROOT / UCX10).read_text(encoding="utf-8")
    assert set(re.findall(r"_hull_core\(\)\.(\w+)", src10)) == {"convexity", "accept_hull_volume"}
    assert {"build", "publish", "convexity", "accept_hull_volume"} <= _defs("adapters/max/agr_tools/ucx_core.py")
    cmd = (ROOT / "src/dt_ai/geometry/ucx_command.py").read_text(encoding="utf-8")
    assert "ucx_core.py" not in cmd.replace("ucx10_core.py", "")  # the CLI never loads the panel module
    for name, cmap in resolved.items():  # ucx_core.py is not filed as a duplicate anywhere
        for c in cmap["contexts"]:
            assert all("agr_tools/ucx_core.py" not in d["at"] for d in c.get("duplicates", [])), (name, c["id"])


# ---- AC 3: ucx_mesh_dump.py docstring
def test_ucx_mesh_dump_docstring_matches_baked_probe_not_ordinary_readback():
    dump = (ROOT / "tools/blender/ucx_mesh_dump.py").read_text(encoding="utf-8")
    rb = (ROOT / "tools/blender/fbx_readback.py").read_text(encoding="utf-8")
    doc = ast.get_docstring(ast.parse(dump)) or ""
    for token in ("bake_space_transform=True", "`baked_transforms` probe", "tools/blender/fbx_readback.py",
                  "not its ordinary readback import"):
        assert token in doc, token
    assert "Import as `tools/blender/fbx_readback.py`" not in doc
    # the import calls themselves are unchanged (docstring-only scope)
    assert dump.count("bpy.ops.import_scene.fbx(") == 1
    assert "bpy.ops.import_scene.fbx(filepath=str(src), bake_space_transform=True, use_image_search=False)" in dump
    assert "bpy.ops.import_scene.fbx(filepath=str(source), use_image_search=False)" in rb
    assert "bpy.ops.import_scene.fbx(filepath=str(path), bake_space_transform=True, use_image_search=False)" in rb
