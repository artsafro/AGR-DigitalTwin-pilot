"""new-case: Regression checks for explicit, statically resolved repository imports."""
import ast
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


def test_shared_readers_and_geometry_use_public_interfaces():
    """Check the reviewed production consumers. Benchmarks and mutation probes are separate."""
    consumers = {
        "adapters/max/agr_tools/export_core.py": {"twinqa.fbx_header"},
        "tools/qa/validate_package.py": {"twinqa.fbx_header"},
        "tools/blender/ground_json_to_fbx.py": {"adapters.max.agr_tools.export_meta"},
        "src/dt_ai/cli/export_readback.py": {"dt_ai.procedure", "dt_ai.intake.material_ids"},
        "src/dt_ai/cli/uv_phase.py": {"dt_ai.intake.facade"},
        "src/dt_ai/geometry/ground_cake.py": {"twinqa.geometry.topology", "twinqa.geometry.mesh"},
        "src/dt_ai/geometry/ground_texel.py": {"twinqa.scene"},
        "src/dt_ai/intake/facade_ifc.py": {"dt_ai.geometry.facade"},
        "tools/methods/methods_metrics.py": {"dt_ai.geometry.ucx_build", "twinqa.scene"},
        "tools/qa/roof_parapet_seam.py": {"twinqa.look"},
    }
    violations = []
    for path, owners in consumers.items():
        tree = ast.parse((ROOT / path).read_bytes(), filename=path)
        aliases = set(owners)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and not node.level:
                for item in node.names:
                    if node.module in owners and item.name.startswith("_"):
                        violations.append((path, node.lineno, item.name))
                    if f"{node.module}.{item.name}" in owners:
                        aliases.add(item.asname or item.name)
            elif isinstance(node, ast.Import):
                aliases.update(item.asname for item in node.names if item.name in owners and item.asname)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr.startswith("_") and ast.unparse(node.value) in aliases:
                violations.append((path, node.lineno, node.attr))
    assert not violations, violations
