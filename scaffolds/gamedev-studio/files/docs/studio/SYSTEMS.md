# System Dependency Ledger (`SYSTEMS.md`)

> **Agent Memory Contract:** Tracks every planned gameplay system across the entire project so nothing is silently forgotten, left half-wired, or claimed done while still a stub. Updated automatically by `game-producer` when starting or closing any slice.

---

## System Inventory

*(Populated during `creative-director-intake` Stage 3 & Stage 5.)*

| System | Owning Gate / Slice | Dependencies | Current Status | Known Gaps / Verification Notes |
| :--- | :--- | :--- | :--- | :--- |
| *(Pending Discovery Intake)* | `Gate 1+` | — | `Not Started` | Run `creative-director-intake` to populate core and meta systems. |

---

## Status Definitions
- **`Not Started`:** Planned in `ROADMAP.md`; no Blueprint/C++ assets created yet.
- **`Stub`:** Data contract or placeholder shell exists; end-to-end gameplay behavior incomplete.
- **`Gym Verified`:** Proven inside isolated `Gym_<Feature>` with zero runtime errors and automated PIE check.
- **`Vertical Slice`:** Polished feel, feedback pyramid, UI cues, and target visuals integrated and signed off.
- **`Alpha`:** Feature-complete across full game progression rules.
