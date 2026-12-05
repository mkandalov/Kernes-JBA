"""Quick terminal runner for testing Kernes Dyzurny without opening JetBrains IDE."""

from __future__ import annotations

import asyncio
import sys
from typing import Any

import httpx

from .config import Settings
from .loop import AgentLoop, LoopCallbacks, OllamaClient
from .mcp_client import create_tool_backend


async def _run_cli(initial_prompt: str | None) -> None:
    cfg = Settings.from_env()
    backend = create_tool_backend(cfg)
    print(
        f"Kernes Dyżurny CLI | model={cfg.ollama_model} | host={cfg.ollama_host} "
        f"| tools={type(backend).__name__}"
    )

    async def on_tool_start(name: str, title: str, args: dict[str, Any], is_mutating: bool) -> str:
        tag = "MUTATE" if is_mutating else "READ"
        print(f"  [{tag}] {title}")
        return name

    async def on_tool_finish(call_id: str, ok: bool, output: str) -> None:
        status = "ok" if ok else "FAIL"
        print(f"    -> {status} ({len(output)} chars)")

    async def request_permission(call_id: str, title: str, args: dict[str, Any]) -> bool:
        ans = input(f"  Approve action '{title}'? [y/N]: ").strip().lower()
        return ans in {"y", "yes", "tak", "да"}

    callbacks = LoopCallbacks(
        on_tool_start=on_tool_start,
        on_tool_finish=on_tool_finish,
        request_permission=request_permission,
    )

    history: list[dict[str, Any]] = []
    async with (
        backend,
        httpx.AsyncClient(
            base_url=cfg.ollama_host,
            trust_env=False,
            timeout=httpx.Timeout(cfg.ollama_timeout_s, connect=5.0),
        ) as http,
    ):
        loop = AgentLoop(OllamaClient(http, cfg), backend, cfg)
        if initial_prompt:
            res = await loop.run_turn(initial_prompt, history, callbacks)
            print("\n" + res.answer + "\n")
            return

        print("Type an incident question (Ctrl+D or 'exit' to quit).\n")
        while True:
            try:
                user_text = input("dyzurny> ").strip()
            except EOFError:
                break
            if not user_text or user_text.lower() in {"exit", "quit"}:
                break
            res = await loop.run_turn(user_text, history, callbacks)
            print("\n" + res.answer + "\n")
            history = [
                *history,
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": res.answer},
            ][-16:]


def main() -> None:
    prompt = " ".join(sys.argv[1:]).strip() or None
    asyncio.run(_run_cli(prompt))


if __name__ == "__main__":
    main()
