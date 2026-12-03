# Feature Fit Review Templates

## 1. Claim ledger (step 1)

```markdown
| # | Group | Claim from the draft | Source line |
| :-: | :--- | :--- | :--- |
| C1 | Data | Owners are mirrored into table `<table>` | overview §3 |
| C2 | Roles | "Viewer" is a first-class role | overview §4 |
| C3 | Visibility | Any signed-in user can search all resources | overview §6 |
```

## 2. Findings report (step 5)

```markdown
## Alignment summary
[2-4 sentences: overall fit, the 2-3 serious mismatches, and what is already right.]

## Findings

| # | Claim | Evidence | Class | Severity | Proposed fix |
| :-: | :-: | :--- | :--- | :-: | :--- |
| 1 | C1 | `<path>`: table removed; links stored in `<table2>` | Draft error | Medium | Restate with `<table2>` |
| 2 | C2 | `<enum path>`: no viewer value | Open decision | High | New question; decide in an ADR |
| 3 | C3 | Agent rules: cross-user views only in admin | Open decision | High | New question for the core team |

## Questions the code already answers (Proposed)
| ID | Proposed answer | Evidence |

## New questions
| ID | Question | Decider | Blocks |

## Problems inside the draft
- [Status claim, numbering mismatch, missing demo slice, broken links.]
```

## 3. Question tracker conventions (step 6)

- IDs are permanent. New questions take the next free number.
- Status: `Open`, `Proposed`, `Answered (YYYY-MM-DD)`.
- Group questions by who decides: external platform team, product and governance, core team and engineering.
- **Blocks** column: `Code` (the shape of code or data depends on it), `Demo` (a mockup depends on it),
  `Prod` (only real use depends on it; use a placeholder or fake until then).
- Add a summary table that lists question IDs per **Blocks** value.

## 4. "How this fits the app today" section (step 6)

```markdown
## N. How <feature> fits <app> today

### N.1 Data model mapping
| Feature concept | App today | Notes |

### N.2 Rules the app already enforces
| Rule | Where | Effect on this feature |

### N.3 What does not exist yet
- [Missing capability, one line each.]

### N.4 Demo or legacy code in this area
| Item | Path | Plan (remove, reuse, replace) |

### N.5 Reference implementations
| Concern | Follow this | Notes |
```

## 5. Changes from the first draft (step 6)

```markdown
## Changes from the first draft
| Change | Reason |
| :--- | :--- |
| Status changed to Draft | `Code`-blocking questions are open |
```
