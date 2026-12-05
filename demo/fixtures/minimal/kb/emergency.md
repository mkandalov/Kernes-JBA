# Emergency Procedures — MedRegistry

## 1. General Triage
When external connectivity is lost, verify local service health first and check UPS status.
Always take a configuration backup before editing any production file.

## 2. Local Credential Cache Fallback
When the clinic loses internet uplink and sign-in cannot reach the external identity broker:
1. Back up the active auth configuration (`configs/auth.yaml`).
2. Switch `auth.mode` from `cloud_idp` to `local_cache` and set `fallback_enabled: true`.
3. Restart the `auth` service (`docker compose restart auth` or local service restart).
4. Verify doctors can sign in using cached local credentials.

## 3. Log Disk Exhaustion
If disk usage exceeds 90%, rotate or truncate stale error logs under `/var/log/medregistry` after taking a backup snapshot.
