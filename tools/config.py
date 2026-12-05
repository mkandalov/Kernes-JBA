"""Configuration & path resolution for Kernes Dyżurny tools.

All paths can be overridden via environment variables so tests and
offline demo setups work seamlessly with or without Docker.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _pick_dir(env_var: str, primary: Path, fallback: Path) -> Path:
    override = os.environ.get(env_var)
    if override:
        return Path(override).expanduser().resolve()
    if primary.exists():
        return primary
    return fallback


@dataclass(frozen=True)
class ToolsConfig:
    root: Path
    state_dir: Path
    logs_dir: Path
    kb_dir: Path
    data_dir: Path
    reports_dir: Path
    whitelist_path: Path
    session_id: str

    @property
    def blackbox_db(self) -> Path:
        override = os.environ.get("DYZURNY_BLACKBOX_DB")
        return Path(override).expanduser().resolve() if override else self.data_dir / "blackbox.db"

    @property
    def kb_index_db(self) -> Path:
        return self.data_dir / "kb_index.db"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"


def get_config() -> ToolsConfig:
    root = Path(os.environ.get("DYZURNY_ROOT", str(REPO_ROOT))).expanduser().resolve()
    minimal = root / "demo" / "fixtures" / "minimal"

    state_dir = _pick_dir("DYZURNY_STATE_DIR", root / "demo" / "state", minimal / "state")
    logs_dir = _pick_dir("DYZURNY_LOGS_DIR", root / "demo" / "logs", minimal / "logs")
    kb_dir = _pick_dir("DYZURNY_KB_DIR", root / "kb", minimal / "kb")

    data_dir = Path(os.environ.get("DYZURNY_DATA_DIR", str(root / ".dyzurny"))).expanduser().resolve()
    reports_dir = Path(os.environ.get("DYZURNY_REPORTS_DIR", str(root / "reports"))).expanduser().resolve()
    whitelist_path = Path(
        os.environ.get("DYZURNY_WHITELIST", str(REPO_ROOT / "tools" / "whitelist.yaml"))
    ).expanduser().resolve()
    session_id = os.environ.get("DYZURNY_SESSION_ID", "default")

    return ToolsConfig(
        root=root,
        state_dir=state_dir,
        logs_dir=logs_dir,
        kb_dir=kb_dir,
        data_dir=data_dir,
        reports_dir=reports_dir,
        whitelist_path=whitelist_path,
        session_id=session_id,
    )
