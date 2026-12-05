"""Snapshot backup & restore for files and directories before mutations."""

from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.common import err_result, ok_result, rel_path, resolve_safe_path
from tools.config import ToolsConfig, get_config


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_backup(paths: list[str], config: ToolsConfig | None = None) -> dict[str, Any]:
    cfg = config or get_config()
    if not paths:
        return err_result("At least one path is required for backup.")

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snapshot_id = f"snap-{ts}-{uuid.uuid4().hex[:8]}"
    snap_dir = cfg.backups_dir / snapshot_id
    files_dir = snap_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    missing: list[str] = []

    for raw_path in paths:
        try:
            src = resolve_safe_path(raw_path, cfg.root)
        except ValueError as exc:
            return err_result(str(exc))

        if not src.exists():
            missing.append(raw_path)
            continue

        rel = rel_path(src, cfg.root)
        dst = files_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)

        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
            entries.append({"path": rel, "is_dir": True})
        else:
            shutil.copy2(src, dst)
            entries.append({"path": rel, "is_dir": False, "sha256": _sha256_file(src)})

    if not entries:
        shutil.rmtree(snap_dir, ignore_errors=True)
        return err_result(f"None of the requested paths exist: {missing}")

    manifest = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "entries": entries,
        "missing": missing,
    }
    (snap_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return ok_result(
        {
            "snapshot_id": snapshot_id,
            "backed_up": [e["path"] for e in entries],
            "missing": missing,
        }
    )


def restore_backup(snapshot_id: str, config: ToolsConfig | None = None) -> dict[str, Any]:
    cfg = config or get_config()
    if not snapshot_id or "/" in snapshot_id or ".." in snapshot_id:
        return err_result(f"Invalid snapshot_id: {snapshot_id!r}")

    snap_dir = cfg.backups_dir / snapshot_id
    manifest_path = snap_dir / "manifest.json"
    if not manifest_path.exists():
        return err_result(f"Snapshot not found: {snapshot_id}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files_dir = snap_dir / "files"
    restored: list[str] = []

    for entry in manifest.get("entries", []):
        rel = entry["path"]
        src = files_dir / rel
        dst = resolve_safe_path(rel, cfg.root)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if entry.get("is_dir"):
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
        restored.append(rel)

    return ok_result({"snapshot_id": snapshot_id, "restored": restored})


def list_backups(config: ToolsConfig | None = None) -> dict[str, Any]:
    cfg = config or get_config()
    if not cfg.backups_dir.exists():
        return ok_result({"snapshots": []})

    snapshots = []
    for manifest_path in sorted(cfg.backups_dir.glob("*/manifest.json"), reverse=True):
        try:
            snapshots.append(json.loads(manifest_path.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return ok_result({"snapshots": snapshots})
