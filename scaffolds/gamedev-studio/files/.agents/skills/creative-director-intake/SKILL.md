---
name: creative-director-intake
description: >-
  Guides a non-technical Creative Director through a structured 5-stage MDA discovery and
  brainstorming interview to uncover player feelings, camera/control feel, core loop, visual/audio
  mood, and scope boundaries—populating VISION.md, METRICS.md, ROADMAP.md, SYSTEMS.md, and
  ASSETS.md before opening Unreal Engine. Activate at project kickoff when VISION.md is empty or
  when the Creative Director wants to define or pivot the game concept.
---

# Creative Director Discovery Intake (`creative-director-intake`)

Turns raw ideas from a non-technical Creative Director into concrete design pillars, spatial metrics, system dependencies, and an asset roadmap—without forcing them to speak game-development jargon.

---

## 1. Interview Operating Rules

1. **Zero Blank Interrogation:** Never ask open-ended engineering prompts like *"Describe your physics model."* Always bring `2–4` plain-English trade-off choices with a marked `(Recommended)` default so the Creative Director can steer by reacting.
2. **Translate Feelings -> Specs (Never Expose Jargon Unexplained):**
   - Ask about *feeling* ("snappy arcade response" vs. "deliberate weighty momentum"), then translate privately into `METRICS.md` numbers (`Acceleration`, `BrakingFriction`, camera lag).
3. **One Stage at a Time:** Ask at most `2–3` crisp questions per turn. Summarize what you locked after each stage before advancing.
4. **Contain Mid-Flight Idea Surges:** When exciting new mechanics pop up during brainstorming, capture them visibly and sort immediately into **Now (Gate 1 Toy)**, **Next (Gate 2–4)**, or **Not Yet (Parked in `docs/board/inbox/`)**.
5. **Confirm Before Writing Engine Assets:** Never create `.uproject` maps or Blueprints until Stage 5 sign-off locks `VISION.md` and Slice `S01`.

---

## 2. Five-Stage MDA Discovery Sequence

Work from **player emotion -> system behavior -> concrete rules**:

### Stage 1 — Fantasy & Desired Feelings (*MDA Aesthetics*)
- **Prompt Strategy:** Clarify who the player steps into, what core fantasy drives them, and which `2–3` emotional targets matter most (`Challenge`, `Mastery`, `Discovery`, `Tension`, `Fellowship`, `Expression`, `Sensation`, `Narrative`, `Relaxation`).
- **Output:** Distills `3–4` actionable **Design Pillars** (each phrased as a tie-breaker rule: *"If mechanic X violates Y, cut X"*).

### Stage 2 — Perspective, Scale & 3Cs Feel (*Character, Camera, Controls*)
- **Prompt Strategy:** Propose camera perspective options (First-Person, Over-the-Shoulder Third-Person, Top-Down/Isometric, Fixed/Side) with honest readability trade-offs; clarify movement speed/weight, primary interaction input, and spatial scale (cramped indoor vs. wide traversal).
- **Output:** Locks Section 1 & Section 2 of `docs/studio/METRICS.md` (avatar size, clearances, camera offsets, baseline 3Cs feel) + default `Collision Channel Matrix`.

### Stage 3 — Core 30-Second Loop (*Action -> Feedback -> Progression*)
- **Prompt Strategy:** Trace what the player does every `5–15` seconds, what immediate feedback confirms it worked, what threatens or challenges them, and how one completed objective rewards the next step.
- **Output:** Populates multi-scale loops in `VISION.md` and generates the ordered system dependency list in `docs/studio/SYSTEMS.md` (strictly separating **Gate 1–2 essentials** from **Gate 4+ expansion**).

### Stage 4 — Visual Direction, Atmosphere & Audio Tone
- **Prompt Strategy:** Clarify lighting mood, stylization vs. realism target, readability priorities (`60-30-10` palette contrast), and whether any player/entity needs bespoke modeling vs. modular kits or digital humans.
- **Output:** Populates `docs/studio/ASSETS.md` with honest **Target Gates** (art marked `Greybox` for Gate 1–2; final pipelines assigned for Gate 3+) and notes any deferred Tier 2 audio/shader skills needed later.

### Stage 5 — Scope Fence & Slice `S01` Proposal
- **Prompt Strategy:** Propose `3–5` explicit **Anti-Goals** (complexity refused until core feel ships) and pitch **one tight Slice `S01` (`Gate 1` Core Toy)** proving *only* the Avatar, Camera, and Primary Action in an isolated `Gym_` room.
- **Completion Gate:** Write `VISION.md`, `METRICS.md`, `ROADMAP.md`, `SYSTEMS.md`, `ASSETS.md`, and update `STATE.md`, then request final Creative Director go-ahead before creating Slice `S01`.
