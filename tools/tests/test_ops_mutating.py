"""Tests for mutating tools (propose_patch, run_command, whitelist) and reports."""

from __future__ import annotations

from pathlib import Path

from tools.backup.store import restore_backup
from tools.ops.mutating import propose_patch, run_command
from tools.ops.reports import draft_incident_report


AUTH_DIFF = """--- a/demo/fixtures/minimal/configs/auth.yaml
+++ b/demo/fixtures/minimal/configs/auth.yaml
@@ -2,6 +2,6 @@
 auth:
-  mode: cloud_idp
+  mode: local_cache
   idp_url: https://auth.cloud-idp.com/oauth/token
   timeout_ms: 30000
   local_cache_path: /var/lib/medregistry/local_users.sqlite
-  fallback_enabled: false
+  fallback_enabled: true
"""


def test_propose_patch_preview_apply_and_restore(workspace: Path) -> None:
    rel = "demo/fixtures/minimal/configs/auth.yaml"
    target = workspace / rel
    before = target.read_text(encoding="utf-8")

    # Dry-run preview does not mutate file
    preview = propose_patch(rel, AUTH_DIFF, reason="Preview local auth mode", apply=False)
    assert preview["ok"] is True
    assert preview["data"]["applied"] is False
    assert target.read_text(encoding="utf-8") == before

    # Apply creates backup automatically and updates file
    applied = propose_patch(rel, AUTH_DIFF, reason="Switch to local auth per emergency.md §2", apply=True)
    assert applied["ok"] is True
    assert applied["data"]["applied"] is True
    snap_id = applied["data"]["snapshot_id"]
    assert snap_id is not None

    after = target.read_text(encoding="utf-8")
    assert "mode: local_cache" in after
    assert "fallback_enabled: true" in after

    # Restoring the auto-created backup rolls back cleanly
    restored = restore_backup(snap_id)
    assert restored["ok"] is True
    assert target.read_text(encoding="utf-8") == before


def test_run_command_whitelist_and_injection_block(workspace: Path) -> None:
    # Whitelisted read-only command succeeds
    ok = run_command("ls demo/fixtures/minimal", reason="Inspect minimal fixtures")
    assert ok["ok"] is True
    assert ok["data"]["mutating"] is False
    assert "state" in ok["data"]["stdout"]

    # Non-whitelisted command is blocked
    denied = run_command("rm -rf /", reason="Bad command")
    assert denied["ok"] is False
    assert "not allowed by whitelist" in denied["error"]

    # Shell injection is blocked even with whitelisted prefix
    injected = run_command("ls demo; cat /etc/passwd", reason="Injection attempt")
    assert injected["ok"] is False
    assert "Forbidden shell operator" in injected["error"]


def test_run_command_mutating_takes_auto_backup(workspace: Path) -> None:
    log_rel = "demo/fixtures/minimal/logs/api.log"
    log_file = workspace / log_rel
    original = log_file.read_text(encoding="utf-8")
    assert len(original) > 0

    res = run_command(f"truncate -s 0 {log_rel}", reason="Clear oversized log file")
    assert res["ok"] is True
    assert res["data"]["mutating"] is True
    snap_id = res["data"]["snapshot_id"]
    assert snap_id is not None
    assert log_file.read_text(encoding="utf-8") == ""

    # Verify auto-backup can restore the truncated log
    assert restore_backup(snap_id)["ok"] is True
    assert log_file.read_text(encoding="utf-8") == original


def test_draft_incident_report_all_formats(workspace: Path) -> None:
    for fmt in ("nis2", "client", "handover"):
        res = draft_incident_report(
            format=fmt,
            title="MedRegistry Cloud IdP Outage",
            summary="Doctors could not log in while internet was down.",
            root_cause="Auth delegated to auth.cloud-idp.com.",
            actions_taken=["Switched auth.mode to local_cache"],
        )
        assert res["ok"] is True
        report_file = workspace / res["data"]["file"]
        assert report_file.exists()
        assert "MedRegistry Cloud IdP Outage" in report_file.read_text(encoding="utf-8")

    bad = draft_incident_report(format="pdf")
    assert bad["ok"] is False
