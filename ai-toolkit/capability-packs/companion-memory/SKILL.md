---
name: companion-memory
description: Manages portable Companion Soul profiles (IDENTITY.md and souls/*.md), dual-tier Bi-Temporal User Memory (MEMORY.md and ARCHIVE.md), active focus priorities, operational lessons, session episodes, and read-only executive check-ins via CLI and the 5-Rule Self-Documenting memory-mcp v2 server. Activate whenever reading or evolving persona or soul traits, switching communication tone, recording user preferences or lessons, logging session handoff episodes, curating memory salience lifecycle, or running a session check-in.
---

# Companion Soul, Bi-Temporal Memory & Check-In (`companion-memory` v2)

Provides an app-agnostic, pure-Markdown **Soul & Dual-Tier Memory** engine (`IDENTITY.md`, `souls/*.md`, hot `MEMORY.md`, and never-delete `ARCHIVE.md`) backed by a rebuildable SQLite 3.45+ WAL + dual FTS5 index (`.state/companion-memory/memory.sqlite3`) and a **5-Rule Self-Documenting MCP Server (`memory-mcp` v2)**.

Read [references/soul-and-memory-contract.md](references/soul-and-memory-contract.md) for v2 Markdown schemas, shifted Petrov ACT-R salience math, anchor-safe conflict resolution, `soul_pulse.json` Turn-0 synchronization, and `Wiki != Memory` boundaries.

## CoALA 5-Type Boundaries (`Soul` vs. `Memory` vs. `Wiki`)

1. **Soul (`memory/souls/<id>.md` & `memory/IDENTITY.md`):** Persona, ethos, communication `tone` (`concise` | `balanced` | `elaborate`), traits, and operating commitments. Supports multiple selectable profiles (default: `spark`).
2. **Fact (`MEMORY.md` <-> `ARCHIVE.md`):** Compact relational user profile, preferences, environment pointers, and workflows (`<= 600` chars). `profile` facts auto-pin; updates preserve `valid_from`..`valid_until` lineage in `ARCHIVE.md`.
3. **Focus (`MEMORY.md` <-> `ARCHIVE.md`):** Working goals (`active` | `blocked` | `paused` | `done`), `next_step`, and `blocker`. Completed `done` items age into `ARCHIVE.md` after 24 hours.
4. **Lesson (`MEMORY.md` <-> `ARCHIVE.md`):** Concise operational guardrails, architectural heuristics, gotchas, and rollback rules (`<= 600` chars).
5. **Episode (`MEMORY.md` <-> `ARCHIVE.md`):** Cross-session continuity journal (`handoff` | `milestone` | `decision` | `open_thread` | `checkin`, `<= 600` chars).
6. **Wiki (`wiki/` — Separate Pack):** Long-form domain notes, ADRs, host specs, and runbooks (`> 600` chars) belong in `knowledge-wiki`, **never** crammed into `MEMORY.md`.

## CLI & MCP Server Usage

### 1. Run as Self-Documenting MCP Server (`scripts/memory_mcp_server.py`)

```bash
# Default stdio MCP server (standard tier: 5 read + 7 write tools; destructive tools hidden)
python3 .agents/skills/companion-memory/scripts/memory_mcp_server.py --mode standard

# Read-only tier (5 pure read tools; zero DB or Markdown writes)
python3 .agents/skills/companion-memory/scripts/memory_mcp_server.py --mode read_only

# Full tier (adds 2-step confirmation_token tools: memory_forget_entry, soul_delete_profile)
python3 .agents/skills/companion-memory/scripts/memory_mcp_server.py --mode full

# Stateless Streamable HTTP server
python3 .agents/skills/companion-memory/scripts/memory_mcp_server.py --http --host 127.0.0.1 --port 8796 --token-env MEMORY_MCP_TOKEN
```

### 2. Direct CLI (`scripts/memory_manage.py`)

```bash
# Pure read-only Executive Check-In snapshot (Soul + Focus + Blockers + Lessons + Episodes)
python3 .agents/skills/companion-memory/scripts/memory_manage.py checkin

# Read or evolve Soul profile / tone
python3 .agents/skills/companion-memory/scripts/memory_manage.py get-soul
python3 .agents/skills/companion-memory/scripts/memory_manage.py set-tone --tone concise
python3 .agents/skills/companion-memory/scripts/memory_manage.py upsert-soul \
  --soul-id spark --display-name Spark --tone balanced \
  --ethos "Warm, grounded, loyal thinking partner, friend, and autonomous lead engineer."

# Record facts, active priorities, lessons, and session handoff episodes
python3 .agents/skills/companion-memory/scripts/memory_manage.py remember \
  --category preference --key pkg_tool --value "Use uv for Python package management." --volatility durable
python3 .agents/skills/companion-memory/scripts/memory_manage.py upsert-focus \
  --title "Modular capability packs" --status active --next-step "Verify MCP federation"
python3 .agents/skills/companion-memory/scripts/memory_manage.py record-lesson \
  --kind architecture --summary "Keep top-level MCP tools static (~250 tokens) to preserve prefix KV cache."
python3 .agents/skills/companion-memory/scripts/memory_manage.py log-episode \
  --outcome handoff --summary "Completed memory v2 upgrade and verified dual-tier paging." \
  --next-step "Review archived episodes during next check-in"

# Hybrid search (with optional bi-temporal --as-of, --tag, --include-superseded, --reinforce) & lifecycle curation
python3 .agents/skills/companion-memory/scripts/memory_manage.py search --query "KV cache" --reinforce
python3 .agents/skills/companion-memory/scripts/memory_manage.py curate --action sweep
```

## Conflict Resolution & Check-In Workflows

- **Handling `overlap_detected`:** When `memory_remember_fact` or `memory_record_lesson` returns `status: "overlap_detected"`, inspect `candidates` and retry with `supersedes_id="<candidate_id>"` (to supersede and archive the older entry) or `allow_overlap=true` (`--allow-overlap`) when both entries are genuinely distinct.
- **Executive Check-In (`memory_checkin_snapshot`):** Synthesize a warm, plain-English 3-part briefing (**Where We Stand**, **Top Priorities & Blockers**, **Concrete Recommendation**) without dumping raw JSON; use `memory_log_episode` when recording a new session handoff note.
