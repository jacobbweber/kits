# SDLC Craft Kit (`sdlc-craft-kit`)

A lightweight set of **8 Open Agent Skills** (**6 core craft skills + 2 deliberate user-only companion skills**) designed to pair a process **you understand and drive** with your own personal custom instructions, while keeping the skills and templates focused strictly on the engineering work that adds value.

### Three Responsibilities, Zero Overlap

| Layer | Who Owns It | What Lives Here |
| :--- | :--- | :--- |
| **1. Lifecycle Flow** | **You (Human Builder)** | Understanding the simple flow below and choosing what to do next—no stage numbers, no router skill, and no mandatory multi-stop ceremony trapping small work. |
| **2. Collaboration Style** | **Your Personal Instructions** | How AI communicates, explains concepts, paces pauses, and interacts with you—kept in your own global rules so it stays personal and portable. |
| **3. Engineering Craft & Templates** | **These Skills (`skills/`)** | The heavy lifting that adds value in each phase: framing scope without tech guesses, slicing small, auditing codebase fit, hardening contracts, verifying real behavior, and writing Day-2 runbooks (with templates co-located in `references/` and non-blocking unknowns parked in `open-questions.md`). |

---

## Upstream Product Steps & Overall Flow

Notice how **Product & Slicing** stay free of technical guessing, **Architecture** enters gently (for minimal macro constraints or Brownfield codebase fit) and **grows ADRs incrementally over time**, and **Tactical Design** happens one tiny slice at a time right before coding.

```mermaid
flowchart TD
    Hunch["Raw Hunch or Problem"] -.->|"Optional Manual Braindump"| WB["whiteboard-product (User-Only: whiteboard.md)"]
    WB -.->|"Optionally Attach Later"| FP
    Hunch --> Lane{"How Big Is the Work?"}

    Lane -->|"Tiny Fix or Bug"| BV_Bug["build-and-verify (Repro-First Fix)"]
    Lane -->|"New App or Feature"| FP["1. frame-product (Pain, Scope, Journey - Zero Tech)"]
    Lane -->|"Existing Codebase Feature"| AA_BF["assess-architecture (3-Bucket Codebase Fit)"]

    FP -->|"product.md + open-questions.md"| SW["2. slice-work (Tiny 1-Session Vertical Slices)"]
    AA_BF -->|"Hard Invariants + Conventions + ADRs"| SW
    FP -.->|"Need Macro Stack or Hosting Constraints?"| AA_GF["assess-architecture (Minimal Macro + ADRs)"]
    AA_GF -.-> SW

    SW -->|"Pick ONE Slice"| HS["3. harden-slice (4-Box Design: Data Model, Core / Policy, Adapter, Coordinator)"]
    HS -->|"Locked Contracts + Crash Rules"| BV["4. build-and-verify (Build, Prove Behavior, Fresh-Eyes Diff Check)"]
    BV -.->|"Optional Manual Mentoring"| CM["code-mentor (User-Only: What, Why, Where Lessons)"]
    BV -->|"Next Slice?"| SW
    BV -->|"Ready to Run in Real Life"| OP["build-and-verify (2:00 AM Operations Runbook)"]
    BV -.->|"New Fork Discovered During Coding"| AA_ADR["assess-architecture (Record Incremental ADR)"]

    Coach["altitude-coach (Read-Only Anytime: Sort Altitude, Idea Surges, Next Move)"] -.-> FP
    Coach -.-> SW
    Coach -.-> HS
```

*(Optional visual companions: if you also install standalone [`design-canvas`](../../learn/design-canvas/README.md) or [`uml-components`](../../learn/uml-components/README.md) from `agent-kits/learn/`, invoke them manually right after `harden-slice` or `build-and-verify` whenever you want a visual seam diagram.)*

---

## Three Work Lanes (Never Over-Process Small Work)

| Work Lane | When to Use It | Minimum Skills Needed |
| :--- | :--- | :--- |
| **Lane 1: Tiny Fix or Bug** | A clear defect, small config tweak, or 1-file change in an existing repo. | `build-and-verify` *(Debug mode: reproduce first -> fix -> prove green)* |
| **Lane 2: Small Tool or Single Feature** | A focused CLI, script, or single capability you can finish in 1–2 sessions. | `frame-product` *(1 page, optional)* -> `slice-work` -> `harden-slice` -> `build-and-verify` |
| **Lane 3: Multi-Feature App or Major Brownfield Feature** | Multiple interconnected capabilities, external APIs, or adding features into an existing app. | `frame-product` *(greenfield)* / `assess-architecture` -> `slice-work` -> per-slice loop (`harden-slice` -> `build-and-verify`) -> `build-and-verify` *(Operate mode)* |

---

## Three Planning Terms (Zero Agile Jargon)

Corporate Agile often uses six words for three real concepts. This kit keeps only the three that help solo or AI-assisted building:

| Term Used Here | Replaces | Concrete Definition & Sizing Rule |
| :--- | :--- | :--- |
| **Feature** | *Epic* | One recognizable capability area (for example, `Vault AppRole Auth`). Drop `Epic`. |
| **Slice** *(or Increment)* | *Vertical Slice*, *Testable Piece*, *Sprint* | **Your single unit of work.** One thin end-to-end strip delivering **1–3 observable behaviors** that can be designed, coded, and tested in **one focused session**. Drop `Sprint`. |
| **Milestone** | — | Optional release label grouping slices toward a target (for example, `v0.1 Lab Ready`). |

---

## Altitude Boundaries: What Belongs Where

Whenever you or the AI feel tempted to decide everything at once, check this table (or run `altitude-coach`):

| Altitude | Owns | Explicitly Refuses to Own | What Breaks If Blurred |
| :--- | :--- | :--- | :--- |
| **Product** (`frame-product`) | Failing moment, actors (including Security/Audit blockers), In/Out of Scope, observable user steps. | Programming languages, databases, classes, API endpoints, retry loops. | Premature tool guesses lock you into bad assumptions before the real problem is clear. |
| **Macro Architecture** (`assess-architecture`) | Expensive-to-reverse system constraints (runtime, state/secret location, auth boundary, structural style), Brownfield 3-bucket fit, incremental ADRs. | Per-slice DTO fields, helper function names, every future module invented upfront. | Designing every module before seeing small slices creates speculative abstractions that get discarded later. |
| **Slice** (`slice-work`) | 1–3 observable behaviors, safe-first order, paired happy + failure `Given / When / Then` checks. | Database table definitions, internal class signatures, error integers. | Giant slices force 20 design decisions at once; horizontal layers (*"build DB first"*) cannot be tested end-to-end. |
| **Tactical Design** (`harden-slice`) | One tiny slice mapped into **4 literal roles**: **Data Model**, **Core / Policy**, **Adapter**, **Coordinator** + crash/retry idempotency + redaction. | Writing full production code or changing product scope silently. | Skipping pre-code hardening forces the AI to invent edge rules, retry safety, and error codes mid-edit. |
| **Build & Verify** (`build-and-verify`) | Clean typed code, fresh behavior tests, fresh-eyes diff vs. design audit, repro-first debugging, 2:00 AM runbooks. | Skipping test runs, weakening assertions, or silently changing contracts without updating the slice doc. | Same-session blind spots and remembered test results let broken code pass as complete. |
| **Open Question** (`open-questions.md`) | Unresolved workplace rules, external approvals, or uncertain API behaviors paired with a safe working assumption. | Blocking early slices when a safe default or read-only boundary keeps progress moving. | Turning every unknown into a hard stop traps you in endless meetings before writing a working slice. |

---

## Skill & Co-Located Template Index

Templates live directly inside the `references/` folder of the craft skill that uses them so output structure and engineering guardrails never drift apart. Browse any template directly below:

### Core Craft Skills (6)

| Skill | Job It Owns | Pull It Out When... | Co-Located Templates |
| :--- | :--- | :--- | :--- |
| [`frame-product`](skills/frame-product/SKILL.md) | Upstream pain discovery, scope walls, tech-free journey | Starting a new idea or clarifying fuzzy requirements | [`product.template.md`](skills/frame-product/references/product.template.md), [`open-questions.template.md`](skills/frame-product/references/open-questions.template.md) |
| [`slice-work`](skills/slice-work/SKILL.md) | Vertical slicing into tiny 1-session testable slices | Turning `product.md` or a feature request into ordered slices | [`slice.template.md`](skills/slice-work/references/slice.template.md) |
| [`assess-architecture`](skills/assess-architecture/SKILL.md) | Greenfield macro constraints, Brownfield 3-bucket fit, incremental ADRs, API quirks | Evaluating an existing repo, locking macro boundaries, or hitting an architectural fork | [`architecture.template.md`](skills/assess-architecture/references/architecture.template.md), [`adr.template.md`](skills/assess-architecture/references/adr.template.md), [`tech-ref.template.md`](skills/assess-architecture/references/tech-ref.template.md) |
| [`harden-slice`](skills/harden-slice/SKILL.md) | Pre-code 4-box contracts, crash/retry matrix, fail-closed rules, telemetry | Locking exact contracts for **one** tiny slice before coding | [`design.template.md`](skills/harden-slice/references/design.template.md) |
| [`build-and-verify`](skills/build-and-verify/SKILL.md) | Implementing slice, proving behavior, fresh-eyes diff audit, repro-first debug, Day-2 runbook | Writing code, verifying tests, fixing a bug, or preparing a 2:00 AM runbook | [`testing-strategy.template.md`](skills/build-and-verify/references/testing-strategy.template.md), [`operations-runbook.template.md`](skills/build-and-verify/references/operations-runbook.template.md) |
| [`altitude-coach`](skills/altitude-coach/SKILL.md) | Read-only altitude sorter, 3-bucket idea surge triage, repo status re-entry | Feeling overwhelmed, unsure where a detail belongs, or deciding the logical next move | *(Read-only — zero file templates)* |

### Deliberate User-Only Companion Skills (2 — `disable-model-invocation: true`)

These two skills stay completely decoupled from the core craft skills (zero cross-references and zero always-loaded model discovery tax). Invoke them explicitly when you want them:

| Skill | Job It Owns | Pull It Out When... | Co-Located Templates |
| :--- | :--- | :--- | :--- |
| [`whiteboard-product`](skills/whiteboard-product/SKILL.md) | Unstructured pre-product brainstorming into a disposable `whiteboard.md` | Dumping messy technical and non-technical thoughts before you are ready to frame `product.md` | [`whiteboard.template.md`](skills/whiteboard-product/references/whiteboard.template.md) |
| [`code-mentor`](skills/code-mentor/SKILL.md) | Senior-to-junior walkthrough of implemented code (what, why, and where it lives) | Learning from a completed slice or diff via failure-first reasoning (chat or `docs/lessons/`) | [`lessons.template.md`](skills/code-mentor/references/lessons.template.md) |

---

## Installation (Open Agent Skills Standard)

1. **Copy the skills:** Copy the 8 folders under `skills/` into your workspace or user open skills directory (for example, `.agents/skills/` or `~/.agents/skills/`, or whichever standard Agent Skills folder your chosen AI tool reads).
2. **Keep personal preferences separate:** Keep your communication, explanation, and coaching style inside your own global instructions file rather than modifying the skills.
3. **Verify kit integrity anytime:** Run the zero-dependency Python self-check from the kit root:

```bash
python tests/validate_kit.py -v
```
