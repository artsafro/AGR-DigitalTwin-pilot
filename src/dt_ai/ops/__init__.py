from functools import cache
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from dt_ai.ops.contour import rebuild_by_contour  # noqa: F401  (#338)


@cache
def load_mesh_quality_stage():
    """Load the repository-owned stage used by both public entry points."""
    path = Path(__file__).resolve().parents[3] / "tools/qa/mesh_quality_observe.py"
    spec = spec_from_file_location("agr_mesh_quality_observe", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load mesh-quality stage: {path}")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
