# HANDOFF.md — Live Status for Whoever Takes the Next Shift

> Update **before every shift handover**. Newest information on top. Write so that a person (or an AI agent) with zero context knows what to do.

---

## 🟢 Current state
_Last updated: 05.12 23:55 — Tsimur_

- `tools/` MCP server + all 15 tools (read-only ops, SQLite FTS5 KB search, SHA-256 Black Box, snapshot backup/restore, whitelisted `run_command`, unified-diff `propose_patch`, incident report drafter) implemented on branch `tsimur/tools-mvp` with **22 passing pytest tests** (including live MCP stdio round-trip).
- `demo/fixtures/minimal/` created (state JSONs, logs, `auth.yaml`, `emergency.md`, `criticality.md`) so `tools/` and `agent/` work offline without Docker.
- `agent/` and full `demo/medregistry`, `kb/`, `docs/` still pending.

## ▶️ How to run
```bash
# 1. Ollama
# On Tsimur's 32 GB machine (team LLM server, LAN only):
OLLAMA_HOST=0.0.0.0 OLLAMA_VULKAN=1 ollama serve
ollama pull qwen3:30b-a3b  # or qwen4:35b-a3b (requires Ollama >= 0.40.21)
# On other laptops:
export OLLAMA_HOST=http://<tsimur-lan-ip>:11434
export OLLAMA_MODEL=qwen3:30b-a3b
# Standalone fallback (no LAN): ollama pull qwen3:4b && export OLLAMA_MODEL=qwen3:4b OLLAMA_HOST=http://localhost:11434

# 2. Tools server (Python 3.11+, offline, no Docker required)
uv venv .venv && uv pip install --python .venv/bin/python -r tools/requirements.txt
.venv/bin/pytest -v tools/tests
.venv/bin/python tools/server.py
# Verify Black Box hash chain:
.venv/bin/python -m tools.blackbox.store

# 3. Agent (normally started by JetBrains Air via ~/.jetbrains/acp.json)
python -m dyzurny.acp_server

# 4. Demo scenario
./demo/scenarios/s1/break.sh
```

## ✅ Done
- [x] Concept and README
- [x] Roles and plan (TEAM.md), contracts (AGENTS.md)
- [x] `demo/fixtures/minimal/` (state, logs, configs, minimal KB)
- [x] `tools/` MCP server (`tools/server.py`) with all §5.2 tools + `verify_blackbox`
- [x] `tools/blackbox/` SHA-256 hash-chained SQLite WAL audit log + tamper verifier
- [x] `tools/backup/` snapshot backup & restore (auto-called before mutations)
- [x] `tools/kb/` SQLite FTS5 section-aware runbook search with file/section/line citations
- [x] `tools/whitelist.yaml` + injection-safe `run_command` and unified-diff `propose_patch`
- [x] `tools/tests/` (22 tests passing, offline & Docker-free)

## 🔧 In progress / unfinished
| What | Started by | Where it stopped | Files |
|---|---|---|---|
| Live Ollama + Air smoke test | Misha | Waiting for Ollama (`qwen3:4b` locally or Tsimur's `qwen3:30b-a3b`) | `agent/`, `~/.jetbrains/acp.json` |
| Real MCP tools server (`tools/server.py`) | Tsimur | Not started yet — `agent/` auto-switches from mock to MCP as soon as `tools/server.py` exists | `tools/` |

## 🌙 For Andrii (shift 2)
_Misha/Tsimur fill this in before sleeping. Each item: what to do, where, how to verify._
1. **Already done for you:** `kb/*.md`, `demo/scenarios/s1..s4/` (`break.sh`/`reset.sh`), `docs/DATASET.md`, `docs/DEMO_SCRIPT.md`.
2. **Your focus tonight:**
   - Polish slides (`docs/PRESENTATION.md` / deck for **Sun 11:45** submission) based on `docs/DEMO_SCRIPT.md`.
   - Build the offline incident dashboard + Black Box viewer (`dashboard/`) once the design is ready.
   - Optional: dockerised `demo/medregistry` if needed (file-based `demo/state/` already works end-to-end).
   - Help finish any remaining items from `tools/` if Tsimur leaves notes below.
3. Verify end-to-end with `PYTHONPATH=agent agent/.venv/bin/python -m dyzurny.cli "..."`.

## ☀️ For the morning shift (filled in by Andrii)
- _what was done overnight_
- _what is broken / questions for Misha and Tsimur_

## ⚠️ Known issues
- Ollama is not yet installed on Misha's Mac; live LLM test pending either `brew install ollama && ollama pull qwen3:4b` or Tsimur's LAN IP.

## 🧠 Decisions made along the way
- **Final submission:** once the MVP is ready, all code is moved to the registered repo `https://github.com/refrigerator2/KERNES-AGENT-AI`. `Kernes-JBA` is the working repo.
- **LLM:** `qwen3:30b-a3b` on Tsimur's 32 GB laptop as the team's LAN LLM server (demo model); `qwen3:14b` alternative; `qwen3:4b` on Misha's 8 GB M2 for dev and standalone fallback. Owner: Misha (Tsimur only keeps his machine running Ollama). See `AGENTS.md` §6.
- **Night shift:** before sleeping Tsimur leaves his laptop on, plugged in, with `ollama serve` running — or Andrii uses `qwen3:4b`/`qwen3:14b` locally.
- Working folder on Misha's machine: `~/Desktop/JB-Kernes/Kernes-JBA`.
- Python for the whole stack (agent + MCP tools) for faster integration.
- All tools must also work **without Docker**, using `demo/state/*.json`, so the demo cannot fail.
