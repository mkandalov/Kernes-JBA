# Service Criticality Matrix

## 1. Tier 1 — Life & Clinical Operations (Keep Running)
- `db`: Patient registry database. Never stop unless UPS drops below 10%.
- `auth`: Staff authentication. Required for all clinical access.
- `api`: Core patient registry API.

## 2. Tier 3 — Non-Critical Shedding Candidates (Stop When UPS < 40%)
- `analytics`: Reporting and dashboard metrics. Safe to stop immediately during power outage (`docker compose stop analytics`).
