"""new-case: Regression checks for explicit, statically resolved repository imports."""
from pathlib import Path

from tools.architecture.import_graph import dependencies, cyclic_edges

ROOT = Path(__file__).resolve().parents[2]


def test_cycles_include_local_relative_imports_and_skip_typing_only(tmp_path):
    root = tmp_path / 'src/pkg'
    root.mkdir(parents=True)
    (root / '__init__.py').write_text('')
    (root / 'a.py').write_text('from . import b\nif TYPE_CHECKING:\n    from . import c\n')
    (root / 'b.py').write_text('def use():\n    from pkg.a import value\n')
    (root / 'c.py').write_text('import pkg.a\n')
    graph = dependencies(tmp_path)
    assert cyclic_edges(graph) == {('pkg.a', 'pkg.b'), ('pkg.b', 'pkg.a')}
    assert 'pkg.c' not in graph['pkg.a']


# Existing local import cycles in c6084464, excluding the three removed in this change.
# List directed edges so a new dependency inside a known group also fails.
KNOWN = {
    ("dt_ai.geometry.assemblies", "dt_ai.geometry.facade"),
    ("dt_ai.geometry.facade", "dt_ai.geometry.assemblies"),
    ("dt_ai.geometry.facade_system", "dt_ai.geometry.twin_review"),
    ("dt_ai.geometry.twin_assemblies", "dt_ai.geometry.facade_system"),
    ("dt_ai.geometry.twin_review", "dt_ai.geometry.twin_assemblies"),
    ("dt_ai.ops.inv_xview", "dt_ai.ops.inv_xview_fast"),
    ("dt_ai.ops.inv_xview_fast", "dt_ai.ops.inv_xview"),
    ("dt_ai.spec.mesh", "dt_ai.spec.openings"),
    ("dt_ai.spec.openings", "dt_ai.spec.mesh"),
    ("tools.architecture.call_chains", "tools.architecture.route_map"),
    ("tools.architecture.duplicate_guard", "tools.architecture.call_chains"),
    ("tools.architecture.duplicate_guard", "tools.architecture.route_map"),
    ("tools.architecture.route_map", "tools.architecture.duplicate_guard"),
    ("tools.windows.samples", "tools.windows.samples_state"),
    ("tools.windows.samples_state", "tools.windows.samples"),
    ("twinqa.evals.build_show", "twinqa.evals.graders"),
    ("twinqa.evals.capability", "twinqa.evals.pr_graders"),
    ("twinqa.evals.graders", "twinqa.evals.build_show"),
    ("twinqa.evals.graders", "twinqa.evals.capability"),
    ("twinqa.evals.graders", "twinqa.evals.pr_graders"),
    ("twinqa.evals.graders", "twinqa.evals.subagent_timebox"),
    ("twinqa.evals.pr_graders", "twinqa.evals.graders"),
    ("twinqa.evals.subagent_timebox", "twinqa.evals.graders"),
}


def test_repository_imports_have_no_new_cycles_or_reversed_boundaries():
    graph = dependencies(ROOT)
    assert not (cyclic_edges(graph) - KNOWN)
    for source, prefix in (
        ("dt_ai.intake.vpm_udim_stage", "agr_mcp"),
        ("dt_ai.core.models", "dt_ai.intake"),
        ("dt_ai.core.models", "dt_ai.spec"),
        ("dt_ai.core.models", "dt_ai.parts"),
        ("dt_ai.parts.floor_evidence", "dt_ai.intake"),
        ("adapters.max.agr_tools.seams_core", "tools"),
        ("adapters.max.agr_tools.course_grid_core", "tools"),
    ):
        assert not {target for target in graph[source]
                    if target == prefix or target.startswith(prefix + ".")}, source
