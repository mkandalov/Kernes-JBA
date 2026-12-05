"""End-to-end smoke tests for the MCP server and automatic Black Box logging."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from tools import server
from tools.blackbox.store import BlackBox
from tools.config import get_config

EXPECTED_TOOLS = {
    "service_status",
    "system_resources",
    "power_status",
    "read_logs",
    "git_history",
    "read_code",
    "read_config",
    "find_external_deps",
    "search_docs",
    "propose_patch",
    "run_command",
    "backup",
    "restore",
    "draft_incident_report",
    "verify_blackbox",
}


def test_mcp_server_registers_all_tools() -> None:
    tools = asyncio.run(server.mcp.list_tools())
    names = {t.name for t in tools}
    assert EXPECTED_TOOLS.issubset(names)


def test_server_s1_flow_logs_to_blackbox(workspace: Path) -> None:
    s_res = server.service_status("auth")
    assert s_res["ok"] is True
    assert s_res["data"]["services"][0]["status"] == "degraded"

    l_res = server.read_logs("auth", level="ERROR")
    assert l_res["ok"] is True
    assert l_res["sources"]

    d_res = server.find_external_deps("demo/fixtures/minimal/configs")
    assert d_res["ok"] is True
    assert "auth.cloud-idp.com" in d_res["data"]["unique_hosts"]

    kb_res = server.search_docs("local credential cache")
    assert kb_res["ok"] is True
    assert kb_res["sources"]

    # Every call above should have logged tool_call + tool_result to Black Box
    cfg = get_config()
    bb = BlackBox(cfg.blackbox_db)
    events = bb.list_events()
    assert len(events) == 8

    ver = server.verify_blackbox()
    assert ver["ok"] is True
    assert ver["data"]["valid"] is True
    assert ver["data"]["count"] == 8


def test_mcp_stdio_roundtrip(workspace: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent.parent
    server_script = str(repo_root / "tools" / "server.py")

    async def _run() -> tuple[set[str], dict]:
        params = StdioServerParameters(
            command=sys.executable,
            args=[server_script],
            env=dict(os.environ),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools_resp = await session.list_tools()
                names = {t.name for t in tools_resp.tools}
                call_resp = await session.call_tool("power_status", {})
                payload = json.loads(call_resp.content[0].text)
                return names, payload

    names, payload = asyncio.run(_run())
    assert EXPECTED_TOOLS.issubset(names)
    assert payload["ok"] is True
    assert payload["data"]["battery_percent"] == 35
    assert payload["sources"]

