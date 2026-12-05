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
ollama pull qwen3:4b        # default (8 GB RAM); qwen3:8b on 16 GB+
export OLLAMA_MODEL=qwen3:4b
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
- **LLM:** `qwen3:4b` by default (Misha's M2 has 8 GB RAM, IntelliJ also needs memory), `qwen3:8b` on 16 GB+ machines, `llama3.2:3b` as fallback. Owner: Misha. See AGENTS.md §6.
- Working folder on Misha's machine: `~/Desktop/JB-Kernes/Kernes-JBA`.
- Python for the whole stack (agent + MCP tools) for faster integration.
- All tools must also work **without Docker**, using `demo/state/*.json`, so the demo cannot fail.
