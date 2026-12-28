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


def test_repository_imports_have_no_cycles_or_reversed_boundaries():
    graph = dependencies(ROOT)
    assert not cyclic_edges(graph)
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
