# TEAM.md — Roles & Plan Until the Deadline

> Deadline: **Sun 6.12, 12:00** (code freeze). Slides must be sent by **11:45** to katarzyna.kowalska@best.pw.edu.pl.
> Technical rules and contracts: [`AGENTS.md`](AGENTS.md). Current state and next tasks for whoever takes over: [`HANDOFF.md`](HANDOFF.md).

## Who does what

| Person | Role | Folders | Deliverable |
|---|---|---|---|
| **Misha** | Agent core: ACP + **LLM deployment** | `agent/` | Ollama + model setup and benchmark, agent connects to JetBrains Air, calls tools, asks for permission, cites sources |
| **Tsimur** | Tools + safety | `tools/` | MCP server with all tools, Black Box, backups, command whitelist |
| **Andrii** | Demo, knowledge base, presentation + night shift 😄 | `demo/`, `kb/`, `docs/` | Demo system with 4 scenarios, runbooks, `DATASET.md`, demo script, slides. Also finishes whatever Misha and Tsimur leave in `HANDOFF.md` |

> 🐍 **Python everywhere** (agent, MCP tools, demo system). Misha loves Python, and a single language for the whole team makes night-time integration faster. No Rust/Go unless absolutely necessary.

## Working in three shifts

The night is split: first two of us, then Andrii alone. Therefore:
- **Everything another person needs must be in the repo**, not in someone's head or in chat.
- Before going to sleep, Misha and Tsimur **must update `HANDOFF.md` and push their code**.
- Andrii starts by reading `HANDOFF.md`, not by asking in chat — we'll be asleep.

### Shift 1: Misha + Tsimur (≈ 23:00 – 03:30)
| Time | Misha | Tsimur |
|---|---|---|
| 23:00–23:45 | Install Ollama + `qwen3:4b` locally, connect to Tsimur's LAN server, quick tool-calling test; `agent/` skeleton, `acp.json.example`, verify connection to Air | Install Ollama, `ollama pull qwen3:30b-a3b`, run `OLLAMA_HOST=0.0.0.0 ollama serve`, share LAN IP; `tools/server.py` skeleton, result format (AGENTS §5.1) |
| 23:45–00:15 | **Together:** `demo/fixtures/minimal` — a couple of logs, one runbook, `ups.json`. Nothing to test on without it | ← |
| 00:15–02:00 | Ollama tool-calling loop, system prompt, mandatory source citations | Read-only tools: `service_status`, `read_logs`, `system_resources`, `power_status`, `git_history`, `search_docs` |
| 02:00–03:00 | `request_permission` before mutating tools, status streaming | `blackbox`, `backup`/`restore`, `run_command` + whitelist, `propose_patch` |
| 03:00–03:30 | **Together:** run scenario `s1` on minimal data, **fill in `HANDOFF.md`**, push to `main` | ← |

### Shift 2: Andrii alone (≈ 03:30 until morning)
In priority order:
1. Read `HANDOFF.md` → install Ollama + pull the model listed there → check that `main` runs.
2. **`demo/medregistry`** + scenarios `s1`…`s4` (`break.sh` / `reset.sh`) + realistic logs + `demo/state/*.json`.
3. **`kb/`**: `emergency.md`, `criticality.md`, `architecture.md`, `nis2_reporting.md` with numbered sections.
4. Items from the "For Andrii" section in `HANDOFF.md` (unfinished tools, bugs).
5. **`docs/DATASET.md`** (required by the jury), **`docs/DEMO_SCRIPT.md`**, slide draft `docs/PRESENTATION.md`.
6. Before leaving / in the morning: update `HANDOFF.md`.

> If something from Misha or Tsimur is broken and blocks you: don't rewrite their code from scratch. Make a minimal fix, note it in `HANDOFF.md`, and keep working using the `demo/state/` files.

### Shift 3: everyone (≈ 09:00 – 12:00)
| Time | Task |
|---|---|
| 09:00–10:00 | Integration: all 4 scenarios end-to-end in Air, fixes |
| 10:00–10:45 | Feature freeze. Demo rehearsal with Wi-Fi off, **record a backup demo video** |
| 10:45–11:30 | Final slides, README, `DATASET.md` |
| **11:45** | **Send the presentation** |
| **12:00** | Code freeze |

## Rules
- Branches: `misha/*`, `tsimur/*`, `andrii/*`. Merge into `main` only what works.
- Changing a shared contract (AGENTS §5)? Update `AGENTS.md` and mention it in `HANDOFF.md`.
- The main goal is **one perfectly working scenario `s1`**. The other three are a bonus.
