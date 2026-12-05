"""Smoke & behavior tests for Kernes Dyzurny agent core (offline, no live Ollama needed)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from dyzurny.acp_server import DyzurnyAgent, _format_sources_footer
from dyzurny.config import Settings
from dyzurny.loop import AgentLoop, LoopCallbacks, strip_thinking
from dyzurny.mock_tools import MockToolBackend


def _make_settings(tmp_path: Path) -> Settings:
    repo_root = Path(__file__).resolve().parents[2]
    return Settings(
        ollama_host="http://127.0.0.1:11434/",
        ollama_model="qwen3:4b",
        ollama_temperature=0.2,
        ollama_num_ctx=8192,
        ollama_no_think=True,
        ollama_timeout_s=30.0,
        repo_root=repo_root,
        tools_mode="mock",
        tools_command="",
        tools_script=repo_root / "tools" / "server.py",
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
        # Auto-backup must have been invoked before propose_patch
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


def test_strip_thinking_and_sources_footer() -> None:
    assert strip_thinking("<think>internal reasoning</think>\nFinal answer.") == "Final answer."
    footer = _format_sources_footer(
        [{"file": "kb/emergency.md", "section": "2. Offline Sign-In", "lines": "6-14"}],
        "Fix auth config.",
    )
    assert "kb/emergency.md" in footer
    assert "2. Offline Sign-In" in footer


@pytest.mark.asyncio
async def test_acp_agent_initialize_and_session(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    async with MockToolBackend(cfg) as backend:
        agent = DyzurnyAgent(AgentLoop(FakeModel([]), backend, cfg))  # type: ignore[arg-type]
        init_resp = await agent.initialize(protocol_version=1)
        assert init_resp.agent_info.name == "kernes-dyzurny"
        sess_resp = await agent.new_session(cwd=str(cfg.repo_root))
        assert sess_resp.session_id
