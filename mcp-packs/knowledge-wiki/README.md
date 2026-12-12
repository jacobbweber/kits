# Co-Owned Knowledge Wiki 3.0 (`knowledge-wiki`)

A zero-dependency Python 3.12+ **pure-Markdown Knowledge Warehouse, Self-Documenting MCP Server (`wiki-mcp`), and Antigravity Explorer MCP App (`wiki-ui-mcp` + client `plugin/`)** with 12 governed templates, SQLite WAL + FTS5 + 2-hop ontology bridge search, deliberate overlap curation, user-author edit protection, and never-delete revision lineage.

---

## Why This Pack Exists

Raw agent note folders quickly degrade into orphan Markdown dumps, conversational chatter, overwritten human notes, or database lock-in. `knowledge-wiki` separates **human-owned pure Markdown (`wiki/`)** from **rebuildable SQLite FTS5 state (`.state/knowledge-wiki/`)** using a **"One Wiki, Two Doors"** design:
- **Door 1 — AI Curation & Search (`wiki_mcp_server.py` behind `mcp-meta-broker`):** Exposes 12 tiered tools (`01_inbox` staging, 4-step overlap curation, FTS5 + 2-hop ontology search, diffs, and 2-step confirmation gates) without bloating top-level prompt context.
- **Door 2 — Human Visual Explorer (`wiki_ui_mcp_server.py` + `plugin/`):** Serves a self-contained **Antigravity MCP App (`ui://knowledge-wiki/explorer.html`)** for Side Panel and Full-Page browsing—complete with collapsible folder tree, live search, clickable `[[wikilinks]]`, `Attach` to prompt, and a **`Metadata: Off`** default toggle that keeps YAML frontmatter tucked away until needed.
- **Zero Pre-Work Auto-Bootstrap:** Point `--wiki-dir` at an empty directory (or existing Markdown folder) and `knowledge-wiki` automatically scaffolds folders, seeds templates, and builds the FTS5 + 2-hop ontology index.

---

## Package Contents

```text
knowledge-wiki/
├── README.md                              # Overview, MCP/UI/CLI usage, installation & helper prompts
├── SKILL.md                               # Progressive-disclosure curation & search skill (<= 150 lines)
├── references/
│   ├── curation-and-templates.md          # Deliberate overlap synthesis & template governance rules
│   ├── tag-authority.md                   # Seed controlled vocabulary & ontology bridge registry
│   └── templates/*.md                     # 12 built-in governed Markdown templates (ADR, SOP, Host Spec, etc.)
├── ui/
│   ├── vendor/ext-apps-with-deps.mjs      # Vendored @modelcontextprotocol/ext-apps@2.0.4 browser bundle (MIT)
│   ├── app.css                            # Host-theme-synced styles (Light & Dark)
│   ├── app.mjs                            # Tree, search, GFM + [[wikilink]] renderer & Metadata toggle
│   ├── build_ui.py                        # Pure-Python 3.12 bundler producing single-file explorer.html
│   └── explorer.html                      # Self-contained MCP App served at ui://knowledge-wiki/explorer.html
├── plugin/                                # Portable Antigravity client plugin (Side Panel + Full-Page UI)
│   ├── README.md                          # Cross-platform copy-install instructions (Linux, macOS, Windows)
│   ├── plugin.json                        # Antigravity plugin manifest
│   ├── mcp_config.json                    # Generic HTTP template (stamped dynamically on install)
│   ├── assets/logo.svg                    # Dual-theme square SVG icon
│   └── scripts/install_plugin.py          # Auto-discovers broker host & installs to ~/.gemini/config/plugins/
├── scripts/
│   ├── wiki_engine.py                     # Core 4-folder Markdown warehouse engine + UI-safe note reader
│   ├── wiki_curation.py                   # Overlap inspection, anti-loss validation & atomic commit/revert
│   ├── wiki_search.py                     # Hybrid FTS5 + BM25 + 2-hop ontology bridge search & directory tree
│   ├── wiki_store.py                      # Rebuildable SQLite WAL + FTS5 index store
│   ├── wiki_templates.py                  # 12 template schemas & tag/ontology authority helpers
│   ├── wiki_frontmatter.py                # Deterministic YAML parser/renderer, path resolution & secret guards
│   ├── wiki_maintenance.py                # Graph audit, diff, ontology consolidation & asset proxy helpers
│   ├── wiki_manage.py                     # Direct CLI wrapper
│   ├── wiki_mcp_runtime.py                # Pure-stdlib MCP JSON-RPC runtime, _meta UI support & Tailscale guard
│   ├── wiki_mcp_server.py                 # Door 1: 5-Rule Self-Documenting AI MCP server (wiki://guide + 12 tools)
│   └── wiki_ui_mcp_server.py              # Door 2: Read-only MCP App UI server (open_wiki + app-only wiki_ui_fetch)
└── tests/                                 # Unit tests for templates, runtime HTTP/Tailscale guard, UI bundle & plugin installer
    ├── test_install_plugin.py
    ├── test_wiki_mcp_runtime_ui.py
    ├── test_wiki_templates.py
    ├── test_wiki_ui_bundle.py
    └── test_wiki_ui_mcp_server.py
```

---

## Quick Start (MCP Servers & CLI)

100% Python 3.12+ standard library (`zero pip install`, zero Node/npm required):

```bash
# Door 1: AI Curation MCP server (stdio behind mcp-meta-broker, or --http)
python3 scripts/wiki_mcp_server.py --wiki-dir ~/workshop/services/prod/mcp-hub/wiki --state-dir ~/workshop/services/prod/mcp-hub/.state/knowledge-wiki --mode standard

# Door 2: Read-only Antigravity Explorer MCP App server (Streamable HTTP on :8795/mcp)
python3 scripts/wiki_ui_mcp_server.py --http --host 0.0.0.0 --port 8795 --trust-loopback-and-tailscale --wiki-dir ~/workshop/services/prod/mcp-hub/wiki --state-dir ~/workshop/services/prod/mcp-hub/.state/knowledge-wiki

# Direct CLI search, inbox capture & graph audit
python3 scripts/wiki_manage.py --wiki-dir ~/workshop/services/prod/mcp-hub/wiki search --query "network matrix"
python3 scripts/wiki_manage.py --wiki-dir ~/workshop/services/prod/mcp-hub/wiki graph
```

---

## Installation

Copy `knowledge-wiki/` into your 24/7 host packs folder, and install the lightweight client `plugin/` onto any workstation running the Antigravity App:
- **Host MCP Runtime:** `~/workshop/services/prod/mcp-hub/packs/knowledge-wiki/` (register `wiki_mcp_server.py` in `mcp-meta-broker`'s `packs.json`, and run `wiki_ui_mcp_server.py --http --port 8795` for UI clients)
- **Antigravity Client Plugin (Side Panel & Full-Page Explorer):** `python3 mcp-packs/knowledge-wiki/plugin/scripts/install_plugin.py` (copies `plugin/` into `~/.gemini/config/plugins/knowledge-wiki/` and auto-derives `<host>:8795/mcp` from `~/.gemini/config/mcp_config.json`)
- **Standalone Agent Skill Roots:** `.agents/skills/knowledge-wiki/`, `.claude/skills/knowledge-wiki/`, or `.cursor/skills/knowledge-wiki/`

---

## Optional Helper Prompts

- **Open Visual Explorer:**
  `"Open the Knowledge Wiki Explorer in the side panel and jump to our architecture hub note."`
- **Ground Before Probing:**
  `"Search knowledge-wiki for [service/host/topic] before probing any endpoints or writing a new design."`
- **Capture & Curate Architecture Decision:**
  `"Stage an ADR in knowledge-wiki's inbox covering [decision], inspect overlap candidates, and graduate it cleanly into 02_knowledge/software-dev/."`
