"""Tests for SQLite FTS5 knowledge base search with citations."""

from __future__ import annotations

from pathlib import Path

from tools.kb.search import search_docs


def test_search_docs_finds_local_auth_fallback(workspace: Path) -> None:
    res = search_docs("identity broker local credential cache", k=3)
    assert res["ok"] is True
    assert res["data"]["count"] >= 1
    assert len(res["sources"]) >= 1

    top = res["data"]["matches"][0]
    assert "emergency.md" in top["file"]
    assert "2. Local Credential Cache Fallback" in top["section"]
    assert "-" in top["lines"]


def test_search_docs_finds_criticality(workspace: Path) -> None:
    res = search_docs("UPS analytics stop", k=3)
    assert res["ok"] is True
    assert any("criticality.md" in m["file"] for m in res["data"]["matches"])


def test_search_docs_reindexes_on_kb_change(workspace: Path) -> None:
    # First search builds index
    assert search_docs("local_cache")["ok"] is True

    # Add a new runbook file
    new_doc = workspace / "demo" / "fixtures" / "minimal" / "kb" / "db_pool.md"
    new_doc.write_text("# DB Tuning\n\n## 1. Connection Pool\nKeep pool_size at 50.\n", encoding="utf-8")

    res = search_docs("pool_size 50")
    assert res["ok"] is True
    assert any("db_pool.md" in m["file"] for m in res["data"]["matches"])
