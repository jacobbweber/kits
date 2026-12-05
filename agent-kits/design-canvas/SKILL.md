---
name: design-canvas
description: >-
  Interactive visual architecture and component-seam mapper for any codebase,
  feature spec, or PR diff. Separates conceptual layers (WHY components exist and
  HOW puzzle-piece contracts snap together) from repo folder scaffolding (WHERE
  files live on disk), distinguishes Design (contracts/rules/shapes) from
  Engineering (plumbing/I/O/UI), traces real end-to-end flows, exposes what breaks
  if a piece is removed, and renders either a self-contained interactive HTML
  canvas or a native Obsidian .canvas (JSON Canvas 1.0) file.
user-invocable: true
---

# Design Canvas: Visual Architecture & Seam Mapper (`design-canvas`)

## Core Purpose
Cut cognitive load when designing, reviewing, or learning a feature or increment. Instead of forcing a human to decode nested repository folders or long file diffs, project the exact components into a **spatial visual canvas** showing **why each piece exists**, **how contracts snap together like puzzle pieces**, **which pieces are Design vs. Engineering**, and **what breaks if a piece is skipped**.

---

## Hard Rules
- **Never Edit Application Source Code:** Only inspect specs/code/diffs read-only and generate the visual canvas output file (`.html` or `.canvas`).
- **Separate WHY From WHERE:** Group the main canvas strictly by **conceptual architectural layers** (not directory trees). Place the **Repo Folder Scaffold** in a separate toggleable side column linked to the canvas so folders stay clearly framed as a storage cabinet.
- **Concrete Grounding Only:** Every node must correspond to a real observed file/symbol (from existing code/diff) or an explicitly labeled **Projected** piece (from a Stage 4 spec or planned increment). Never invent ungrounded mystery boxes.
- **75–90% Simplified Technical English (STE):** Keep card summaries, breakage explanations, and flow narratives crisp, active-voice, and scannable.

---

## Input Scopes & Output Renderers

Auto-detect from the user's request (or accept explicit flags):

| Axis | Options | When to Use |
| :--- | :--- | :--- |
| **Input Scope** | **`spec`** *(pre-code design)* · **`diff`** *(PR/commit review)* · **`code`** *(existing module)* | Works before coding (from a design doc), during PR review, or while onboarding onto an existing feature. |
| **Output Format** | **`html`** *(Default — interactive explorer)* · **`obsidian`** *(JSON Canvas 1.0 `.canvas`)* | Use `html` for interactive filtering, flow tracing, and C#/TS/Python/PS code previews; use `obsidian` for freeform spatial boards in Obsidian. |

---

## Five-Step Distillation Protocol

### 1. Gather Scope & Identify Native Layers *(Read-Only)*
Inspect the target design spec, PR diff, or existing feature files. Identify the repository's **actual architectural layers** (e.g., `Entry / Web`, `Application / Coordination`, `Core / Pure Logic`, `Infrastructure / Adapters`, or `Public / Private` scripts)—never force one architecture onto a codebase that uses another. See [`references/component-and-seam-taxonomy.md`](./references/component-and-seam-taxonomy.md).

### 2. Extract Components & Classify `Design` vs. `Engineering`
Break the slice into **6–16 meaningful components** (projected or real file pieces) and tag every node:
- **`Design` *(Dashed Border — Contracts, Rules & Shapes)*:** Interfaces/seams, DTOs, config records, domain constants, pure business rules, and entity/schema contracts (*WHAT must exist and how boundaries connect*).
- **`Engineering` *(Solid Border — Plumbing, I/O & UI)*:** HTTP clients, token caches, DB context/migrations, fakes/simulators, DI/factory wiring, query services, background job handlers, endpoints, and UI screens (*HOW contracts are fulfilled*).

### 3. Map Puzzle-Piece Seams & Failure Modes *(Productive Failure)*
For every node, record:
- **Upstream (`plugsFrom`) & Downstream (`plugsTo`):** Exact clickable seams showing what plugs into what. Highlight the **2–4 key inter-layer contract seams** as interlocking `🧩` pills between layer containers.
- **Why It Exists:** 1–2 plain-English sentences tied to a real architectural boundary.
- **What Breaks Without It:** One concrete, realistic failure mode (silent leak, stale URL, blank screen, race condition, broken offline test) if that piece is deleted or skipped.
- **Code Snippet:** Concise 8–22 line real or projected code snippet showing the actual contract or implementation shape.

### 4. Author 1–3 End-to-End Flow Traces
Define 1–3 concrete user/system journeys (e.g., *Flow 1: Happy-Path Read*, *Flow 2: Async Write / Retry*, *Flow 3: Connection Test*) as ordered node lists with 1-line step narratives proving how a real data packet moves across seams.

### 5. Render & Verify Canvas Output
- **For `html`:** Follow [`references/html-canvas-blueprint.md`](./references/html-canvas-blueprint.md) to output a single self-contained `.html` file with: Kind Filter (`All` / `Design` / `Engineering`), Toggleable Left **Repo Folder Scaffold** column, Clickable `🧩` Seam Pills, **Flow Tracer** with numbered step badges, and a sticky **Right Inspector Panel** (Why, Plugs Into, What Breaks, Code Preview).
  - Use **Host-Themed mode** inside Antigravity artifacts (allowlisted Tailwind + semantic host CSS vars), OR **Standalone Offline mode** (embedded zero-CDN CSS + built-in Light/Dark toggle) for local browsers / VS Code / corporate networks.
- **For `obsidian`:** Follow [`references/obsidian-json-canvas-spec.md`](./references/obsidian-json-canvas-spec.md) to emit valid JSON Canvas 1.0 with layer groups, color-coded `[Design]`/`[Eng]` cards, labeled seam edges, and an optional left folder column.
- **Verify:** Confirm valid syntax (HTML/JS or JSON), zero broken node IDs in `plugsFrom`/`plugsTo`/`FLOWS`, and all file paths match the inspected repo/spec.

*(See [`examples/worked-scenarios.md`](./examples/worked-scenarios.md) for three complete examples across specs, PR diffs, and Obsidian exports.)*
