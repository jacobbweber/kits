---
name: knowledge-wiki
description: Searches, captures, validates, and curates the co-owned 4-folder Markdown Knowledge Wiki (01_inbox, 02_knowledge, 03_resources, 04_archive) using governed templates, SQLite FTS5 plus 2-hop ontology bridges, deliberate overlap synthesis, user-author protection, and never-delete archive lineage. Activate whenever reading, searching, capturing, auditing, diffing, or graduating durable domain notes, runbooks, ADRs, host specs, recipes, or binary asset proxies.
---

# Co-Owned Knowledge Wiki 3.0 (`knowledge-wiki`)

Operate the pure-Markdown 4-folder warehouse (`wiki/`) and its rebuildable SQLite WAL + FTS5 index (`.state/knowledge-wiki/wiki.sqlite3`) through the deterministic stdlib CLI:

```bash
python3 .agents/skills/knowledge-wiki/scripts/wiki_manage.py <subcommand> [options]
```

Consult [references/curation-and-templates.md](references/curation-and-templates.md) for the full 12-template matrix, YAML schema, and strategy rules.

## Non-Negotiable Operating Laws

1. **Code Owns Control (Never Bypass the CLI):** Never write or edit files inside `wiki/02_knowledge/` or `wiki/04_archive/` with raw `write_file`/`edit_file` calls, and never place `.sqlite3` or `.json` files inside `wiki/`. All schema validation, ontology normalization, full-read verification, and archive lineage run through `wiki_manage.py`.
2. **Inbox First (`01_inbox/`):** Stage new Companion notes in `01_inbox/` first (`capture_inbox` or `create_proxy_note`). Direct Companion creation inside `02_knowledge/` is blocked by the One-Door Inbox Guard.
3. **Deliberate Multi-Step Curation (`validate -> preview -> commit`):**
   - **Step 1 — Audit:** Run `inspect_graduation --path 01_inbox/<note>.md` to obtain `curation_id`, `required_reads`, `ontology_bridges`, `domains`, and `recommended_templates`.
   - **Step 2 — Full Read:** Run `read --path <candidate>` on **every** path in `required_reads` (and any `02_knowledge/` note you plan to merge into). Skipping reads fails `validate_curation` mechanically.
   - **Step 3 — Validate & Inspect Diff:** Choose `CREATE_NEW`, `MERGE_AND_REFINE`, `SPLIT_MULTI`, or `KEEP_SEPARATE` and run `validate_curation --curation-id <id> --strategy <STRATEGY> --outputs-file <json_file>` (or `--outputs-json`). Inspect the returned `diff` preview (`diff --curation-id <id>`) and fix all `violations` if exit code is `1`.
   - **Step 4 — Respect Co-Ownership (`--confirm-user-edit`):** When `touches_user_notes` is `true` (or when editing/merging/trashing/verifying any `author: user` note), present the unified diff to your human partner in chat and wait for explicit approval before passing `--confirm-user-edit` to `commit_curation`.
   - **Step 5 — Commit & Reversible Lineage:** Run `commit_curation --curation-id <id>`. Originals and prior revisions are preserved in `04_archive/` with `supersedes` / `superseded_by` lineage and can be rolled back via `revert_curation --tx-id <ctx_id>`.

## Core CLI Subcommands

- **Search & Discovery:**
  - `search --query "<free text | tag:esxi | domain:homelab | has:rack_unit>" [--limit 12] [--include-archive]`
  - `list [--folder 02_knowledge] [--limit 40]` | `tree` | `graph` | `reindex`
  - `read --path <rel_path_or_stem>` (records read telemetry without mutating disk)
- **Templates & Taxonomy:**
  - `list_templates` | `read_template --template <slug>` | `save_template --slug <slug> --title "<Title>" --required-sections "Sec A,Sec B" --content-file <skeleton.md>`
  - `tag_authority` | `consolidate_ontology [--aliases "old-term -> canonical-term"] [--dry-run]`
- **Capture & Assets:**
  - `capture_inbox --title "<Title>" --content "<Markdown>" [--tags "a,b"] [--ontology "c,d"] [--template <slug>]`
  - `create_proxy_note --asset-path "03_resources/manuals/spec.pdf" --title "<Title>" --summary "<Summary>" [--highlights "<Bullets>"]`
  - `upload_asset --filename diagram.png --data-base64 "<b64>" [--alt-text "Topology"]`
- **Curation, Diffs & Freshness:**
  - `inspect_graduation [--path 01_inbox/<note>.md]`
  - `validate_curation --curation-id <cur_id> --strategy <CREATE_NEW|MERGE_AND_REFINE|SPLIT_MULTI|KEEP_SEPARATE> --outputs-json '<json>' [--rationale "..."] [--allow-condense]`
  - `commit_curation --curation-id <cur_id> [--confirm-user-edit]`
  - `curation_history` | `revert_curation --tx-id <ctx_id> [--confirm-user-edit]`
  - `diff [--path <rel_path>] [--compare-to <rel_path>] [--curation-id <cur_id>]`
  - `list_stale [--as-of YYYY-MM-DDTHH:MM:SSZ]` | `verify_note --path <rel_path> [--audit-summary "..."] [--confirm-user-edit]`
  - `trash --path <rel_path> [--confirm-user-edit]` | `list_trash` | `restore --trash-id <id_or_path>`

## Self-Documenting MCP Server Surface (`wiki-mcp`)

Expose this exact warehouse over MCP (`wiki://guide`, `wiki://templates`, `wiki://tag-authority`, prompts, and mode-tiered tools):

```bash
python3 .agents/skills/knowledge-wiki/scripts/wiki_mcp_server.py [--mode read_only|standard|full] [--http --host 127.0.0.1 --port 8795]
```
