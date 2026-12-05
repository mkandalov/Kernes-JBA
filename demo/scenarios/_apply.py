#!/usr/bin/env python3
"""Deterministic scenario generator for Kernes Dyzurny (works without Docker).

Usage:
    python3 demo/scenarios/_apply.py reset
    python3 demo/scenarios/_apply.py s1 | s2 | s3 | s4
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parents[1]
STATE_DIR = DEMO_DIR / "state"
LOGS_DIR = DEMO_DIR / "logs"
CONFIG_DIR = DEMO_DIR / "config"


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.lstrip("\n"), encoding="utf-8")


def apply_reset() -> None:
    _write_json(
        STATE_DIR / "services.json",
        {
            "scenario": "healthy",
            "services": [
                {"name": "auth", "status": "running", "latency_ms": 42, "restarts": 0},
                {"name": "api", "status": "running", "latency_ms": 38, "restarts": 0},
                {"name": "db", "status": "running", "latency_ms": 9, "restarts": 0},
                {"name": "analytics", "status": "running", "latency_ms": 180, "restarts": 0},
            ],
        },
    )
    _write_json(
        STATE_DIR / "resources.json",
        {
            "disk_percent": 41,
            "disk_free_gb": 18.8,
            "memory_percent": 52,
            "cpu_percent": 19,
            "largest_dir": "/var/lib/postgresql (7.4 GB)",
        },
    )
    _write_json(
        STATE_DIR / "ups.json",
        {
            "battery_percent": 100,
            "on_battery": False,
            "estimated_runtime_min": 140,
            "load_watts": 380,
        },
    )
    _write_text(
        CONFIG_DIR / "auth.yaml",
        """
        # MedRegistry Auth Configuration
        auth_mode: cloud_idp
        cloud_idp_url: https://auth.cloud-idp.com/oauth/token
        cloud_timeout_ms: 30000
        local_cache_path: /etc/medregistry/local_credentials.db
        allow_offline_fallback: false
        """,
    )
    _write_text(
        CONFIG_DIR / "api.yaml",
        """
        # MedRegistry Clinical API Configuration
        listen_port: 8000
        db_host: 127.0.0.1
        db_port: 5432
        db_pool_max: 50
        db_pool_timeout_ms: 5000
        """,
    )
    _write_text(
        CONFIG_DIR / "analytics.yaml",
        """
        # MedRegistry Analytics Configuration
        listen_port: 8002
        telemetry_url: https://telemetry.medcloud-saas.eu/ingest
        export_interval_s: 60
        """,
    )
    _write_text(
        LOGS_DIR / "auth.log",
        """
        2026-12-05T22:55:01Z INFO  auth-svc: login ok user=dr.kowalski latency_ms=41
        2026-12-05T22:57:14Z INFO  auth-svc: login ok user=nurse.mazur latency_ms=39
        """,
    )
    _write_text(
        LOGS_DIR / "api.log",
        """
        2026-12-05T22:56:00Z INFO  api-svc: GET /patients/ward-3 200 latency_ms=34
        2026-12-05T22:58:12Z INFO  api-svc: POST /prescriptions 201 latency_ms=45
        """,
    )
    _write_text(
        LOGS_DIR / "db.log",
        """
        2026-12-05T22:55:00Z INFO  postgres: checkpoint complete (0.4s), active_connections=18/100
        """,
    )
    _write_text(
        LOGS_DIR / "analytics.log",
        """
        2026-12-05T22:57:00Z INFO  analytics-svc: batch kpi export ok
        """,
    )


def apply_s1() -> None:
    """s1: Blackout — cloud auth unreachable + UPS 35% + disk 96% (main 5-min demo)."""
    apply_reset()
    _write_json(
        STATE_DIR / "services.json",
        {
            "scenario": "s1_cloud_auth_outage",
            "services": [
                {"name": "auth", "status": "degraded", "latency_ms": 30012, "restarts": 2},
                {"name": "api", "status": "running", "latency_ms": 48, "restarts": 0},
                {"name": "db", "status": "running", "latency_ms": 11, "restarts": 0},
                {"name": "analytics", "status": "degraded", "latency_ms": 15000, "restarts": 1},
            ],
        },
    )
    _write_json(
        STATE_DIR / "resources.json",
        {
            "disk_percent": 96,
            "disk_free_gb": 1.4,
            "memory_percent": 68,
            "cpu_percent": 34,
            "largest_dir": "/var/log/medregistry (14.2 GB)",
        },
    )
    _write_json(
        STATE_DIR / "ups.json",
        {
            "battery_percent": 35,
            "on_battery": True,
            "estimated_runtime_min": 42,
            "load_watts": 410,
        },
    )
    _write_text(
        LOGS_DIR / "auth.log",
        """
        2026-12-05T23:01:02Z INFO  auth-svc: login attempt user=dr.kowalski
        2026-12-05T23:01:32Z ERROR auth-svc: timeout connecting to https://auth.cloud-idp.com/oauth/token after 30000ms
        2026-12-05T23:01:32Z WARN  auth-svc: login rejected user=dr.kowalski reason=idp_unreachable
        2026-12-05T23:02:10Z INFO  auth-svc: login attempt user=dr.nowak
        2026-12-05T23:02:40Z ERROR auth-svc: timeout connecting to https://auth.cloud-idp.com/oauth/token after 30000ms
        2026-12-05T23:02:40Z WARN  auth-svc: login rejected user=dr.nowak reason=idp_unreachable
        2026-12-05T23:03:05Z ERROR auth-svc: timeout connecting to https://auth.cloud-idp.com/oauth/token after 30000ms
        """,
    )
    _write_text(
        LOGS_DIR / "analytics.log",
        """
        2026-12-05T23:01:00Z WARN  analytics-svc: failed pushing telemetry to https://telemetry.medcloud-saas.eu/ingest (network unreachable), retrying in 5s
        2026-12-05T23:01:05Z WARN  analytics-svc: failed pushing telemetry to https://telemetry.medcloud-saas.eu/ingest (network unreachable), retrying in 5s
        """,
    )


def apply_s2() -> None:
    """s2: Bad release reduced db_pool_max from 50 to 5 -> DB connection timeouts."""
    apply_reset()
    _write_json(
        STATE_DIR / "services.json",
        {
            "scenario": "s2_db_pool_exhaustion",
            "services": [
                {"name": "auth", "status": "running", "latency_ms": 44, "restarts": 0},
                {"name": "api", "status": "degraded", "latency_ms": 5120, "restarts": 3},
                {"name": "db", "status": "running", "latency_ms": 14, "restarts": 0},
                {"name": "analytics", "status": "running", "latency_ms": 210, "restarts": 0},
            ],
        },
    )
    _write_text(
        CONFIG_DIR / "api.yaml",
        """
        # MedRegistry Clinical API Configuration
        listen_port: 8000
        db_host: 127.0.0.1
        db_port: 5432
        db_pool_max: 5
        db_pool_timeout_ms: 5000
        """,
    )
    _write_text(
        LOGS_DIR / "api.log",
        """
        2026-12-05T23:10:01Z INFO  api-svc: started with db_pool_max=5 (commit a3f91c2)
        2026-12-05T23:12:04Z ERROR api-svc: pool_acquire_timeout waited 5000ms active=5/5 queued=29 endpoint=/patients/ward-2
        2026-12-05T23:12:06Z ERROR api-svc: pool_acquire_timeout waited 5000ms active=5/5 queued=34 endpoint=/prescriptions
        2026-12-05T23:12:09Z ERROR api-svc: pool_acquire_timeout waited 5000ms active=5/5 queued=41 endpoint=/patients/er
        """,
    )


def apply_s3() -> None:
    """s3: Disk 98% full of runaway error logs -> api crashing on write."""
    apply_reset()
    _write_json(
        STATE_DIR / "services.json",
        {
            "scenario": "s3_disk_full",
            "services": [
                {"name": "auth", "status": "running", "latency_ms": 60, "restarts": 0},
                {"name": "api", "status": "crashed", "latency_ms": 0, "restarts": 7},
                {"name": "db", "status": "degraded", "latency_ms": 340, "restarts": 0},
                {"name": "analytics", "status": "crashed", "latency_ms": 0, "restarts": 5},
            ],
        },
    )
    _write_json(
        STATE_DIR / "resources.json",
        {
            "disk_percent": 98,
            "disk_free_gb": 0.4,
            "memory_percent": 71,
            "cpu_percent": 42,
            "largest_dir": "/var/log/medregistry (18.9 GB)",
        },
    )
    _write_text(
        LOGS_DIR / "api.log",
        """
        2026-12-05T23:15:11Z ERROR api-svc: OSError: [Errno 28] No space left on device: '/var/log/medregistry/api.log'
        2026-12-05T23:15:12Z FATAL api-svc: unable to flush audit buffer, exiting (code 1)
        """,
    )


def apply_s4() -> None:
    """s4: UPS battery at 28% on battery power -> must shed non-critical services."""
    apply_reset()
    _write_json(
        STATE_DIR / "services.json",
        {
            "scenario": "s4_low_ups_battery",
            "services": [
                {"name": "auth", "status": "running", "latency_ms": 49, "restarts": 0},
                {"name": "api", "status": "running", "latency_ms": 51, "restarts": 0},
                {"name": "db", "status": "running", "latency_ms": 12, "restarts": 0},
                {"name": "analytics", "status": "running", "latency_ms": 310, "restarts": 0},
            ],
        },
    )
    _write_json(
        STATE_DIR / "ups.json",
        {
            "battery_percent": 28,
            "on_battery": True,
            "estimated_runtime_min": 31,
            "load_watts": 435,
        },
    )
    _write_text(
        LOGS_DIR / "analytics.log",
        """
        2026-12-05T23:20:00Z INFO  analytics-svc: running heavy nightly KPI aggregation (cpu=62%)
        2026-12-05T23:20:30Z WARN  analytics-svc: external telemetry endpoint unreachable, buffering locally
        """,
    )


SCENARIOS = {
    "reset": apply_reset,
    "s1": apply_s1,
    "s2": apply_s2,
    "s3": apply_s3,
    "s4": apply_s4,
}


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in SCENARIOS:
        print(f"Usage: {sys.argv[0]} [{'|'.join(SCENARIOS)}]", file=sys.stderr)
        sys.exit(2)
    name = sys.argv[1]
    SCENARIOS[name]()
    print(f"[demo] applied scenario: {name} -> {STATE_DIR}")


if __name__ == "__main__":
    main()
