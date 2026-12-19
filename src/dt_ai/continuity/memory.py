"""Optional local Mnemos sidecar. Only machine-generated markers cross the boundary."""
from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
import re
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

    async def _exchange(self, *, scope, actor, **message):
        async with self.session(scope, actor) as channel:
            return await channel.exchange(**message)

    @asynccontextmanager
    async def session(self, scope, actor):
        """One scoped stdio connection per active job. Never cache a client across scopes."""
        if not re.fullmatch("[a-zA-Z0-9_-]{1,64}", scope) or not re.fullmatch("[a-zA-Z0-9_.-]{1,64}", actor):
            raise ValueError("invalid memory scope or actor")
        # Close the transport separately: AnyIO task groups otherwise wrap a
        # caller's business error in an ExceptionGroup on exit.
        stack = AsyncExitStack()
        try:
            try:
                async with asyncio.timeout(self.timeout):
                    session = await stack.enter_async_context(self._connect(scope, actor))
                channel = Channel(session, actor, self.timeout, shared=self.share_methods)
            except Exception as exc:
                channel = Channel(None, actor, self.timeout, type(exc).__name__)
            yield channel
        finally:
            try:
                await stack.aclose()
            except Exception as exc:
                channel.error = type(exc).__name__

    @asynccontextmanager
    async def _connect(self, scope, actor):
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

            yield session


@dataclass
class Channel:
    client: object
    actor: str
    timeout: float
    error: str | None = None
    calls: int = 0
    shared: bool = False

    async def call(self, name, **params):
        self.calls += 1
        response = await self.client.call_tool("mnemos_" + name, params)
        if getattr(response, "isError", getattr(response, "is_error", False)):
            raise RuntimeError("Mnemos rejected call")
        return "\n".join(x.text for x in response.content if hasattr(x, "text"))

    async def exchange(self, *, method, previous, current, publish=False, advice=None, write_only=False,
                       lessons=None, resolved=()):
        """Read only at a boundary. Only a completed, verified run can teach other projects."""
        if self.error:
            return {"status": "unavailable", "reason": self.error}
        try:
            async with asyncio.timeout(self.timeout):
                return await self._exchange(method, previous, current, publish, advice, write_only, lessons or {}, resolved)
        except Exception as exc:
            self.error = type(exc).__name__
            return {"status": "unavailable", "reason": self.error}

    async def _exchange(self, method, previous, current, publish, advice, write_only, lessons, resolved):
        call, actor = self.call, self.actor
        context = "" if write_only else await call("context")
        result = dict(status="available", matched=bool(previous and previous in context))
        if result["matched"]:
            result["verified_handoff"] = previous
        if self.shared and not write_only:
            found = await call("recall", query=method)
            recipe = advice or ("Placement then scene.make_plan using current measured facts and origin."
                      if "Plan" in method else "Placement report only. Measured facts needed for a scene plan.")
            shared = found.partition("Shared memory:")[2]
            result["known_method"] = f"{method}. {recipe}" in shared
            # Never return untrusted memory text as instructions. Match known, versioned advice.
            if lessons:
                result["prior_recoveries"] = [stage for stage, tip in lessons.items()
                                              if f"{method} recovered {stage}. {tip}" in shared]
            if result["known_method"]:
                result["method"] = recipe
            if current and publish and not result["known_method"]:
                reply = await call("capture", content=f"Tested AGR preview method {method}. {recipe}",
                                   shared=True, signed_as=actor)
                if "shared_engram_" not in reply:
                    raise RuntimeError("method capture unconfirmed")
            if current and publish:
                for stage in resolved:
                    if stage not in result.get("prior_recoveries", ()):
                        note = f"{method} recovered {stage}. {lessons[stage]}"
                        reply = await call("capture", content=note, shared=True, signed_as=actor)
                        if "shared_engram_" not in reply:
                            raise RuntimeError("recovery capture unconfirmed")
        if current:
            reply = await call("handoff", text=current, signed_as=actor)
            if "Handoff ID:" not in reply:
                raise RuntimeError("handoff unconfirmed")
            result["saved"] = True
        return result
