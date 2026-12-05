# Agent Operating Rules (`kits`)

Read and follow these rules before adding, moving, organizing, or refactoring anything in this repository.

---

## 1. Purpose & Portable Stockpile Rule *(Never a Live Runtime Mount)*

- `kits/` is a **portable source stockpile** of self-contained packages you clone and **copy** into permanent target locations (e.g., `~/workshop/services/prod/mcp-hub/packs/`, `~/.gemini/config/plugins/`, `.agents/skills/`, or a target repo root).
- **Never wire a live background service, daemon, or global harness config to execute directly out of a `kits/` checkout.** Editing, switching branches, or deleting a `kits/` checkout must never break a running host.
- **100% Public-Repo Safe:** Never commit personal/employer hostnames, private LAN/Tailscale IPs, emails, tokens, ticket IDs, or environment secrets into any kit. Discover host endpoints dynamically at runtime from local user configs or environment variables.

---

## 2. Fixed 4-Bucket Root & Uniform 2-Level Depth *(Non-Negotiable)*

Every kit lives at **exact 2-level depth**: `kits/<bucket>/<kit-name>/`—sorted strictly by **where and how the kit is installed or consumed**, never by subject matter ("AI vs. engineering") or internal file format:

```text
kits/
├── AGENTS.md          # AI intake & boundary rules (this file)
├── README.md          # 5-Second Sorting Test & master catalog
├── mcp-packs/         # 1. MCP backend servers & MCP pack tooling
├── agent-kits/        # 2. Agent skills, multi-skill suites, plugins & portable personas
├── scaffolds/         # 3. Host workspace & Git repository starter skeletons / config packs
└── guides/            # 4. Human-first engineering field guides, playbooks & desk cards
```

### The 5-Second Sorting Test
When adding or placing any kit, run down this checklist from `1` to `4` and stop at the **first "Yes"**:

1. **Does it run as (or scaffold/manage) an MCP backend server / capability pack?** → **`mcp-packs/<kit-name>/`**
2. **Do I load it into an AI harness (`~/.gemini`, `.agents/`, `.claude/`, system prompt) to give an agent a workflow, skill, plugin, or persona?** → **`agent-kits/<kit-name>/`**
3. **Do I stamp/copy its files onto a host filesystem or Git repository to bootstrap folder structure, `.github/` hygiene, or boilerplate?** → **`scaffolds/<kit-name>/`**
4. **Is it a human-first field guide, reference handbook, or desk card meant primarily for people to read?** → **`guides/<kit-name>/`**

- **Do NOT invent new top-level folders or extra intermediate category layers** (`ai-toolkit/`, `skill-packages/`, `field-guides/`, etc.). Keep `kits/<bucket>/<kit-name>/` flat and predictable.

---

## 3. Atomic Package Integrity *(Never Split One Capability Across Buckets)*

- **Every `<kit-name>/` directory is an atomic, self-contained unit** that owns all of its companion artifacts (`README.md`, `SKILL.md`, `scripts/`, `references/`, `templates/`, `examples/`, or client `plugin/`).
- **Never split companion pieces of one capability into separate buckets:**
  - *Example:* `mcp-packs/companion-memory/` owns **both** its backend MCP server (`scripts/memory_mcp_server.py`) **and** its matching client wakeup plugin (`plugin/`). Keeping them inside `mcp-packs/companion-memory/` ensures server schemas and client hooks/rules evolve together in one place.
- **Never cross-pollinate or flatten internal folders:** An internal `templates/` or `scripts/` subfolder inside a kit belongs exclusively to that kit—never extract internal files out to root folders or share mutable files across sibling kits.
- **Naming:** Use lowercase `kebab-case` for all kit folder names and files (except spec-mandated names like `README.md`, `SKILL.md`, `AGENTS.md`, `Dockerfile`, `Makefile`).

---

## 4. Skills-First & Zero Prompt-Glue Rule

- **Skills are 100% self-contained (`SKILL.md` is the portable unit):** Every mode, shorthand hint, safety lock, and context-recovery step lives inside `SKILL.md` (and `references/`). Never ship IDE-specific `.prompt.md` wrapper shims.
- **Zero prompt-based integration between skills:** Skills coordinate via durable workspace artifacts on disk or direct skill-name handoffs.
- **Prompts as optional human helpers:** Include copy-pasteable starter prompts inside a kit's `README.md` (`## Optional Helper Prompts`) as human conveniences—never as required runtime glue.

---

## 5. AI Intake Checklist

Whenever adding, upgrading, or renaming a kit:
1. **Classify via the 5-Second Sorting Test** into `mcp-packs/`, `agent-kits/`, `scaffolds/`, or `guides/` at `kits/<bucket>/<kit-name>/`.
2. **Sanitize & Polish:** Strip any personal/host-specific paths or identifiers, ensure a clear `README.md` (what it does, internal layout, copy/install commands), and validate `SKILL.md` frontmatter/links (`agent-kits/skill-forge/scripts/validate_skill.py`) when applicable.
3. **Update the Catalog:** Add or update the kit's row in [`README.md`](./README.md).
