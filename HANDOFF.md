# HANDOFF.md — Live Status for Whoever Takes the Next Shift

> Update **before every shift handover**. Newest information on top. Write so that a person (or an AI agent) with zero context knows what to do.

---

## 🟢 Current state
_Last updated: 05.12 23:44 — Misha_

- **Misha's `agent/` core is complete and tested (9/9 pytest passing).**
  - ACP `stdio` server (`agent/dyzurny/acp_server.py`) ready for JetBrains Air with **native colored before/after diff previews** (`agent/dyzurny/diff_preview.py`) on `propose_patch` permission prompts.
  - One-command JetBrains Air installer (`agent/install_acp.py`) that merges `"Kernes Dyzurny"` into `~/.jetbrains/acp.json`.
  - Ollama tool-calling loop (`agent/dyzurny/loop.py`) with `think: false` for Qwen3, `temperature=0.2`, automatic `backup` before `propose_patch`/`run_command`, permission gates (`session/request_permission`), and local source citation footer.
  - Real MCP `stdio` client (`agent/dyzurny/mcp_client.py`, verified against FastMCP over stdio) targeting `tools/server.py`, plus automatic fixture-backed mock fallback (`agent/dyzurny/mock_tools.py`) when `tools/server.py` does not exist yet.
  - Minimal `s1` fixtures in `demo/fixtures/minimal/` (`state/*.json`, `logs/auth.log`, `config/auth.yaml`, `kb/emergency.md`, `kb/criticality.md`).
  - Terminal CLI (`python -m dyzurny.cli`) for quick testing without opening IntelliJ.

## ▶️ How to run
```bash
# 0. Setup Python venv (once)
python3 -m venv agent/.venv
agent/.venv/bin/pip install -r agent/requirements.txt

# 1. Run offline unit/smoke tests (no Ollama needed)
PYTHONPATH=agent agent/.venv/bin/pytest -v agent/tests/test_agent.py

# 2. Ollama (on Tsimur's 32 GB machine — LAN LLM server)
OLLAMA_HOST=0.0.0.0 ollama serve
ollama pull qwen3:30b-a3b

# 3. Quick CLI test (point to Tsimur's LAN IP, or localhost with qwen3:4b)
export OLLAMA_HOST=http://<tsimur-lan-ip>:11434
export OLLAMA_MODEL=qwen3:30b-a3b
PYTHONPATH=agent agent/.venv/bin/python -m dyzurny.cli "Doctors can't log in, what's going on?"

# 4. JetBrains Air integration (one command, works on Tsimur's / Misha's / Andrii's laptop)
python3 agent/install_acp.py --host http://127.0.0.1:11434 --model qwen3:30b-a3b
```

## ✅ Done
- [x] Concept and README
- [x] Roles and plan (`TEAM.md`), contracts (`AGENTS.md`)
- [x] `agent/` core: config, MCP client (FastMCP stdio verified) + mock backend, prompts + NIS2/client/handover templates, Ollama loop, ACP `stdio` server with native IDE colored diff previews, `install_acp.py`, CLI, 9 passing tests
- [x] `demo/fixtures/minimal/` for `s1` smoke tests
- [x] Full knowledge base in `kb/` (`emergency.md`, `criticality.md`, `architecture.md`, `nis2_reporting.md`) with numbered sections
- [x] All 4 reproducible demo scenarios (`demo/scenarios/s1..s4/break.sh` & `reset.sh`, zero Docker required; `s1` active by default)
- [x] Jury documentation: `docs/DATASET.md` and 5-minute `docs/DEMO_SCRIPT.md`
- [x] `acp.json.example`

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
