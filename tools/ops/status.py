"""System, service, and UPS power status tools (Docker-optional)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from tools.common import err_result, make_source, ok_result, rel_path
from tools.config import ToolsConfig, get_config


def _try_docker_services(root: Path) -> list[dict[str, Any]] | None:
    if os.environ.get("DYZURNY_USE_DOCKER", "0") != "1":
        return None
    if not shutil.which("docker"):
        return None
    try:
        proc = subprocess.run(
            ["docker", "compose", "ps", "--format", "json"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        services = []
        for line in proc.stdout.strip().splitlines():
            item = json.loads(line)
            services.append(
                {
                    "name": item.get("Service") or item.get("Name", "unknown"),
                    "status": item.get("State", "unknown"),
                    "health": item.get("Health", "unknown"),
                    "note": item.get("Status", ""),
                }
            )
        return services or None
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None


def service_status(service: str | None = None, config: ToolsConfig | None = None) -> dict[str, Any]:
    cfg = config or get_config()
    sources: list[dict[str, str]] = []

    services = _try_docker_services(cfg.root)
    backend = "docker"

    if services is None:
        backend = "state_file"
        state_file = cfg.state_dir / "services.json"
        if not state_file.exists():
            return err_result(f"Service state file not found: {state_file}")
        try:
            raw = json.loads(state_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return err_result(f"Invalid JSON in {state_file}: {exc}")
        services = raw.get("services", raw) if isinstance(raw, dict) else raw
        sources.append(make_source(file=rel_path(state_file, cfg.root)))

    if service:
        filtered = [s for s in services if s.get("name") == service]
        if not filtered:
            return err_result(f"Service not found: {service}", sources=sources)
        services = filtered

    return ok_result({"backend": backend, "services": services}, sources=sources)


def _live_system_resources(root: Path) -> dict[str, Any]:
    usage = shutil.disk_usage(root)
    total_gb = round(usage.total / (1024**3), 2)
    used_gb = round(usage.used / (1024**3), 2)
    disk_pct = round((usage.used / usage.total) * 100, 1) if usage.total else 0.0

    mem_total_kb = 0
    mem_avail_kb = 0
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                mem_total_kb = int(line.split()[1])
            elif line.startswith("MemAvailable:"):
                mem_avail_kb = int(line.split()[1])
    mem_used_kb = max(0, mem_total_kb - mem_avail_kb)
    mem_pct = round((mem_used_kb / mem_total_kb) * 100, 1) if mem_total_kb else 0.0

    try:
        load1, load5, load15 = os.getloadavg()
    except OSError:
        load1, load5, load15 = 0.0, 0.0, 0.0

    return {
        "disk": {
            "mount": str(root),
            "used_percent": disk_pct,
            "used_gb": used_gb,
            "total_gb": total_gb,
        },
        "memory": {
            "used_percent": mem_pct,
            "used_gb": round(mem_used_kb / (1024**2), 2),
            "total_gb": round(mem_total_kb / (1024**2), 2),
        },
        "cpu": {
            "load_1m": round(load1, 2),
            "load_5m": round(load5, 2),
            "load_15m": round(load15, 2),
            "cores": os.cpu_count() or 1,
        },
    }


def system_resources(config: ToolsConfig | None = None) -> dict[str, Any]:
    cfg = config or get_config()
    disk_file = cfg.state_dir / "disk.json"
    if disk_file.exists():
        try:
            data = json.loads(disk_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return err_result(f"Invalid JSON in {disk_file}: {exc}")
        return ok_result(
            {"source": "state_file", **data},
            sources=[make_source(file=rel_path(disk_file, cfg.root))],
        )

    return ok_result({"source": "live", **_live_system_resources(cfg.root)})


def power_status(config: ToolsConfig | None = None) -> dict[str, Any]:
    cfg = config or get_config()
    ups_file = cfg.state_dir / "ups.json"
    if not ups_file.exists():
        return err_result(f"UPS state file not found: {ups_file}")
    try:
        data = json.loads(ups_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return err_result(f"Invalid JSON in {ups_file}: {exc}")

    return ok_result(data, sources=[make_source(file=rel_path(ups_file, cfg.root))])
