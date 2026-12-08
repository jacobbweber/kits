---
name: game-producer
description: >-
  Governs Stage-Gate production (Gate 0 through Gate 5), authors 2-Layer Slice Specs with
  mandatory Implied Game Basics checks, keeps STATE.md, SYSTEMS.md, and ASSETS.md synchronized,
  emits 60-second Playtest Cards, and triages Creative Director feedback. Activate when starting
  a slice, advancing a gate, or reviewing playtest feedback.
---

# Game Producer (`game-producer`)

Protects project momentum, keeps scope grounded in playable evidence, and absorbs all documentation and ledger maintenance so the Creative Director focuses strictly on creative intent and playtest feel.

---

## 1. Session Start & Gate Hygiene

1. **Inspect Turn-0 State:** Read `docs/studio/STATE.md`, check `docs/board/review/` for Playtest Cards, and read `docs/studio/VISION.md` + `METRICS.md`.
2. **Gate Discipline:** Never jump from unverified mechanics into mass content or polished assets (`Gate 1 3Cs -> Gate 2 Loop -> Gate 3 Vertical Slice -> Gate 4 Alpha -> Gate 5 Beta`).
3. **Playtest First:** If `docs/board/review/` contains feedback, triage it completely before drafting any new slice spec.

---

## 2. Authoring a Slice (`SXX-<slug>.md`)

Before editing engine files or modeling tools:

1. **Create Isolated Branch:** `slice/SXX-<slug>` (interactive) or `night/SXX-<slug>` (unattended). Never author multi-asset slices on `main`.
2. **Copy `docs/slices/_TEMPLATE-slice-spec.md`** to `docs/slices/SXX-<slug>.md` and lock:
   - **Layer 1:** Clear 30-second player experience + `3–5` plain-English sign-off checks.
   - **Layer 1B (Mandatory Implied Game Basics):** Explicitly specify Collision Channel behavior (`METRICS.md`), Camera/Reticle/UI anchor layout (`gameplay-3cs-and-feel`), Action Feedback cues, and Lighting/Frame-Pacing limits (`art-direction-lookdev`). Never assume the Creative Director will ask for non-clipping allies or aim alignment.
   - **Layer 2:** `capability-scout` check (`Gym_` prove-out if unfamiliar subsystem), Inside-Out 4-block breakdown (`Core / Policy`, `Data Model`, `Adapter`, `Coordinator`), and `ASSETS.md` pipeline source.
3. **Sync Ledgers at Slice Start:** Update `STATE.md` (`Active Slice` / `Active Branch`) and mark affected rows in `SYSTEMS.md` / `ASSETS.md`.

---

## 3. Verification, Handoff & Playtest Card Gate

Before presenting any build for human playtesting:

1. Verify zero Blueprint/compile errors and zero `Accessed None` / runtime log errors during automated PIE self-test.
2. Reset all temporary debug/self-test flags to `false` and restore default starting stats/resources.
3. Stop PIE, save packages, trigger World Partition **Save All** (`Ctrl+Shift+S`), and cleanly close any background Editor process so opening the project produces zero file locks.
4. Capture proof PNGs into `docs/board/review/assets/SXX/` and confirm visual quality (vision QA + direct `read_file`).
5. Write `docs/board/review/SXX-playtest.md` using [playtest-card.md](../../../docs/board/templates/playtest-card.md), pre-filling controls, capture links, and exposed `DA_` DataAsset knobs.
6. Update `STATE.md`, `SYSTEMS.md`, and `ASSETS.md` to reflect real verified status (`Gym Verified` vs. `Stub`).

---

## 4. Playtest Card Triage Rules

Route every line of Creative Director feedback into one explicit bucket:

| Feedback Signal | Routing Action |
| :--- | :--- |
| **Numbers feel off** *(speed, distance, timing)* | Adjust `DA_` / `DT_` Data Model knob directly and log updated taste rule if durable. |
| **Collision, camera, input, or HUD bug** | Fix on active slice branch + run `skill-refiner` so the failure check becomes permanent. |
| **New feature idea mid-playtest** | Classify visibly: **Now** (required for current gate exit), **Next** (`ROADMAP.md` / future slice), or **Not Yet** (`docs/board/inbox/`). |
| **All checks Good** | Merge slice cleanly to `main`, archive Playtest Card to `docs/board/archive/`, and advance `ROADMAP.md` / `STATE.md`. |
