# Agent Operating Rules (`kits`)

Read and follow these rules before adding, moving, organizing, or refactoring anything in this repository.

---

## Core Organization Rules

### 1. Package Integrity & Strict Boundary Rule *(Non-Negotiable)*
- **Every kit or package is a self-contained, atomic unit** that owns its internal directory layout (e.g., its own `templates/`, `references/`, `examples/`, `skills/`, `scripts/`, or `README.md`).
- **Never assume a relationship between identically named folders at different levels.** If a package under `ai-toolkit/skill-packages/` has an internal `templates/` or `scripts/` folder, and the root (or another domain) also has a `templates/` or `scripts/` folder, they serve completely different purposes.
- **Never break apart or cross-pollinate packages:**
  - Do **not** extract a package's internal files into a generic root-level folder.
  - Do **not** dump unrelated standalone artifacts inside an existing kit/package folder.
  - Moving an entire package into a better parent category is fine—always keep the package intact.

### 2. Fluid, Organic Growth *(No Empty Placeholders)*
- This repository is intentionally **not** locked into a rigid upfront taxonomy; stored work spans unpredictable domains over time.
- **Create folders only when real content arrives.** Never pre-create empty placeholder directories for future categories.
- When adding something new:
  1. Place it in an existing domain/category folder if one fits naturally.
  2. Otherwise, create a clean, generalized domain folder (and artifact-type subfolder when warranted) that scales cleanly as sibling items arrive.

### 3. General Structure Pattern & Naming
Prefer a clean, predictable hierarchy:

```text
kits/
└── <domain>/
    └── <artifact-type>/          # Optional: use when a domain holds multiple asset types
        └── <kit-or-package>/     # Self-contained unit with its own README.md
```

- **Naming:** Use lowercase `kebab-case` for all folders and files (except spec-mandated names like `README.md`, `SKILL.md`, `AGENTS.md`, `Dockerfile`, `Makefile`).
- **Self-Documenting Kits:** Every multi-file kit or package must include its own `README.md` explaining what it is, how to install/use it, and any prerequisites.

### 4. Skills-First & Zero Prompt-Glue Rule
- **Skills are 100% self-contained (`SKILL.md` is the portable unit):** Every mode, shorthand hint, safety lock, and upstream context recovery step must live inside `SKILL.md` (and `references/`). Never ship IDE-specific `.prompt.md` wrapper shims inside skill packages.
- **Zero prompt-based integration between skills:** Never wire two skills together through a loose prompt file. Skills communicate through durable workspace artifacts on disk or direct skill-name handoffs; if a router or orchestrator adds real workflow value (e.g., `sdlc-next`), package it as a complete, standalone `SKILL.md`.
- **Prompts as optional human helpers:** Include copy-pasteable starter prompts inside a skill package's `README.md` (`## Optional Helper Prompts`) as reference conveniences for the user—never as required integration artifacts. Reserve `ai-toolkit/prompts/` strictly for standalone, non-skill prompts (e.g., raw system prompts or non-agent templates).

#### Illustrative Example Domains *(Create Only When Needed)*
| Domain Folder | Example Contents |
|---|---|
| `ai-toolkit/` | `skill-packages/`, `prompts/`, `instructions/`, `mcp-configs/`, `evals/` |
| `infrastructure/` | Terraform/Bicep modules, Docker Compose stacks, Kubernetes manifests, CI/CD pipelines |
| `scaffolding/` | Project starter kits, boilerplate repos, template generators |
| `templates/` | Standalone document, ADR, runbook, or config templates (unrelated to package-internal templates) |
| `scripts/` | Reusable PowerShell, Bash, or Python automation utilities |
| `homelab/` | Personal/home network, media, IoT, or self-hosted stacks |

---

## AI Intake Workflow

When the user provides raw material (a prompt, skill draft, script, config, or template) to add to `kits/`:

1. **Classify & Place:** Choose the best existing domain/artifact-type folder, or create a new generalized one if it represents a new domain. Never disturb unrelated packages.
2. **Normalize & Polish:** Upgrade raw input into a clean, portable, reusable artifact:
   - **Agent Skills:** Package with valid `SKILL.md` YAML frontmatter (`name`, `description`, `user-invocable`), keep all mode/routing logic inside `SKILL.md` (zero `.prompt.md` shims), move bulky tables/templates into `references/`, and include a concise package `README.md` with optional copy-paste helper prompts.
   - **Templates / Scaffolding / Scripts:** Strip hardcoded personal or project-specific values, document inputs/variables, and include usage examples.
3. **Preserve Boundaries:** Keep all files belonging to that kit together inside its own folder.
4. **Update the Catalog:** Add or update the item's entry in [`README.md`](./README.md).
