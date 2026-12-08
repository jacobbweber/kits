# Stage-Gate Production Roadmap (`ROADMAP.md`)

Game development advances through **playable milestone gates**, never blind multi-system backlogs. No gate advances until the Creative Director playtests the active build and signs off via a Playtest Card.

---

## Gate Progression

| Gate | Stage Name | Purpose | Exit Criteria (Go / Hold / Recycle) | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Gate 0** | **Studio Bootstrap** | Establish studio operating contract, discipline skills, living ledgers, and verification audit. | `tools/audit-project.ps1` passes cleanly; committed on `main`. | **Done** |
| **Gate 0.5** | **Creative Discovery** | Run `creative-director-intake` 5-stage interview to lock MDA vision, metrics, loops, and scope fence. | `VISION.md`, `METRICS.md`, `SYSTEMS.md`, `ASSETS.md` populated & Creative Director signed off. | **Next** |
| **Gate 1** | **3Cs Prototype (`Gym_`)** | Prove Avatar movement, Camera framing, and Primary Action feel great in an untextured `Gym_` room. | Zero compile/runtime errors, `DA_` tuning exposed, Creative Director signs off on 30-second feel. | Pending |
| **Gate 2** | **First Playable Loop** | Connect the primary action to one complete `Challenge -> Reward -> Reset` gameplay loop in greybox. | Playable end-to-end without editor intervention; automated PIE self-test passes. | Pending |
| **Gate 3** | **Vertical Slice** | Take **one** small representative encounter/area to target art, lighting, shader, VFX, UI, and audio bar. | Assets routed per `art-direction-lookdev`, target FPS/VSM budget met, lookdev QA approved. | Pending |
| **Gate 4** | **Alpha (Feature Complete)** | Implement remaining core systems using proven `DataAsset` / `DataTable` schemas. | Game playable start-to-finish across all core systems with placeholder art tolerated. | Pending |
| **Gate 5** | **Beta (Content & Polish)** | Replace remaining placeholders, tune pacing/economy, squash bugs, and profile final performance. | Zero blocker bugs, full asset QA pass, ready for release candidate evaluation. | Pending |

---

## Completed Slices
- *None yet — complete Discovery (`Gate 0.5`) before starting Slice `S01`.*
