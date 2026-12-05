"""Configure ~/.jetbrains/acp.json for Kernes Dyzurny in one command.

Usage:
    python3 agent/install_acp.py
    python3 agent/install_acp.py --host http://192.168.1.42:11434 --model qwen3:30b-a3b
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def build_entry(repo_root: Path, host: str, model: str, tools_mode: str) -> dict:
    venv_unix = repo_root / "agent" / ".venv" / "bin" / "python"
    venv_win = repo_root / "agent" / ".venv" / "Scripts" / "python.exe"
    if venv_unix.exists():
        python_cmd = str(venv_unix)
    elif venv_win.exists():
        python_cmd = str(venv_win)
    else:
        python_cmd = sys.executable

    return {
        "command": python_cmd,
        "args": ["-m", "dyzurny.acp_server"],
        "env": {
            "PYTHONPATH": str(repo_root / "agent"),
            "OLLAMA_HOST": host,
            "OLLAMA_MODEL": model,
            "DYZURNY_REPO_ROOT": str(repo_root),
            "DYZURNY_TOOLS_MODE": tools_mode,
        },
        "use_idea_mcp": False,
        "use_custom_mcp": False,
    }


def install_acp(target: Path, repo_root: Path, host: str, model: str, tools_mode: str) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        data = json.loads(target.read_text(encoding="utf-8"))
    else:
        data = {}
    servers = data.setdefault("agent_servers", {})
    servers["Kernes Dyzurny"] = build_entry(repo_root, host, model, tools_mode)
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Register Kernes Dyzurny in ~/.jetbrains/acp.json")
    parser.add_argument("--host", default="http://127.0.0.1:11434", help="Ollama host URL")
    parser.add_argument("--model", default="qwen3:30b-a3b", help="Ollama model name")
    parser.add_argument("--tools-mode", default="auto", choices=["auto", "mcp", "mock"])
    parser.add_argument(
        "--output",
        default=str(Path.home() / ".jetbrains" / "acp.json"),
        help="Path to JetBrains acp.json",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    out = install_acp(Path(args.output).expanduser(), repo_root, args.host, args.model, args.tools_mode)
    print(f"Updated {out} with 'Kernes Dyzurny' (host={args.host}, model={args.model}, mode={args.tools_mode}).")


if __name__ == "__main__":
    main()
