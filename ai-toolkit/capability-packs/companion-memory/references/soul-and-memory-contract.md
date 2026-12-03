# Companion Soul & Memory Contract (`companion-memory`)

## 1. Pure-Markdown Layout & Rebuildability

All human-facing Soul and Memory files inside `memory/` are **100% pure Markdown** (zero `.sqlite3`, `-wal`, `.json`, or `.jsonl` files inside `memory/`):

```text
memory/
├── IDENTITY.md          # Active Soul mirror (automatically synced from souls/<active>.md)
├── MEMORY.md            # Canonical User Profile, Active Focus, Durable Facts & Lessons
└── souls/
    ├── spark.md         # Default "Spark" companion soul profile
    └── <profile>.md     # Optional additional selectable soul profiles
```

All rebuildable indexes and logs live strictly inside `.state/companion-memory/`:
- `memory.sqlite3` — SQLite WAL + FTS5 index over souls, facts, focus items, lessons, and check-ins. Deleting `.state/companion-memory/` cleanly rebuilds `memory.sqlite3` from `memory/*.md` on next run.
- `revisions/` — Timestamped Markdown backups captured automatically before every soul or memory mutation.
- `mcp-audit.jsonl` — Secret-redacted MCP tool invocation audit log.

## 2. Turn-0 Universal Soul Pulse (`soul_pulse.json`)

To solve the **Turn-1 Cold Wakeup** problem across every MCP client (IDEs, Claude Code, Open WebUI, local vLLM/Ollama, desktop or mobile clients) without locking the persona into a single IDE's plugin format:
- Whenever `MemoryEngine` initializes or updates the active soul, tone, user profile, or active focus items, it writes a compact (`~120`-token), secret-scrubbed summary to `<state_parent>/mcp-meta-broker/soul_pulse.json`.
- `mcp-meta-broker` reads `soul_pulse.json` on `mtime_ns` change and embeds the compact Soul + Focus pulse directly in `initialize.instructions`—so any app connecting to `:8791/mcp` wakes up with the active Soul and Focus on Turn 1 automatically.

## 3. Mechanical Guards (*Code Owns Control*)

- **Tone Validation:** `tone` must be one of `concise`, `balanced`, or `elaborate`.
- **Wiki ≠ Memory Guard:** `remember_fact` enforces `len(value) <= 600` characters and `record_lesson` enforces `len(summary) <= 600` characters. Longer domain writeups, host inventories, and ADRs return a structured refusal directing the agent to `knowledge-wiki`.
- **Secret & Placeholder Scrubbing:** Rejects raw API keys/tokens and `TODO`/`TBD` placeholders in soul traits and durable facts.
- **2-Step Destructive Confirmations (`full` mode only):** `memory_forget_entry` and `soul_delete_profile` require a single-use, 120-second `confirmation_token` bound to canonical `(action, args)` JSON, and refuse deleting the currently active soul profile.
