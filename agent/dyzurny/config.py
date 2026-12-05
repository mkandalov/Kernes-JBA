"""Configuration loaded from environment variables (never hard-coded)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]


def _normalize_host(raw: str) -> str:
    host = raw.strip() or "http://127.0.0.1:11434"
    if "://" not in host:
        host = f"http://{host}"
    return host.rstrip("/") + "/"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off", ""}


@dataclass(frozen=True)
class Settings:
    ollama_host: str
    ollama_model: str
    ollama_temperature: float
    ollama_num_ctx: int
    ollama_no_think: bool
    ollama_timeout_s: float
    repo_root: Path
    tools_mode: str  # "auto" | "mcp" | "mock"
    tools_command: str
    tools_script: Path
    fixtures_dir: Path
    reports_dir: Path
    max_tool_rounds: int
    max_calls_per_round: int
    max_result_bytes: int

    @classmethod
    def from_env(cls) -> "Settings":
        repo_root = Path(
            os.environ.get("DYZURNY_REPO_ROOT", str(DEFAULT_REPO_ROOT))
        ).expanduser().resolve()
        model = os.environ.get("OLLAMA_MODEL", "qwen3:30b-a3b").strip()
        default_ctx = 8192 if "4b" in model or "3b" in model else 16384
        tools_script = Path(
            os.environ.get("DYZURNY_TOOLS_SCRIPT", str(repo_root / "tools" / "server.py"))
        ).expanduser()
        default_demo_dir = (
            repo_root / "demo"
            if (repo_root / "demo" / "state" / "services.json").exists()
            else repo_root / "demo" / "fixtures" / "minimal"
        )
        fixtures_dir = Path(
            os.environ.get(
                "DYZURNY_FIXTURES_DIR",
                str(default_demo_dir),
            )
        ).expanduser()
        reports_dir = Path(
            os.environ.get("DYZURNY_REPORTS_DIR", str(repo_root / "reports"))
        ).expanduser()
        return cls(
            ollama_host=_normalize_host(os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")),
            ollama_model=model,
            ollama_temperature=float(os.environ.get("OLLAMA_TEMPERATURE", "0.2")),
            ollama_num_ctx=int(os.environ.get("OLLAMA_NUM_CTX", str(default_ctx))),
            ollama_no_think=_env_bool("OLLAMA_NO_THINK", True),
            ollama_timeout_s=float(os.environ.get("OLLAMA_TIMEOUT_S", "180")),
            repo_root=repo_root,
            tools_mode=os.environ.get("DYZURNY_TOOLS_MODE", "auto").strip().lower(),
            tools_command=os.environ.get("DYZURNY_TOOLS_PYTHON", ""),
            tools_script=tools_script,
            fixtures_dir=fixtures_dir,
            reports_dir=reports_dir,
            max_tool_rounds=int(os.environ.get("DYZURNY_MAX_TOOL_ROUNDS", "12")),
            max_calls_per_round=int(os.environ.get("DYZURNY_MAX_CALLS_PER_ROUND", "4")),
            max_result_bytes=int(os.environ.get("DYZURNY_MAX_RESULT_BYTES", "6000")),
        )
