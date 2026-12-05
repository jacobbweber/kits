# Knowledge Wiki 3.0 — Governed Templates, Ontology Bridges & Curation Reference

## 1. The 12 Governed Seed Templates (`03_resources/templates/`)

Every note graduated into `02_knowledge/` must declare a valid governed `template` slug, include every mandated `## <Required Section>` heading, and contain zero unfilled `${PLACEHOLDER}`, `{{var}}`, `[TODO]`, `TODO`, `TBD`, `FIXME`, or `<Title>` markers:

| Template Slug | `document_type` | Cadence | Required Sections (`## ...`) | When to Pick |
| :--- | :--- | :--- | :--- | :--- |
| `zettelkasten-atomic` | `concept` | `365d` | `Core Idea`, `Mechanism & Context`, `Connections` | Single atomic fact, mental model, health/nutrition principle, or durable claim. |
| `adr-decision` | `decision` | `180d` | `Context & Problem`, `Options Considered`, `Decision`, `Consequences` | Architectural, homelab, tooling, or workflow decisions with options and tradeoffs. |
| `sop-runbook` | `procedure` | `90d` | `Prerequisites`, `Procedure`, `Verification`, `Rollback & Troubleshooting` | Repeatable procedures: equipment service, Ansible playbooks, backups, patching. |
| `concept-map-system-hub` | `hub` | `365d` | `Domain Overview`, `Component & Note Map`, `Cross-Domain Bridges` | Domain or system index (MOC) connecting `>=3` child notes inside a domain. |
| `concept-comparison` | `comparison` | `180d` | `Evaluation Criteria`, `Comparison Matrix`, `Tradeoffs & Recommendation` | Side-by-side evaluation of competing tools, hypervisors, hardware, or strategies. |
| `dikw-pyramid-of-insight` | `synthesis` | `365d` | `Raw Data & Observations`, `Structured Information`, `Synthesized Knowledge`, `Actionable Wisdom` | Multi-source synthesis distilling raw observations into durable principles. |
| `weekly-worklog` | `log` | `90d` | `Highlights & Outcomes`, `Completed Work`, `Open Threads & Next Steps` | Dated operational logs, lab maintenance sessions, or milestone rollups. |
| `standard-note` | `reference` | `365d` | `Overview`, `Key Details` | General structured reference documentation, quick guides, and factual summaries. |
| `homelab-host-spec` | `host-spec` | `90d` | `Hardware & Compute Profile`, `Network & Management`, `Services & Workloads`, `Operations & Notes` | Physical servers, blades (Cisco UCS), hypervisors (VMware ESXi / Proxmox), NAS, or GPU nodes. |
| `homelab-network-matrix` | `network-matrix` | `90d` | `VLAN & Subnet Matrix`, `IPAM & Static Allocations`, `Routing & Firewall Policy` | Unified VLAN, IPAM allocation, DNS, gateway, and firewall policy matrix. |
| `proxy-asset-note` | `asset-proxy` | `180d` | `Asset Metadata & Location`, `Executive Summary & Key Facts`, `Extracted Highlights` | Searchable Markdown companion note for binary PDFs, manuals, images, or work docs in `03_resources/`. |
| `cooking-recipe` | `recipe` | `365d` | `Ingredients`, `Instructions`, `Notes & Pairing` | Culinary recipes, measured ingredients, cooking steps, and serving variations. |

Register custom domain templates at any time with `save_template` (`--slug`, `--title`, `--document-type`, `--required-sections`, `--content`).

---

## 2. Rich YAML Frontmatter Schema (`02_knowledge/`)

- `uid`: Stable generated identifier (`wk-YYYYMMDD-<hex>`)
- `title`: Human-readable note title
- `summary`: 1–2 sentence executive prose summary (`>=20` chars)
- `author`: `user` | `companion` (Dual-Author Guard blocks unconfirmed edits to `author: user` notes)
- `status`: `inbox` | `active` | `archived` | `trashed`
- `template`: Governed template slug from `03_resources/templates/` (never `inbox-raw` in `02_knowledge/`)
- `document_type`: Template document category
- `domain`: Top-level folder under `02_knowledge/` (`homelab`, `automation`, `software-dev`, `equipment-ops`, `health-performance`, `cooking`, `household`, `work-ops`, `general`, or custom domain)
- `topic`: Optional second-level subfolder (`02_knowledge/<domain>/<topic>/<note>.md`; deeper nesting is rejected)
- `tags`: Concrete kebab-case tags (`>=1` required, never `inbox`)
- `ontology`: Canonical cross-domain bridge concepts from `03_resources/tag-authority.md` (`>=1` required; synonyms heal automatically on write)
- `related`: Normalized `[[wikilink]]` references extracted from frontmatter and body
- `supersedes` / `superseded_by` / `curation_tx_id`: Automatic Never-Delete lineage pointers into `04_archive/`
- `last_verified_at` / `review_after_days` / `last_audit_summary`: Freshness verification cadence metadata audited via `list_stale` and stamped via `verify_note`

---

## 3. Four Explicit Multi-Step Curation Strategies

1. **`CREATE_NEW`**: Graduates a distinct topic (or the first seed note in a brand-new domain, which may have zero `[[wikilinks]]`; once a domain contains `>=1` note, the Domain-Aware Anti-Orphan Guard requires `>=1` `[[wikilink]]`).
2. **`MERGE_AND_REFINE`**: Absorbs staged `01_inbox/` facts directly into an existing `02_knowledge/` note's governed sections:
   - Target note and all `must_read` overlap candidates (`overlap_score >= 0.34`) must be read via `read` first.
   - Lazy bottom-dump headings (`## Appended Update`, `## New Notes Dump`, `## Inbox Dump`, `## Raw Append`, `## Merged Appendix`) are mechanically rejected.
   - Word count must retain `>=75%` of the existing note and `100%` of fenced code blocks unless `--allow-condense` is explicitly set.
3. **`SPLIT_MULTI`**: Decomposes a multi-concept `01_inbox/` capture into `>=2` cross-linked `02_knowledge/` notes (every sibling output must link to at least one sibling split note via `[[wikilink]]`).
4. **`KEEP_SEPARATE`**: Graduates a separate note despite overlap only when accompanied by an explicit `--rationale` (`>=20` chars) and `[[wikilink]]` connection.

---

## 4. Storage Boundaries, CLI Resolution & Exit Codes

- **Pure Markdown Content (`wiki/`):** Contains `01_inbox/`, `02_knowledge/`, `03_resources/`, `04_archive/`, and soft-delete `trash/`. Never place `.sqlite3`, `-wal`, `-shm`, or `.json` files inside `wiki/`.
- **Rebuildable Machine State (`.state/knowledge-wiki/wiki.sqlite3`):** Holds SQLite WAL + FTS5 tables (`wiki_notes_index`, `wiki_fts`, `wiki_links_index`, `wiki_read_telemetry`, `wiki_curation_sessions`, `wiki_curation_history`). Deleting `.state/knowledge-wiki/` triggers an automatic rebuild from `wiki/` Markdown on the next run.
- **Path Resolution Priority:**
  1. `--wiki-dir` (alias `--content-dir`) and `--state-dir`
  2. `ANTIGRAVITYX_WIKI_DIR` and `ANTIGRAVITYX_STATE_DIR` (falling back to `PLUGIN_DATA` for state)
  3. Nearest ancestor containing `.agents/` or `.git/` -> `<workspace_root>/wiki` and `<workspace_root>/.state/knowledge-wiki`
- **Exit Codes:**
  - `0`: `{"ok": true, "action": "...", ...}`
  - `1`: `{"ok": false, "action": "...", "error": "...", "violations": [...]}`
  - `2`: CLI argument/usage error
