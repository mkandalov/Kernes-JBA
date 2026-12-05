"""Ollama client and multi-step tool-calling loop for Kernes Dyzurny."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx

from .config import Settings
from .mcp_client import MUTATING_TOOLS, ToolBackend, ToolSpec, ToolsUnavailable
from .prompts import SYSTEM_PROMPT

LOG = logging.getLogger(__name__)
_THINK_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


class ModelUnavailable(RuntimeError):
    """The configured Ollama endpoint failed or returned an unusable response."""


class MutationUnconfirmed(ToolsUnavailable):
    """The tool backend disconnected after a mutating tool was dispatched."""


def compact_json(value: Any, *, sort_keys: bool = False) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=sort_keys,
        allow_nan=False,
    )


def strip_thinking(text: str) -> str:
    return _THINK_RE.sub("", text).strip()


def format_result_for_llm(result: dict[str, Any], max_bytes: int) -> str:
    payload = compact_json(result)
    if len(payload.encode("utf-8")) <= max_bytes:
        return payload
    # Keep sources and error, trim oversized data payload cleanly
    slim = {
        "ok": result.get("ok", True),
        "data": {"truncated": True, "preview": payload[: max(200, max_bytes // 2)]},
        "sources": result.get("sources", [])[:6],
        "error": result.get("error"),
    }
    return compact_json(slim)


class OllamaClient:
    """Thin async client for Ollama's /api/chat endpoint with native tool calling."""

    def __init__(self, http: httpx.AsyncClient, settings: Settings) -> None:
        self._http = http
        self._settings = settings

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        no_think: bool | None = None,
    ) -> dict[str, Any]:
        use_no_think = self._settings.ollama_no_think if no_think is None else no_think
        payload: dict[str, Any] = {
            "model": self._settings.ollama_model,
            "messages": messages,
            "tools": tools,
            "stream": False,
            "options": {
                "temperature": self._settings.ollama_temperature,
                "num_ctx": self._settings.ollama_num_ctx,
            },
        }
        # Qwen3 supports Ollama's top-level `think: false` flag for fast tool loops
        if use_no_think and "qwen3" in self._settings.ollama_model.lower():
            payload["think"] = False

        try:
            response = await self._http.post("api/chat", json=payload)
            response.raise_for_status()
            body = response.json()
            message = body["message"]
            if not isinstance(message, dict) or message.get("role") != "assistant":
                raise ValueError("invalid assistant message from Ollama")
            content = message.get("content")
            if content is None:
                message["content"] = ""
            elif not isinstance(content, str):
                raise ValueError("invalid assistant content type")
            else:
                message["content"] = strip_thinking(content)

            calls = message.get("tool_calls")
            if calls is None:
                message.pop("tool_calls", None)
                calls = []
            if not isinstance(calls, list):
                raise ValueError("invalid tool_calls list")
            for call in calls:
                fn = call.get("function") if isinstance(call, dict) else None
                if not isinstance(fn, dict) or not isinstance(fn.get("name"), str):
                    raise ValueError("invalid tool call function entry")
                args = fn.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError as exc:
                        raise ValueError("tool call arguments JSON invalid") from exc
                if not isinstance(args, dict):
                    raise ValueError("tool call arguments must be an object")
                fn["arguments"] = args
            return message
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise ModelUnavailable(
                f"Ollama chat failed ({self._settings.ollama_host}, model={self._settings.ollama_model}): {exc}"
            ) from exc


@dataclass
class LoopCallbacks:
    """Hooks used by ACP (or CLI) to stream tool progress and ask operator permission."""

    on_tool_start: Callable[[str, str, dict[str, Any], bool], Awaitable[str]] | None = None
    on_tool_status: Callable[[str, str], Awaitable[None]] | None = None
    on_tool_finish: Callable[[str, bool, str], Awaitable[None]] | None = None
    request_permission: Callable[[str, str, dict[str, Any]], Awaitable[bool]] | None = None


@dataclass
class TurnResult:
    answer: str
    sources: list[dict[str, str]] = field(default_factory=list)
    tool_calls_count: int = 0
    limit_reached: bool = False


def _tool_definitions(specs: list[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters,
            },
        }
        for spec in specs
    ]


class AgentLoop:
    """Runs one conversational turn with multi-step tool calling, auto-backup, and permission gates."""

    def __init__(
        self,
        model: OllamaClient,
        backend: ToolBackend,
        settings: Settings,
    ) -> None:
        self._model = model
        self._backend = backend
        self._settings = settings

    async def run_turn(
        self,
        user_text: str,
        history: list[dict[str, Any]],
        callbacks: LoopCallbacks | None = None,
    ) -> TurnResult:
        cb = callbacks or LoopCallbacks()
        specs = await self._backend.list_tools()
        tools_by_name = {spec.name: spec for spec in specs}
        definitions = _tool_definitions(specs)

        user_msg = {"role": "user", "content": user_text}
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *history,
            user_msg,
        ]
        attempted_mutations: set[str] = set()
        collected_sources: list[dict[str, str]] = []
        seen_sources: set[tuple[str, str, str]] = set()
        total_calls = 0

        for round_idx in range(self._settings.max_tool_rounds + 1):
            message = await self._model.chat(messages, definitions)
            calls = message.get("tool_calls") or []
            if not calls:
                answer = (message.get("content") or "").strip()
                if not answer:
                    raise ModelUnavailable("Ollama returned an empty answer.")
                return TurnResult(
                    answer=answer,
                    sources=collected_sources,
                    tool_calls_count=total_calls,
                )

            if round_idx == self._settings.max_tool_rounds:
                break

            messages.append(message)
            for call in calls[: self._settings.max_calls_per_round]:
                fn = call["function"]
                name: str = fn["name"]
                arguments: dict[str, Any] = fn["arguments"]
                total_calls += 1
                result_str, sources = await self._execute_tool(
                    name, arguments, tools_by_name, attempted_mutations, cb
                )
                for src in sources:
                    key = (src.get("file", ""), src.get("section", ""), src.get("lines", ""))
                    if key not in seen_sources:
                        seen_sources.add(key)
                        collected_sources.append(src)
                messages.append({"role": "tool", "tool_name": name, "content": result_str})

        return TurnResult(
            answer=(
                "Reached the maximum tool-call limit for this turn. "
                "Ask a follow-up question to continue from the findings above."
            ),
            sources=collected_sources,
            tool_calls_count=total_calls,
            limit_reached=True,
        )

    async def _execute_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        tools_by_name: dict[str, ToolSpec],
        attempted_mutations: set[str],
        cb: LoopCallbacks,
    ) -> tuple[str, list[dict[str, str]]]:
        if name not in tools_by_name:
            return compact_json({"ok": False, "error": f"tool_unavailable:{name}"}), []

        is_mutating = name in MUTATING_TOOLS
        arg_summary = compact_json(arguments, sort_keys=True)
        title = f"{name} {arg_summary}" if is_mutating else name

        if is_mutating and len(arg_summary) > 4000:
            return compact_json({"ok": False, "error": "mutation_arguments_too_long"}), []

        call_id = ""
        if cb.on_tool_start is not None:
            call_id = await cb.on_tool_start(name, title, arguments, is_mutating)

        mutation_dispatched = False
        try:
            if is_mutating and name != "backup":
                if title in attempted_mutations:
                    err = compact_json({"ok": False, "error": "mutation_already_attempted"})
                    if cb.on_tool_finish is not None:
                        await cb.on_tool_finish(call_id, False, err)
                    return err, []
                attempted_mutations.add(title)

                if cb.request_permission is not None:
                    approved = await cb.request_permission(call_id, title, arguments)
                    if not approved:
                        err = compact_json({"ok": False, "error": "operator_rejected"})
                        if cb.on_tool_finish is not None:
                            await cb.on_tool_finish(call_id, False, err)
                        return err, []

                if cb.on_tool_status is not None:
                    await cb.on_tool_status(call_id, "in_progress")

                # Rule 4 (AGENTS.md): automatic backup before any propose_patch or mutating run_command
                if "backup" in tools_by_name and name in {"propose_patch", "run_command"}:
                    backup_paths = [arguments["path"]] if "path" in arguments else ["config/"]
                    await self._backend.call_tool("backup", {"paths": backup_paths})

            mutation_dispatched = is_mutating
            raw_result = await self._backend.call_tool(name, arguments)
        except ToolsUnavailable as exc:
            err = compact_json({"ok": False, "error": "tools_connection_lost"})
            if cb.on_tool_finish is not None:
                await cb.on_tool_finish(call_id, False, err)
            if mutation_dispatched:
                raise MutationUnconfirmed(str(exc)) from exc
            raise

        formatted = format_result_for_llm(raw_result, self._settings.max_result_bytes)
        ok = bool(raw_result.get("ok", True))
        if cb.on_tool_finish is not None:
            await cb.on_tool_finish(call_id, ok, formatted)
        sources = raw_result.get("sources") if isinstance(raw_result.get("sources"), list) else []
        return formatted, sources
