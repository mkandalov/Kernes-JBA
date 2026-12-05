"""Git history tool returning recent commits, short diffs, and source citations."""

from __future__ import annotations

import subprocess
from typing import Any

from tools.common import err_result, make_source, ok_result
from tools.config import ToolsConfig, get_config


def git_history(
    path: str | None = None,
    since: str | None = None,
    limit: int = 10,
    config: ToolsConfig | None = None,
) -> dict[str, Any]:
    cfg = config or get_config()
    limit = max(1, min(int(limit), 30))

    cmd = [
        "git",
        "log",
        f"-n{limit}",
        "--date=iso-strict",
        "--pretty=format:%H%x1f%ad%x1f%an%x1f%s",
    ]
    if since:
        cmd.append(f"--since={since}")
    if path:
        cmd.extend(["--", path])

    try:
        proc = subprocess.run(
            cmd,
            cwd=cfg.root,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except OSError as exc:
        return err_result(f"Failed to run git: {exc}")

    if proc.returncode != 0:
        return err_result(proc.stderr.strip() or "git log failed")

    commits: list[dict[str, Any]] = []
    sources: list[dict[str, str]] = []

    for line in proc.stdout.strip().splitlines():
        if not line:
            continue
        parts = line.split("\x1f")
        if len(parts) != 4:
            continue
        sha, date_str, author, subject = parts

        diff_cmd = ["git", "show", "--stat", "--patch", "-U2", "--format=", sha]
        if path:
            diff_cmd.extend(["--", path])
        diff_proc = subprocess.run(
            diff_cmd,
            cwd=cfg.root,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        diff_text = (diff_proc.stdout or "").strip()
        if len(diff_text) > 1200:
            diff_text = diff_text[:1200] + "\n... (truncated)"

        short_sha = sha[:8]
        commits.append(
            {
                "hash": short_sha,
                "full_hash": sha,
                "date": date_str,
                "author": author,
                "subject": subject,
                "diff": diff_text,
            }
        )
        sources.append(make_source(file=path or "git", section=f"commit {short_sha}: {subject}"))

    return ok_result({"count": len(commits), "commits": commits}, sources=sources)
