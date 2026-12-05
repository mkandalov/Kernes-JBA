# HANDOFF.md — Live Status for Whoever Takes the Next Shift

> Update **before every shift handover**. Newest information on top. Write so that a person (or an AI agent) with zero context knows what to do.

---

## 🟢 Current state
_Last updated: 05.12 23:15 — Misha_

- README, AGENTS.md, TEAM.md exist. No code yet.
- Idea and roles are agreed (see README and TEAM.md).

## ▶️ How to run (fill in once code exists)
```bash
# 1. Ollama
# On Tsimur's 32 GB machine (team LLM server, LAN only):
OLLAMA_HOST=0.0.0.0 ollama serve
ollama pull qwen3:30b-a3b
# On other laptops:
export OLLAMA_HOST=http://<tsimur-lan-ip>:11434
export OLLAMA_MODEL=qwen3:30b-a3b
# Standalone fallback (no LAN): ollama pull qwen3:4b && export OLLAMA_MODEL=qwen3:4b OLLAMA_HOST=http://localhost:11434
# 2. Tools server
python tools/server.py
# 3. Agent (normally started by JetBrains Air via ~/.jetbrains/acp.json)
python -m dyzurny.acp_server
# 4. Demo scenario
./demo/scenarios/s1/break.sh
```

## ✅ Done
- [x] Concept and README
- [x] Roles and plan (TEAM.md), contracts (AGENTS.md)

## 🔧 In progress / unfinished
| What | Started by | Where it stopped | Files |
|---|---|---|---|
| — | — | — | — |

## 🌙 For Andrii (shift 2)
_Misha/Tsimur fill this in before sleeping. Each item: what to do, where, how to verify._
1. Main tasks from TEAM.md → "Shift 2".
2. _…add unfinished items from `agent/` and `tools/` here…_

## ☀️ For the morning shift (filled in by Andrii)
- _what was done overnight_
- _what is broken / questions for Misha and Tsimur_

## ⚠️ Known issues
- _—_

## 🧠 Decisions made along the way
- **Final submission:** once the MVP is ready, all code is moved to the registered repo `https://github.com/refrigerator2/KERNES-AGENT-AI`. `Kernes-JBA` is the working repo.
- **LLM:** `qwen3:30b-a3b` on Tsimur's 32 GB laptop as the team's LAN LLM server (demo model); `qwen3:14b` alternative; `qwen3:4b` on Misha's 8 GB M2 for dev and standalone fallback. Owner: Misha (Tsimur only keeps his machine running Ollama). See AGENTS.md §6.
- **Night shift:** before sleeping Tsimur leaves his laptop on, plugged in, with `ollama serve` running — or Andrii uses `qwen3:4b`/`qwen3:14b` locally.
- Working folder on Misha's machine: `~/Desktop/JB-Kernes/Kernes-JBA`.
- Python for the whole stack (agent + MCP tools) for faster integration.
- All tools must also work **without Docker**, using `demo/state/*.json`, so the demo cannot fail.
