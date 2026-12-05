# AGENTS.md — Instructions for AI coding agents

> Read this file **before** touching the repo. Then read [`TEAM.md`](TEAM.md) (who owns what) and [`HANDOFF.md`](HANDOFF.md) (current state, what to do next).

## 1. Project in one paragraph
**Kernes Dyżurny** is a fully offline AI on-call copilot for small IT companies (20–250 people) that have no dedicated SRE team. It runs inside **JetBrains IDE (Air)** via **ACP over `stdio`**, uses a **local LLM (Ollama)** with **tool calling**, investigates incidents across logs, services, git, code, configs and internal runbooks, proposes fixes behind **human approval**, and drafts a **NIS2 / client incident report**. Hackathon: B#L JetBrains AI Track. Hard deadline: **Sun 6.12.2026 12:00**, slides by **11:45**.

## 2. Non-negotiable rules
1. **Offline only.** No runtime calls to the internet. No cloud APIs, no CDNs, no telemetry. Only `localhost` (Ollama, demo services).
2. **No hallucinated procedures.** Every recommended procedure must cite a local source: `file` + `section` (or line range). If nothing is found, the agent says so.
3. **Human in the loop.** Any write, patch or command goes through ACP `session/request_permission`. Read-only tools run freely.
4. **Backup before change.** `backup` is called automatically before any `propose_patch` is applied or any mutating `run_command`.
5. **Everything is logged** to the Black Box (hash-chained audit log). Never bypass it.
6. **Command whitelist.** `run_command` only executes commands from `tools/whitelist.yaml`.
7. **Stay in your area.** Only edit folders owned by your human (see §4). If you must change a shared contract (§5), update this file and note it in `HANDOFF.md`.
8. **Demo must never break.** Keep `main` runnable. Work on branches `misha/*`, `tsimur/*`, `andrii/*`, merge when it works.

## 3. Repository layout (target)
```
Kernes-JBA/
├── agent/                 # Misha — ACP server, LLM tool loop, prompts
│   └── dyzurny/
│       ├── acp_server.py  # ACP over stdio entrypoint
│       ├── loop.py        # Ollama tool-calling loop
│       ├── prompts/       # system prompt, report templates
│       └── mcp_client.py  # talks to tools server
├── tools/                 # Tsimur — MCP tools server + safety
│   ├── server.py          # MCP server exposing all tools
│   ├── ops/               # service_status, logs, resources, power, git...
│   ├── kb/                # search_docs (SQLite FTS5 index)
│   ├── blackbox/          # hash-chained audit log + verify
│   ├── backup/            # snapshot / restore
│   └── whitelist.yaml
├── demo/                  # Andrii — demo system & scenarios
│   ├── medregistry/       # small dockerised "client system"
│   ├── scenarios/         # s1..s4: break / reset scripts + generated logs
│   ├── state/             # simulated ups.json, disk.json (fallback without Docker)
│   └── fixtures/minimal/  # tiny dataset for unit tests (created first!)
├── kb/                    # Andrii — company runbooks (the RAG knowledge base)
│   ├── emergency.md
│   ├── criticality.md
│   └── architecture.md
├── docs/                  # Andrii — dataset docs, presentation, demo script
├── acp.json.example
├── AGENTS.md  TEAM.md  HANDOFF.md  README.md
```

## 4. Ownership
| Area | Owner | Fallback owner after 03:30 |
|---|---|---|
| `agent/` | Misha | Andrii (only items listed in `HANDOFF.md`) |
| `tools/` | Tsimur | Andrii (only items listed in `HANDOFF.md`) |
| `demo/`, `kb/`, `docs/` | Andrii | Misha/Tsimur create minimal fixtures until he arrives |

## 5. Shared contracts (do not change silently)

### 5.1 Tool result format
Every tool returns JSON:
```json
{
  "ok": true,
  "data": { "...": "tool-specific" },
  "sources": [ { "file": "kb/emergency.md", "section": "2. Local auth mode", "lines": "14-38" } ],
  "error": null
}
```
`sources` is mandatory for `search_docs`, `read_code`, `read_config`, `read_logs`, `git_history` (may be empty for others).

### 5.2 Tools
| Tool | Args | Mutating | Notes |
|---|---|---|---|
| `service_status` | `service?` | no | Docker if available, else `demo/state/*.json` |
| `system_resources` | – | no | disk / mem / cpu |
| `power_status` | – | no | reads `demo/state/ups.json` |
| `read_logs` | `service, since?, level?, limit?` | no | returns grouped errors + counts |
| `git_history` | `path?, since?, limit?` | no | commits + short diffs |
| `read_code` / `read_config` | `path, lines?` | no | |
| `find_external_deps` | `path?` | no | external hosts found in code/config |
| `search_docs` | `query, k?` | no | FTS5 over `kb/` with sections |
| `propose_patch` | `path, diff, reason` | **yes** | shown as diff, needs permission |
| `run_command` | `cmd, reason` | **yes** | whitelist + permission |
| `backup` / `restore` | `paths[]` / `snapshot_id` | **yes** | auto-called before mutations |
| `draft_incident_report` | `format: "nis2" \| "client" \| "handover"` | no | writes to `reports/` |

### 5.3 Black Box event
```json
{ "ts": "ISO-8601", "session": "id", "type": "tool_call|tool_result|decision|permission|patch",
  "payload": { }, "prev_hash": "sha256", "hash": "sha256" }
```

### 5.4 Demo scenarios
| ID | Symptom | Root cause | Expected fix |
|---|---|---|---|
| `s1` | Nobody can log in | auth depends on cloud IdP (no internet) | switch to local auth mode (`kb/emergency.md` §2) |
| `s2` | Many DB timeouts | bad commit: pool 50 → 5 | revert commit / restore config |
| `s3` | Service crashes | disk 96 % full of error logs | rotate / clean logs |
| `s4` | UPS 35 % | power running out | stop non-critical services per `kb/criticality.md` |

Each scenario has `demo/scenarios/sN/break.sh` and `reset.sh`.

## 6. Tech choices
- **Python 3.11+** everywhere (one language = faster integration).
- **ACP:** `agent-client-protocol` Python SDK or minimal JSON-RPC over stdio.
- **MCP:** official `mcp` Python SDK.
- **LLM (owner: Misha):** served by **Ollama**. Endpoint from env `OLLAMA_HOST` (default `http://localhost:11434`), model from env `OLLAMA_MODEL`.
  **Setup = "office LLM server":** the strongest team laptop (Tsimur, 32 GB RAM) runs Ollama for the whole team over the **local network** (`OLLAMA_HOST=0.0.0.0 ollama serve`). No internet involved — this mirrors a real small company with one beefy box in the server room.
  | Profile | Model | RAM (Q4) | Where |
  |---|---|---|---|
  | **demo / main** | `qwen3:30b-a3b` | ~19 GB | Tsimur's 32 GB machine. MoE: 30B knowledge, only 3B active → fast even on CPU; strong tool calling |
  | alt strong | `qwen3:14b` | ~9 GB | if 30b-a3b is too slow on Tsimur's hardware, or on 16 GB machines |
  | dev / fallback | `qwen3:4b` | ~2.6 GB | Misha's M2 8 GB for local development and as offline backup if the LAN server is down |
  - Thinking mode off (`/no_think`) for tool loops; on only for final diagnosis/report if latency allows.
  - Keep context ≤ 16k tokens (≤ 8k on `qwen3:4b`), short tool schemas, `temperature` 0.2.
  - Never hard-code host or model; switching must be a one-line env change.
  - **Jury note (task rules allow it):** the demo uses a 32 GB laptop as the local LLM server; on an 8 GB laptop the same agent runs fully standalone with `qwen3:4b`.
- **Storage:** SQLite (WAL) for KB index and Black Box.
- **Demo:** Docker Compose; every tool must also work **without Docker** using `demo/state/` files.

## 7. Definition of done (for any task)
- Runs offline (`Wi-Fi off` test).
- Has at least one smoke test or a reproducible command in the PR/commit message.
- Logged to Black Box if it is a tool.
- `HANDOFF.md` updated if it changes what others should do next.

---

## 8. Sub-agents
When an AI assistant works on this repo, it may split work into the following sub-agents. Each sub-agent gets **only its folder** plus read access to contracts in §5.

### 8.1 `agent-core` (owner: Misha)
> You build the ACP `stdio` server and the Ollama tool-calling loop in `agent/`. Load tools from the MCP server in `tools/`. Enforce: cite sources, call `request_permission` before mutating tools, stop after max 12 tool calls per turn, stream short status updates to the IDE. Output: working `python -m dyzurny.acp_server` connectable from JetBrains Air via `acp.json`.

### 8.2 `tools-engineer` (owner: Tsimur)
> You implement the MCP server in `tools/` exactly per §5.1–5.3. Read-only tools first (`service_status`, `read_logs`, `system_resources`, `power_status`, `git_history`, `search_docs`), then `backup`, `blackbox`, then mutating tools. Every tool must work without Docker using `demo/state/`. Output: `python tools/server.py` + pytest smoke tests against `demo/fixtures/minimal`.

### 8.3 `scenario-builder` (owner: Andrii)
> You build `demo/medregistry` (tiny FastAPI/Flask service with `auth`, `api`, `db`, `analytics`), scenarios `s1..s4` with `break.sh` / `reset.sh`, realistic generated logs, and `demo/state/*.json`. Output: each scenario reproducible in < 10 s, documented in `docs/DEMO_SCRIPT.md`.

### 8.4 `kb-writer` (owner: Andrii)
> You write company-style runbooks in `kb/` with numbered sections so citations are precise: `emergency.md`, `criticality.md`, `architecture.md`, `nis2_reporting.md`. Each runbook must actually contain the fix for the matching scenario in §5.4, phrased **differently** from the log messages (to show the LLM's value over grep).

### 8.5 `docs-presenter` (owner: Andrii)
> You write `docs/DATASET.md` (required by the jury: what data, where from, synthetic vs real), `docs/DEMO_SCRIPT.md` (5-minute demo, minute by minute) and the slide outline `docs/PRESENTATION.md`. Slides due **Sun 11:45**.

### 8.6 `reviewer` (anyone)
> Before merging to `main`: check offline rule, citation rule, permission rule, Black Box logging, and that `s1` demo still works end to end.
