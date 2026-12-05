"""Incident report drafter (NIS2, client summary, and shift handover)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tools.blackbox.store import BlackBox
from tools.common import err_result, make_source, ok_result, rel_path
from tools.config import ToolsConfig, get_config

VALID_FORMATS = {"nis2", "client", "handover"}


def _format_timeline(events: list[dict[str, Any]]) -> str:
    if not events:
        return "- _(No Black Box events recorded yet.)_"
    lines = []
    for ev in events[-20:]:
        etype = ev["type"]
        payload = ev.get("payload", {})
        tool = payload.get("tool") or payload.get("path") or ""
        detail = payload.get("reason") or payload.get("ok")
        summary = f"`{etype}`"
        if tool:
            summary += f" ({tool})"
        if detail is not None and etype != "tool_call":
            summary += f" — {detail}"
        lines.append(f"- **{ev['ts']}** · {summary}")
    return "\n".join(lines)


def draft_incident_report(
    format: str,
    title: str = "Production Incident — MedRegistry",
    summary: str = "",
    root_cause: str = "",
    actions_taken: list[str] | None = None,
    session_id: str | None = None,
    config: ToolsConfig | None = None,
) -> dict[str, Any]:
    cfg = config or get_config()
    fmt = (format or "").strip().lower()
    if fmt not in VALID_FORMATS:
        return err_result(f"Invalid report format {format!r}. Expected one of: {sorted(VALID_FORMATS)}")

    now = datetime.now(timezone.utc)
    ts_iso = now.isoformat()
    ts_slug = now.strftime("%Y%m%dT%H%M%SZ")

    bb = BlackBox(cfg.blackbox_db)
    events = bb.list_events(session=session_id, limit=50)
    verification = bb.verify_chain()
    timeline_md = _format_timeline(events)
    actions_md = (
        "\n".join(f"- {a}" for a in actions_taken)
        if actions_taken
        else "- _(See Black Box timeline below.)_"
    )

    if fmt == "nis2":
        content = f"""# NIS2 Early Warning Incident Report (24h)

- **Incident Title:** {title}
- **Generated (UTC):** {ts_iso}
- **Directive Reference:** EU NIS2 Directive 2022/2555 (Art. 23 — 24h Early Warning)
- **Black Box Integrity:** {"VERIFIED" if verification["valid"] else "FAILED"} ({verification["count"]} chained events)

## 1. Executive Summary
{summary or "Service disruption detected during offline / connectivity-loss event."}

## 2. Suspected Root Cause
{root_cause or "Under investigation — see evidence timeline below."}

## 3. Mitigation & Containment Actions
{actions_md}

## 4. Audit Timeline (Black Box)
{timeline_md}

## 5. Next Steps (72h Full Notification)
- Confirm full restoration of upstream connectivity and normal authentication mode.
- Perform root-cause post-mortem and submit 72h NIS2 update if required.
"""
    elif fmt == "client":
        content = f"""# Client Incident Summary

- **Incident:** {title}
- **Date (UTC):** {ts_iso}
- **Status:** Mitigated / Monitored

## What Happened
{summary or "An operational incident affected system availability."}

## Root Cause
{root_cause or "Identified during on-call triage (details in engineering log)."}

## Actions Taken
{actions_md}

## Timeline
{timeline_md}
"""
    else:  # handover
        content = f"""# Shift Handover Note

- **Topic:** {title}
- **Handover Time (UTC):** {ts_iso}
- **Black Box Audit:** {"OK" if verification["valid"] else "CHECK REQUIRED"} ({verification["count"]} events)

## Current Situation
{summary or "Emergency mitigation applied during night shift."}

## Root Cause & Active Workarounds
{root_cause or "Check active configs and backup snapshots before reverting temporary changes."}

## Actions Completed This Shift
{actions_md}

## Recent Activity (Black Box)
{timeline_md}

## Recommended Morning Follow-ups
- Verify system health, disk space, and UPS/power state.
- Review any backup snapshots in `.dyzurny/backups/` before permanent cleanup.
"""

    cfg.reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = cfg.reports_dir / f"{fmt}_{ts_slug}.md"
    report_path.write_text(content, encoding="utf-8")
    file_rel = rel_path(report_path, cfg.root)

    return ok_result(
        {
            "format": fmt,
            "file": file_rel,
            "blackbox_verified": verification["valid"],
            "event_count": verification["count"],
            "content": content,
        },
        sources=[make_source(file=file_rel, section=f"{fmt} report")],
    )
