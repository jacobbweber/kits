# Implementation Walkthrough: [Increment, Feature, or Fix Name]

- **Scope:** `[Increment F0X/inc-0Y | Feature | Bug Fix | Refactoring]`
- **Related Design / Docs:** `[docs/engineering-design.md or docs/features/F0X/inc-0Y.md]`

---

## 1. At-a-Glance Code Map (What Changed & Where)

```text
<repo-or-module-root>/
├── <existing-dir>/
│   ├── <untouched-neighbor-file>          # (existing context)
│   ├── <new-file-1>                       # [NEW] <2-5 word role>
│   └── <modified-existing-file-1>         # [MODIFIED] <what was wired/added here>
├── <existing-dir-2>/
│   ├── <new-file-2>                       # [NEW] <2-5 word role>
│   └── <modified-existing-file-2>         # [MODIFIED] <what was wired/added here>
└── tests/
    └── <new-or-updated-test-file>         # [NEW / MODIFIED] <what scenarios this proves>
```

### Created vs. Modified Files

| Change | File Path | Layer / Role | What Was Added or Changed |
| :---: | :--- | :--- | :--- |
| **`[NEW]`** | `[path/to/new-file]` | `[Core / Adapter / Entry]` | [1-sentence summary of the new module's job.] |
| **`[MODIFIED]`** | `[path/to/existing-file]` | `[DI / Router / Host Wiring]` | [Exact registration, route, or call added to existing code.] |

---

## 2. System View (Zoom Out: End-to-End Flow)

[3–5 plain-English sentences explaining what capability works now and how a real trigger or request moves across the files above from start to finish.]

```mermaid
flowchart LR
    Entry["[Entry / Caller]"] --> Coord["[Coordination / Handler]"]
    Coord --> Core["[Pure Domain Rule]"]
    Coord --> Adapter["[External Adapter / Store]"]
```

---

## 3. Guided Breakdown (Zoom In: Why Each Piece Lives Here)

1. **`[File / Module 1]` (`[NEW]` or `[MODIFIED]` — `[Layer]`):**
   - **What it owns:** [Plain-English responsibility.]
   - **Why it lives here (and how it connects):** [Why this belongs in this layer rather than another, or which existing seam in `[existing-file]` calls it.]
   - **Failure mode prevented:** [Exact bug, race, or leak prevented by this design.]

2. **`[File / Module 2]` (`[NEW]` or `[MODIFIED]` — `[Layer]`):**
   - **What it owns:** [Plain-English responsibility.]
   - **Why it lives here (and how it connects):** [How it plugs into existing host code cleanly.]
   - **Failure mode prevented:** [Exact bug, race, or leak prevented.]

---

## 4. Verification & Reusable Takeaways

- **Verified Checks:** `[Build / lint / unit & integration tests executed and passing]`
- **Key Engineering Takeaways:**
  - [1–2 concise mental models or codebase patterns worth remembering for the next slice.]
