---
name: codebase-xray
description: >-
  Strictly read-only brownfield software archaeology and codebase onboarding skill.
  Use when entering an unfamiliar or legacy repository to map real running
  architecture (C4 top-down), detect drift between stale docs and live code, trace
  one end-to-end request or job flow with exact file paths, identify Michael
  Feathers seams and reference extension patterns, and classify Green/Yellow/Red
  modification risk zones before writing any code.
user-invocable: true
---

# Codebase X-Ray: Brownfield Software Archaeology (`codebase-xray`)

## Core Purpose
Build an accurate, evidence-backed mental map of an **unfamiliar or legacy codebase** before touching a single line of code—preventing "confident tourist" edits that break hidden contracts or trust outdated documentation.

---

## Hard Safety Locks
- **Strictly Read-Only by Default:** Never edit source code, configs, or tests during an X-Ray. Write a durable `docs/ARCHAEOLOGY.md` summary **only** if the user explicitly asks to save it (`save` hint).
- **Code Beats Docs:** Always verify live build files, startup wiring, schemas, and entrypoints against `README.md` or `docs/`. Whenever prose disagrees with running code, report the drift explicitly.
- **Cite Real Evidence:** Every architectural claim must reference an actual observed file path or symbol—never guess what an unread file does.
- **75–90% Simplified Technical English (STE):** Short active sentences, C4 diagrams, and compact tables so the user absorbs the whole system in minutes.

---

## Three Scan Modes

Select one mode from the user's request (default to `overview` for a new repo):

| Mode | Trigger Hint | What It Delivers |
| :--- | :--- | :--- |
| **`overview`** *(Default)* | `overview` *(or default)* | Top-down **C4 Map** (Context → Containers → Components) + **Doc-vs-Code Drift Table** + **External Dependencies** + **Tribal Unknowns**. |
| **`trace`** | `trace <flow>` | One concrete **End-to-End Packet Trace** following a single real action across every layer with exact file paths and symbols. |
| **`seam`** | `seam <target>` | **Living Reference Pattern Files** to mirror + **Michael Feathers Seams** (isolation & characterization test points) + **Green / Yellow / Red Risk Zones**. |

---

## Four-Step Archaeology Protocol

Read [`references/archaeology-playbook.md`](./references/archaeology-playbook.md) for safe read-only probes, git history heuristics, and seam classification rules.

### 1. Excavate Layer 1: Live Runtime Reality *(Syntax & Wiring)*
Inspect top-down before reading deep helper files:
- Build/package manifests (`*.sln`, `package.json`, `pyproject.toml`, `go.mod`, `Dockerfile`, `docker-compose*`) to identify real runtimes, frameworks, and deployable containers.
- Composition roots / startup files (`Program.cs`, `main.*`, `app.*`, routing tables, DI registration, migrations, CI pipelines) to confirm what *actually* boots and connects.

### 2. Excavate Layer 2: Historical Signal & Doc Drift *(Evolution)*
- Run safe read-only `git log` checks (recent commits, high-churn hotspots) when git history exists to spot active migrations, fragile modules, or abandoned subsystems.
- Compare live code wiring against `README.md`, `AGENTS.md`, and `docs/`. Log every mismatch (e.g., retired frameworks still named in docs, dead endpoints, unimplemented stubs) in the **Doc-vs-Code Drift Table**.

### 3. Excavate Layer 3: Boundaries, Seams & Tribal Gaps *(Theory)*
- **Map the Surrounding Shape:** Identify entry points, auth/trust boundaries, persistence schemas, async workers, and external integrations.
- **Identify Safe Seams (`seam` mode):** Find the closest existing well-structured feature to copy as a living template, locate seams where fakes/characterization tests can isolate side effects, and label **Green / Yellow / Red** modification zones.
- **Name What Code Cannot Tell You:** Explicitly list **Tribal / Intent Unknowns** (business rules, external team agreements, undocumented prod constraints) that require human confirmation.

### 4. Render Compact X-Ray Report
Format findings using [`references/xray-report-templates.md`](./references/xray-report-templates.md). End with **1–2 Recommended Next Moves** (e.g., *"Run `codebase-xray` in `trace <flow>` mode on the worker handler, or evaluate host invariants in `assess-architecture`"*).

*(See [`examples/worked-scenarios.md`](./examples/worked-scenarios.md) for three complete brownfield walkthroughs.)*
