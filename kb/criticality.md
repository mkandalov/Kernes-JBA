# Service Criticality & Power Shedding Policy — MedRegistry

> Applies when the clinic server room is running on generator or UPS battery power during a blackout.

## 1. Tier 0 — Life-Critical Clinical Core (Keep Running Until Shutdown)
These services directly support active patient care and must remain online as long as power exists:
- **`db`** — PostgreSQL patient records and medication orders. Never stop except for orderly shutdown at UPS < 10%.
- **`api`** — Clinical backend serving ward terminals over the local clinic LAN.
- **`auth`** — Clinician sign-in (must operate in `local_cache` mode when internet uplink is lost; see `kb/emergency.md` §2).

## 2. Tier 1 — Operational Support (Keep While UPS >= 25%)
- Local Black Box audit writer and configuration backup store (negligible power draw, legally required for NIS2 evidence).

## 3. Tier 2 — Non-Critical Services (Shed First When UPS < 40%)
When `power_status` reports `on_battery: true` and **`battery_percent < 40`** (or estimated runtime < 60 minutes):
- **`analytics`** — Management reporting, KPI aggregation, and cloud telemetry exporter.
  - Safe to stop immediately: `docker compose stop analytics`.
  - Expected benefit: reduces server CPU/RAM load and extends UPS runtime by **~20–25%**.
  - Zero impact on clinical care or patient safety; historical data can be recomputed after power returns.

## 4. Emergency Orderly Shutdown Threshold (UPS < 15%)
If `battery_percent < 15` and generator fuel is unavailable:
1. Draft a shift handover note and NIS2 early warning (`draft_incident_report`).
2. Notify clinic head nurse to switch to paper contingency forms.
3. Flush database buffers and perform a clean shutdown to prevent PostgreSQL corruption.
