# Companion Soul & Memory v2 Contract (`companion-memory`)

## 1. Pure-Markdown Dual-Tier Layout & Rebuildability

All human-facing Soul and Memory files inside `memory/` are **100% pure Markdown** (zero `.sqlite3`, `-wal`, `.json`, or `.jsonl` files inside `memory/`):

```text
memory/
├── IDENTITY.md          # Active Soul mirror (synced automatically with souls/<active>.md)
├── MEMORY.md            # Hot Working Memory (<= 8,500 stripped prose chars; 25/10/15/5 section caps)
├── ARCHIVE.md           # Never-Delete Cold & Historical Ledger (cooled + superseded lineage)
└── souls/
    ├── spark.md         # Default "Spark" companion soul profile
    └── <profile>.md     # Optional additional selectable soul profiles
```

- **Lossless Inline Metadata (`<!-- mem:{...} -->`) & Automatic Stripping:**
  On disk, bullets in `MEMORY.md` and `ARCHIVE.md` carry a compact trailing HTML metadata comment (`<!-- mem:{"id":...,"vf":...} -->`) preserving exact timestamps, volatility, pin locks, hit counts, tags, and superseding lineage. When served via MCP (`memory://context`, `memory://archive`, or the `spark_awaken` prompt), comments are stripped automatically so models see clean, low-token prose.
- **Rebuildable State & Multi-File Fingerprint Sync (`.state/companion-memory/`):**
  - `memory.sqlite3` (`PRAGMA user_version = 2`) — SQLite WAL + dual FTS5 (`porter unicode61` + `trigram`), `file_manifest` (`mtime_ns`, `size_bytes`, `sha256_16` across `IDENTITY.md`, `souls/*.md`, `MEMORY.md`, `ARCHIVE.md`), and `read_telemetry`.
  - Human edits to any Markdown file sync cleanly while merging `read_telemetry` access counts. Deleting `.state/companion-memory/` rebuilds `memory.sqlite3` from `memory/*.md` on next run.
  - Existing v1 databases (`user_version = 0`) automatically back up `memory.sqlite3` and `*.md` into `revisions/` and upgrade to v2 with zero loss (`profile` facts auto-pinned, `checkins` migrated to `episodes`).

## 2. Shifted Petrov Salience & Hybrid FTS5 Ranking

1. **Shifted Petrov (2006) $O(1)$ Salience $S(m) \in (0, 1]$ (`pinned=1` $\Rightarrow S=1.0$):**
   Uses shifted elapsed days $t_1 = 1 + \Delta\text{days}(\text{now}, T_{\text{last}})$ and $t_n = \max(t_1, 1 + \Delta\text{days}(\text{now}, T_{\text{created}}))$ across three decay classes:
   - `durable` ($d = 0.25, \mu = +0.55$) — profile, core preferences, architectural guardrails.
   - `project` ($d = 0.50, \mu = +0.25$) — active project facts, focus items, session episodes.
   - `ephemeral` ($d = 0.85, \mu = -0.05$) — short-lived workarounds (~5-day cooling).
   Unpinned active entries with $S(m) < 0.20$, `done` focus items older than 24 hours, and section/char-cap overflows page non-destructively into `ARCHIVE.md` and auto-warm back to `MEMORY.md` when reinforced.
2. **Multiplicative Hybrid Search (`<5 ms`, Zero Embeddings):**
   Combines `porter unicode61` BM25, `trigram` FTS5, de-hyphenated/camelCase compound shadows (`meta-broker` $\to$ `meta broker metabroker`), synonym clusters, and `tags` via $\text{Score}(q,m) = \gamma_{\text{valid}} \cdot R(q,m) \cdot (0.65 + 0.35 S(m))$ so pinned items with zero query relevance ($R=0$) never pollute search results. Supports point-in-time `as_of` queries over `valid_from`..`valid_until`.

## 3. Anchor-Safe Write State Machine & Turn-0 Soul Pulse

- **Write-Time Outcomes:**
  1. `NOOP_REINFORCE`: Exact/near-duplicate ($\text{sim} \ge 0.92$) with identical `AnchorSignature` (negations, numbers/ports/versions, backtick IDs) increments `hit_count` and refreshes `last_accessed_at`—never swallowing polarity (`Always` $\to$ `Never`) or port (`:8006` $\to$ `:8099`) flips.
  2. `SUPERSEDE_AND_ARCHIVE`: Updating an existing `(category, key)` fact or passing `supersedes_id` closes `old.valid_until = new.valid_from` and moves the prior record to `ARCHIVE.md`.
  3. `OVERLAP_DETECTED`: Cross-key or lesson overlap ($\ge 0.50$) returns an actionable refusal naming candidate IDs and instructing the caller to pass `supersedes_id` or `allow_overlap=true`.
- **Turn-0 Universal Soul Pulse (`soul_pulse.json`):**
  Writes a compact, secret-scrubbed summary to `<state_parent>/mcp-meta-broker/soul_pulse.json` so `mcp-meta-broker` embeds active Soul, tone, partner, and top focus items in `initialize.instructions`.
- **Mode Tiers & Safety Guards:**
  Enforces single-line `<= 600`-char `Wiki != Memory` caps, secret/placeholder scrubbing, strict zero-write purity in `read_only` mode (including `memory_checkin_snapshot`), non-destructive `archive`/`retire`/`restore` in `standard` mode, and 2-step `confirmation_token` gates on `memory_forget_entry` and `soul_delete_profile` in `full` mode.
