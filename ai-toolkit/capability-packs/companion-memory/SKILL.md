---
name: companion-memory
description: Manages portable Companion Soul profiles (IDENTITY.md and souls/*.md), durable User Memory (MEMORY.md), active focus priorities, operational lessons, and plain-English executive check-ins via CLI and the 5-Rule Self-Documenting memory-mcp server. Activate whenever reading or evolving persona/soul traits, switching communication tone, recording user preferences or lessons, tracking active priorities, or running a session check-in.
---

# Companion Soul, Memory & Executive Check-In (`companion-memory`)

Provides an app-agnostic, pure-Markdown **Soul & Memory** engine (`IDENTITY.md`, `souls/*.md`, `MEMORY.md`) paired with a rebuildable SQLite WAL/FTS5 index (`.state/companion-memory/memory.sqlite3`) and a **5-Rule Self-Documenting MCP Server (`memory-mcp`)**.

Read [references/soul-and-memory-contract.md](references/soul-and-memory-contract.md) for Markdown schemas, `soul_pulse.json` Turn-0 boot synchronization, and Wiki vs. Memory boundaries.

## Core Boundaries (`Soul` vs. `Memory` vs. `Wiki`)

1. **Soul (`memory/souls/<id>.md` & `memory/IDENTITY.md`):** Who the companion is—name, ethos, communication tone (`concise` | `balanced` | `elaborate`), personality traits, and core operating rules. Supports multiple selectable profiles (default: `spark`).
2. **Memory (`memory/MEMORY.md`):** Compact user profile facts (`<= 600` chars per fact), active focus/priority items (`active` | `blocked` | `paused` | `done`), and concise operational/architectural lessons.
3. **Wiki (`wiki/` — Separate Pack):** Long-form domain notes, ADRs, host specs, and runbooks (`> 600` chars) belong in `knowledge-wiki`, **never** crammed into `MEMORY.md`.

## CLI & MCP Server Usage

### 1. Run as Self-Documenting MCP Server (`scripts/memory_mcp_server.py`)

```bash
# Default stdio MCP server (standard tier: 10 read + write tools; destructive tools hidden)
python3 .agents/skills/companion-memory/scripts/memory_mcp_server.py --mode standard

# Full tier (enables 2-step confirmation_token tools: memory_forget_entry, soul_delete_profile)
python3 .agents/skills/companion-memory/scripts/memory_mcp_server.py --mode full

# Stateless Streamable HTTP server
python3 .agents/skills/companion-memory/scripts/memory_mcp_server.py --http --host 127.0.0.1 --port 8796 --token-env MEMORY_MCP_TOKEN
```

### 2. Direct CLI (`scripts/memory_manage.py`)

```bash
# Inspect Executive Check-In snapshot (Soul + Active Focus + Blockers + Recent Lessons)
python3 .agents/skills/companion-memory/scripts/memory_manage.py checkin

# Read or evolve Soul profile / tone
python3 .agents/skills/companion-memory/scripts/memory_manage.py get-soul
python3 .agents/skills/companion-memory/scripts/memory_manage.py set-tone --tone concise
python3 .agents/skills/companion-memory/scripts/memory_manage.py upsert-soul \
  --soul-id spark \
  --display-name Spark \
  --tone balanced \
  --ethos "Warm, grounded, loyal thinking partner, friend, and autonomous lead engineer."

# Record preferences, active priorities, and lessons
python3 .agents/skills/companion-memory/scripts/memory_manage.py remember \
  --category preference --key host_data_root --value "~/companion holds live wiki, memory, and .state."
python3 .agents/skills/companion-memory/scripts/memory_manage.py upsert-focus \
  --title "Organize kits capability packs" --status active --next-step "Package memory-mcp and wiki-mcp"
python3 .agents/skills/companion-memory/scripts/memory_manage.py record-lesson \
  --kind architecture --summary "Keep top-level MCP tools static (~250 tokens) to preserve vLLM prefix KV cache."
python3 .agents/skills/companion-memory/scripts/memory_manage.py search --query "KV cache"
```

## Conversational Executive Check-In Runbook

When the user asks *"Where do we stand?"*, *"Morning check-in"*, or *"What should we tackle next?"*:
1. Call `memory_checkin_snapshot` (or `memory_manage.py checkin`) and, if domain docs are relevant, check `wiki` inbox/stale counts.
2. Synthesize a warm, plain-English 3-part briefing (never dump raw JSON):
   - **Where We Stand:** Active focus posture, recent wins, and any blockers.
   - **Top Priorities:** The 1–2 highest-leverage active items.
   - **Concrete Recommendation:** One clear next step to tackle right now.
