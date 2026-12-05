# System Architecture — MedRegistry (On-Prem Clinic Deployment)

> Maintained by Kernes Software House under 24/7 SLA (max 1 hour Sev-1 downtime).

## 1. Topology Overview
`MedRegistry` runs on a single on-premise server inside the clinic's server room, reachable by doctors and nurses over the **internal clinic LAN** even when external internet connectivity is completely lost.

| Service | Port (LAN) | Role | Config File |
|---|---|---|---|
| `auth` | `8001` | Clinician authentication & session tokens | `demo/config/auth.yaml` |
| `api` | `8000` | Patient records, prescriptions, ward schedule | `demo/config/api.yaml` |
| `db` | `5432` | PostgreSQL 16 primary database | managed internally |
| `analytics` | `8002` | Dashboards, KPI batch jobs, external telemetry | `demo/config/analytics.yaml` |

## 2. External Cloud Dependencies (Blackout Risk Map)
Although `MedRegistry` is hosted on-prem, two modules normally talk to external hosts:
1. **`auth` → `https://auth.cloud-idp.com/oauth/token`**:
   - Used in normal operation (`auth_mode: cloud_idp`) for centralized SSO.
   - **Failure mode offline:** every login waits 30 seconds (`cloud_timeout_ms: 30000`) and fails, locking out clinicians.
   - **Mitigation:** local credential cache at `/etc/medregistry/local_credentials.db` (see `kb/emergency.md` §2).
2. **`analytics` → `https://telemetry.medcloud-saas.eu/ingest`**:
   - Pushes anonymised usage metrics every 60 seconds.
   - **Failure mode offline:** retries silently and spams warning logs; safe to stop during outages (see `kb/criticality.md` §3).

## 3. Database Connection Pooling
- `api` maintains a connection pool to `db` configured via `db_pool_max` in `demo/config/api.yaml`.
- Normal clinic peak load (35 ward terminals + lab feeds) requires `db_pool_max >= 40` (standard setting: `50`).
- PostgreSQL `max_connections` is set to `100`.
