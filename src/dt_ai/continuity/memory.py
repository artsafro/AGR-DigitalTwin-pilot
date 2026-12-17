"""Optional local Mnemos sidecar. Only machine-generated markers cross the boundary."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Mnemos:
    executable: Path
    store: Path
    share_methods: bool = False
    timeout: float = 20

    def exchange(self, **args):
        # Keep an unavailable optional dependency or broken MCP server off the critical path.
        try:
            return asyncio.run(asyncio.wait_for(self._exchange(**args), self.timeout))
        except Exception as exc:
            return {"status": "unavailable", "reason": type(exc).__name__}

    async def _exchange(self, *, scope, actor, method, previous, current):
        from mcp.client.session import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client

        if not self.executable.is_absolute() or not self.executable.is_file():
            raise FileNotFoundError("missing Mnemos executable")
        self.store.mkdir(mode=0o700, parents=True, exist_ok=True)
        env = dict(HOME=str(self.store), USERPROFILE=str(self.store), MNEMOS_AGENT_MODEL=actor,
                   MNEMOS_SHARED_MEMORY="on" if self.share_methods else "off",
                   MNEMOS_SHARED_MEMORY_DB=str(self.store / "methods.db"),
                   PATH=os.pathsep.join([str(self.executable.parent), os.defpath]))
        params = StdioServerParameters(command=str(self.executable), cwd=str(self.store), env=env,
            args=["serve", "--mode", "simple", "--db-path", str(self.store / (scope + ".db")),
                  "--person-id", "local", "--agent-id", "agr-" + scope, "--project-scope", scope])
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()

            async def call(name, **params):
                response = await session.call_tool("mnemos_" + name, params)
                if getattr(response, "isError", getattr(response, "is_error", False)):
                    raise RuntimeError("Mnemos rejected call")
                return "\n".join(x.text for x in response.content if hasattr(x, "text"))

            context = await call("context")
            result = dict(status="available", matched=bool(previous and previous in context))
            if result["matched"]:
                result["verified_handoff"] = previous
            if self.share_methods:
                found = await call("recall", query=method)
                recipe = ("Placement then scene.make_plan using current measured facts and origin."
                          if "Plan" in method else "Placement report only. Measured facts needed for a scene plan.")
                result["known_method"] = f"{method}. {recipe}" in found.partition("Shared memory:")[2]
                if result["known_method"]:
                    result["method"] = recipe
                if current and not result["known_method"]:
                    reply = await call("capture", content=f"Tested AGR preview method {method}. {recipe}",
                                       shared=True, signed_as=actor)
                    if "shared_engram_" not in reply:
                        raise RuntimeError("method capture unconfirmed")
            if current:
                reply = await call("handoff", text=current, signed_as=actor)
                if "Handoff ID:" not in reply:
                    raise RuntimeError("handoff unconfirmed")
                result["saved"] = True
            return result
