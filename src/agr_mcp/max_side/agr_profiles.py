"""Compatibility entry point for building a profiled Max daemon server."""
import os

from ..profiles import (CLASSES, DEFAULT, DOCK_PROFILES, FILE, MARKUP, PROFILES,  # noqa: F401
                        allowed, filter_catalog, profile_of, tool_class)


def build_server(profile: str, **kw):
    """server.build_server with the profile applied (dev also turns AGR_MCP_UNSAFE on for its own catalogue)."""
    from .. import server
    from dt_ai.parts.gate1 import JOB_ENV

    profile = profile_of(value=profile)
    env = {"AGR_MCP_UNSAFE": "1"} if profile == "dev" else {}
    if JOB_ENV in os.environ:
        env[JOB_ENV] = os.environ[JOB_ENV]
    return server.build_server(env=env, profile=profile, **kw)
