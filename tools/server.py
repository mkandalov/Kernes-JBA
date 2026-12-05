"""Kernes Dyżurny MCP tools server.

Exposes all diagnostic, KB, safety, mutating, and reporting tools per AGENTS.md §5
with automatic SHA-256 hash-chained Black Box logging on every call.

Run:
    python tools/server.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

# Allow running directly as `python tools/server.py` from repo root
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from mcp.server.mcpserver import MCPServer as _MCPServer
except ImportError:  # pragma: no cover - fallback for mcp < 2.0
    from mcp.server.fastmcp import FastMCP as _MCPServer  # type: ignore[no-redef]

from tools.backup.store import create_backup, restore_backup
from tools.blackbox.store import BlackBox
from tools.common import ok_result
from tools.config import get_config
from tools.kb.search import search_docs as _search_docs
from tools.ops.files import (
    find_external_deps as _find_external_deps,
    read_code as _read_code,
    read_config as _read_config,
)
from tools.ops.git_ops import git_history as _git_history
from tools.ops.logs import read_logs as _read_logs
from tools.ops.mutating import (
    propose_patch as _propose_patch,
    run_command as _run_command,
)
from tools.ops.reports import draft_incident_report as _draft_incident_report
from tools.ops.status import (
    power_status as _power_status,
    service_status as _service_status,
    system_resources as _system_resources,
)

mcp = _MCPServer("dyzurny-tools")


def _logged_call(name: str, args: dict[str, Any], fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    cfg = get_config()
    bb = BlackBox(cfg.blackbox_db)
    bb.append_event("tool_call", {"tool": name, "args": args}, session=cfg.session_id)

    result = fn()

    if name == "propose_patch" and result.get("ok"):
        data = result.get("data") or {}
        bb.append_event(
            "patch",
            {
                "path": data.get("path"),
                "reason": data.get("reason"),
                "applied": data.get("applied"),
                "snapshot_id": data.get("snapshot_id"),
            },
            session=cfg.session_id,
        )

    bb.append_event(
        "tool_result",
        {
            "tool": name,
            "ok": result.get("ok"),
            "error": result.get("error"),
            "sources": result.get("sources", []),
        },
        session=cfg.session_id,
    )
    return result


@mcp.tool()
def service_status(service: str | None = None) -> dict[str, Any]:
    """Check service/container health (Docker if enabled, else demo/state/services.json)."""
    return _logged_call("service_status", {"service": service}, lambda: _service_status(service=service))


@mcp.tool()
def system_resources() -> dict[str, Any]:
    """Check disk, memory, and CPU usage (uses demo/state/disk.json if present, else live)."""
    return _logged_call("system_resources", {}, lambda: _system_resources())


@mcp.tool()
def power_status() -> dict[str, Any]:
    """Read UPS battery status and estimated runtime from demo/state/ups.json."""
    return _logged_call("power_status", {}, lambda: _power_status())


@mcp.tool()
def read_logs(
    service: str,
    since: str | None = None,
    level: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """Read service logs with optional time/level filter and grouped error counts."""
    return _logged_call(
        "read_logs",
        {"service": service, "since": since, "level": level, "limit": limit},
        lambda: _read_logs(service=service, since=since, level=level, limit=limit),
    )


@mcp.tool()
def git_history(
    path: str | None = None,
    since: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Inspect recent git commits and short diffs."""
    return _logged_call(
        "git_history",
        {"path": path, "since": since, "limit": limit},
        lambda: _git_history(path=path, since=since, limit=limit),
    )


@mcp.tool()
def read_code(path: str, lines: str | None = None) -> dict[str, Any]:
    """Read a source file inside the workspace with optional line range (e.g. '1-40')."""
    return _logged_call(
        "read_code",
        {"path": path, "lines": lines},
        lambda: _read_code(path=path, lines=lines),
    )


@mcp.tool()
def read_config(path: str, lines: str | None = None) -> dict[str, Any]:
    """Read a configuration file inside the workspace with optional line range."""
    return _logged_call(
        "read_config",
        {"path": path, "lines": lines},
        lambda: _read_config(path=path, lines=lines),
    )


@mcp.tool()
def find_external_deps(path: str | None = None) -> dict[str, Any]:
    """Scan code and configs for external hosts/URLs that fail without internet."""
    return _logged_call(
        "find_external_deps",
        {"path": path},
        lambda: _find_external_deps(path=path),
    )


@mcp.tool()
def search_docs(query: str, k: int = 5) -> dict[str, Any]:
    """Search local runbooks in kb/ via SQLite FTS5 and return file + section citations."""
    return _logged_call(
        "search_docs",
        {"query": query, "k": k},
        lambda: _search_docs(query=query, k=k),
    )


@mcp.tool()
def propose_patch(
    path: str,
    diff: str,
    reason: str,
    apply: bool = True,
) -> dict[str, Any]:
    """Validate and apply a unified diff to a workspace file (auto-backs up before applying)."""
    return _logged_call(
        "propose_patch",
        {"path": path, "reason": reason, "apply": apply},
        lambda: _propose_patch(path=path, diff=diff, reason=reason, apply=apply),
    )


@mcp.tool()
def run_command(
    cmd: str,
    reason: str,
    backup_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Execute a whitelisted command (tools/whitelist.yaml) with auto-backup on mutations."""
    return _logged_call(
        "run_command",
        {"cmd": cmd, "reason": reason, "backup_paths": backup_paths},
        lambda: _run_command(cmd=cmd, reason=reason, backup_paths=backup_paths),
    )


@mcp.tool()
def backup(paths: list[str]) -> dict[str, Any]:
    """Create a snapshot backup of one or more workspace files/directories."""
    return _logged_call("backup", {"paths": paths}, lambda: create_backup(paths=paths))


@mcp.tool()
def restore(snapshot_id: str) -> dict[str, Any]:
    """Restore files from a previously created backup snapshot."""
    return _logged_call("restore", {"snapshot_id": snapshot_id}, lambda: restore_backup(snapshot_id=snapshot_id))


@mcp.tool()
def draft_incident_report(
    format: str,
    title: str = "Production Incident — MedRegistry",
    summary: str = "",
    root_cause: str = "",
    actions_taken: list[str] | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Draft a 'nis2', 'client', or 'handover' incident report in reports/."""
    return _logged_call(
        "draft_incident_report",
        {"format": format, "title": title},
        lambda: _draft_incident_report(
            format=format,
            title=title,
            summary=summary,
            root_cause=root_cause,
            actions_taken=actions_taken,
            session_id=session_id,
        ),
    )


@mcp.tool()
def verify_blackbox() -> dict[str, Any]:
    """Verify the SHA-256 hash chain of the Black Box audit log."""
    cfg = get_config()
    bb = BlackBox(cfg.blackbox_db)
    return ok_result(bb.verify_chain())


if __name__ == "__main__":
    mcp.run(transport="stdio")
