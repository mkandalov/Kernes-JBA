"""Tests for SHA-256 hash-chained Black Box audit log."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from tools.blackbox.store import GENESIS_HASH, BlackBox


def test_blackbox_chain_and_verify(tmp_path: Path) -> None:
    bb = BlackBox(tmp_path / "blackbox.db")
    e1 = bb.append_event("tool_call", {"tool": "service_status"}, session="s1")
    e2 = bb.append_event("tool_result", {"tool": "service_status", "ok": True}, session="s1")

    assert e1["prev_hash"] == GENESIS_HASH
    assert e2["prev_hash"] == e1["hash"]

    ver = bb.verify_chain()
    assert ver["valid"] is True
    assert ver["count"] == 2
    assert ver["errors"] == []

    events = bb.list_events(session="s1")
    assert len(events) == 2
    assert events[0]["type"] == "tool_call"
    assert events[1]["type"] == "tool_result"


def test_blackbox_detects_tampering(tmp_path: Path) -> None:
    db_path = tmp_path / "blackbox.db"
    bb = BlackBox(db_path)
    bb.append_event("tool_call", {"tool": "read_logs"}, session="s1")
    bb.append_event("decision", {"note": "switch to local_cache"}, session="s1")

    # Tamper directly with SQLite payload
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE events SET payload = '{\"note\":\"tampered\"}' WHERE id = 2")
        conn.commit()

    ver = bb.verify_chain()
    assert ver["valid"] is False
    assert len(ver["errors"]) == 1
    assert "hash mismatch" in ver["errors"][0]


def test_blackbox_rejects_invalid_type(tmp_path: Path) -> None:
    bb = BlackBox(tmp_path / "blackbox.db")
    with pytest.raises(ValueError):
        bb.append_event("unknown_type", {})
