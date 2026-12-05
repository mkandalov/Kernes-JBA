"""Tests for read-only operational diagnostic tools."""

from __future__ import annotations

import subprocess
from pathlib import Path

from tools.ops.files import find_external_deps, read_code, read_config
from tools.ops.git_ops import git_history
from tools.ops.logs import read_logs
from tools.ops.status import power_status, service_status, system_resources


def test_service_status_all_and_filtered(workspace: Path) -> None:
    res = service_status()
    assert res["ok"] is True
    assert res["data"]["backend"] == "state_file"
    names = [s["name"] for s in res["data"]["services"]]
    assert {"auth", "api", "db", "analytics"}.issubset(set(names))

    auth_res = service_status("auth")
    assert auth_res["ok"] is True
    assert len(auth_res["data"]["services"]) == 1
    assert auth_res["data"]["services"][0]["status"] == "degraded"

    missing = service_status("nonexistent")
    assert missing["ok"] is False


def test_system_resources_state_and_live_fallback(workspace: Path) -> None:
    res = system_resources()
    assert res["ok"] is True
    assert res["data"]["source"] == "state_file"
    assert res["data"]["disk"]["used_percent"] == 96.0

    # Remove disk.json to verify live fallback works without state file
    (workspace / "demo" / "fixtures" / "minimal" / "state" / "disk.json").unlink()
    live = system_resources()
    assert live["ok"] is True
    assert live["data"]["source"] == "live"
    assert live["data"]["disk"]["total_gb"] > 0


def test_power_status(workspace: Path) -> None:
    res = power_status()
    assert res["ok"] is True
    assert res["data"]["battery_percent"] == 35
    assert res["data"]["status"] == "on_battery"
    assert len(res["sources"]) == 1


def test_read_logs_groups_errors_and_cites(workspace: Path) -> None:
    res = read_logs("auth", level="ERROR")
    assert res["ok"] is True
    assert res["data"]["total_matched"] == 3
    assert res["data"]["grouped_errors"][0]["count"] == 3
    assert "auth.cloud-idp.com" in res["data"]["grouped_errors"][0]["message"]
    assert len(res["sources"]) == 1
    assert "auth.log" in res["sources"][0]["file"]


def test_read_code_config_and_external_deps(workspace: Path) -> None:
    cfg = read_config("demo/fixtures/minimal/configs/auth.yaml", lines="1-5")
    assert cfg["ok"] is True
    assert "cloud_idp" in cfg["data"]["content"]
    assert cfg["sources"][0]["lines"] == "1-5"

    code = read_code("tools/whitelist.yaml", lines="1-5")
    assert code["ok"] is True
    assert len(code["sources"]) == 1

    deps = find_external_deps("demo/fixtures/minimal/configs")
    assert deps["ok"] is True
    assert "auth.cloud-idp.com" in deps["data"]["unique_hosts"]
    assert len(deps["sources"]) >= 1


def test_git_history_in_temp_repo(workspace: Path) -> None:
    subprocess.run(["git", "init"], cwd=workspace, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@kernes.local"], cwd=workspace, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=workspace, check=True)
    subprocess.run(["git", "add", "demo/fixtures/minimal/configs/auth.yaml"], cwd=workspace, check=True)
    subprocess.run(["git", "commit", "-m", "Add initial auth config"], cwd=workspace, check=True, capture_output=True)

    res = git_history(limit=5)
    assert res["ok"] is True
    assert res["data"]["count"] == 1
    assert res["data"]["commits"][0]["subject"] == "Add initial auth config"
    assert len(res["sources"]) == 1
