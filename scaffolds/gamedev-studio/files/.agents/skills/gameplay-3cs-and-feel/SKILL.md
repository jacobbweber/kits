---
name: gameplay-3cs-and-feel
description: >-
  Operating manual for designing and tuning the 3Cs (Character, Camera, Controls), Collision
  Channel isolation, Action Timelines (Anticipation-Impact-Recovery), and multi-sensory
  Feedback Pyramids using DataAsset tuning knobs. Activate whenever implementing or tuning
  player locomotion, camera behavior, targeting, combat/interaction feel, or entity spacing.
---

# Gameplay 3Cs & Game Feel (`gameplay-3cs-and-feel`)

Governs how input translates into responsive motion, spatial readability, and tactile impact. If the 3Cs or feedback loops feel muddy, no amount of downstream visuals fixes the game.

---

## 1. The 3Cs Operating Checklist

Every playable avatar slice MUST specify and tune all three dimensions via `DA_` DataAssets before leaving `Gym_`:

### Character (Physical Presence)
- Lock avatar height, capsule radius, and step-up height in `METRICS.md` before building level geometry.
- Tune **Acceleration**, **Braking Deceleration (Friction)**, **Air Control**, and **Gravity Scale** deliberately—never ship raw engine template defaults untouched.
- Separate **Movement Orientation** (`bOrientRotationToMovement`) from **Aim/Action Orientation** (`bUseControllerRotationYaw`) cleanly based on whether the player is exploring vs. aiming/interacting.

### Camera (Player Eyes & Spatial Bridge)
- Never leave aiming/action traces aligned only to pawn actor feet—align targeted abilities and projectiles to the **real active camera ray** (`PlayerCameraManager` location + forward rotation) paired with a dead-center or clearly mapped reticle.
- Configure smooth spring-arm distance/shoulder-offset transitions (`EventTick(DeltaSeconds)` lerp) and clean camera collision channels so nearby allies, pickups, or VFX never trigger camera zoom snapping.
- Bound FOV shifts, pitch limits, and trauma shake decay smoothly so fast turns remain legible.

### Controls (Player Hands & Input Hygiene)
- Specify **Hold vs. Toggle** explicitly for every continuous state (sprint, aim, block, crouch, channel).
- Support forgiving timing windows where precision actions apply (e.g., input buffering `0.1–0.15s`, ledge forgiveness).
- Never swallow parent Enhanced Input Mapping Context initialization when subclassing `Character` or `PlayerController`.

---

## 2. Implied Physics & Collision Channel Rules

1. **Zero Accidental Player Bouncing:** Friendly companions, floating orbs, pickups, and VFX MUST use `NoCollision` (setting **both** `CollisionProfileName: "NoCollision"` and `CollisionEnabled: "NoCollision"` on primitive components + `SetActorEnableCollision(false)` on spawn).
2. **Keep-Out Spacing Over Physics Shoving:** Maintain spatial separation for followers using deterministic horizontal (`XY`) target offsets + minimum radius clamping (`METRICS.md`) rather than physics collisions against the player capsule.
3. **Reliable Aim Hitboxes:** When non-blocking actors must still receive targeted hits or interaction traces, either expose explicit query-only trace channels OR run clean geometric camera-ray projection tests against target chest height.

---

## 3. Action Timeline & Feedback Pyramid

Structure every active player or enemy ability around a clear **3-Phase Timeline**:

1. **Anticipation (Wind-up / Telegraph):** Readable pose, glow, wind-up animation, or audio cue so attacks and commitments feel telegraphed and weighty rather than snapping out of thin air.
2. **Impact (Active Frame):** Converge visual + audio + camera cues simultaneously on hit/activation (`hit flash`, directional particle burst, hitstop freeze/dilation when appropriate, scaled trauma camera shake, subtle FOV punch, crisp confirm reticle flash, layered impact audio).
3. **Recovery (Follow-through & Cancel Windows):** Define recovery commitment vs. explicit dodge/action cancel windows; never leave actors stuck in dead input states.

---

## 4. Greybox `Gym_` Verification Gate

- Expose speed, camera boom length/offsets, cooldowns, and feedback intensities on a `DA_` DataAsset (`Instance Editable` for live tuning).
- Prove locomotion, camera/reticle alignment, and collision spacing (`Partner/Entity` min separation) inside `Gym_<Feature>` via automated PIE logs before advancing to content or art.
