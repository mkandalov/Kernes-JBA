"""Log reader with level/time filtering, error grouping, and line citations."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from tools.common import err_result, make_source, ok_result, rel_path
from tools.config import ToolsConfig, get_config

LOG_LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)\s+"
    r"(?P<level>DEBUG|INFO|WARN|WARNING|ERROR|CRITICAL|FATAL)\s+"
    r"(?:(?P<svc>[A-Za-z0-9_.-]+)\s+)?"
    r"(?P<msg>.*)$"
)
REL_TIME_RE = re.compile(r"^(\d+)([smhd])$")


def _parse_ts(raw: str) -> datetime | None:
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _parse_since(since: str | None) -> datetime | None:
    if not since:
        return None
    m = REL_TIME_RE.match(since.strip().lower())
    if m:
        val, unit = int(m.group(1)), m.group(2)
        delta = {
            "s": timedelta(seconds=val),
            "m": timedelta(minutes=val),
            "h": timedelta(hours=val),
            "d": timedelta(days=val),
        }[unit]
        return datetime.now(timezone.utc) - delta
    return _parse_ts(since.strip())


def read_logs(
    service: str,
    since: str | None = None,
    level: str | None = None,
    limit: int = 50,
    config: ToolsConfig | None = None,
) -> dict[str, Any]:
    cfg = config or get_config()
    if not service or "/" in service or ".." in service:
        return err_result(f"Invalid service name: {service!r}")

    log_file = cfg.logs_dir / f"{service}.log"
    if not log_file.exists():
        available = sorted(p.stem for p in cfg.logs_dir.glob("*.log")) if cfg.logs_dir.exists() else []
        return err_result(
            f"Log file not found for service '{service}'. Available: {available}"
        )

    since_dt = _parse_since(since)
    wanted_level = level.upper() if level else None
    if wanted_level == "WARNING":
        wanted_level = "WARN"

    limit = max(1, min(int(limit), 500))
    all_lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()

    matched: list[tuple[int, str, str, str]] = []
    level_counts: Counter[str] = Counter()
    grouped_errors: Counter[str] = Counter()

    for lineno, raw in enumerate(all_lines, start=1):
        m = LOG_LINE_RE.match(raw)
        if m:
            line_ts = _parse_ts(m.group("ts"))
            line_level = "WARN" if m.group("level") == "WARNING" else m.group("level")
            msg = m.group("msg").strip()
        else:
            line_ts = None
            line_level = "UNKNOWN"
            msg = raw.strip()

        if since_dt and line_ts and line_ts < since_dt:
            continue
        if wanted_level and line_level != wanted_level:
            continue

        level_counts[line_level] += 1
        if line_level in {"ERROR", "CRITICAL", "FATAL", "WARN"}:
            grouped_errors[f"[{line_level}] {msg}"] += 1
        matched.append((lineno, line_level, msg, raw))

    tail = matched[-limit:]
    file_rel = rel_path(log_file, cfg.root)
    if tail:
        lines_range = f"{tail[0][0]}-{tail[-1][0]}"
    else:
        lines_range = f"1-{len(all_lines)}" if all_lines else "0-0"

    return ok_result(
        {
            "service": service,
            "total_matched": len(matched),
            "level_counts": dict(level_counts),
            "grouped_errors": [
                {"message": msg, "count": cnt}
                for msg, cnt in grouped_errors.most_common(20)
            ],
            "entries": [
                {"line": ln, "level": lvl, "text": raw}
                for ln, lvl, _, raw in tail
            ],
        },
        sources=[make_source(file=file_rel, section=f"{service} logs", lines=lines_range)],
    )
