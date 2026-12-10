"""Intake: "study the sources" (historical: archive/2026-11:docs/HARNESS_PLAN.md §15)."""


def drawing_method():
    """Locate the worktree's body method from installed CLI/MCP console scripts."""
    import sys
    from pathlib import Path

    root = str(Path(__file__).resolve().parents[3])
    if root not in sys.path:
        sys.path.insert(0, root)
    from tools.methods.body import dxf_intake

    return dxf_intake
