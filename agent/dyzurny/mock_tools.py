"""Fixture-backed mock tool backend so agent/ can be tested before tools/server.py is ready."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .config import Settings
from .mcp_client import ToolSpec

_URL_RE = re.compile(r"https?://([a-zA-Z0-9.-]+)")
_WHITELIST_PREFIXES = (
    "docker compose restart ",
    "docker compose stop ",
    "docker compose ps",
    "scripts/rotate_logs.sh",
)


def _ok(data: Any, sources: list[dict[str, str]] | None = None) -> dict[str, Any]:
    return {"ok": True, "data": data, "sources": sources or [], "error": None}


def _err(message: str) -> dict[str, Any]:
    return {"ok": False, "data": None, "sources": [], "error": message}


TOOL_SPECS: list[ToolSpec] = [
    ToolSpec(
        name="service_status",
        description="Check status and latency of local services/containers.",
        parameters={
            "type": "object",
            "properties": {"service": {"type": "string", "description": "Optional service name."}},
        },
    ),
    ToolSpec(
        name="system_resources",
        description="Check disk, memory, and CPU usage on the host.",
        parameters={"type": "object", "properties": {}},
    ),
    ToolSpec(
        name="power_status",
        description="Check UPS battery level and estimated runtime.",
        parameters={"type": "object", "properties": {}},
    ),
    ToolSpec(
        name="read_logs",
        description="Read and group recent log entries for a service.",
        parameters={
            "type": "object",
            "properties": {
                "service": {"type": "string", "description": "Service name, e.g. auth, api, db."},
                "level": {"type": "string", "description": "Optional level filter: ERROR, WARN, INFO."},
                "limit": {"type": "integer", "description": "Max lines to return."},
            },
            "required": ["service"],
        },
    ),
    ToolSpec(
        name="git_history",
        description="Inspect recent git commits and short diffs.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "limit": {"type": "integer"},
            },
        },
    ),
    ToolSpec(
        name="read_code",
        description="Read a source file with line numbers.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "lines": {"type": "string", "description": "Optional range like 1-40."},
            },
            "required": ["path"],
        },
    ),
    ToolSpec(
        name="read_config",
        description="Read a configuration file.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    ),
    ToolSpec(
        name="find_external_deps",
        description="Scan configs/code for external cloud URLs or hosts.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string"}},
        },
    ),
    ToolSpec(
        name="search_docs",
        description="Search internal runbooks and architecture docs; returns file + section citations.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "k": {"type": "integer"},
            },
            "required": ["query"],
        },
    ),
    ToolSpec(
        name="propose_patch",
        description="Apply a proposed patch/diff to a config or code file (requires operator approval).",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "diff": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["path", "diff", "reason"],
        },
    ),
    ToolSpec(
        name="run_command",
        description="Run a whitelisted operational command (requires operator approval).",
        parameters={
            "type": "object",
            "properties": {
                "cmd": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["cmd", "reason"],
        },
    ),
    ToolSpec(
        name="backup",
        description="Create a snapshot backup of files before modifying them.",
        parameters={
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["paths"],
        },
    ),
    ToolSpec(
        name="restore",
        description="Restore files from a previous backup snapshot.",
        parameters={
            "type": "object",
            "properties": {"snapshot_id": {"type": "string"}},
            "required": ["snapshot_id"],
        },
    ),
    ToolSpec(
        name="draft_incident_report",
        description="Write a structured NIS2, client, or shift-handover report to reports/.",
        parameters={
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": ["nis2", "client", "handover"]},
                "title": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["format", "content"],
        },
    ),
]


class MockToolBackend:
    """Reads demo/fixtures/minimal/ so Misha can test the full agent loop standalone."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._root = settings.fixtures_dir
        self._snapshots: dict[str, list[str]] = {}
        self._applied_patches: list[dict[str, str]] = []

    async def __aenter__(self) -> "MockToolBackend":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def list_tools(self) -> list[ToolSpec]:
        return list(TOOL_SPECS)

    def _read_json(self, rel: str) -> tuple[Any, str]:
        p = self._root / rel
        return json.loads(p.read_text(encoding="utf-8")), str(p.relative_to(self._settings.repo_root))

    def _safe_resolve(self, rel_path: str) -> Path | None:
        candidates = [self._root / rel_path, self._settings.repo_root / rel_path]
        for cand in candidates:
            resolved = cand.resolve()
            if resolved.is_file() and (
                self._root.resolve() in resolved.parents
                or self._settings.repo_root.resolve() in resolved.parents
            ):
                return resolved
        return None

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None:
            return _err(f"unknown_tool: {name}")
        return handler(arguments or {})

    def _tool_service_status(self, args: dict[str, Any]) -> dict[str, Any]:
        data, rel = self._read_json("state/services.json")
        services = data.get("services", [])
        target = args.get("service")
        if target:
            services = [s for s in services if s.get("name") == target]
        return _ok({"services": services}, [{"file": rel, "section": "services", "lines": "1-10"}])

    def _tool_system_resources(self, _: dict[str, Any]) -> dict[str, Any]:
        data, rel = self._read_json("state/resources.json")
        return _ok(data, [{"file": rel, "section": "resources", "lines": "1-10"}])

    def _tool_power_status(self, _: dict[str, Any]) -> dict[str, Any]:
        data, rel = self._read_json("state/ups.json")
        return _ok(data, [{"file": rel, "section": "ups", "lines": "1-10"}])

    def _tool_read_logs(self, args: dict[str, Any]) -> dict[str, Any]:
        service = str(args.get("service", "auth")).strip()
        log_path = self._root / "logs" / f"{service}.log"
        if not log_path.exists():
            return _err(f"no logs for service '{service}'")
        lines = log_path.read_text(encoding="utf-8").splitlines()
        level = (args.get("level") or "").upper().strip()
        if level:
            lines = [ln for ln in lines if f" {level} " in ln]
        limit = int(args.get("limit") or 50)
        lines = lines[-limit:]
        counts = Counter(
            ln.split(" ", 2)[1] for ln in lines if len(ln.split(" ", 2)) >= 2
        )
        rel = str(log_path.relative_to(self._settings.repo_root))
        return _ok(
            {"service": service, "counts": dict(counts), "lines": lines},
            [{"file": rel, "section": f"{service}.log", "lines": f"1-{len(lines)}"}],
        )

    def _tool_git_history(self, args: dict[str, Any]) -> dict[str, Any]:
        commits = [
            {
                "hash": "9f4c1a2",
                "ts": "2026-12-05T18:10:00Z",
                "author": "jan.nowak",
                "message": "Enforce cloud IdP SSO for clinician logins",
                "files": ["config/auth.yaml"],
            },
            {
                "hash": "3b1e8d0",
                "ts": "2026-12-04T15:20:00Z",
                "author": "anna.zielinska",
                "message": "Add local credential cache path to auth.yaml",
                "files": ["config/auth.yaml"],
            },
        ]
        limit = int(args.get("limit") or 5)
        return _ok({"commits": commits[:limit]}, [{"file": "git", "section": "log", "lines": "1-2"}])

    def _tool_read_config(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._tool_read_code(args)

    def _tool_read_code(self, args: dict[str, Any]) -> dict[str, Any]:
        path_arg = str(args.get("path", "")).strip()
        resolved = self._safe_resolve(path_arg)
        if resolved is None:
            return _err(f"file_not_found: {path_arg}")
        text = resolved.read_text(encoding="utf-8")
        lines = text.splitlines()
        rel = str(resolved.relative_to(self._settings.repo_root))
        return _ok(
            {"path": rel, "content": text},
            [{"file": rel, "section": resolved.name, "lines": f"1-{len(lines)}"}],
        )

    def _tool_find_external_deps(self, _: dict[str, Any]) -> dict[str, Any]:
        findings: list[dict[str, Any]] = []
        sources: list[dict[str, str]] = []
        cfg_dir = self._root / "config"
        if cfg_dir.exists():
            for p in sorted(cfg_dir.rglob("*")):
                if not p.is_file():
                    continue
                for idx, line in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
                    for match in _URL_RE.finditer(line):
                        host = match.group(1)
                        if host not in {"localhost", "127.0.0.1"}:
                            rel = str(p.relative_to(self._settings.repo_root))
                            findings.append({"file": rel, "line": idx, "host": host, "url": match.group(0)})
                            sources.append({"file": rel, "section": p.name, "lines": str(idx)})
        return _ok({"external_dependencies": findings}, sources)

    def _tool_search_docs(self, args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query", "")).lower()
        k = int(args.get("k") or 3)
        tokens = [t for t in re.findall(r"[a-z0-9_]+", query) if len(t) > 2]
        kb_dirs = [self._settings.repo_root / "kb", self._root / "kb"]
        hits: list[tuple[int, dict[str, Any], dict[str, str]]] = []
        for kb_dir in kb_dirs:
            if not kb_dir.exists():
                continue
            for md in sorted(kb_dir.glob("*.md")):
                rel = str(md.relative_to(self._settings.repo_root))
                lines = md.read_text(encoding="utf-8").splitlines()
                # Split by ## sections
                sections: list[tuple[str, int, int, str]] = []
                cur_title, start = md.name, 1
                buf: list[str] = []
                for idx, line in enumerate(lines, start=1):
                    if line.startswith("## "):
                        if buf:
                            sections.append((cur_title, start, idx - 1, "\n".join(buf)))
                        cur_title, start, buf = line[3:].strip(), idx, [line]
                    else:
                        buf.append(line)
                if buf:
                    sections.append((cur_title, start, len(lines), "\n".join(buf)))
                for title, s_line, e_line, body in sections:
                    hay = (title + " " + body).lower()
                    score = sum(1 for tok in tokens if tok in hay)
                    if score > 0 or not tokens:
                        hits.append(
                            (
                                score,
                                {"file": rel, "section": title, "lines": f"{s_line}-{e_line}", "excerpt": body},
                                {"file": rel, "section": title, "lines": f"{s_line}-{e_line}"},
                            )
                        )
        hits.sort(key=lambda item: item[0], reverse=True)
        top = hits[:k]
        return _ok({"matches": [m for _, m, _ in top]}, [s for _, _, s in top])

    def _tool_backup(self, args: dict[str, Any]) -> dict[str, Any]:
        paths = args.get("paths") or []
        snap_id = f"snap-{uuid4().hex[:8]}"
        self._snapshots[snap_id] = list(paths)
        return _ok({"snapshot_id": snap_id, "paths": paths, "mode": "mock"})

    def _tool_restore(self, args: dict[str, Any]) -> dict[str, Any]:
        snap_id = str(args.get("snapshot_id", ""))
        if snap_id not in self._snapshots:
            return _err(f"unknown_snapshot: {snap_id}")
        return _ok({"restored": snap_id, "paths": self._snapshots[snap_id], "mode": "mock"})

    def _tool_propose_patch(self, args: dict[str, Any]) -> dict[str, Any]:
        entry = {
            "path": str(args.get("path", "")),
            "diff": str(args.get("diff", "")),
            "reason": str(args.get("reason", "")),
        }
        self._applied_patches.append(entry)
        return _ok({"applied": True, "mode": "mock", **entry})

    def _tool_run_command(self, args: dict[str, Any]) -> dict[str, Any]:
        cmd = str(args.get("cmd", "")).strip()
        if not any(cmd.startswith(prefix) for prefix in _WHITELIST_PREFIXES):
            return _err(f"command_not_whitelisted: {cmd}")
        return _ok({"cmd": cmd, "exit_code": 0, "stdout": f"[mock] executed: {cmd}", "mode": "mock"})

    def _tool_draft_incident_report(self, args: dict[str, Any]) -> dict[str, Any]:
        fmt = str(args.get("format", "nis2")).strip().lower()
        content = str(args.get("content", "")).strip()
        if fmt not in {"nis2", "client", "handover"}:
            return _err(f"invalid_format: {fmt}")
        self._settings.reports_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_path = self._settings.reports_dir / f"{ts}_{fmt}.md"
        out_path.write_text(content + "\n", encoding="utf-8")
        try:
            rel = str(out_path.relative_to(self._settings.repo_root))
        except ValueError:
            rel = str(out_path)
        return _ok({"path": rel, "format": fmt}, [{"file": rel, "section": fmt, "lines": "1"}])
