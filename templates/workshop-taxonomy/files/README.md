# Workshop Workspace Taxonomy (`workshop/`)

Single-root workspace directory structure keeping home directories (`~/`) and drive roots (`D:\`) permanently free of project sprawl. Every repository, prototype, temporary clone, running service, archived experiment, and staged deletion belongs to exactly one top-level folder based on **ownership and lifecycle**.

---

## Directory Tree

```text
workshop/
├── README.md          # Quick sorting rules & lifecycle guardrails (this file)
├── development/       # Active projects you own and build (Git repo or non-Git)
├── sandbox/           # Quick personal prototypes, ideas, and spikes (no pressure to finish)
├── scratch/           # Disposable temp space: 3rd-party public clones, unzips, throwaway checks
├── services/          # Running local daemons & deployments (decoupled from source repos)
│   ├── prod/          #   Live daily services and production runtimes
│   └── qa/            #   Staging deployments on test ports before promoting to prod/
├── archive/           # Cold storage: retired projects and paused work worth keeping
└── trash/             # Low-commitment purgatory: dump duplicates/test artifacts fast; empty anytime
```

---

## The 5-Second Sorting Test

When creating, cloning, or moving any folder, run down this checklist from top to bottom and stop at the first **"Yes"**:

| # | Question | Folder | Lifecycle & Wipe Rule |
| :---: | :--- | :--- | :--- |
| **1** | **Is a live background daemon, container mount, or service running directly out of it?** | `services/prod/` *(or `services/qa/` while testing)* | Never move or delete without stopping/repointing its service unit or container mount first. |
| **2** | **Did someone else write it** *(public reference clone, temp download, extracted `.zip`)* **just to inspect or borrow ideas?** | `scratch/` | **100% disposable.** Safe to wipe blind anytime without losing a line of your own work. |
| **3** | **Am I actively building or maintaining it as a real project, tool, or reusable kit?** | `development/` | Version-controlled (or intentionally local); keep working trees clean. |
| **4** | **Am I tinkering with my own quick prototype, toy script, or unbounded idea?** | `sandbox/` | Zero pressure to polish. Graduate winners to `development/`; sweep untouched `>60d` items to `archive/` or `trash/`. |
| **5** | **Is it my own retired/paused work that I might want to look back on someday?** | `archive/` | Group by host or year (e.g., `archive/2026/`). Strip rebuildable `.venv` / `node_modules` to save disk space. |
| **6** | **Is it a duplicate copy, test snapshot, or clutter I don't want to agonize over right now?** | `trash/` | Zero-guilt holding pen. Permanently delete subfolders whenever you want disk space back. |

---

## Anti-Sprawl Guardrails

1. **Nothing Outside `workshop/`:** Never clone, unzip, or `mkdir` directly in `~/` or `D:\`. If you aren't sure what something will become yet, start in `sandbox/` (your code) or `scratch/` (someone else's code).
2. **Sort by Ownership & Intent, Not `git clone`:** Do not create a generic `repos/` folder. Your own active repos live in `development/`; 3rd-party public clones live in `scratch/`.
3. **Decouple Live Services from Dev Checkouts (`services/` vs `development/`):** Deploy running background services into `services/prod/` (or system data dirs) so editing or switching branches inside `development/` never crashes a live service.
4. **Prevent Cross-OS Case Collisions in `archive/`:** Never store two folders side-by-side whose names differ only by capitalization (e.g., `Agent-OS` vs `agent-os`); suffix them (`Agent-OS-v1`, `agent-os-v2`) so archives copy safely across Linux (`ext4`) and Windows (`NTFS`).
