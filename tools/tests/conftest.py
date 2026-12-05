"""Pytest fixtures providing an isolated workspace with demo/fixtures/minimal."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture()
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    src_minimal = REPO_ROOT / "demo" / "fixtures" / "minimal"
    dst_minimal = tmp_path / "demo" / "fixtures" / "minimal"
    shutil.copytree(src_minimal, dst_minimal)

    tools_dir = tmp_path / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "tools" / "whitelist.yaml", tools_dir / "whitelist.yaml")

    monkeypatch.setenv("DYZURNY_ROOT", str(tmp_path))
    monkeypatch.setenv("DYZURNY_STATE_DIR", str(dst_minimal / "state"))
    monkeypatch.setenv("DYZURNY_LOGS_DIR", str(dst_minimal / "logs"))
    monkeypatch.setenv("DYZURNY_KB_DIR", str(dst_minimal / "kb"))
    monkeypatch.setenv("DYZURNY_DATA_DIR", str(tmp_path / ".dyzurny"))
    monkeypatch.setenv("DYZURNY_REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("DYZURNY_WHITELIST", str(tools_dir / "whitelist.yaml"))
    monkeypatch.setenv("DYZURNY_SESSION_ID", "test-session")
    monkeypatch.delenv("DYZURNY_BLACKBOX_DB", raising=False)
    monkeypatch.delenv("DYZURNY_USE_DOCKER", raising=False)
    return tmp_path
