# Co-Owned Knowledge Wiki 3.0 (`knowledge-wiki`)

A zero-dependency Python 3.12+ **pure-Markdown Knowledge Warehouse & Self-Documenting MCP Server (`wiki-mcp`)** with 12 governed templates, SQLite WAL + FTS5 + 2-hop ontology bridge search, deliberate overlap curation, user-author edit protection, and never-delete revision lineage.

---

## Why This Pack Exists

Raw agent note folders quickly degrade into orphan Markdown dumps, conversational chatter, overwritten human notes, or database lock-in. `knowledge-wiki` separates **human-owned pure Markdown (`wiki/`)** from **rebuildable SQLite FTS5 state (`.state/knowledge-wiki/`)** and ships as **both** a direct CLI skill and a **5-Rule Self-Documenting MCP Server (`wiki-mcp`)**:
- **4-Folder Lifecycle:** `01_inbox` (fast staging) → `02_knowledge` (curated domain notes, max 2-level depth) → `03_resources` (templates, `tag-authority.md`, binary assets) → `04_archive` (immutable revision & curation history).
- **Deliberate Curation Gates:** Mechanically enforces full-read telemetry on overlapping notes before `CREATE_NEW`, `EXTEND_NOTE`, `SUPERSEDE_MERGE`, or `SPLIT_INTO_MULTIPLE` commits.
- **Zero Pre-Work Auto-Bootstrap:** Point `--wiki-dir` at an empty directory (or existing Markdown folder) and `wiki-mcp` automatically scaffolds folders, seeds templates, and builds the FTS5 + 2-hop ontology index.

---

## Package Contents

```text
knowledge-wiki/
├── README.md                              # Overview, MCP/CLI usage, installation & helper prompts
├── SKILL.md                               # Progressive-disclosure curation & search skill (<= 150 lines)
├── references/
│   ├── curation-and-templates.md          # Deliberate overlap synthesis & template governance rules
│   ├── tag-authority.md                   # Seed controlled vocabulary & ontology bridge registry
│   └── templates/*.md                     # 12 built-in governed Markdown templates (ADR, SOP, Host Spec, etc.)
└── scripts/
    ├── wiki_engine.py                     # Core 4-folder Markdown warehouse engine
    ├── wiki_curation.py                   # Overlap inspection, anti-loss validation & atomic commit/revert
    ├── wiki_search.py                     # Hybrid FTS5 + BM25 + 2-hop ontology bridge search
    ├── wiki_store.py                      # Rebuildable SQLite WAL + FTS5 index store
    ├── wiki_templates.py                  # 12 template schemas & tag/ontology authority helpers
    ├── wiki_frontmatter.py                # Deterministic YAML parser/renderer, path resolution & secret guards
    ├── wiki_maintenance.py                # Graph audit, diff, ontology consolidation & asset proxy helpers
    ├── wiki_manage.py                     # Direct CLI wrapper
    ├── wiki_mcp_runtime.py                # Pure-stdlib MCP JSON-RPC runtime + 2-step ConfirmationStore
    └── wiki_mcp_server.py                 # 5-Rule Self-Documenting MCP server (wiki://guide + 12 tiered tools)
```

---

## Quick Start (MCP Server & CLI)

100% Python 3.12+ standard library (`zero pip install`):

```bash
# Run as stdio MCP server (or pass --http --host 127.0.0.1 --port 8795)
python3 scripts/wiki_mcp_server.py --wiki-dir ~/companion/wiki --state-dir ~/companion/.state/knowledge-wiki --mode standard

# Direct CLI search, inbox capture & graph audit
python3 scripts/wiki_manage.py --wiki-dir ~/companion/wiki search --query "network matrix"
python3 scripts/wiki_manage.py --wiki-dir ~/companion/wiki graph
```

---

## Installation

Copy `knowledge-wiki/` into your host packs folder or agent skill root:
- **Host MCP Runtime:** `~/companion/packs/knowledge-wiki/` (registered in `mcp-meta-broker`'s `packs.json`)
- **Agent Skill Roots:** `.agents/skills/knowledge-wiki/`, `.claude/skills/knowledge-wiki/`, or `.cursor/skills/knowledge-wiki/`

---

## Optional Helper Prompts

- **Ground Before Probing:**
  `"Search knowledge-wiki for [service/host/topic] before probing any endpoints or writing a new design."`
- **Capture & Curate Architecture Decision:**
  `"Stage an ADR in knowledge-wiki's inbox covering [decision], inspect overlap candidates, and graduate it cleanly into 02_knowledge/software-dev/."`
