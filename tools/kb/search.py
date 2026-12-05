"""SQLite FTS5 section-aware search over local markdown runbooks (kb/)."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from pathlib import Path
from typing import Any

from tools.common import err_result, make_source, ok_result, rel_path
from tools.config import ToolsConfig, get_config

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}")


def _parse_markdown_sections(path: Path, root: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    file_rel = rel_path(path, root)

    sections: list[dict[str, Any]] = []
    current_heading = path.stem
    start_line = 1
    buf: list[str] = []

    def flush(end_line: int) -> None:
        body = "\n".join(buf).strip()
        if body:
            sections.append(
                {
                    "file": file_rel,
                    "section": current_heading,
                    "start_line": start_line,
                    "end_line": end_line,
                    "content": body,
                }
            )

    for idx, line in enumerate(lines, start=1):
        m = HEADING_RE.match(line)
        if m:
            flush(idx - 1)
            current_heading = m.group(2).strip()
            start_line = idx
            buf = [line]
        else:
            buf.append(line)

    flush(len(lines))
    return sections


def _kb_fingerprint(kb_dir: Path) -> str:
    h = hashlib.sha256()
    for md in sorted(kb_dir.rglob("*.md")):
        st = md.stat()
        h.update(f"{md.as_posix()}:{st.st_mtime_ns}:{st.st_size}\n".encode("utf-8"))
    return h.hexdigest()


def _ensure_index(cfg: ToolsConfig) -> sqlite3.Connection:
    cfg.kb_index_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(cfg.kb_index_db, timeout=10.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.row_factory = sqlite3.Row

    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts USING fts5(
            file UNINDEXED,
            section,
            start_line UNINDEXED,
            end_line UNINDEXED,
            content,
            tokenize='porter unicode61'
        )
        """
    )

    fingerprint = _kb_fingerprint(cfg.kb_dir)
    row = conn.execute("SELECT value FROM meta WHERE key = 'fingerprint'").fetchone()
    if row and row["value"] == fingerprint:
        return conn

    conn.execute("DELETE FROM kb_fts")
    for md in sorted(cfg.kb_dir.rglob("*.md")):
        for sec in _parse_markdown_sections(md, cfg.root):
            conn.execute(
                "INSERT INTO kb_fts (file, section, start_line, end_line, content) VALUES (?, ?, ?, ?, ?)",
                (sec["file"], sec["section"], sec["start_line"], sec["end_line"], sec["content"]),
            )
    conn.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES ('fingerprint', ?)",
        (fingerprint,),
    )
    conn.commit()
    return conn


def _run_fts_query(conn: sqlite3.Connection, fts_expr: str, k: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT file, section, start_line, end_line, content, bm25(kb_fts) AS score
        FROM kb_fts
        WHERE kb_fts MATCH ?
        ORDER BY score ASC
        LIMIT ?
        """,
        (fts_expr, k),
    ).fetchall()


def search_docs(query: str, k: int = 5, config: ToolsConfig | None = None) -> dict[str, Any]:
    cfg = config or get_config()
    if not query or not query.strip():
        return err_result("Query must not be empty.")
    if not cfg.kb_dir.exists():
        return err_result(f"Knowledge base directory not found: {cfg.kb_dir}")

    tokens = TOKEN_RE.findall(query)
    if not tokens:
        return err_result(f"No searchable terms in query: {query!r}")

    k = max(1, min(int(k), 20))
    conn = _ensure_index(cfg)
    try:
        # Try strict AND first, then fall back to OR for natural-language queries
        and_expr = " AND ".join(f'"{t}"' for t in tokens)
        rows = _run_fts_query(conn, and_expr, k)
        if not rows and len(tokens) > 1:
            or_expr = " OR ".join(f'"{t}"' for t in tokens)
            rows = _run_fts_query(conn, or_expr, k)
    finally:
        conn.close()

    matches: list[dict[str, Any]] = []
    sources: list[dict[str, str]] = []
    for r in rows:
        lines_range = f"{r['start_line']}-{r['end_line']}"
        matches.append(
            {
                "file": r["file"],
                "section": r["section"],
                "lines": lines_range,
                "snippet": r["content"][:600],
            }
        )
        sources.append(make_source(file=r["file"], section=r["section"], lines=lines_range))

    return ok_result({"query": query, "count": len(matches), "matches": matches}, sources=sources)
