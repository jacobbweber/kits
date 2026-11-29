# Worked Scenarios: `lesson-distiller` in Action

Four concrete end-to-end examples showing how `lesson-distiller` mines sessions, applies the **6-Tier Routing Ladder**, enforces the **Sanitization Gate**, and prunes bloated instructions.

---

## Scenario 1: External API Quirk → Tier 1 Test + Tier 2 Solution Note *(Not `AGENTS.md`!)*

**Session Context:** A developer spent 40 minutes debugging why a user lookup crashed with a JSON deserialization exception. The external identity API returns `204 No Content` (empty body) instead of `404 Not Found` when a user has never signed in. During the same chat, the developer also fixed a minor spelling typo in a variable name.

**User invokes:** `/lesson-distiller`

### Step 3 — Critique-First Candidate Table
| # | What Broke / Trigger | Distilled Rule or Workflow | Smallest Right Home | Scope |
| :---: | :--- | :--- | :--- | :--- |
| 1 | JSON parser crashed on empty `204` body during entity lookup | Treat `204 No Content` from `POST /identity/lookup` as absent (`null`), not a JSON body or error. | **Tier 1** (`IdentityClientTests`) + **Tier 2** (`docs/solutions/identity-lookup-204.md`) | `Repo-Local` |

- **Filtered Out (Tier 0 Noise):** One-off typo fix in local variable name (no recurring failure class).
- **Why NOT Tier 4 (`AGENTS.md`):** This quirk applies only when editing the identity HTTP client—loading it on every UI or CSS prompt wastes context tokens.

**User replies:** *"Apply #1."*

### Result
1. Adds a deterministic unit test feeding HTTP `204 No Content` into the client (`Tier 1`).
2. Writes a 25-line atomic note in `docs/solutions/identity-lookup-204.md` (`Tier 2`).
3. Leaves `AGENTS.md` completely unbloated (`+0 lines`).

---

## Scenario 2: Recurring AI Workflow Mistake → Tier 3 Surgical Skill Patch

**Session Context:** Twice this week, while drafting feature specs using an existing `feature-backlog` skill, the AI invented guessed answers for unresolved stakeholder questions and baked them into the spec as hard rules.

**User invokes:** `/lesson-distiller`

### Step 3 — Critique-First Candidate Table
| # | What Broke / Trigger | Distilled Rule or Workflow | Smallest Right Home | Scope |
| :---: | :--- | :--- | :--- | :--- |
| 1 | AI turned unconfirmed stakeholder unknowns into fake requirements inside feature specs | Never invent default answers for unresolved business/platform policy questions; record them in `open-questions.md` with owner and what they unblock. | **Tier 3** (Patch `skills/feature-backlog/SKILL.md`, +2 lines) | `Portable` |

- **Why NOT Tier 5 (New Skill):** An existing backlog skill already owns this phase. Creating a separate *"no-guessing"* skill would cause trigger collisions.

**User replies:** *"Apply #1 to the local skill and also give me a portable export."*

### Result
Applies a 2-line surgical rule inside `skills/feature-backlog/SKILL.md` (`≤ 150` lines verified) and outputs a sanitized **Portable Export Block** ready to paste into the user's personal toolkit.

---

## Scenario 3: Work Breakthrough → Personal Toolkit (`Portable` Sanitized Export)

**Session Context:** Inside an employer repo (`acme-portal`), the developer solved a tricky failure where a Linux container running against `ldaps://dc01.corp.acme.internal:636` failed Kerberos binding until `SASL_SECPROPS maxssf=0` and an explicit `krb5.conf` KDC block were generated at startup.

**User invokes:** `/lesson-distiller portable`

### Step 3 — Critique-First Candidate Table
| # | What Broke / Trigger | Distilled Rule or Workflow | Smallest Right Home | Scope |
| :---: | :--- | :--- | :--- | :--- |
| 1 | Linux container LDAPS + Kerberos bind failed with SASL encryption layer rejection | On Linux containers binding over LDAPS:636 with Kerberos, set `SASL_SECPROPS maxssf=0` in `/etc/ldap/ldap.conf` and generate explicit KDC entries in `krb5.conf`. | **Tier 2** (Sanitized Portable Reference Note — zero `acme` identifiers) | `Portable` |

**User replies:** *"Export #1."*

### Step 4 — Sanitization Verification & Output
- Scrubbed `acme-portal`, `dc01.corp.acme.internal`, and internal service account username → replaced with `<service-container>`, `ldaps://dc.example.test:636`, and `svc-sync@EXAMPLE.TEST`.
- Outputs a clean **Portable Lesson Export (Sanitized)** block safe to store in personal notes or kits without touching or leaking employer files.

---

## Scenario 4: Quarterly Maintenance (`Prune & Consolidate` Mode)

**Session Context:** After three months of fast feature delivery, a project's `AGENTS.md` grew to **238 lines** and agents started ignoring critical database transaction rules buried near the bottom.

**User invokes:** `/lesson-distiller prune`

### Step 3 — Critique-First Audit Table
| # | Bloat / Hygiene Issue Found | Recommended Pruning Action | Impact |
| :---: | :--- | :--- | :--- |
| 1 | Lines 45–88: 43 lines of code-formatting prose (`use trailing commas`, `2-space indent`) | **Tier 1 Offload:** Already enforced by `.editorconfig` + CI formatter; delete prose block. | `-43 lines` |
| 2 | Lines 110–162: 52 lines of vendor webhook quirks | **Tier 2 Extract:** Move to `docs/solutions/webhook-quirks.md`; keep 1-line index link in `AGENTS.md`. | `-51 lines` |
| 3 | Lines 175–194: 20 lines of legacy queue rules from a retired broker | **Tier 0 Delete:** Contradicts current architecture; remove obsolete rules. | `-20 lines` |
| 4 | Lines 200–238: 38-line database migration checklist repeated in two places | **Tier 5 Graduate:** Promote into `skills/db-migration/SKILL.md`; leave 1-line pointer. | `-37 lines` |

**User replies:** *"Approve #1, #2, and #3; hold #4 for next sprint."*

### Result
`AGENTS.md` shrinks cleanly from **238 lines → 124 lines** (under the `150`-line attention budget), contradictions disappear, and zero knowledge is lost.
