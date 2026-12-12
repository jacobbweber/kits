# Kits (`kits/`)

Portable, public-repo-safe stockpile of self-contained **MCP capability packs, AI agent skills/personas, workspace & repository scaffolds, and engineering field guides**—designed to be cloned anywhere and **copied** cleanly into whichever host, AI harness, or repository needs them.

> **AI & Maintainer Rules:** See [`AGENTS.md`](./AGENTS.md) for atomic package boundary rules, public-repo sanitization, and intake checks.

---

## Directory Tree

Every kit sits at a uniform **2-level path** (`kits/<bucket>/<kit-name>/`) sorted by **where and how you install or use it**—never split by topic ("AI vs. engineering") or internal file format:

```text
kits/
├── README.md          # 5-Second Sorting Test & master catalog (this file)
├── AGENTS.md          # Atomic boundary, sanitization & intake rules for AI agents
├── mcp-packs/         # MCP backend servers & pack tooling (+ bundled client plugins)
├── agent-kits/        # Agent skills, multi-skill suites & portable personas
├── scaffolds/         # Host filesystem & Git repository starter skeletons
└── guides/            # Human-first engineering field guides & desk cards
```

---

## The 5-Second Sorting Test

When creating or looking for a kit, run down this checklist from top to bottom and stop at the **first "Yes"**:

| # | Question | Bucket | Typical Copy / Install Target | Boundary Rule |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Does it run as (or scaffold/manage) an MCP backend server / capability pack?** | [`mcp-packs/`](./mcp-packs/) | `~/workshop/services/prod/mcp-hub/packs/<kit>/` *(+ `~/.gemini/config/plugins/` if it ships a client `plugin/`)* | Keep matching client `plugin/`, `SKILL.md`, and server `scripts/` together inside the same pack folder. |
| **2** | **Do I load it into an AI harness (`~/.gemini`, `.agents/`, `.claude/`) to give an agent a workflow, skill, or persona?** | [`agent-kits/`](./agent-kits/) | `.agents/skills/<kit>/`, `~/.gemini/config/AGENTS.md`, or `~/.gemini/config/plugins/` | Self-contained (`SKILL.md` + `references/` + `scripts/`); zero `.prompt.md` wrapper shims. |
| **3** | **Do I stamp/copy its files onto a host or Git repo to bootstrap folder structure, `.github/` configs, or boilerplate?** | [`scaffolds/`](./scaffolds/) | Host root (`~/workshop`, `D:\workshop`) or target repo root (`.github/`, `.gitignore`) | Idempotent bootstrap scripts or drop-in `files/` trees with zero personal identifiers. |
| **4** | **Is it a human-first field guide, playbook, or desk reference meant primarily for people to read?** | [`guides/`](./guides/) | Read directly or share with teammates | Standalone Markdown / diagrams with concrete failure-first examples. |

### Anti-Sprawl Guardrails
1. **Stockpile, Not Live Runtime:** Always **copy** kits into their target host/repo location—never point live daemons or global configs directly at a `kits/` Git checkout.
2. **Never Split One Capability Across Buckets:** If an MCP pack ships a client plugin (`mcp-packs/companion-memory/plugin/`), or a skill ships helper scripts and templates, everything stays inside `kits/<bucket>/<kit-name>/`.
3. **Fixed Top-Level Buckets (`kits/<bucket>/<kit-name>/`):** Do not add nested intermediate folders (`skill-packages/`, `field-guides/`, etc.)—every kit's `README.md` lives two steps from root.

---

## Catalog

### 1. MCP Capability Packs (`mcp-packs/`)

| Kit | Location | Category | Harness | Description |
| :--- | :--- | :--- | :--- | :--- |
| **3-Tool MCP Meta-Broker** | [`mcp-packs/mcp-meta-broker/`](./mcp-packs/mcp-meta-broker/README.md) | `Router` | `Open MCP + Skill` | Zero-dependency Python 3.12 dynamic MCP router (`list_packs`, `open_pack`, `call_pack_tool`) federating local `stdio` and remote Streamable HTTP packs in ~250 static tokens with 100% KV-cache preservation and hot-reloaded `packs.json`. |
| **Companion Soul & Memory** | [`mcp-packs/companion-memory/`](./mcp-packs/companion-memory/README.md) | `Memory & Soul` | `Open MCP + Antigravity Plugin` | App-agnostic Companion Soul (`IDENTITY.md` + `souls/*.md`), Dual-Tier Bi-Temporal User Memory (`MEMORY.md` + `ARCHIVE.md`), priorities, lessons, Executive Check-In (`memory-mcp` v2), and portable Antigravity client `plugin/` (Turn-0 `SessionStart` wakeup hook + auto-write rules). |
| **Knowledge Wiki 3.0** | [`mcp-packs/knowledge-wiki/`](./mcp-packs/knowledge-wiki/README.md) | `Knowledge Base` | `Open MCP + Antigravity App` | Co-owned 4-folder pure-Markdown Knowledge Warehouse (`wiki-mcp`), 12 governed templates, rebuildable SQLite FTS5 + 2-hop ontology bridges, deliberate overlap synthesis, and Antigravity Explorer MCP App (`wiki-ui-mcp` + client `plugin/`). |
| **Guided SDLC Doc Portal** | [`mcp-packs/sdlc-portal/`](./mcp-packs/sdlc-portal/README.md) | `SDLC Viewer` | `Antigravity MCP App` | Grounded Minimalist Side-Pane SDLC Project Builder (`v1.3.1`) over plain Git Markdown with automatic `SessionStart`/`PreInvocation` project binding, zero-CDN GFM & A-Frame Mermaid SVG diagrams, 3-Option `Adopt`/`Append`/`Tweak` AI cards, 4-point Stage-Gate checks, and `Dark Slate` / `Midnight Blue` / `Paper on Dark` themes. |
| **Local GPU Worker Fleet v2.1** | [`mcp-packs/local-gpu-worker/`](./mcp-packs/local-gpu-worker/README.md) | `Local Inference` | `Open MCP + Antigravity Plugin` | 5-Rule Self-Documenting MCP pack and client plugin orchestrating dual local GPU endpoints for Pass-by-Path file recon, NFKC quote-verified reasoning, Cross-Host Judging, `git diff` audits, vision QA, verified drafting, Golden Evals, and GPU Fleet dashboard UI. |
| **MCP Pack Authoring** | [`mcp-packs/mcp-pack-authoring/`](./mcp-packs/mcp-pack-authoring/README.md) | `Pack Scaffolder` | `Open MCP + Skill` | Scaffolds, mechanically verifies, and registers **5-Rule Self-Documenting MCP Packs** (`<pack>://guide` resource, fallback guide tool, mode tiers `read_only`/`standard`/`full`, and 2-step `ConfirmationStore`). |

### 2. Agent Kits — Skills, Suites & Personas (`agent-kits/`)

| Kit | Location | Category | Harness | Description |
| :--- | :--- | :--- | :--- | :--- |
| **SDLC Craft Kit** | [`agent-kits/sdlc-craft-kit/`](./agent-kits/sdlc-craft-kit/README.md) | `SDLC Craft` | `Open Standard (6 Core + 2 Manual-Only)` | Lean, user-driven 8-skill SDLC craft suite (`frame-product`, `slice-work`, `assess-architecture`, `harden-slice`, `build-and-verify`, `altitude-coach` + manual-only `whiteboard-product`, `code-mentor`) with co-located templates and zero router ceremony. |
| **Work Breakdown** | [`agent-kits/work-breakdown/`](./agent-kits/work-breakdown/README.md) | `SDLC Craft` | `Open Standard` | Evidence-driven brownfield & shared-authority work breakdown (`goal`, `map`, `refine`, `reconcile`, `implement`): separates confirmed facts/proposals/unknowns, routes blockers to bounded spikes, and ships one approved ticket at a time. |
| **Design Canvas** | [`agent-kits/design-canvas/`](./agent-kits/design-canvas/README.md) | `Visual Architecture` | `Open Standard (Manual-Only)` | Turns slice specs, PR diffs, or codebase modules into zero-CDN interactive HTML or Obsidian `.canvas` architecture maps separating conceptual layers (`WHY` + `🧩` contract seams) from toggleable repo folders (`WHERE`), verified via `validate_canvas.py --strict`. |
| **UML Components** | [`agent-kits/uml-components/`](./agent-kits/uml-components/README.md) | `Visual Architecture` | `Open Standard (Manual-Only)` | Generates authentic UML 2.5 Lollipop & Socket component diagrams (`Provided —o`, `Required —C`, `Assembly —o(—`, Trust & Transaction overlays, Live-vs-Fake snap-swap) rendered as zero-CDN `svg-html`, `plantuml`, or `markdown`. |
| **Codebase X-Ray** | [`agent-kits/codebase-xray/`](./agent-kits/codebase-xray/README.md) | `Audit & Triage` | `Open Standard` | Strictly read-only brownfield software archaeology: C4 top-down map, Doc-vs-Code drift audit, single end-to-end packet trace, Michael Feathers seams, and Green/Yellow/Red risk zones. |
| **Feature Fit Review** | [`agent-kits/feature-fit-review/`](./agent-kits/feature-fit-review/README.md) | `Audit & Triage` | `Open Standard` | Checks an external feature draft, spec, or ADR set against a live codebase, repo rules, and platform limits—building a claim ledger, gating findings, and rewriting approved copies in repo conventions. |
| **Pre-Mortem** | [`agent-kits/pre-mortem/`](./agent-kits/pre-mortem/README.md) | `Audit & Triage` | `Open Standard` | Strictly read-only adversarial pre-ship stress test combining Gary Klein's Obituary, FMEA × STRIDE threat/reliability analysis, and Tiger/Paper-Tiger/Elephant triage. |
| **OODA Loop** | [`agent-kits/ooda-loop/`](./agent-kits/ooda-loop/README.md) | `Audit & Triage` | `Open Standard` | Adapts John Boyd's OODA Loop for situational sensemaking, assumption-testing, and context-calibrated action (`Probe`, `Surface`, `Document`, `Propose & Gate`, `Execute`). |
| **Code Review Response** | [`agent-kits/code-review-response/`](./agent-kits/code-review-response/README.md) | `Audit & Triage` | `Open Standard` | Non-sycophantic inbound PR review triage: verifies reviewer claims against live callers and git history, blocks YAGNI creep, and applies verified fixes sequentially. |
| **Lesson Distiller** | [`agent-kits/lesson-distiller/`](./agent-kits/lesson-distiller/README.md) | `Audit & Triage` | `Open Standard` | Post-session retrospective & procedural memory distiller (`Distill` + `Prune` modes) with a 6-tier Smallest Right Home routing ladder, anti-bloat budgets, and Work-to-Personal sanitization gate. |
| **Stakeholder Brief** | [`agent-kits/stakeholder-brief/`](./agent-kits/stakeholder-brief/README.md) | `Audit & Triage` | `Open Standard` | Converts messy technical context or brain-dumps into calm BLUF async updates, 1-page SCQA/Minto decision memos with trade-offs, or team-routed discovery question sheets. |
| **Skill Forge** | [`agent-kits/skill-forge/`](./agent-kits/skill-forge/README.md) | `Build & DevOps` | `Open Standard + CLI` | Portable skill authoring, hardening, deterministic validation (`scaffold_skill.py`, `validate_skill.py`), and `RED → GREEN → REFACTOR` subagent pressure testing. |
| **MCP Server Builder** | [`agent-kits/mcp-server-builder/`](./agent-kits/mcp-server-builder/README.md) | `Build & DevOps` | `Open Standard + CLI` | Designs, implements, and smoke-tests MCP servers in Python (`FastMCP`) or TypeScript (`stdio` & Streamable HTTP, OAuth 2.1, context budgets, `mcp_smoke_inspector.py`). |
| **Git Worktree Isolation** | [`agent-kits/git-worktree-isolation/`](./agent-kits/git-worktree-isolation/README.md) | `Build & DevOps` | `Open Standard + CLI` | Full Git worktree lifecycle (`Create`, `Inspect`, `Teardown`) with `.gitignore` safety checks, polyglot lockfile bootstrap, and dirty-tree guards (`worktree_manager.py`). |
| **Webapp Playwright Testing** | [`agent-kits/webapp-playwright-testing/`](./agent-kits/webapp-playwright-testing/README.md) | `Build & DevOps` | `Open Standard + CLI` | Live browser UI reconnaissance, console/network error capture, and Windows/POSIX multi-server lifecycle management (`with_server.py`) with Python Playwright. |
| **Explainer Video Scriptwriter** | [`agent-kits/explainer-video-scriptwriter/`](./agent-kits/explainer-video-scriptwriter/README.md) | `Creative & Media` | `Open Standard` | Produces high-engagement visual explainer video scripts (Vox, Kurzgesagt, 3Blue1Brown, Shorts) as a 2-column VO + visual/editing cue table. |
| **Hand-Drawn Scrollytelling** | [`agent-kits/hand-drawn-scrollytelling/`](./agent-kits/hand-drawn-scrollytelling/README.md) | `Creative & Media` | `Open Standard` | Builds single-file interactive, hand-drawn graph-paper notebook scrollytelling web explainers where inline SVG sketches draw themselves step-by-step on scroll. |
| **Media Transcript Extractor** | [`agent-kits/media-transcript-extractor/`](./agent-kits/media-transcript-extractor/README.md) | `Creative & Media` | `Open Standard + CLI` | Cross-platform `yt-dlp` caption extractor and rolling-caption WebVTT/SRT deduplicator (`extract_transcript.py`) outputting clean `.txt` or timestamped `.md`. |
| **Companion Instructions** | [`agent-kits/companion/`](./agent-kits/companion/README.md) | `Persona` | `Open Standard (Portable MD)` | Lean, vendor-agnostic AI collaboration constitution (`companion.md`) grounded in cognitive load theory, productive failure, psychological safety + candor, propose-first momentum, and idea containment (`Now` / `Next` / `Not Yet`). |

### 3. Host & Repository Scaffolds (`scaffolds/`)

| Kit | Location | Category | Harness | Description |
| :--- | :--- | :--- | :--- | :--- |
| **Workshop Workspace Taxonomy** | [`scaffolds/workshop-taxonomy/`](./scaffolds/workshop-taxonomy/README.md) | `Host Taxonomy` | `Cross-Platform Python` | Cross-platform single-root `workshop/` folder skeleton (`development/`, `sandbox/`, `scratch/`, `services/{prod,qa}/`, `archive/`, `trash/`), 5-Second Sorting Test `README.md`, and idempotent Python bootstrapper (`init_workshop.py`). |
| **GitHub Repo Hygiene** | [`scaffolds/github-repo-hygiene/`](./scaffolds/github-repo-hygiene/README.md) | `GitHub Config` | `Git / GitHub` | Drop-in `.github/` collaboration pack (`card.yml` autonomous work card, Story/Bug/Epic Issue Forms, PR template with 2-Min Human Verification Runbook, declarative `labels.yml`), polyglot `.gitignore`, and `CHANGELOG.md`. |
| **Game Studio Scaffold** | [`scaffolds/gamedev-studio/`](./scaffolds/gamedev-studio/README.md) | `GameDev Repo` | `Open Standard (UE 5.8 + Blender)` | Genre-agnostic UE 5.8 + Blender 5.2 Stage-Gate game studio skeleton (`AGENTS.md`, 6 living bibles including `METRICS.md`/`SYSTEMS.md`/`ASSETS.md`, Implied Game Basics slice template, 8 lean discipline skills with `creative-director-intake`, and `audit-project.ps1`). |

### 4. Engineering Guides (`guides/`)

| Kit | Location | Category | Harness | Description |
| :--- | :--- | :--- | :--- | :--- |
| **From Feature to Code** | [`guides/feature-to-code/`](./guides/feature-to-code/README.md) | `Field Guide` | `Human Reference` | Human-first software engineering guidebook & 60-second desk triage card bridging linear scripting to black-box components (`public` vs. `private` seams), `Read` vs. `Ask` vs. `Spike` triage, the 5 universal feature seams, and Rolling-Wave PR ordering. |
