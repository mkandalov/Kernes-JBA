# 5-Minute Final Demo Script — Kernes Dyżurny

> Hard timing: **5 min presentation + 3 min Q&A**.
> Pre-demo check: **turn Wi-Fi OFF** on stage (or use a local-only hotspot to Tsimur's 32 GB laptop if demonstrating LAN server mode — announce explicitly!).

---

## Before Stepping on Stage (Checklist)
- [ ] Run `./demo/scenarios/s1/break.sh` (sets `auth` cloud timeout + UPS 35% + disk 96%).
- [ ] Verify Ollama is warm (`qwen3:30b-a3b` loaded in RAM on Tsimur's 32 GB laptop — send 1 warm-up prompt so first token is instant).
- [ ] Open **JetBrains IntelliJ IDEA + Air plugin** with `Kernes Dyzurny` selected.
- [ ] Keep backup recorded video open in a tab just in case.

---

## Minute-by-Minute Script

### 0:00 – 0:45 | The Problem (Slides 1–2)
- **Hook:** *"88% of Fortune 100 use JetBrains, but the **largest number of JetBrains companies** are small software houses — 20 to 250 developers."*
- They maintain 24/7 SLA systems for clinics, banks, logistics — **with no dedicated SRE team**. At 3 a.m. a regular developer is on call.
- Normally they ask ChatGPT, Google, or a senior colleague. During a **blackout or cyberattack** — all cloud tools vanish. Even on a normal day, **NDA forbids pasting client code into cloud AI**. And under **EU NIS2**, they must file an incident report within 24 hours.

### 0:45 – 1:15 | The Solution & Offline Proof (Slide 3)
- **Kernes Dyżurny:** a 100% local AI on-call copilot living **inside JetBrains IDE (Air)** via **ACP over `stdio`** + **MCP tools**.
- **Hardware note (per rules):** *"Our demo runs `qwen3:30b-a3b` on a 32 GB laptop acting as a LAN-only office server — just like a small company's server room. The exact same agent also runs standalone on an 8 GB MacBook Air with `qwen3:4b`."*
- **Show Wi-Fi OFF** (zero internet).

### 1:15 – 3:45 | Live Demo in JetBrains Air (Scenario `s1`)
**Story:** Clinic blackout. `MedRegistry` is running on the clinic LAN + UPS. A doctor calls: *"Nobody can log in!"*

1. **Prompt in Air:** `"Doctors can't log in to MedRegistry, what's going on?"`
2. **Watch multi-step tool calls stream live in Air:**
   - `service_status` → `auth` degraded (30 s latency)
   - `read_logs("auth")` → `timeout connecting to https://auth.cloud-idp.com/oauth/token`
   - `find_external_deps` / `read_config` → `auth_mode: cloud_idp`
   - `search_docs` → cites **`[kb/emergency.md § 2]`** (Offline Sign-In Fallback)
   - `power_status` & `system_resources` → spots **UPS 35% (42 min)** and **disk 96%**!
3. **Human-in-the-loop + Colored Diff + Auto-Backup:**
   - Agent proposes `propose_patch` on `demo/config/auth.yaml`.
   - **JetBrains Air pops up a native red/green before/after diff** (`cloud_idp` → `local_cache`) + **Approve / Reject** (`session/request_permission`).
   - Click **Approve** → automatic `backup` snapshot created → patch applied → `docker compose restart auth` (approved).
4. **Proactive secondary risk:**
   - Agent flags UPS 35% + disk 96% and cites **`[kb/criticality.md § 3]`** (*stop `analytics` to extend UPS runtime by ~25%*) and **`[kb/emergency.md § 4]`** (*rotate logs*).
5. **One-click Compliance Report:**
   - Prompt: `"Draft a NIS2 early-warning report and shift handover note."`
   - Agent writes `reports/*_nis2.md` with timeline, root cause, approved actions, and cited local sources.

### 3:45 – 4:30 | Safety & Engineering Highlights (Slide 4)
- **Why an LLM is essential here (not a script):** correlates logs + configs + git + human-written runbooks phrased in different words, prioritises under battery constraints, and drafts human-readable NIS2 reports.
- **Anti-hallucination:** every procedure cites `[file § section]`, enforced in prompt + ACP sources footer.
- **Black Box:** SHA-256 hash-chained audit log of every tool call and approval; automatic backups + command whitelist.

### 4:30 – 5:00 | Wrap-up (Slide 5)
- Useful **every day** (NDA-safe local AI inside IntelliJ) and **life-saving in a crisis** (100% offline, NIS2-ready).
- *"Thank you — happy to take questions!"*

---

## Expected Jury Q&A (3 min)
- **Q: Why not just grep the logs?**
  *A: Log says `timeout connecting to auth.cloud-idp.com`; runbook says "Offline Sign-In Fallback when external identity verification fails" — zero overlapping keywords. Plus grep cannot correlate a bad git commit or weigh UPS 35% against service criticality.*
- **Q: What if the LLM hallucinates a dangerous shell command?**
  *A: Three layers of defense: (1) strict command whitelist in `tools/whitelist.yaml`, (2) mandatory ACP `session/request_permission` with colored diff preview, (3) automatic `backup` snapshot + SHA-256 Black Box audit log.*
- **Q: Does it really run on an ordinary laptop?**
  *A: Yes — `OLLAMA_MODEL` is a single env var. On 32 GB we use `qwen3:30b-a3b` (MoE, only 3B active parameters); on an 8 GB MacBook M2 it runs standalone on `qwen3:4b` (~2.6 GB).*
