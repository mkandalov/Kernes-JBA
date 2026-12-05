# Emergency Runbook — MedRegistry

## 1. General Rules
Always create a snapshot backup of configuration files before modifying them. Never restart `db` while active clinical writes are in progress.

## 2. Offline Sign-In Fallback (When External Identity Verification Fails)
When doctors cannot sign in because external identity verification cannot be reached (for example during an uplink outage or blackout):

1. Verify `config/auth.yaml`.
2. Switch `auth_mode` from `cloud_idp` to `local_cache` and set `allow_offline_fallback: true`.
3. Create a backup before saving the config.
4. Restart the `auth` service (`docker compose restart auth`).
5. Confirm that clinicians can sign in using cached local credentials.

## 3. High Disk Usage From Error Logs
If disk usage exceeds 90% due to rapid error logging, rotate and archive logs older than 1 hour using `scripts/rotate_logs.sh`.
