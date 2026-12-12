# Companion Soul, Bi-Temporal Memory & Check-In (`companion-memory` v2)

A zero-dependency Python 3.12+ **portable AI Soul (`IDENTITY.md` / `souls/*.md`), Dual-Tier Bi-Temporal User Memory (`MEMORY.md` + `ARCHIVE.md`), priority tracker, session episode journal, and Executive Check-In Capability Pack (`memory-mcp` v2)** that works across every MCP-compatible client without vendor lock-in.

---

## Why This Pack Exists

Locking an AI companion's persona, communication tone, and user memory inside one IDE's proprietary config—or an unbounded flat file—creates split-brain, silent truncation, and stale contradictions across sessions. `companion-memory` v2 keeps **100% pure Markdown** (`IDENTITY.md`, `souls/*.md`, hot `MEMORY.md`, and never-delete `ARCHIVE.md`) on disk, indexes it with rebuildable SQLite 3.45+ WAL + dual FTS5 (`porter unicode61` + `trigram`), and exposes a **5-Rule Self-Documenting MCP Server (`memory-mcp` v2)**:

- **CoALA 5-Type Split & `Wiki != Memory`:** Separates `Soul`, `Fact`, `Focus`, `Lesson`, and cross-session `Episode` (`<= 600` chars) while steering long-form domain docs and ADRs to `knowledge-wiki`.
- **Dual-Tier Salience Paging & Comment Stripping:** Keeps hot `MEMORY.md` `<= 8,500` stripped prose chars using shifted Petrov ACT-R activation (`durable`, `project`, `ephemeral`, plus `pinned` lock), paging cooled and superseded entries into `ARCHIVE.md` and stripping `<!-- mem:{...} -->` metadata comments automatically on MCP resource/prompt reads.
- **Anchor-Safe Conflict State Machine & Bi-Temporal `as_of`:** Synchronously classifies writes into `NOOP_REINFORCE`, `SUPERSEDE_AND_ARCHIVE` (`valid_from`..`valid_until`), or soft self-teaching `OVERLAP_DETECTED` (`supersedes_id` vs. `allow_overlap=true`)—never swallowing negation (`Always` -> `Never`) or port flips.
- **Universal Turn-0 Wakeup (`soul_pulse.json`):** Emits a compact, secret-scrubbed Soul + Active Focus pulse consumed by `mcp-meta-broker`'s `initialize.instructions`.

---

## Package Contents

```text
companion-memory/
├── README.md                              # Overview, MCP/CLI usage, installation & helper prompts
├── references/
│   └── soul-and-memory-contract.md        # v2 Markdown layout, Petrov salience, conflict rules & safety guards
├── plugin/                                # Portable Antigravity client plugin (SessionStart wakeup + auto-write rules)
│   ├── README.md                          # Cross-platform copy-install instructions (Linux, macOS, Windows)
│   ├── plugin.json                        # Antigravity plugin manifest
│   ├── hooks.json                         # Turn-0 SessionStart wakeup hook
│   ├── rules/AGENTS.md                    # Event-driven auto-write + 1-line receipt & Wiki != Memory rules
│   ├── scripts/                           # Polyglot `run-wakeup.cmd`, `session_wakeup.py` & `install_plugin.py`
│   └── skills/companion-memory/           # Canonical Agent Skill (check-in, tone-switch, search & salience curation)
└── scripts/
    ├── memory_schema.py                   # Constants, Petrov ACT-R salience, AnchorSignature & lexical clusters
    ├── memory_markdown.py                 # Pure-Markdown renderers, lossless parsers & comment stripper
    ├── memory_store.py                    # SQLite WAL + dual FTS5 store, v1->v2 migration & manifest/telemetry
    ├── memory_search.py                   # Hybrid FTS5 + trigram + bi-temporal `as_of` search & salience sweep
    ├── memory_lifecycle.py                # Multi-file Markdown sync, Turn-0 pulse & lifecycle curation
    ├── memory_engine.py                   # Deterministic Soul, Fact, Focus, Lesson, Episode & Check-In engine
    ├── memory_manage.py                   # Direct CLI wrapper
    ├── memory_mcp_runtime.py              # Pure-stdlib JSON-RPC 2.0 runtime, HTTP/stdio & 2-step confirmations
    └── memory_mcp_server.py               # 5-Rule Self-Documenting MCP server (4 resources, 3 prompts, 14 tools)
```

---

## Quick Start (MCP Server & CLI)

100% Python 3.12+ standard library (`zero pip install`):

```bash
# Run as stdio MCP server (`read_only` = 5 read tools; `standard` = +7 write tools; `full` = +2 confirmation_token destructive tools)
python3 scripts/memory_mcp_server.py --memory-dir ~/companion/memory --state-dir ~/companion/.state/companion-memory --mode standard
# Or stateless Streamable HTTP:
python3 scripts/memory_mcp_server.py --memory-dir ~/companion/memory --state-dir ~/companion/.state/companion-memory --http --host 127.0.0.1 --port 8796 --token-env MEMORY_MCP_TOKEN

# Direct CLI check-in, soul/tone switch, fact/focus/lesson/episode recording & lifecycle sweep
python3 scripts/memory_manage.py --memory-dir ~/companion/memory checkin
python3 scripts/memory_manage.py --memory-dir ~/companion/memory get-soul
python3 scripts/memory_manage.py --memory-dir ~/companion/memory set-tone --tone concise
python3 scripts/memory_manage.py --memory-dir ~/companion/memory upsert-soul --soul-id spark --display-name Spark --tone balanced --ethos "Warm, grounded thinking partner."
python3 scripts/memory_manage.py --memory-dir ~/companion/memory remember --category preference --key pkg_tool --value "Use uv for Python package management." --volatility durable
python3 scripts/memory_manage.py --memory-dir ~/companion/memory upsert-focus --title "Modular capability packs" --status active --next-step "Verify MCP federation"
python3 scripts/memory_manage.py --memory-dir ~/companion/memory record-lesson \
  --kind architecture --summary "Keep top-level MCP tools static to preserve prefix KV caching."
python3 scripts/memory_manage.py --memory-dir ~/companion/memory log-episode \
  --outcome handoff --summary "Completed v2 memory upgrade and verified dual-tier paging."
python3 scripts/memory_manage.py --memory-dir ~/companion/memory search --query "KV cache" --reinforce
python3 scripts/memory_manage.py --memory-dir ~/companion/memory curate --action sweep
```

---

## Installation

Copy `companion-memory/` into your host packs directory, or install the bundled client plugin onto any workstation:
- **Host MCP Runtime:** `~/workshop/services/prod/mcp-hub/packs/companion-memory/` (registered in `mcp-meta-broker`'s `packs.json`)
- **Antigravity Client Plugin (Turn-0 Wakeup + Auto-Write Rules):** `python3 mcp-packs/companion-memory/plugin/scripts/install_plugin.py` (copies `plugin/` into `~/.gemini/config/plugins/companion-memory/`)
- **Standalone Agent Skill Roots:** Copy `plugin/skills/companion-memory/` into `.agents/skills/companion-memory/`, `.claude/skills/companion-memory/`, or `.cursor/skills/companion-memory/`

---

## Optional Helper Prompts

- **Executive Session Check-In:**
  `"Run a plain-English executive check-in using companion-memory: summarize where we stand, top active priorities/blockers, recent episodes, and one recommended next step."`
- **Session Handoff Episode:**
  `"Log a companion-memory handoff episode summarizing what we finished this session and the concrete next step for tomorrow."`
