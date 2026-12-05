"""Mutating tools with mandatory command whitelist and automatic backups."""

from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import yaml

from tools.backup.store import create_backup
from tools.common import err_result, make_source, ok_result, rel_path, resolve_safe_path
from tools.config import ToolsConfig, get_config

FORBIDDEN_SHELL_TOKENS = (";", "&&", "||", "|", "`", "$(", ">", "<", "\n", "\r")
HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _apply_unified_diff(original_lines: list[str], diff_text: str) -> list[str]:
    """Apply a unified diff to original_lines. Raises ValueError on mismatch."""
    diff_lines = diff_text.splitlines()
    hunks: list[tuple[int, list[str]]] = []

    i = 0
    while i < len(diff_lines):
        line = diff_lines[i]
        m = HUNK_HEADER_RE.match(line)
        if m:
            old_start = int(m.group(1))
            i += 1
            hunk_body: list[str] = []
            while i < len(diff_lines) and not diff_lines[i].startswith("@@ "):
                if diff_lines[i].startswith("\\ No newline"):
                    i += 1
                    continue
                hunk_body.append(diff_lines[i])
                i += 1
            hunks.append((old_start, hunk_body))
        else:
            i += 1

    if not hunks:
        raise ValueError("No valid unified diff hunks (@@ -a,b +c,d @@) found.")

    result: list[str] = []
    cursor = 0  # 0-based index into original_lines

    for old_start, hunk_body in hunks:
        target_idx = max(0, old_start - 1)
        if target_idx < cursor:
            raise ValueError("Overlapping diff hunks.")
        result.extend(original_lines[cursor:target_idx])
        cursor = target_idx

        for hline in hunk_body:
            if not hline:
                prefix, content = " ", ""
            else:
                prefix, content = hline[0], hline[1:]

            if prefix == " ":
                if cursor >= len(original_lines) or original_lines[cursor] != content:
                    got = original_lines[cursor] if cursor < len(original_lines) else "<EOF>"
                    raise ValueError(
                        f"Context mismatch at line {cursor + 1}: expected {content!r}, got {got!r}"
                    )
                result.append(original_lines[cursor])
                cursor += 1
            elif prefix == "-":
                if cursor >= len(original_lines) or original_lines[cursor] != content:
                    got = original_lines[cursor] if cursor < len(original_lines) else "<EOF>"
                    raise ValueError(
                        f"Removal mismatch at line {cursor + 1}: expected {content!r}, got {got!r}"
                    )
                cursor += 1
            elif prefix == "+":
                result.append(content)
            else:
                raise ValueError(f"Invalid diff line prefix: {hline!r}")

    result.extend(original_lines[cursor:])
    return result


def propose_patch(
    path: str,
    diff: str,
    reason: str,
    apply: bool = True,
    config: ToolsConfig | None = None,
) -> dict[str, Any]:
    """Validate and (when apply=True) apply a unified diff with automatic backup."""
    cfg = config or get_config()
    if not path or not diff or not reason:
        return err_result("path, diff, and reason are all required.")

    try:
        target = resolve_safe_path(path, cfg.root)
    except ValueError as exc:
        return err_result(str(exc))

    if not target.exists() or not target.is_file():
        return err_result(f"Target file not found: {path}")

    original_text = target.read_text(encoding="utf-8")
    had_trailing_nl = original_text.endswith("\n")
    original_lines = original_text.splitlines()

    try:
        patched_lines = _apply_unified_diff(original_lines, diff)
    except ValueError as exc:
        return err_result(f"Failed to apply diff to {path}: {exc}")

    file_rel = rel_path(target, cfg.root)
    sources = [make_source(file=file_rel, section="patch")]

    if not apply:
        return ok_result(
            {
                "path": file_rel,
                "reason": reason,
                "applied": False,
                "snapshot_id": None,
                "diff": diff,
                "preview_lines": len(patched_lines),
            },
            sources=sources,
        )

    backup_res = create_backup([file_rel], config=cfg)
    if not backup_res["ok"]:
        return err_result(f"Auto-backup failed before patch: {backup_res['error']}")

    snapshot_id = backup_res["data"]["snapshot_id"]
    new_text = "\n".join(patched_lines) + ("\n" if had_trailing_nl or patched_lines else "")
    target.write_text(new_text, encoding="utf-8")

    return ok_result(
        {
            "path": file_rel,
            "reason": reason,
            "applied": True,
            "snapshot_id": snapshot_id,
            "diff": diff,
        },
        sources=sources,
    )


def _load_whitelist(whitelist_path: Path) -> list[dict[str, Any]]:
    if not whitelist_path.exists():
        raise FileNotFoundError(f"Whitelist file not found: {whitelist_path}")
    data = yaml.safe_load(whitelist_path.read_text(encoding="utf-8")) or {}
    return data.get("commands", [])


def _match_whitelist(argv: list[str], rules: list[dict[str, Any]]) -> dict[str, Any] | None:
    for rule in rules:
        prefix = rule.get("prefix") or []
        if prefix and len(argv) >= len(prefix) and argv[: len(prefix)] == prefix:
            return rule
    return None


def _infer_backup_targets(argv: list[str], explicit: list[str] | None, cfg: ToolsConfig) -> list[str]:
    if explicit:
        return explicit
    targets: list[str] = []
    for token in argv[1:]:
        if token.startswith("-"):
            continue
        try:
            candidate = resolve_safe_path(token, cfg.root)
        except ValueError:
            continue
        if candidate.exists():
            targets.append(rel_path(candidate, cfg.root))
    if not targets and cfg.state_dir.exists():
        targets.append(rel_path(cfg.state_dir, cfg.root))
    return targets


def run_command(
    cmd: str,
    reason: str,
    backup_paths: list[str] | None = None,
    config: ToolsConfig | None = None,
) -> dict[str, Any]:
    """Execute a whitelisted command (shell=False) with auto-backup on mutations."""
    cfg = config or get_config()
    if not cmd or not cmd.strip():
        return err_result("Command must not be empty.")
    if not reason or not reason.strip():
        return err_result("Reason is required for run_command.")

    for bad in FORBIDDEN_SHELL_TOKENS:
        if bad in cmd:
            return err_result(f"Forbidden shell operator {bad!r} in command.")

    try:
        argv = shlex.split(cmd)
    except ValueError as exc:
        return err_result(f"Invalid command syntax: {exc}")

    if not argv:
        return err_result("Command must not be empty.")

    try:
        rules = _load_whitelist(cfg.whitelist_path)
    except (OSError, yaml.YAMLError) as exc:
        return err_result(f"Failed to load whitelist: {exc}")

    matched = _match_whitelist(argv, rules)
    if not matched:
        return err_result(
            f"Command not allowed by whitelist: {cmd!r}",
            data={"argv": argv, "whitelist": rel_path(cfg.whitelist_path, cfg.root)},
        )

    mutating = bool(matched.get("mutating", False))
    snapshot_id: str | None = None

    if mutating:
        targets = _infer_backup_targets(argv, backup_paths, cfg)
        if targets:
            backup_res = create_backup(targets, config=cfg)
            if not backup_res["ok"]:
                return err_result(f"Auto-backup failed before command: {backup_res['error']}")
            snapshot_id = backup_res["data"]["snapshot_id"]

    try:
        proc = subprocess.run(
            argv,
            cwd=cfg.root,
            shell=False,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except FileNotFoundError:
        return err_result(f"Executable not found: {argv[0]}", data={"argv": argv, "snapshot_id": snapshot_id})
    except subprocess.TimeoutExpired:
        return err_result(f"Command timed out after 30s: {cmd}", data={"argv": argv, "snapshot_id": snapshot_id})

    payload = {
        "cmd": cmd,
        "argv": argv,
        "reason": reason,
        "mutating": mutating,
        "snapshot_id": snapshot_id,
        "returncode": proc.returncode,
        "stdout": proc.stdout[:4000],
        "stderr": proc.stderr[:2000],
    }
    if proc.returncode != 0:
        return err_result(f"Command exited with status {proc.returncode}", data=payload)
    return ok_result(payload)
