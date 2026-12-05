"""Shared result envelope and path helpers (AGENTS.md §5.1)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def make_source(file: str, section: str = "", lines: str = "") -> dict[str, str]:
    src: dict[str, str] = {"file": file}
    if section:
        src["section"] = section
    if lines:
        src["lines"] = lines
    return src


def ok_result(data: Any, sources: list[dict[str, str]] | None = None) -> dict[str, Any]:
    return {
        "ok": True,
        "data": data,
        "sources": sources if sources is not None else [],
        "error": None,
    }


def err_result(message: str, data: Any = None, sources: list[dict[str, str]] | None = None) -> dict[str, Any]:
    return {
        "ok": False,
        "data": data,
        "sources": sources if sources is not None else [],
        "error": message,
    }


def rel_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def resolve_safe_path(user_path: str, root: Path) -> Path:
    """Resolve user_path relative to root and ensure it stays inside root."""
    candidate = Path(user_path)
    resolved = (candidate if candidate.is_absolute() else root / candidate).resolve()
    root_resolved = root.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"Path escapes workspace root: {user_path}") from exc
    return resolved
