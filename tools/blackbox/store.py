"""SHA-256 hash-chained audit log backed by SQLite (WAL mode).

Event format (AGENTS.md §5.3):
{
  "ts": "ISO-8601",
  "session": "id",
  "type": "tool_call|tool_result|decision|permission|patch",
  "payload": {},
  "prev_hash": "sha256",
  "hash": "sha256"
}
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GENESIS_HASH = "0" * 64
VALID_TYPES = {"tool_call", "tool_result", "decision", "permission", "patch"}


def _compute_hash(ts: str, session: str, event_type: str, payload_json: str, prev_hash: str) -> str:
    canonical = json.dumps(
        {
            "ts": ts,
            "session": session,
            "type": event_type,
            "payload": json.loads(payload_json),
            "prev_hash": prev_hash,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class BlackBox:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    session TEXT NOT NULL,
                    type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    hash TEXT NOT NULL
                )
                """
            )

    def append_event(
        self,
        event_type: str,
        payload: dict[str, Any],
        session: str = "default",
    ) -> dict[str, Any]:
        if event_type not in VALID_TYPES:
            raise ValueError(f"Invalid Black Box event type: {event_type!r}")

        ts = datetime.now(timezone.utc).isoformat()
        payload_json = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT hash FROM events ORDER BY id DESC LIMIT 1").fetchone()
            prev_hash = row["hash"] if row else GENESIS_HASH
            digest = _compute_hash(ts, session, event_type, payload_json, prev_hash)
            conn.execute(
                """
                INSERT INTO events (ts, session, type, payload, prev_hash, hash)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (ts, session, event_type, payload_json, prev_hash, digest),
            )
            conn.commit()

        return {
            "ts": ts,
            "session": session,
            "type": event_type,
            "payload": json.loads(payload_json),
            "prev_hash": prev_hash,
            "hash": digest,
        }

    def list_events(self, session: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if session:
                rows = conn.execute(
                    """
                    SELECT ts, session, type, payload, prev_hash, hash
                    FROM events WHERE session = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (session, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT ts, session, type, payload, prev_hash, hash
                    FROM events
                    ORDER BY id DESC LIMIT ?
                    """,
                    (limit,),
                ).fetchall()

        events = [
            {
                "ts": r["ts"],
                "session": r["session"],
                "type": r["type"],
                "payload": json.loads(r["payload"]),
                "prev_hash": r["prev_hash"],
                "hash": r["hash"],
            }
            for r in reversed(rows)
        ]
        return events

    def verify_chain(self) -> dict[str, Any]:
        errors: list[str] = []
        expected_prev = GENESIS_HASH
        count = 0

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, ts, session, type, payload, prev_hash, hash FROM events ORDER BY id ASC"
            ).fetchall()

        for row in rows:
            count += 1
            if row["prev_hash"] != expected_prev:
                errors.append(
                    f"Event #{row['id']}: prev_hash mismatch (expected {expected_prev[:12]}..., got {row['prev_hash'][:12]}...)"
                )
            recomputed = _compute_hash(
                row["ts"], row["session"], row["type"], row["payload"], row["prev_hash"]
            )
            if row["hash"] != recomputed:
                errors.append(
                    f"Event #{row['id']}: hash mismatch (tampered payload or metadata)"
                )
            expected_prev = row["hash"]

        return {"valid": len(errors) == 0, "count": count, "errors": errors}


def main() -> int:
    from tools.config import get_config

    cfg = get_config()
    bb = BlackBox(cfg.blackbox_db)
    result = bb.verify_chain()
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
