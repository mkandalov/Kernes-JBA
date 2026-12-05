"""Unified tool backend: real MCP stdio client (Tsimur's tools/server.py) + mock fallback."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any, Protocol

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult, PaginatedRequestParams

from .config import Settings

MUTATING_TOOLS: frozenset[str] = frozenset({
    "propose_patch",
    "run_command",
    "backup",
    "restore",
})

ALLOWED_TOOLS: frozenset[str] = MUTATING_TOOLS | frozenset({
    "service_status",
    "system_resources",
    "power_status",
    "read_logs",
    "git_history",
    "read_code",
    "read_config",
    "find_external_deps",
    "search_docs",
    "draft_incident_report",
})


class ToolsUnavailable(RuntimeError):
    """The local MCP tools server could not be reached or failed mid-call."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


class ToolBackend(Protocol):
    async def __aenter__(self) -> "ToolBackend": ...
    async def __aexit__(self, *args: object) -> None: ...
    async def list_tools(self) -> list[ToolSpec]: ...
    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


def _decode_mcp_result(result: CallToolResult) -> dict[str, Any]:
    data: Any = result.structuredContent
    # FastMCP wraps plain return values as {"result": <value>}
    if isinstance(data, dict) and set(data.keys()) == {"result"}:
        inner = data["result"]
        if isinstance(inner, str):
            try:
                data = json.loads(inner)
            except json.JSONDecodeError:
                data = {"text": inner}
        else:
            data = inner

    if data is None:
        blocks = [block.text for block in result.content if getattr(block, "type", None) == "text"]
        if len(blocks) == 1:
            try:
                data = json.loads(blocks[0])
            except json.JSONDecodeError:
                data = {"text": blocks[0]}
        else:
            data = {"text": blocks}

    if isinstance(data, dict) and {"ok", "data", "sources", "error"}.issubset(data.keys()):
        if result.isError and data.get("ok", True):
            data = {**data, "ok": False, "error": data.get("error") or "tool_failed"}
        return data

    if result.isError:
        return {"ok": False, "data": None, "sources": [], "error": str(data)}
    return {"ok": True, "data": data, "sources": [], "error": None}


class MCPToolClient:
    """Keeps one local Python MCP tools server process alive across ACP sessions."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._active = False
        self._task: asyncio.Task[None] | None = None
        self._ready: asyncio.Future[ClientSession | ToolsUnavailable] | None = None
        self._stop = asyncio.Event()

    async def __aenter__(self) -> "MCPToolClient":
        self._active = True
        return self

    async def __aexit__(self, *_: object) -> None:
        self._active = False
        self._stop.set()
        if self._task is not None:
            await self._task

    def _server_params(self) -> StdioServerParameters:
        script = self._settings.tools_script
        if not script.exists():
            raise ToolsUnavailable(f"MCP tools server script not found: {script}")
        python_bin = self._settings.tools_command or sys.executable
        env = {
            k: os.environ[k]
            for k in (
                "PATH",
                "PYTHONPATH",
                "DYZURNY_REPO_ROOT",
                "DYZURNY_FIXTURES_DIR",
                "DYZURNY_REPORTS_DIR",
            )
            if k in os.environ
        }
        env.setdefault("DYZURNY_REPO_ROOT", str(self._settings.repo_root))
        return StdioServerParameters(
            command=python_bin,
            args=[str(script)],
            cwd=self._settings.repo_root,
            env=env,
        )

    async def _run(
        self,
        params: StdioServerParameters,
        ready: asyncio.Future[ClientSession | ToolsUnavailable],
    ) -> None:
        try:
            async with stdio_client(params, errlog=sys.stderr) as (read, write):
                async with ClientSession(
                    read, write, read_timeout_seconds=timedelta(seconds=30)
                ) as session:
                    await session.initialize()
                    ready.set_result(session)
                    await self._stop.wait()
        except Exception as exc:
            if not ready.done():
                err = ToolsUnavailable(f"Could not start MCP tools server ({params.args}): {exc}")
                err.__cause__ = exc
                ready.set_result(err)

    async def _session(self) -> ClientSession:
        if not self._active:
            raise RuntimeError("Use MCPToolClient inside an async context manager.")
        if self._task is not None and self._stop.is_set():
            await asyncio.shield(self._task)
        if self._task is None or self._task.done():
            params = self._server_params()
            self._stop.clear()
            self._ready = asyncio.get_running_loop().create_future()
            self._task = asyncio.create_task(self._run(params, self._ready))
        assert self._ready is not None
        result = await asyncio.shield(self._ready)
        if isinstance(result, ToolsUnavailable):
            raise result
        return result

    def _disconnect(self, session: ClientSession) -> None:
        if self._ready is not None and self._ready.done() and self._ready.result() is session:
            self._stop.set()

    async def list_tools(self) -> list[ToolSpec]:
        session = await self._session()
        specs: list[ToolSpec] = []
        cursor: str | None = None
        seen: set[str] = set()
        try:
            while True:
                params = PaginatedRequestParams(cursor=cursor) if cursor is not None else None
                page = await session.list_tools(params=params)
                for tool in page.tools:
                    if tool.name in ALLOWED_TOOLS:
                        specs.append(
                            ToolSpec(
                                name=tool.name,
                                description=tool.description or "",
                                parameters=tool.inputSchema or {"type": "object", "properties": {}},
                            )
                        )
                cursor = page.nextCursor
                if cursor is None:
                    return specs
                if cursor in seen:
                    raise ValueError("MCP tools server repeated pagination cursor.")
                seen.add(cursor)
        except Exception as exc:
            self._disconnect(session)
            raise ToolsUnavailable(f"MCP list_tools failed: {exc}") from exc

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        session = await self._session()
        try:
            raw = await session.call_tool(
                name, arguments, read_timeout_seconds=timedelta(seconds=60)
            )
            return _decode_mcp_result(raw)
        except Exception as exc:
            self._disconnect(session)
            raise ToolsUnavailable(f"MCP call_tool({name}) failed: {exc}") from exc


def create_tool_backend(settings: Settings) -> ToolBackend:
    """Select real MCP server or fixture-backed mock according to settings.tools_mode."""
    from .mock_tools import MockToolBackend

    mode = settings.tools_mode
    if mode == "mock":
        return MockToolBackend(settings)
    if mode == "mcp":
        return MCPToolClient(settings)
    # "auto": use real MCP server if tools/server.py exists, else mock fallback
    if Path(settings.tools_script).exists():
        return MCPToolClient(settings)
    return MockToolBackend(settings)
