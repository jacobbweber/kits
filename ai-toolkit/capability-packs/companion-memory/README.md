# Companion Soul, Memory & Check-In (`companion-memory`)

A zero-dependency Python 3.12+ **portable AI Soul (`IDENTITY.md` / `souls/*.md`), persistent User Memory (`MEMORY.md`), priority tracker, and Executive Check-In Capability Pack (`memory-mcp`)** that works across every MCP-compatible client without vendor lock-in.

---

## Why This Pack Exists

Locking an AI companion's persona, communication tone, and user memory inside one IDE's proprietary config creates split-brain across machines and apps. `companion-memory` keeps **100% pure Markdown** (`IDENTITY.md`, `souls/*.md`, `MEMORY.md`) on disk, indexes it with rebuildable SQLite WAL/FTS5, and exposes a **5-Rule Self-Documenting MCP Server (`memory-mcp`)**:
- **Selectable, Evolvable Souls:** Maintain a default `spark` profile alongside optional custom profiles (`architect`, `tutor`, etc.), switch `tone` (`concise` | `balanced` | `elaborate`) live from any app, and preserve timestamped backups on every edit.
- **Universal Turn-0 Wakeup (`soul_pulse.json`):** Automatically emits a compact (`~120`-token) secret-scrubbed Soul + Active Focus pulse consumed by `mcp-meta-broker`'s `initialize.instructions`—so **any** MCP client wakes up with the right persona and context on Turn 1.
- **Mechanical `Wiki != Memory` Boundary:** Enforces `<= 600` chars on durable facts and lessons, steering long-form domain notes and ADRs to `knowledge-wiki`.

---

## Package Contents

```text
companion-memory/
├── README.md                              # Overview, MCP/CLI usage, installation & helper prompts
├── SKILL.md                               # Progressive-disclosure Soul, Memory & Check-In skill (<= 150 lines)
├── references/
│   └── soul-and-memory-contract.md        # Markdown layout, Turn-0 soul_pulse.json & safety guards
└── scripts/
    ├── memory_store.py                    # Pure-Markdown parser/renderer, SQLite FTS5 store & revision archiver
    ├── memory_engine.py                   # Deterministic Soul, Fact, Focus, Lesson & Check-In engine
    ├── memory_manage.py                   # Direct CLI wrapper
    └── memory_mcp_server.py               # 5-Rule Self-Documenting MCP server (memory://guide + 12 tiered tools)
```

---

## Quick Start (MCP Server & CLI)

100% Python 3.12+ standard library (`zero pip install`):

```bash
# Run as stdio MCP server (or --http --host 127.0.0.1 --port 8796)
python3 scripts/memory_mcp_server.py --memory-dir ~/companion/memory --state-dir ~/companion/.state/companion-memory --mode standard

# Direct CLI check-in, tone switch & lesson recording
python3 scripts/memory_manage.py --memory-dir ~/companion/memory checkin
python3 scripts/memory_manage.py --memory-dir ~/companion/memory set-tone --tone concise
python3 scripts/memory_manage.py --memory-dir ~/companion/memory record-lesson \
  --kind architecture --summary "Keep top-level MCP tools static to preserve prefix KV caching."
```

---

## Installation

Copy `companion-memory/` into your host packs directory or skill root:
- **Host MCP Runtime:** `~/companion/packs/companion-memory/` (registered in `mcp-meta-broker`'s `packs.json`)
- **Agent Skill Roots:** `.agents/skills/companion-memory/`, `.claude/skills/companion-memory/`, or `.cursor/skills/companion-memory/`

---

## Optional Helper Prompts

- **Executive Session Check-In:**
  `"Run a plain-English executive check-in using companion-memory: summarize where we stand, top active priorities/blockers, and one recommended next step."`
- **Evolve Soul or Preferences:**
  `"Update my companion-memory profile with [preference/focus] and switch active communication tone to concise."`
