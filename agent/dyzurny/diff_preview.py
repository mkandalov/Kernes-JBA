"""Build native ACP before/after diff previews for propose_patch in JetBrains Air."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from acp import tool_diff_content
from acp.schema import FileEditToolCallContent, ToolCallLocation

from .config import Settings


def _resolve_existing_file(path_arg: str, settings: Settings) -> Path | None:
    if not path_arg:
        return None
    raw = Path(path_arg)
    candidates = [raw] if raw.is_absolute() else [settings.repo_root / raw, settings.fixtures_dir / raw]
    allowed_roots = (settings.repo_root.resolve(), settings.fixtures_dir.resolve())
    for cand in candidates:
        resolved = cand.resolve()
        if resolved.is_file() and any(root in resolved.parents for root in allowed_roots):
            return resolved
    return None


def apply_simple_diff(old_text: str, diff_text: str) -> str:
    """Apply a unified or simple -/+ line diff to old_text for preview rendering."""
    if not diff_text.strip():
        return old_text

    removed: list[str] = []
    added: list[str] = []
    for raw_line in diff_text.splitlines():
        if raw_line.startswith(("---", "+++", "@@")):
            continue
        if raw_line.startswith("-"):
            removed.append(raw_line[1:])
        elif raw_line.startswith("+"):
            added.append(raw_line[1:])

    if not removed and not added:
        # Model provided full replacement content directly
        return diff_text

    if not old_text:
        return "\n".join(added)

    lines = old_text.splitlines()
    # Replace matching removed lines in order (1-to-1 when counts match, else block replace)
    if len(removed) == len(added) and removed:
        out = list(lines)
        matched_any = False
        for old_ln, new_ln in zip(removed, added):
            for idx, cur in enumerate(out):
                if cur == old_ln or cur.strip() == old_ln.strip():
                    out[idx] = new_ln
                    matched_any = True
                    break
        if matched_any:
            return "\n".join(out) + ("\n" if old_text.endswith("\n") else "")

    # Block replacement fallback
    if removed:
        first_idx = None
        for idx, cur in enumerate(lines):
            if cur == removed[0] or cur.strip() == removed[0].strip():
                first_idx = idx
                break
        if first_idx is not None:
            end_idx = min(len(lines), first_idx + len(removed))
            out = lines[:first_idx] + added + lines[end_idx:]
            return "\n".join(out) + ("\n" if old_text.endswith("\n") else "")

    # If only additions were given, append them cleanly
    out = lines + added
    return "\n".join(out) + ("\n" if old_text.endswith("\n") else "")


def build_patch_preview(
    arguments: dict[str, Any],
    settings: Settings,
) -> tuple[list[FileEditToolCallContent], list[ToolCallLocation]]:
    """Return ACP diff content and file location for a propose_patch call."""
    path_arg = str(arguments.get("path", "")).strip()
    if not path_arg:
        return [], []

    resolved = _resolve_existing_file(path_arg, settings)
    display_path = str(resolved) if resolved is not None else str((settings.repo_root / path_arg).resolve())

    if "old_text" in arguments and "new_text" in arguments:
        old_text: str | None = str(arguments["old_text"])
        new_text = str(arguments["new_text"])
    else:
        old_text = resolved.read_text(encoding="utf-8") if resolved is not None else None
        diff_text = str(arguments.get("diff", ""))
        new_text = apply_simple_diff(old_text or "", diff_text)

    content = [tool_diff_content(path=display_path, new_text=new_text, old_text=old_text)]
    locations = [ToolCallLocation(path=display_path)]
    return content, locations
