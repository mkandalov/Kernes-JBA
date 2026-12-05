"""Tests for snapshot backup & restore."""

from __future__ import annotations

from pathlib import Path

from tools.backup.store import create_backup, list_backups, restore_backup


def test_backup_and_restore_roundtrip(workspace: Path) -> None:
    cfg_rel = "demo/fixtures/minimal/configs/auth.yaml"
    cfg_file = workspace / cfg_rel
    original = cfg_file.read_text(encoding="utf-8")

    b_res = create_backup([cfg_rel])
    assert b_res["ok"] is True
    snap_id = b_res["data"]["snapshot_id"]
    assert cfg_rel in b_res["data"]["backed_up"]

    # Mutate file
    cfg_file.write_text("auth:\n  mode: broken\n", encoding="utf-8")
    assert cfg_file.read_text(encoding="utf-8") != original

    # Restore
    r_res = restore_backup(snap_id)
    assert r_res["ok"] is True
    assert cfg_file.read_text(encoding="utf-8") == original

    # List snapshots
    l_res = list_backups()
    assert l_res["ok"] is True
    assert any(s["snapshot_id"] == snap_id for s in l_res["data"]["snapshots"])


def test_backup_rejects_path_traversal(workspace: Path) -> None:
    res = create_backup(["../../etc/passwd"])
    assert res["ok"] is False
    assert "escapes workspace root" in res["error"]


def test_restore_missing_snapshot(workspace: Path) -> None:
    res = restore_backup("snap-does-not-exist")
    assert res["ok"] is False
    assert "not found" in res["error"].lower()
