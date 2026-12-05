# Product & Technical Brief — Kernes Dyżurny

---

## 1. Project Overview & Hackathon Goal

### What it is
**Kernes Dyżurny** is a 100% offline AI on-call copilot for small/medium IT companies (20–250 people) without a dedicated SRE team. It runs inside **JetBrains IDE (Air)** via **ACP over `stdio`**, powered by a **local LLM (Ollama)** and an **MCP tools server**.

### Core problem
During an internet blackout, cyberattack, or cloud outage, a regular developer on call (*dyżurny*) loses ChatGPT, Google, Stack Overflow, and cloud dashboards—and cannot paste client code into cloud AI anyway (NDA/GDPR). Meanwhile, the client's on-prem system breaks *because* the internet is down (cloud IdP timeouts, runaway error logs filling disk, UPS battery draining). Dyżurny investigates across local services, logs, git history, code, configs, and internal runbooks, proposes safe fixes behind human approval, takes automatic backups, logs everything to a tamper-evident audit trail, and drafts EU NIS2 / client incident reports.

### Target user
- **Primary:** Regular backend/full-stack developer on night/weekend on-call duty at a 20–250 person software house using IntelliJ IDEA / JetBrains IDE.
- **Secondary (report consumers):** Morning-shift engineer (handover note), client/account manager (SLA summary), compliance/security officer (NIS2 24h early-warning report).

### Hackathon requirements, constraints & judging criteria
- **Event:** B#L (BEST Hacking League) — JetBrains AI Track (*Lokalni agenci: Modele Odporne na Kryzys*).
- **Hard constraints:**
  - **100% offline at runtime** — zero internet calls, no cloud APIs, **no external CDNs (no Google Fonts, remote icons, or external JS/CSS)**, no telemetry. Only `localhost` and local LAN (Ollama server).
  - **Mandatory source citations** — every recommended procedure must cite a local `file` + `section` + `lines` from `kb/` or inspected files. If nothing is found, the agent must say so.
  - **Human in the loop** — every mutating action (`propose_patch`, `run_command`, `backup`/`restore`) requires explicit approval via ACP `session/request_permission`.
  - **Backup before change** — snapshot backup runs automatically before any applied patch or mutating command.
  - **Tamper-evident audit log** — every tool call, result, and patch is logged to a SHA-256 hash-chained SQLite Black Box.
  - **Command whitelist** — `run_command` only executes argv prefixes listed in `tools/whitelist.yaml` (no shell operators).
- **Judging criteria:**
  - Innovation — **30%** (multi-step reasoning across logs + code + git + docs, 15 tools, citation enforcement)
  - Crisis relevance — **20%** (blackout/outage, no internet, time pressure, SLA & NIS2 deadlines)
  - Practical use — **20%** (runs on local laptop / LAN server, daily privacy benefit)
  - Design & IDE UX — **20%** (lives in JetBrains IDE; clear diffs, checklists, cited sources, approval gates)
  - Completeness — **10%** (ACP `stdio`, MCP tools, Black Box, backups, extensible KB)

### End-to-end demo flow (5 minutes, primary scenario `s1`)
**Setting:** On-prem clinic system `MedRegistry` (`auth`, `api`, `db`, `analytics`). Internet uplink is cut; clinic is on generator + UPS.
1. Developer opens JetBrains IDE and asks Dyżurny: *"Doctors can't log in, what's going on?"*
2. Agent calls `service_status` → all services up, `auth` is `degraded` (`30012ms` latency).
3. Agent calls `read_logs("auth", level="ERROR")` → grouped error: `3x timeout connecting to https://auth.cloud-idp.com/oauth/token`.
4. Agent calls `read_config` + `find_external_deps` → confirms `auth.mode: cloud_idp` points to external host `auth.cloud-idp.com`.
5. Agent calls `search_docs("local credential cache")` → returns `kb/emergency.md` §2 (*Local Credential Cache Fallback*, exact lines cited).
6. Agent proposes config patch via `propose_patch` (switches `mode: cloud_idp` → `local_cache`, `fallback_enabled: true`) → **human reviews diff & approves** → automatic snapshot backup created (`snap-...`), patch applied.
7. Agent requests `run_command("docker compose restart auth")` → **human approves** → service restarts, doctors can log in.
8. Agent proactively checks `power_status` (UPS **35%**, 40 min left) and `system_resources` (disk **96%** full in `/var/log/medregistry`) → consults `kb/criticality.md` §2 → proposes stopping `analytics` and truncating stale logs behind approval.
9. Agent calls `draft_incident_report("nis2")` and/or `"handover"` → writes structured Markdown to `reports/`.
10. Presenter runs `verify_blackbox` → confirms intact SHA-256 hash chain across all session actions.

---

## 2. Platform, Stack & Boundaries

### Target platforms & viewports
- **Primary surface:** **JetBrains IDE (Air)** desktop panel (narrow vertical side-panel ~360–520px wide + main editor diff/file viewer ~900–1400px wide, dark theme default matching IntelliJ Darcula / New UI Dark).
- **Secondary surfaces (if designing companion views):**
  - **MedRegistry Demo App** (`demo/medregistry`, desktop web browser `localhost`, ~1280×800): tiny clinic login + patient-list web app used in the live demo to prove login fails before fix and succeeds after fix.
  - **Optional Local Ops / Black Box Viewer** (desktop web or IDE tool window, `localhost` only): read-only view of Black Box audit chain, backups, service/UPS/disk status, and generated reports.

### Stack in repo
- **Backend / Agent:** Python 3.12+, ACP over `stdio` (`agent/dyzurny/`), Ollama local LLM (`qwen4:35b-a3b` / `qwen3:30b-a3b` on 32 GB LAN laptop; `qwen3:4b` fallback).
- **Tools Server:** Python 3.12+, official `mcp` SDK (`MCPServer` over `stdio`, `tools/server.py`), SQLite (WAL + FTS5), PyYAML.
- **Demo System:** Python (FastAPI/Flask) + Docker Compose (with `demo/state/*.json` fallback when Docker is unavailable).
- **Frontend / UI library in repo:** **None yet.** No React/Vue/Tailwind/CSS exists in the repo. Any web UI (e.g., `demo/medregistry` or optional local viewer) must be **100% self-contained / offline** (bundled CSS/JS or plain HTML/CSS/HTMX, zero CDN links).

### Explicitly out of scope for the hackathon
- Cloud hosting, SaaS multi-tenancy, user accounts/RBAC, OAuth/SSO, billing.
- Mobile / responsive phone layouts.
- Real-time log streaming / Prometheus / Grafana integrations (logs are read on demand from files).
- Arbitrary shell execution outside `tools/whitelist.yaml`.
- Autonomous unattended remediation (human approval is mandatory for every write/command).
- Embedding-based vector DBs (local RAG uses SQLite FTS5).

---

## 3. Full Feature Set

### Must-have for demo
| Feature | What the user can do | Status |
|---|---|---|
| **ACP Agent Chat (JetBrains Air)** | Ask natural-language incident questions, receive streamed step-by-step tool status and cited diagnosis | In progress (`agent/`) |
| **Service Health Check (`service_status`)** | Inspect all services or a single service (`status`, `health`, `latency_ms`, `uptime`, `note`) | **Already built** (`tools/ops/status.py`) |
| **Log Inspection & Error Grouping (`read_logs`)** | Filter logs by `service`, `since`, `level`, `limit`; view grouped error counts + line citations | **Already built** (`tools/ops/logs.py`) |
| **Code & Config Inspection (`read_code`, `read_config`)** | Read workspace files with line numbers and exact line-range citations | **Already built** (`tools/ops/files.py`) |
| **External Dependency Scanner (`find_external_deps`)** | Scan files/dirs for non-localhost URLs/hosts that break offline, with file + line citations | **Already built** (`tools/ops/files.py`) |
| **Local Runbook Search (`search_docs`)** | Search `kb/*.md` via SQLite FTS5; get ranked snippets with `file`, numbered `section`, and `lines` | **Already built** (`tools/kb/search.py`) |
| **Diff Patch Proposal & Apply (`propose_patch`)** | Preview unified diff (`apply=False`) or apply (`apply=True`) with automatic pre-patch backup | **Already built** (`tools/ops/mutating.py`) |
| **Whitelisted Command Runner (`run_command`)** | Run approved commands from `tools/whitelist.yaml` (blocks shell injection; auto-backups mutating commands) | **Already built** (`tools/ops/mutating.py`) |
| **Human Approval Gate** | Approve or reject every mutating tool call via ACP `session/request_permission` before execution | In progress (`agent/`) |
| **Snapshot Backup & Restore (`backup`, `restore`)** | Create SHA-256 manifest snapshots of files/dirs and roll back by `snapshot_id` | **Already built** (`tools/backup/store.py`) |
| **Black Box Audit Log & Verifier (`verify_blackbox`)** | Automatically hash-chain every `tool_call`, `tool_result`, and `patch` in SQLite WAL; verify chain integrity | **Already built** (`tools/blackbox/store.py`) |
| **Incident Report Drafter (`draft_incident_report`)** | Generate `nis2`, `client`, or `handover` Markdown reports in `reports/` pulling Black Box timeline & integrity status | **Already built** (`tools/ops/reports.py`) |
| **UPS Power & System Resource Checks (`power_status`, `system_resources`)** | View UPS battery %, estimated runtime, load, disk %, memory %, CPU load | **Already built** (`tools/ops/status.py`) |
| **Scenario `s1` Demo (`MedRegistry` login outage)** | Trigger broken state (`break.sh`), verify login fails in `MedRegistry`, fix via Dyżurny, verify login works, reset (`reset.sh`) | Planned (`demo/medregistry`; minimal fixtures **already built**) |

### Nice-to-have / Stretch
| Feature | What the user can do | Status |
|---|---|---|
| **Git History Diagnosis (`git_history`)** | Inspect recent commits + short diffs to catch bad deploys (Scenario `s2`: DB pool `50 → 5`) | Tool **already built** (`tools/ops/git_ops.py`); scenario `s2` planned |
| **Scenario `s3` (Disk 96% full) & `s4` (UPS 35% load shedding)** | Trigger and remediate disk exhaustion and battery shedding end-to-end | Tools **already built**; demo scripts planned |
| **Full Company Runbook Set (`kb/`)** | `emergency.md`, `criticality.md`, `architecture.md`, `nis2_reporting.md` | Minimal `emergency.md` & `criticality.md` **already built**; full set planned |
| **Local Black Box / Ops Companion UI** | Visual timeline of hash-chained events, one-click integrity badge, backup list + restore trigger, live service/UPS/disk strip | Planned (optional if time allows) |

---

## 4. User Roles & Core User Flows

### User roles
- **Single local role: On-Call Developer (*Dyżurny*).**
- **No login, no registration, no onboarding wizard** for Dyżurny itself (it is a local IDE agent configured via `~/.jetbrains/acp.json`).
- *(Only `demo/medregistry` has a simple simulated clinic staff login form—e.g. `dr.kowalski`—used solely to demonstrate Scenario `s1` breaking and recovering.)*

### Core flows
1. **Incident Triage & Diagnosis**
   - Entry: Developer types symptom in JetBrains Air chat.
   - Loop: Agent streams short status updates as it calls read-only tools (`service_status` → `read_logs` → `read_config`/`find_external_deps` → `search_docs`), up to max 12 tool calls/turn.
   - Completion: Agent outputs structured diagnosis with clickable file/section/line citations.
2. **Approved Remediation (Patch or Command)**
   - Entry: Agent proposes a fix citing a runbook section.
   - Gate: IDE displays ACP permission prompt with exact diff (`propose_patch`) or exact command + reason (`run_command`).
   - Action: User clicks **Approve** or **Reject**.
   - Completion: On Approve, backend auto-creates a backup snapshot (`snap-...`), applies change, logs `patch`/`tool_result` to Black Box, and reports `snapshot_id` for rollback.
3. **Rollback / Recovery**
   - Entry: User asks to undo a change (or clicks Restore on a snapshot).
   - Gate: Permission prompt for `restore(snapshot_id)`.
   - Completion: Original files restored verbatim from `.dyzurny/backups/<snapshot_id>/`.
4. **Proactive Crisis Check (Disk & UPS)**
   - Entry: User asks for system health or agent checks after primary fix.
   - Completion: Agent surfaces warnings (UPS < 40%, Disk > 90%) paired with `kb/criticality.md` / `kb/emergency.md` citations and approval-gated cleanup/shutdown actions.
5. **Incident Reporting & Audit Verification**
   - Entry: User requests NIS2 report, client summary, or shift handover.
   - Completion: `draft_incident_report` writes Markdown to `reports/<format>_<timestamp>.md` and renders preview; `verify_blackbox` shows `VERIFIED (N events)` or flags tampered event IDs.

---

## 5. Screens, Data & UI States

### View 1: JetBrains Air Agent Conversation Panel (Primary)
- **Inputs:** Free-text prompt input, quick-action chips (e.g., *"Check services"*, *"Check UPS & disk"*, *"Draft NIS2 report"*).
- **Outputs shown:**
  - Collapsible tool-call trace cards (tool name, args, `ok`/error badge, duration).
  - Structured diagnosis card: Symptom → Root Cause → Recommended Fix.
  - **Citation pills** (mandatory): clickable links formatted as `file · section · lines` (e.g. `kb/emergency.md · 2. Local Credential Cache Fallback · L7-12`).
  - **System vitals summary chips** when returned: Services (`auth: degraded 30s`), UPS (`35% · 40m left · on_battery`), Disk (`96% used`).
- **Controls:** Send, Stop generation, Copy response, Open cited file/line.

### View 2: Approval / Permission Modal or Inline Card (ACP `session/request_permission`)
- **Triggered by:** `propose_patch`, `run_command`, `backup`, `restore`.
- **Data shown:**
  - Action type badge (`PATCH` / `COMMAND` / `RESTORE`) + mutating indicator.
  - `reason` string explaining why the action is needed + cited runbook source.
  - For `propose_patch`: syntax-highlighted unified diff + target file path + notice *"Auto-backup snapshot will be created before applying"*.
  - For `run_command`: exact tokenized command (`cmd`), whitelist match confirmation, and auto-backup notice if mutating.
- **Controls:** **Approve & Run** (primary), **Reject** (secondary/destructive-safe).

### View 3: Report Preview & Export View (Markdown Viewer in IDE or Companion)
- **Inputs:** Format selector (`nis2` | `client` | `handover`), optional title/summary overrides.
- **Data shown:** Rendered Markdown report, saved file path (`reports/<format>_<ts>.md`), Black Box verification badge (`VERIFIED` + event count).
- **Controls:** Open file in editor, Copy Markdown, Generate another format.

### View 4: Black Box Audit & Backup Drawer (Optional Companion / Demo View)
- **Data shown:**
  - Integrity header: `CHAIN VERIFIED` (green) or `TAMPER DETECTED` (red, with exact failing event IDs & reason).
  - Chronological event table: `ts`, `session`, `type` (`tool_call`, `tool_result`, `decision`, `permission`, `patch`), `payload` summary, truncated `prev_hash` → `hash`.
  - Backup snapshots list: `snapshot_id`, `created_at`, `backed_up` paths.
- **Controls:** Re-verify chain (`verify_blackbox`), Restore snapshot (`restore` behind confirmation).

### View 5: MedRegistry Clinic Web App (`demo/medregistry` — Demo Prop)
- **Screen A (Login):** Username/password form (`dr.kowalski`), subtle auth-mode indicator (`Cloud IdP` vs `Local Cache`), error banner on 504/timeout.
- **Screen B (Patient Registry Dashboard):** Minimal table of mock patients + service status banner proving clinic operations are restored.

### Required UI states across all views
- **Empty states:** No active incident yet (show suggested on-call prompts); no Black Box events yet; no backup snapshots yet; `search_docs` returns 0 matches (explicitly display *"No matching local runbook found — do not improvise procedure"*).
- **Loading / async states:** Local LLM inference and multi-step tool loops are slow (2–15s per step, up to 12 tool calls). Must show **live step-by-step progress** (e.g., *"Step 2/12: Reading `auth` error logs…"*), skeleton/spinner per tool card, and a cancel button—never a frozen blank spinner.
- **Validation states:** Empty query/command blocked; invalid report format; unified diff mismatch error shown cleanly without modifying target file.
- **Error states:**
  - Ollama unreachable / model loading (show local endpoint `OLLAMA_HOST` + retry).
  - Command blocked by `whitelist.yaml` or forbidden shell operator (show clear security-block callout explaining *why* it was blocked).
  - Path traversal blocked (`Path escapes workspace root`).
  - Missing state/log file (show available services list returned by backend).
  - Black Box chain tampered (high-contrast red alert listing exact corrupted event `#id`).

---

## 6. Technical Constraints That Affect UX

- **100% Offline:** Zero external assets. All icons, fonts, and styles must be system fonts or bundled locally.
- **Tool Contract (`AGENTS.md` §5.1):** Every tool returns `{ "ok": bool, "data": ..., "sources": [{"file", "section", "lines"}], "error": str | null }`. UI components can rely on this exact envelope for uniform error banners and citation chips.
- **Latency & Context Budget:**
  - Local Ollama runs `qwen4:35b-a3b` or `qwen3:30b-a3b` over LAN (32 GB laptop) or `qwen3:4b` standalone. Expect **5–30s per full multi-tool turn**.
  - Context is capped at **8k–16k tokens**, max **12 tool calls/turn**, and tool outputs are truncated (`read_logs` max 500 lines, `git_history` diff truncated at 1200 chars, `run_command` stdout 4000 chars / stderr 2000 chars, `search_docs` snippet 600 chars). UX should favor compact, scannable summaries over dumping raw multi-MB logs.
- **Streaming vs. Request/Response:**
  - Agent ↔ IDE streams status updates and text over ACP `stdio`.
  - Agent ↔ MCP Tools is synchronous request/response per tool call (no live log tailing or WebSocket metrics stream).
- **Strict Safety Boundaries:**
  - `run_command` uses `shell=False` and rejects `;`, `&&`, `||`, `|`, `` ` ``, `$(`, `>`, `<`. Only prefixes in `tools/whitelist.yaml` (`docker compose ps/logs/restart/stop/start`, `git status/log/diff/revert --no-edit`, `df`, `free`, `uptime`, `ls`, `truncate -s 0`, `gzip`) can run.
  - `propose_patch` requires valid unified diff hunks (`@@ -a,b +c,d @@`).
  - No Docker required: `service_status` and `system_resources` seamlessly fall back to `demo/state/*.json`.

---

## 7. Open Questions / Flexible Areas (Design Agent's Call)

1. **Visual identity & tone:** Color palette, typography (system/offline fonts), and crisis-severity hierarchy (e.g., how to distinguish routine diagnostics vs. degraded service vs. critical UPS/disk warning vs. permission-gated mutation) while fitting naturally inside JetBrains Dark UI.
2. **Citation UX:** Best way to present inline vs. grouped source citations (`file · section · lines`) so judges immediately see *"zero hallucination, grounded in local runbooks"* during a 5-minute demo.
3. **Tool-loop progress visualization:** Compact timeline/stepper vs. expandable tool cards for showing 4–8 chained tool calls without overwhelming a narrow IDE side panel.
4. **Companion UI scope:** Whether to include a lightweight local web dashboard (`localhost`) for the Black Box audit chain + UPS/disk/service vitals + report viewer during the jury demo, or keep everything inside JetBrains IDE + `MedRegistry`.
5. **MedRegistry demo app aesthetic:** Simple, clean clinic registry UI design (login screen + patient table + subtle offline/auth-mode badge) that reads clearly on a projector during the live demo.
