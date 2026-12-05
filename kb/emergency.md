# Emergency Procedures — MedRegistry On-Call Runbook

> Owner: Core Platform Team (Kernes Software House) · Last reviewed: 2026-11-18 · Applies to: `MedRegistry` on-prem clinic deployments

## 1. Golden Rules Before Any Change
1. **Always snapshot first.** Never edit a production configuration file or restart a service without taking a backup snapshot (`backup`).
2. **Never restart `db` blindly.** Verify no active clinical write transactions are mid-commit before touching PostgreSQL.
3. **Require operator sign-off.** All mutating actions (`propose_patch`, `run_command`, `restore`) must be explicitly approved by the on-call engineer.
4. **Document everything.** Every action must remain in the local Black Box audit log for the morning handover and NIS2 compliance.

## 2. Offline Sign-In Fallback (External Identity Provider Unreachable)
**When to use:** Clinicians report they cannot authenticate or sign-in screens hang during an internet outage, blackout, or external SSO failure.

**Procedure:**
1. Inspect `demo/config/auth.yaml` and confirm whether sign-in is delegated to an external cloud identity endpoint.
2. Create a backup snapshot of `demo/config/auth.yaml`.
3. Update `demo/config/auth.yaml`:
   - Change `auth_mode` from `cloud_idp` to `local_cache`.
   - Set `allow_offline_fallback` to `true`.
4. Restart the authentication container: `docker compose restart auth`.
5. Confirm that `auth` latency drops below `200 ms` and clinicians can sign in with cached local credentials.
6. Keep `cloud_idp_url` intact so normal SSO can be re-enabled once external connectivity returns.

## 3. Database Connection Exhaustion After a Recent Release
**When to use:** Clinical API requests stall waiting for a database slot, or error rates spike shortly after a code/configuration deployment.

**Procedure:**
1. Inspect recent git commits (`git_history`) touching `demo/config/api.yaml` or database pool settings.
2. Compare `db_pool_max` in `demo/config/api.yaml` against the baseline minimum for clinic load (**minimum 40, recommended 50**). Values below 15 will starve concurrent ward terminals.
3. Create a backup snapshot of `demo/config/api.yaml`.
4. Restore `db_pool_max: 50` (and `db_pool_timeout_ms: 5000`) via `propose_patch`, or revert the offending commit.
5. Restart the backend service: `docker compose restart api`.
6. Verify error rate returns to zero in `api` logs.

## 4. Storage Exhaustion Caused by Runaway Log Growth
**When to use:** Host storage utilisation exceeds **90%** (warning) or **95%** (critical), causing services to crash or fail to write state.

**Procedure:**
1. Confirm disk usage with `system_resources` and check which directory dominates consumption (typically `/var/log/medregistry` during repeated retry loops).
2. **Never delete database data files** under `/var/lib/postgresql`.
3. Run the approved log rotation script: `scripts/rotate_logs.sh`.
4. Verify free disk space rises above **20%** and crashed services recover.
5. If a retry storm is still active (for example an unreachable cloud endpoint), fix the underlying dependency first (see §2) so the disk does not fill up again.

## 5. Rollback Procedure
If a configuration change worsens latency or introduces new errors within 2 minutes of restart:
1. Call `restore` with the `snapshot_id` created before the edit.
2. Restart the affected service (`docker compose restart <service>`).
3. Escalate in the shift handover note (`draft_incident_report(format="handover")`).
