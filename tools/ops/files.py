"""Code/config reader and external dependency scanner."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from tools.common import err_result, make_source, ok_result, rel_path, resolve_safe_path
from tools.config import ToolsConfig, get_config

URL_RE = re.compile(r"https?://([A-Za-z0-9.-]+(?::\d+)?)(/[^\s'\"`<>)]*)?")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
SCANNABLE_EXTS = {
    ".py", ".yaml", ".yml", ".json", ".toml", ".env", ".ini", ".cfg",
    ".conf", ".properties", ".xml", ".js", ".ts", ".java", ".kt", ".sh",
}
SKIP_DIRS = {".git", ".venv", "__pycache__", ".dyzurny", "node_modules", ".pytest_cache"}


def _parse_line_range(lines_spec: str | None, total: int) -> tuple[int, int]:
    if not lines_spec:
        return 1, min(total, 200)
    spec = lines_spec.strip()
    if "-" in spec:
        start_s, end_s = spec.split("-", 1)
        start = max(1, int(start_s))
        end = min(total, int(end_s))
    else:
        start = max(1, int(spec))
        end = min(total, start + 50)
    if end < start:
        end = start
    return start, end


def _read_text_file(path: str, lines: str | None, cfg: ToolsConfig) -> dict[str, Any]:
    if not path:
        return err_result("Path is required.")
    try:
        resolved = resolve_safe_path(path, cfg.root)
    except ValueError as exc:
        return err_result(str(exc))

    if not resolved.exists() or not resolved.is_file():
        return err_result(f"File not found: {path}")

    all_lines = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
    total = len(all_lines)
    try:
        start, end = _parse_line_range(lines, total)
    except ValueError:
        return err_result(f"Invalid lines range: {lines!r} (expected e.g. '1-40')")

    selected = all_lines[start - 1 : end]
    numbered = "\n".join(f"{idx}: {line}" for idx, line in enumerate(selected, start=start))
    file_rel = rel_path(resolved, cfg.root)

    return ok_result(
        {
            "file": file_rel,
            "total_lines": total,
            "lines": f"{start}-{end}",
            "content": numbered,
        },
        sources=[make_source(file=file_rel, lines=f"{start}-{end}")],
    )


def read_code(path: str, lines: str | None = None, config: ToolsConfig | None = None) -> dict[str, Any]:
    return _read_text_file(path, lines, config or get_config())


def read_config(path: str, lines: str | None = None, config: ToolsConfig | None = None) -> dict[str, Any]:
    return _read_text_file(path, lines, config or get_config())


def _iter_scannable_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    files: list[Path] = []
    for p in sorted(target.rglob("*")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file() and (p.suffix.lower() in SCANNABLE_EXTS or p.name.startswith(".env")):
            files.append(p)
    return files


def find_external_deps(path: str | None = None, config: ToolsConfig | None = None) -> dict[str, Any]:
    cfg = config or get_config()
    try:
        target = resolve_safe_path(path, cfg.root) if path else cfg.root
    except ValueError as exc:
        return err_result(str(exc))

    if not target.exists():
        return err_result(f"Path not found: {path}")

    findings: list[dict[str, Any]] = []
    sources: list[dict[str, str]] = []
    seen_sources: set[tuple[str, str]] = set()

    for file_path in _iter_scannable_files(target):
        file_rel = rel_path(file_path, cfg.root)
        try:
            text_lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for lineno, line in enumerate(text_lines, start=1):
            for match in URL_RE.finditer(line):
                host_port = match.group(1)
                host = host_port.split(":")[0].lower()
                if host in LOCAL_HOSTS or host.endswith(".local"):
                    continue
                url = match.group(0)
                findings.append(
                    {
                        "host": host_port,
                        "url": url,
                        "file": file_rel,
                        "line": lineno,
                        "context": line.strip()[:160],
                    }
                )
                key = (file_rel, str(lineno))
                if key not in seen_sources:
                    seen_sources.add(key)
                    sources.append(make_source(file=file_rel, section=host_port, lines=str(lineno)))

    unique_hosts = sorted({f["host"] for f in findings})
    return ok_result(
        {
            "scanned_path": rel_path(target, cfg.root) if target != cfg.root else ".",
            "unique_hosts": unique_hosts,
            "count": len(findings),
            "findings": findings,
        },
        sources=sources,
    )
