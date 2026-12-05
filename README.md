# Kernes Dyżurny — Offline On-Call Copilot for Small IT Companies

> **B#L (BEST Hacking League) — JetBrains AI Track: *Lokalni agenci: Modele Odporne na Kryzys***
>
> A 100% local AI agent that lives inside **JetBrains IDE (Air)** via **ACP (`stdio`)** and helps an ordinary developer handle a production incident when there is **no internet, no ChatGPT, no Google and no senior engineer** to call.

> [!NOTE]
> Status: **concept / early prototype** (hackathon, 5–6.12.2026). This README describes the idea, scope and planned architecture.

---

## 1. The Problem

### Who we build for
**Software houses and small/medium IT companies (20–250 employees).** According to market data this is the **largest group of JetBrains customers** — mostly Java/Kotlin backend teams using IntelliJ IDEA. Poland alone has thousands of them.

These companies:
- build **and maintain** systems for clients (banks, logistics, e-commerce, public sector);
- are bound by **SLA contracts** — every hour of downtime costs money and reputation;
- increasingly fall under **EU NIS2** (managed ICT service providers) — a significant incident must be reported to authorities within **24 h (early warning)** and **72 h (full notification)**.

### The gap
Large corporations have dedicated **SRE / incident-response teams**. A company with 80 people does not.
At 3 a.m. the person on call (*dyżurny*) is a **regular developer** who:
- knows only their own part of the system;
- normally relies on **ChatGPT, Copilot, Google, Stack Overflow** and Slack-ing a senior colleague;
- **is not allowed to paste client code into cloud AI** anyway (NDA, GDPR).

### The crisis
Blackout, cyberattack, cloud outage (think **AWS us-east-1, Oct 2025** or **CrowdStrike, Jul 2024**), or a cut uplink:
- ❌ cloud AI assistants, search, documentation sites — gone;
- ❌ cloud monitoring dashboards — gone;
- ✅ still available: the laptop, the **local network / server room / client's on-prem servers**, the repository, logs, configs and the company's internal docs.

Meanwhile the client's system is failing **precisely because the internet is gone**: login depends on a cloud identity provider, services hang waiting for external APIs, disks fill with error logs, the UPS battery is draining.

---

## 2. The Solution — *Dyżurny*

> **A local AI on-call partner inside IntelliJ that investigates the incident, explains unfamiliar code, finds the right internal procedure (with citations), proposes safe fixes behind an approval button, and drafts the NIS2 / client incident report — all fully offline.**

### What the agent does

| On-call developer's problem | What *Dyżurny* does |
|---|---|
| "I don't know this part of the system" | Reads and **explains unfamiliar code**, maps what depends on what |
| "What exactly is broken?" | Checks services, disk, memory, logs and **correlates them into one diagnosis** |
| "What changed recently?" | Inspects **git history** and points to the suspicious commit |
| "Why does it break *without internet*?" | Finds **hidden external dependencies** (cloud auth, SaaS APIs, telemetry, CDN) in code & configs |
| "How do I fix it?" | Searches the company's **runbooks / docs (local RAG)** and cites **file + section** |
| "I'm afraid to make it worse" | Proposes the fix as a **diff in the IDE**, takes a **backup first**, runs nothing without **ACP `session/request_permission`** |
| "Power is running out" | Reads UPS status and, based on `docs/criticality.md`, proposes **which non-critical services to shut down** |
| "I must report this" | Drafts the **NIS2 early-warning / client incident report** from the collected facts |
| "Morning shift needs to know" | Writes a **shift handover note** |
| "Who did what tonight?" | Every step goes to a tamper-evident **Black Box** (SHA-256 hash-chained audit log) |

### Why it needs an LLM (and not just a script)
A script can `grep "ERROR"`. It **cannot**:
- understand **code and documentation written by humans** and explain it;
- **connect facts** across logs, git, configs and metrics ("timeouts started 2 min after commit `a3f…` reduced the DB pool from 50 to 5");
- match a symptom to a runbook that describes it **in different words**;
- **prioritise under constraints** ("40 min of battery left — keep patient records, stop analytics");
- **write** a fix, an incident report or a handover note.

And it must be **local**: there is no internet, and client code must never leave the machine. That makes it useful **every day** (privacy), not only during a crisis.

---

## 3. Demo Scenario (5 min)

**Setting:** a small Warsaw software house maintains `MedRegistry` — an internal patient-registry system running on-prem at a clinic. Blackout, the clinic runs on a generator + UPS, the uplink is down.

1. A doctor calls: *"Nobody can log in!"* The on-call dev opens IntelliJ and asks *Dyżurny*: **"Doctors can't log in, what's going on?"**
2. 🩺 `service_status` → all containers up, but `auth` responds in 30 s.
3. 📄 `read_logs` → `timeout connecting to auth.cloud-idp.com`.
4. ⚙️ `read_config` + `find_external_deps` → login is delegated to a cloud identity provider.
5. 📖 `search_docs` → *"Emergency mode: local credential cache — `docs/emergency.md` § 2"* (cited).
6. 🗄️ `backup` → snapshot of config before change.
7. ✏️ `propose_patch` → diff in the IDE switching auth to local mode → **developer clicks Accept**.
8. ▶️ `run_command("docker compose restart auth")` → **permission requested → approved** → doctors can log in ✅
9. 🔋 Agent proactively notices: **UPS 35 %, disk 96 % (error logs)** → proposes log cleanup and stopping the `analytics` service (non-critical per `docs/criticality.md`).
10. 📝 `draft_incident_report` → NIS2-style report + shift handover note; the whole session is visible in the **Black Box**.

---

## 4. Architecture (planned)

```mermaid
flowchart LR
    IDE["JetBrains IDE (Air)"] -- "ACP over stdio" --> Agent["Dyżurny agent (Python)"]
    Agent -- "tool calls" --> LLM["Local LLM (Ollama / llama.cpp)"]
    Agent -- "MCP" --> Tools["Ops tools server"]
    Tools --> Sys["Services / Docker / disk / UPS"]
    Tools --> Repo["Git repo + configs + code"]
    Tools --> Docs["Runbooks & docs (local RAG, SQLite FTS5)"]
    Agent --> BB["Black Box (hash-chained audit log + backups)"]
```

- **Agent core:** Python, ACP over `stdio`, configured in `~/.jetbrains/acp.json`.
- **Model:** small local model with tool calling via **Ollama** — `qwen3:30b-a3b` on a 32 GB team machine acting as a **LAN-only "office LLM server"** (one beefy box in the server room, typical for a small company); the same agent runs fully standalone on an 8 GB laptop with `qwen3:4b`.
- **Tools:** exposed via an MCP server, deterministic and testable.
- **Knowledge:** company runbooks, architecture docs, criticality list — indexed locally (SQLite FTS5 / embeddings).
- **Safety:** citations required for every procedure, human approval for every write/command, automatic backup before changes, full audit trail.

### Planned tools

| Tool | Purpose |
|---|---|
| `service_status` | Which services/containers are up, down or slow |
| `system_resources` | Disk, memory, CPU |
| `power_status` | UPS / battery level and estimated runtime |
| `read_logs` | Filter and summarise logs by service / time window / level |
| `git_history` | Recent commits and diffs |
| `read_code` / `read_config` | Read source & configuration files |
| `find_external_deps` | Detect calls to external hosts / cloud services |
| `search_docs` | Local RAG over runbooks with file + section citations |
| `propose_patch` | Show a diff in the IDE for approval |
| `run_command` | Execute a whitelisted command — **only after permission** |
| `backup` / `restore` | Snapshot and roll back configs / data |
| `draft_incident_report` | NIS2 / client incident report and handover note |

### Example `~/.jetbrains/acp.json`
```json
{
  "agent_servers": {
    "Dyzurny": {
      "command": "python",
      "args": ["-m", "dyzurny.acp_server"],
      "env": { "OLLAMA_HOST": "http://localhost:11434", "OLLAMA_MODEL": "qwen3:30b-a3b" }
    }
  }
}
```

---

## 5. Data

- **Demo system:** a small dockerised `MedRegistry` service with realistic, intentionally broken scenarios (cloud-auth dependency, bad commit, disk full, low UPS).
- **Logs:** synthetic but realistic application, nginx and system logs generated for each scenario.
- **Knowledge base:** a set of company-style runbooks (`docs/emergency.md`, `docs/criticality.md`, `docs/architecture.md`, …).
- **Reference material:** public NIS2 incident-reporting structure (EU Directive 2022/2555) used as the report template.

---

## 6. Hackathon Criteria Mapping

| Criterion | How we address it |
|---|---|
| Innovation (30 %) | Multi-step reasoning across logs + code + git + docs; 10+ tools; citation-enforced answers |
| Crisis relevance (20 %) | Blackout / cyberattack / cloud outage; no internet; time pressure; SLA & NIS2 deadlines |
| Practical use (20 %) | Small local model on a laptop; useful daily because client code never leaves the machine |
| Design & IDE UX (20 %) | Lives in IntelliJ where the target user already works; diffs, checklists, cited sources |
| Completeness (10 %) | ACP `stdio` + `acp.json`, MCP tools, Black Box, backups, extensible knowledge base |

---

## 7. Team — Kernes
- **Misha** — agent core (`agent/`: Python, ACP, Ollama tool loop)
- **Tsimur** — tools & safety (`tools/`: MCP server, Black Box, backups, command whitelist)
- **Andrii** — demo system, knowledge base, docs & presentation (`demo/`, `kb/`, `docs/`) + night-shift takeover

📌 Roles, timeline and shift plan: [`TEAM.md`](TEAM.md) · Rules & contracts for AI coding agents: [`AGENTS.md`](AGENTS.md) · Current status / handoff: [`HANDOFF.md`](HANDOFF.md)
