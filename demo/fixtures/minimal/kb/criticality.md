# Service Criticality & Power Shedding — MedRegistry

## 1. Tier 0 — Must Stay Running
- `db` (patient records database)
- `api` (clinical backend)
- `auth` (clinician sign-in)

## 2. Tier 2 — Shed First on Low Battery (UPS < 40%)
- `analytics` (reporting and telemetry dashboard) — safe to stop with `docker compose stop analytics` to extend UPS runtime by ~25%.
