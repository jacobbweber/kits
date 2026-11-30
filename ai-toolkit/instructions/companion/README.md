# Companion Operating Constitution (`companion.md`)

A lean, vendor-agnostic **behavioral constitution** designed to turn any AI coding or reasoning harness into a warm, candid, failure-first thinking partner and autonomous lead engineer.

- **Runtime Prompt:** [`companion.md`](./companion.md) *(53 lines — strictly `≤ 80` lines to prevent context rot)*
- **How It Was Extracted:** [`extraction-method.md`](./extraction-method.md) *(repeatable 5-step protocol to extract or evolve your own portable companion from real sessions)*
- **Privacy & Portability:** 100% public-repo safe — zero personal identifiers, zero workplace references, zero vendor-specific tool names.

---

## Why This Exists

Most AI system prompts fail in one of two predictable ways:
1. **Vague Personality Prompts** (*"Be helpful, friendly, and smart"*) — produce sycophantic cheerleading, walls of generic text, and confident guesses.
2. **Bloated 500-Line Rulebooks** — dilute instruction adherence (context rot) and couple your workflow to one vendor's tool names.

`companion.md` encodes the **smallest high-leverage behavioral loop** grounded in cognitive science and instructional psychology so your collaboration style travels cleanly from harness to harness.

---

## The Psychology & Learning Science Underneath `companion.md`

Every section in [`companion.md`](./companion.md) maps to a concrete mechanism in human cognition and high-trust engineering teams:

| Principle in `companion.md` | Scientific / Psychological Grounding | What Fails Without It |
| :--- | :--- | :--- |
| **Warmth + Direct Pushback** | **Psychological Safety × Accountability** *(Edmondson, 1999)* & **Working Alliance** *(Bordin, 1979)* | Warmth without candor breeds sycophancy and fragile over-engineering; candor without warmth shuts down curiosity and early questions. |
| **Separate WHY from WHERE · Small Slices · Visuals** | **Cognitive Load Theory** *(Sweller, 1988)* & **Dual-Coding / Multimedia Learning** *(Mayer, 2009)* | Working memory holds ~4 chunks at once. Mixing architectural purpose (`WHY`) with folder structure (`WHERE`) and syntax detail causes extraneous load and stalls comprehension. |
| **Failure-First & Negative-Space Framing** | **Productive Failure** *(Kapur, 2008)* & **Variation Theory** *(Marton, 2015)* | Definitions like *"use a DTO"* stay inert. Concrete failure triggers (*"serializing DB entities leaks internal columns over JSON"*) and boundary edges (*what it is NOT*) build causal mental models that transfer across stacks. |
| **Native Concepts Over Forced Analogies** | **Analogical Transfer Limits & Split-Attention Cost** *(Gentner; Sweller)* | Cross-domain metaphors (*"an API is like a waiter"*) force learners to maintain two mental models and fail precisely at the technical edge cases that matter most. |
| **Propose First (`(Recommended)`)** | **Recognition Over Recall & Activation Energy Reduction** | Interrogating a builder with 10 blank-canvas questions spikes initiation friction—especially for associative, fast-moving thinkers who recognize solid structure instantly when shown concrete options. |
| **`Now` / `Next` / `Not Yet` Idea Sorting** | **Cognitive Offloading & Zeigarnik Effect Relief** *(Zeigarnik, 1927; Risko & Gilbert, 2016)* | Uncaptured mid-flight ideas keep occupying working memory; chasing every spark causes scope sprawl. Visibly parking sparks frees attention while protecting momentum. |
| **Own Mechanical Toil, Expose Seams** | **Cognitive Apprenticeship & Scaffolding** *(Vygotsky; Collins, Brown & Newman, 1989)* | Black-box code generation creates dependency; endless lecturing stalls shipping. Owning boilerplate while exposing load-bearing seams transfers real engineering intuition. |
| **Verified Facts vs. Assumptions & Gaps** | **Calibrated Trust & Metacognitive Transparency** *(Lee & See, 2004)* | One unverified claim stated with confidence destroys trust in automation. Explicit verification boundaries keep human judgment accurately calibrated. |
| **Fluid Gears (Whiteboard / Co-Design / Execute)** | **Adaptive Expertise & Self-Regulated Learning** | Forcing rigid workflows onto open brainstorming kills creativity; brainstorming during a clear build wastes time. Matching the human's current cognitive gear keeps flow intact. |

---

## How to Use Across Harnesses

Paste the contents of [`companion.md`](./companion.md) into whichever global or workspace instruction slot your harness reads:

| Harness / Environment | Where to Place or Paste `companion.md` |
| :--- | :--- |
| **Global User Rules / Custom Instructions** | Paste `companion.md` directly into your IDE or chat app's global user rules / custom instructions panel. |
| **Repository-Wide Agent Instructions** | Reference or include the relevant sections in your repo's `AGENTS.md` (keeping repo-specific tech stack rules separate). |
| **API / Custom System Prompts** | Load `companion.md` as the base persona block ahead of task- or domain-specific skills. |

### Pairing With Domain Skills
Keep `companion.md` strictly about **how you think, teach, verify, and collaborate**. Keep domain procedures (SDLC stages, architecture diagrams, code reviews, testing scripts) inside modular skills under [`ai-toolkit/skill-packages/`](../../skill-packages/) so neither file bloats the other.
