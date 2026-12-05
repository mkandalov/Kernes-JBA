"""Smoke & behavior tests for Kernes Dyzurny agent core (offline, no live Ollama needed)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from acp.schema import (
    AllowedOutcome,
    FileEditToolCallContent,
    RequestPermissionResponse,
    TextContentBlock,
)

from dyzurny.acp_server import DyzurnyAgent, _format_sources_footer
from dyzurny.config import Settings
from dyzurny.diff_preview import build_patch_preview
from dyzurny.loop import AgentLoop, LoopCallbacks, strip_thinking
from dyzurny.mcp_client import MCPToolClient
from dyzurny.mock_tools import MockToolBackend


def _make_settings(tmp_path: Path, *, tools_mode: str = "mock", tools_script: Path | None = None) -> Settings:
    repo_root = Path(__file__).resolve().parents[2]
    return Settings(
        ollama_host="http://127.0.0.1:11434/",
        ollama_model="qwen3:4b",
        ollama_temperature=0.2,
        ollama_num_ctx=8192,
        ollama_no_think=True,
        ollama_timeout_s=30.0,
        repo_root=repo_root,
        tools_mode=tools_mode,
        tools_command=sys.executable,
        tools_script=tools_script or (repo_root / "tools" / "server.py"),
        fixtures_dir=repo_root / "demo" / "fixtures" / "minimal",
        reports_dir=tmp_path / "reports",
        max_tool_rounds=8,
        max_calls_per_round=4,
        max_result_bytes=6000,
    )


class FakeModel:
    """Deterministic scripted LLM to verify tool calling, permission, and auto-backup."""

    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self._responses = list(responses)
        self.calls: list[list[dict[str, Any]]] = []

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        no_think: bool | None = None,
    ) -> dict[str, Any]:
        self.calls.append(list(messages))
        return self._responses.pop(0)


class FakeACPClient:
    """Captures session_update and request_permission calls from DyzurnyAgent."""

    def __init__(self, approve: bool = True) -> None:
        self.approve = approve
        self.updates: list[Any] = []
        self.permission_requests: list[Any] = []

    async def session_update(self, session_id: str, update: Any) -> None:
        self.updates.append((session_id, update))

    async def request_permission(self, session_id: str, tool_call: Any, options: Any) -> RequestPermissionResponse:
        self.permission_requests.append((session_id, tool_call, options))
        option_id = "allow" if self.approve else "deny"
        return RequestPermissionResponse(outcome=AllowedOutcome(outcome="selected", option_id=option_id))


@pytest.mark.asyncio
async def test_mock_backend_reads_s1_fixtures(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    async with MockToolBackend(cfg) as backend:
        specs = await backend.list_tools()
        assert len(specs) == 14

        svc = await backend.call_tool("service_status", {"service": "auth"})
        assert svc["ok"] is True
        assert svc["data"]["services"][0]["status"] == "degraded"

        logs = await backend.call_tool("read_logs", {"service": "auth", "level": "ERROR"})
        assert logs["ok"] is True
        assert logs["data"]["counts"]["ERROR"] == 3
        assert logs["sources"]

        deps = await backend.call_tool("find_external_deps", {})
        assert deps["data"]["external_dependencies"][0]["host"] == "auth.cloud-idp.com"

        docs = await backend.call_tool("search_docs", {"query": "offline sign-in identity"})
        assert docs["ok"] is True
        assert docs["data"]["matches"]
        assert "emergency.md" in docs["sources"][0]["file"]


@pytest.mark.asyncio
async def test_loop_enforces_permission_and_auto_backup(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    model = FakeModel([
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"function": {"name": "read_logs", "arguments": {"service": "auth"}}},
                {"function": {"name": "search_docs", "arguments": {"query": "offline sign-in"}}},
            ],
        },
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "function": {
                        "name": "propose_patch",
                        "arguments": {
                            "path": "config/auth.yaml",
                            "diff": "-auth_mode: cloud_idp\n+auth_mode: local_cache",
                            "reason": "Switch to local cache per emergency.md §2",
                        },
                    }
                }
            ],
        },
        {
            "role": "assistant",
            "content": "Switched auth to local_cache per [demo/fixtures/minimal/kb/emergency.md § 2].",
        },
    ])

    permission_prompts: list[str] = []

    async def approve(call_id: str, title: str, args: dict[str, Any]) -> bool:
        permission_prompts.append(title)
        return True

    async with MockToolBackend(cfg) as backend:
        loop = AgentLoop(model, backend, cfg)  # type: ignore[arg-type]
        result = await loop.run_turn(
            "Doctors cannot log in!",
            [],
            LoopCallbacks(request_permission=approve),
        )

        assert result.tool_calls_count == 3
        assert len(permission_prompts) == 1
        assert "propose_patch" in permission_prompts[0]
        assert len(backend._snapshots) == 1
        assert len(backend._applied_patches) == 1
        assert any("emergency.md" in s["file"] for s in result.sources)


@pytest.mark.asyncio
async def test_loop_blocks_rejected_mutation(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    model = FakeModel([
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "function": {
                        "name": "run_command",
                        "arguments": {
                            "cmd": "docker compose restart auth",
                            "reason": "Restart auth",
                        },
                    }
                }
            ],
        },
        {"role": "assistant", "content": "Understood, command was not executed."},
    ])

    async def reject(call_id: str, title: str, args: dict[str, Any]) -> bool:
        return False

    async with MockToolBackend(cfg) as backend:
        loop = AgentLoop(model, backend, cfg)  # type: ignore[arg-type]
        result = await loop.run_turn(
            "Restart auth",
            [],
            LoopCallbacks(request_permission=reject),
        )
        assert "not executed" in result.answer
        assert len(backend._snapshots) == 0


def test_patch_preview_renders_before_and_after_diff(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    content, locations = build_patch_preview(
        {
            "path": "config/auth.yaml",
            "diff": (
                "-auth_mode: cloud_idp\n"
                "-allow_offline_fallback: false\n"
                "+auth_mode: local_cache\n"
                "+allow_offline_fallback: true\n"
            ),
        },
        cfg,
    )
    assert len(content) == 1
    assert isinstance(content[0], FileEditToolCallContent)
    assert "auth_mode: cloud_idp" in (content[0].old_text or "")
    assert "auth_mode: local_cache" in content[0].new_text
    assert "allow_offline_fallback: true" in content[0].new_text
    assert locations and locations[0].path.endswith("config/auth.yaml")


@pytest.mark.asyncio
async def test_acp_full_turn_sends_colored_diff_in_permission_prompt(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    model = FakeModel([
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "function": {
                        "name": "propose_patch",
                        "arguments": {
                            "path": "config/auth.yaml",
                            "diff": "-auth_mode: cloud_idp\n+auth_mode: local_cache",
                            "reason": "Offline fallback",
                        },
                    }
                }
            ],
        },
        {"role": "assistant", "content": "Patch applied."},
    ])
    fake_client = FakeACPClient(approve=True)

    async with MockToolBackend(cfg) as backend:
        agent = DyzurnyAgent(AgentLoop(model, backend, cfg), cfg)  # type: ignore[arg-type]
        agent.on_connect(fake_client)  # type: ignore[arg-type]
        sess = await agent.new_session(cwd=str(cfg.repo_root))
        resp = await agent.prompt(
            sess.session_id,
            [TextContentBlock(type="text", text="Fix auth for offline mode")],
        )
        assert resp.stop_reason == "end_turn"
        assert len(fake_client.permission_requests) == 1
        _, tool_call_update, options = fake_client.permission_requests[0]
        assert tool_call_update.content
        assert isinstance(tool_call_update.content[0], FileEditToolCallContent)
        assert "local_cache" in tool_call_update.content[0].new_text
        assert [o.option_id for o in options] == ["allow", "deny"]


@pytest.mark.asyncio
async def test_draft_nis2_report_writes_file(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    async with MockToolBackend(cfg) as backend:
        res = await backend.call_tool(
            "draft_incident_report",
            {"format": "nis2", "content": "# NIS2 Early Warning\n- Cause: uplink outage"},
        )
        assert res["ok"] is True
        saved = Path(res["data"]["path"])
        if not saved.is_absolute():
            saved = cfg.repo_root / saved
        assert saved.exists()
        assert "NIS2 Early Warning" in saved.read_text(encoding="utf-8")


def test_install_acp_merges_without_overwriting_other_agents(tmp_path: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from install_acp import install_acp

    acp_file = tmp_path / "acp.json"
    acp_file.write_text(json.dumps({"agent_servers": {"Existing": {"command": "echo"}}}), encoding="utf-8")
    install_acp(acp_file, Path(__file__).resolve().parents[2], "http://10.0.0.5:11434", "qwen3:30b-a3b", "auto")
    parsed = json.loads(acp_file.read_text(encoding="utf-8"))
    assert "Existing" in parsed["agent_servers"]
    entry = parsed["agent_servers"]["Kernes Dyzurny"]
    assert entry["env"]["OLLAMA_HOST"] == "http://10.0.0.5:11434"
    assert entry["env"]["OLLAMA_MODEL"] == "qwen3:30b-a3b"


def test_strip_thinking_and_sources_footer() -> None:
    assert strip_thinking("<think>internal reasoning</think>\nFinal answer.") == "Final answer."
    footer = _format_sources_footer(
        [{"file": "kb/emergency.md", "section": "2. Offline Sign-In", "lines": "6-14"}],
        "Fix auth config.",
    )
    assert "kb/emergency.md" in footer
    assert "2. Offline Sign-In" in footer


@pytest.mark.asyncio
async def test_real_stdio_mcp_client_handshake(tmp_path: Path) -> None:
    """Verify MCPToolClient communicates over real stdio with a Python FastMCP server."""
    dummy_server = tmp_path / "dummy_mcp_server.py"
    dummy_server.write_text(
        "import json\n"
        "from mcp.server.fastmcp import FastMCP\n"
        "mcp = FastMCP('dummy-ops')\n"
        "@mcp.tool()\n"
        "def power_status() -> str:\n"
        "    return json.dumps({'ok': True, 'data': {'battery_percent': 42}, 'sources': [], 'error': None})\n"
        "if __name__ == '__main__':\n"
        "    mcp.run(transport='stdio')\n",
        encoding="utf-8",
    )
    cfg = _make_settings(tmp_path, tools_mode="mcp", tools_script=dummy_server)
    async with MCPToolClient(cfg) as client:
        tools = await client.list_tools()
        assert [t.name for t in tools] == ["power_status"]
        res = await client.call_tool("power_status", {})
        assert res["ok"] is True
        assert res["data"]["battery_percent"] == 42
