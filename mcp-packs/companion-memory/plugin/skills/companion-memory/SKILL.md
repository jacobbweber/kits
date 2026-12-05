---
name: companion-memory
description: Run Executive Check-Ins, switch Companion Soul profiles or communication tone, search bi-temporal memory (MEMORY.md and ARCHIVE.md), resolve overlap_detected superseding writes, and curate Petrov salience lifecycles via the memory pack on meta-broker.
---

# Companion Soul, Bi-Temporal Memory & Check-In (`companion-memory` v2)

Use this skill when performing an **Executive Session Check-In**, switching **Soul profiles or communication tone**, running **bi-temporal / cold-archive searches**, or curating **memory salience lifecycles** through `meta-broker` (`pack="memory"`).

Read [references/soul-and-memory-contract.md](references/soul-and-memory-contract.md) for the v2 Markdown layout, Petrov ACT-R decay classes, conflict state machine, and `Wiki != Memory` boundaries.

## How to Invoke via `meta-broker`

1. Call `open_pack(pack="memory")` once in the conversation to load compact tool signatures.
2. Invoke tools via `call_pack_tool(pack="memory", tool="<tool_name>", arguments={...})`.

## Core Workflows

### 1. Executive Session Check-In (`memory_checkin_snapshot`)
Call `memory_checkin_snapshot(episode_limit=3)` (pure read-only) and present a crisp, plain-English 3-part briefing without dumping raw JSON:
- **Where We Stand:** Active Soul/tone + recent milestone/handoff episodes.
- **Top Priorities & Blockers:** Active focus items and any blockers.
- **Recommended Next Step:** One concrete next move.

### 2. Soul & Tone Switching (`memory_get_soul`, `soul_switch_or_tone`, `soul_upsert_profile`)
- Switch communication verbosity immediately with `soul_switch_or_tone(tone="concise" | "balanced" | "elaborate")` or switch persona with `soul_switch_or_tone(soul_id="<id>")`.
- Create or refine a persona with `soul_upsert_profile(...)`.

### 3. Bi-Temporal Search & Salience Curation (`memory_search`, `memory_curate_lifecycle`)
- Search across hot `MEMORY.md` and cold `ARCHIVE.md` using `memory_search(query=..., include_cold=True, include_superseded=False, as_of=...)`.
- Pin/unpin, cool (`archive`), supersede (`retire`), restore, or run salience sweeps via `memory_curate_lifecycle(action="sweep" | "pin" | "unpin" | "archive" | "retire" | "restore", ...)`.

### 4. Resolving `overlap_detected` Writes
When `memory_remember_fact` or `memory_record_lesson` returns `status: "overlap_detected"`:
- Inspect `candidates` in the tool response.
- Re-call with `supersedes_id="<candidate_id>"` if the new fact/lesson replaces an older path, port, or rule (closing `valid_until` and archiving the old record).
- Re-call with `allow_overlap=True` only when both records are genuinely distinct and simultaneously true.
