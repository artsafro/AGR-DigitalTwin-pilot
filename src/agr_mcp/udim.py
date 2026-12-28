"""new-case: Adapter for the read-only vpm.build preview used by the CLI and MCP."""
from dt_ai.intake.vpm_udim_stage import OP, MaxUnavailable


def max_preview(scene: str, handles: list[int], options: dict, *, transport=None, store=None) -> tuple[dict, dict]:
    """The existing MCP v2 preview of vpm.build in the pinned open Max (same call as `agr_op_preview`)."""
    from agr_mcp import catalog as v2
    from agr_mcp.max_pipe import MaxError
    from agr_mcp.preview_store import PreviewStore

    cat = v2.Catalogue(v2.load_plan(), store or PreviewStore(), transport)
    try:
        out = cat.preview(OP, {"scene": scene, "handles": list(handles), "options": options})
    except MaxError as exc:
        if exc.payload:  # the bridge answered: Max ran and refused (scene_mismatch, stale, error)
            raise ValueError(f"max refused: {exc.args[0]}") from None
        raise MaxUnavailable(str(exc)) from None
    return out.result, out.meta
