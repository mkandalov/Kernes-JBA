"""JetBrains Air ACP (stdio) entry point for Kernes Dyzurny."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import httpx
from acp import (
    PROTOCOL_VERSION,
    Client,
    RequestError,
    run_agent,
    start_tool_call,
    update_agent_message,
    update_tool_call,
)
from acp.schema import (
    AgentCapabilities,
    AllowedOutcome,
    Implementation,
    InitializeResponse,
    NewSessionResponse,
    PermissionOption,
    PromptCapabilities,
    PromptResponse,
    TextContentBlock,
    ToolCallUpdate,
)

from . import __version__
from .config import Settings
from .diff_preview import build_patch_preview
from .loop import AgentLoop, LoopCallbacks, ModelUnavailable, MutationUnconfirmed, OllamaClient
from .mcp_client import ToolBackend, ToolsUnavailable, create_tool_backend

LOG = logging.getLogger(__name__)


@dataclass
class SessionState:
    messages: list[dict[str, Any]] = field(default_factory=list)
    active: asyncio.Task[PromptResponse] | None = None


def _extract_prompt_text(blocks: list[Any]) -> str:
    parts = [block.text for block in blocks if isinstance(block, TextContentBlock)]
    return "\n".join(parts).strip()


def _format_sources_footer(sources: list[dict[str, str]], answer: str) -> str:
    if not sources:
        return answer
    missing = [
        src for src in sources if src.get("file") and src["file"] not in answer
    ]
    if not missing:
        return answer
    lines = ["\n\n---\n**Local sources consulted:**"]
    for src in missing[:8]:
        file_ref = src.get("file", "")
        section = src.get("section", "")
        line_range = src.get("lines", "")
        label = f"`{file_ref}`"
        if section:
            label += f" § {section}"
        if line_range:
            label += f" (L{line_range})"
        lines.append(f"- {label}")
    return answer + "\n".join(lines)


class DyzurnyAgent:
    """ACP agent connecting JetBrains IDE (Air) to the local Ollama + MCP ops loop."""

    def __init__(self, loop: AgentLoop, settings: Settings | None = None) -> None:
        self._loop = loop
        self._settings = settings or Settings.from_env()
        self._sessions: dict[str, SessionState] = {}
        self.connection: Client

    def on_connect(self, conn: Client) -> None:
        self.connection = conn

    async def initialize(self, protocol_version: Any, **kwargs: Any) -> InitializeResponse:
        return InitializeResponse(
            protocol_version=PROTOCOL_VERSION,
            agent_capabilities=AgentCapabilities(
                prompt_capabilities=PromptCapabilities(image=False),
            ),
            agent_info=Implementation(
                name="kernes-dyzurny",
                title="Kernes Dyżurny",
                version=__version__,
            ),
        )

    async def new_session(self, cwd: str, **kwargs: Any) -> NewSessionResponse:
        session_id = str(uuid4())
        self._sessions[session_id] = SessionState()
        return NewSessionResponse(session_id=session_id)

    async def cancel(self, session_id: str, **kwargs: Any) -> None:
        session = self._sessions.get(session_id)
        if session and session.active:
            session.active.cancel()

    async def prompt(self, session_id: str, prompt: list[Any], **kwargs: Any) -> PromptResponse:
        session = self._sessions.get(session_id)
        if session is None or session.active is not None:
            raise RequestError.invalid_params({"sessionId": session_id})
        session.active = asyncio.create_task(self._run_turn(session_id, session, prompt))
        try:
            return await session.active
        except asyncio.CancelledError:
            return PromptResponse(stop_reason="cancelled")
        finally:
            session.active = None

    async def _say(self, session_id: str, text: str) -> None:
        await self.connection.session_update(
            session_id,
            update_agent_message(TextContentBlock(type="text", text=text)),
        )

    async def _run_turn(
        self,
        session_id: str,
        session: SessionState,
        prompt_blocks: list[Any],
    ) -> PromptResponse:
        text = _extract_prompt_text(prompt_blocks)
        if not text:
            await self._say(session_id, "Describe the incident or ask a question about the system.")
            return PromptResponse(stop_reason="end_turn")

        call_previews: dict[str, tuple[list[Any], list[Any]]] = {}

        async def on_tool_start(
            name: str, title: str, arguments: dict[str, Any], is_mutating: bool
        ) -> str:
            call_id = str(uuid4())
            content, locations = (
                build_patch_preview(arguments, self._settings)
                if name == "propose_patch"
                else ([], [])
            )
            if content or locations:
                call_previews[call_id] = (content, locations)
            await self.connection.session_update(
                session_id,
                start_tool_call(
                    call_id,
                    title=title,
                    kind="edit" if is_mutating else "search",
                    status="pending" if is_mutating else "in_progress",
                    content=content or None,
                    locations=locations or None,
                    raw_input=arguments,
                ),
            )
            return call_id

        async def on_tool_status(call_id: str, status: str) -> None:
            await self.connection.session_update(
                session_id,
                update_tool_call(call_id, status=status),
            )

        async def on_tool_finish(call_id: str, ok: bool, output: str) -> None:
            await self.connection.session_update(
                session_id,
                update_tool_call(
                    call_id,
                    status="completed" if ok else "failed",
                    raw_output=output,
                ),
            )

        async def request_permission(
            call_id: str, title: str, arguments: dict[str, Any]
        ) -> bool:
            content, locations = call_previews.get(call_id, ([], []))
            try:
                response = await self.connection.request_permission(
                    session_id,
                    ToolCallUpdate(
                        tool_call_id=call_id,
                        title=title,
                        kind="edit",
                        status="pending",
                        content=content or None,
                        locations=locations or None,
                        raw_input=arguments,
                    ),
                    [
                        PermissionOption(
                            option_id="allow",
                            name="Approve (backup + execute)",
                            kind="allow_once",
                        ),
                        PermissionOption(
                            option_id="deny",
                            name="Reject",
                            kind="reject_once",
                        ),
                    ],
                )
            except RequestError:
                LOG.warning("ACP client could not request permission for %s", call_id)
                return False
            return (
                isinstance(response.outcome, AllowedOutcome)
                and response.outcome.option_id == "allow"
            )

        callbacks = LoopCallbacks(
            on_tool_start=on_tool_start,
            on_tool_status=on_tool_status,
            on_tool_finish=on_tool_finish,
            request_permission=request_permission,
        )

        try:
            turn = await self._loop.run_turn(text, session.messages, callbacks)
            final_text = _format_sources_footer(turn.sources, turn.answer)
            await self._say(session_id, final_text)
            session.messages = [
                *session.messages,
                {"role": "user", "content": text},
                {"role": "assistant", "content": final_text},
            ][-16:]
        except MutationUnconfirmed:
            LOG.exception("MCP tools server disconnected during a mutating action")
            await self._say(
                session_id,
                "Write outcome unconfirmed: the local tools server disconnected. "
                "Check service/config state and backups before retrying.",
            )
        except ToolsUnavailable as exc:
            LOG.exception("Local MCP tools server unavailable")
            await self._say(session_id, f"Local tools server unavailable: {exc}")
        except ModelUnavailable as exc:
            LOG.exception("Local Ollama model unavailable")
            await self._say(session_id, f"Local Ollama model unavailable: {exc}")
        return PromptResponse(stop_reason="end_turn")


async def run_acp(settings: Settings | None = None) -> None:
    cfg = settings or Settings.from_env()
    backend: ToolBackend = create_tool_backend(cfg)
    async with (
        backend,
        httpx.AsyncClient(
            base_url=cfg.ollama_host,
            trust_env=False,
            timeout=httpx.Timeout(cfg.ollama_timeout_s, connect=5.0),
        ) as http,
    ):
        agent_loop = AgentLoop(OllamaClient(http, cfg), backend, cfg)
        await run_agent(DyzurnyAgent(agent_loop, cfg))


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(run_acp())


if __name__ == "__main__":
    main()
