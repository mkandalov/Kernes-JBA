# Incident Reporting & NIS2 Compliance Guide

> Reference: EU Directive 2022/2555 (NIS2), Article 23 — applicable to managed ICT service providers supporting healthcare clients.

## 1. Statutory Deadlines (NIS2 Art. 23)
1. **Early Warning — within 24 hours** of becoming aware of a significant incident:
   - Indicate whether the incident is suspected to be caused by unlawful/malicious acts (cyberattack) or operational/infrastructure failure (e.g., power blackout, uplink loss).
   - State whether it is likely to have a cross-border or clinical service impact.
2. **Incident Notification — within 72 hours**:
   - Initial assessment of severity and impact, indicators of compromise (if any), and mitigation actions taken.
3. **Final Report — within 1 month**:
   - Detailed root-cause analysis, timeline, and long-term preventive measures.

## 2. Required Fields for an Early Warning Draft
When generating a `nis2` report (`draft_incident_report(format="nis2", ...)`), always include:
- Incident ID & detection timestamp (UTC)
- Affected client & system (`MedRegistry — Warsaw Clinic #4`)
- Initial severity (`Sev-1` if clinical sign-in or patient records are unavailable; `Sev-2` if degraded)
- Suspected cause (uplink/power outage vs bad deployment vs cyberattack)
- Immediate containment & recovery actions taken (with timestamps and operator approvals)
- Local evidence & source citations (log files, git commits, runbook sections, Black Box audit log reference)

## 3. Client SLA Update & Shift Handover
- **Client summary (`format="client"`):** plain, jargon-free explanation of impact, fix applied, and whether patient data remained intact.
- **Shift handover (`format="handover"`):** open watch items (UPS battery %, disk %, temporary offline mode that must be reverted once internet returns) and snapshot IDs for rollback.
