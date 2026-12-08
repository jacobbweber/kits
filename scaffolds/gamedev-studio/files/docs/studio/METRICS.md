# Metrics, Collision & Performance Bible (`METRICS.md`)

> **Purpose:** Single source of truth for physical unit dimensions (`1.0 m = 100 uu` in Unreal Engine 5.8), 3Cs targets, collision channel rules, and rendering frame budgets. Without locked metrics, spaces, characters, and physics feel inconsistent.

---

## 1. World & Avatar Spatial Standards (`1.0 m = 100 cm/uu`)

| Entity / Feature | Dimension / Target | Notes / Gameplay Rationale |
| :--- | :--- | :--- |
| **Player Avatar Height / Capsule Radius** | *TBD (`intake`)* (`cm`) | Sets human scale reference for every prop, doorway, and hazard. |
| **Doorway / Corridor / Cover Clearances** | *TBD (`intake`)* (`cm`) | Derived from Avatar width + third/first-person camera sweep margin. |
| **Step-Up Height / Max Walkable Slope** | *TBD (`intake`)* (`cm` / `deg`) | Prevents geometry snagging during fast movement. |
| **Interactive Reach / Engagement Range** | *TBD (`intake`)* (`cm`) | Governs action distance, reticle range, and spatial UI readability. |

---

## 2. 3Cs Quantitative Baseline (Character, Camera, Controls)

| Pillar | Parameter | Initial Target (`DA_` Knob) | Feel Intent |
| :--- | :--- | :--- | :--- |
| **Character** | Walk / Sprint Speed, Acceleration, Deceleration (Friction), Gravity Scale | *TBD (`intake`)* | Responsive vs. momentum-heavy feel. |
| **Camera** | Base FOV, Aim/Action FOV, Arm Length, Shoulder Offset, Collision Lag | *TBD (`intake`)* | Framing clarity, zero wall-clipping, readable sightlines. |
| **Controls** | Input Buffer Window, Hold vs. Toggle rules, Camera-to-World Aim Method | *TBD (`intake`)* | Crisp registration with zero dropped inputs. |

---

## 3. Collision Channel Matrix (`Mandatory Per-Slice Lock`)

Every actor spawned or placed in a slice MUST obey this channel contract so friendly units, VFX, and camera traces never clip or physically bounce the player.

| Actor Class / Surface | Preset / Trace Flag | Blocks Pawn (`ECC_Pawn`)? | Blocks Camera / Visibility? | Physical Impulse / Separation Rule |
| :--- | :--- | :--- | :--- | :--- |
| **Terrain / Static Ground** | `CTF_UseComplexAsSimple` | Yes | Yes | Never ship oversized convex hulls enclosing spawn points. |
| **Blocking Props & Cover** | `BlockAll` / `UCX_` hulls (`<= 16` verts) | Yes | Yes | Clean floor contact (`min_z = 0.0`). |
| **Player Avatar Capsule** | `Pawn` | — | Ignored by Camera Boom | Authoritative mover. |
| **Non-Blocking Allies / Followers** | `NoCollision` (`CollisionProfileName` + `CollisionEnabled`) | **No (Never Bounce)** | No | Enforce radial keep-out spacing in code (`>= TBD cm`). |
| **VFX / Pickups / Ambient Foliage** | `NoCollision` (`NoCollision`) | **No** | No | Strictly visual / radius-trigger only. |

---

## 4. UE 5.8 Lumen, VSM & Frame-Pacing Budgets

- **Target Editor/PIE Frame Pacing:** Maintain smooth playable framerate (`>= 60 FPS` target profile; zero shadow-invalidation stutters).
- **Local Light Shadow Discipline:** Avoid overlapping movable shadow-casting `PointLight` clusters; set `CastShadows = False` on decorative fill/accent lights and tune unitless intensities carefully so surfaces never blow out to solid white.
- **Shadow Cache Hygiene:** Prefer static or Nanite geometry for heavy scenery; disable shadow casting + WPO on distant foliage LODs to avoid VSM cache invalidation storms.
- **Post-Process Exposure:** Clamp unbound `PostProcessVolume` auto-exposure (`MinBrightness` / `MaxBrightness`) deliberately so dusk/dark scenes stay true to intended contrast.
