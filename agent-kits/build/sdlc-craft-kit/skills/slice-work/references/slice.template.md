# Slice [0Y]: [Observable Slice Title]

- **Feature:** `[feature-slug]`
- **Milestone:** `[Optional target, e.g., v0.1 Lab Ready]`
- **Blocked by:** `[None (ready now) | slice-0X]`
- **Status:** `Planned` *(Progression: `Planned` -> `Designed` -> `Built` -> `Verified`)*

## 1. Observable Goal
[1–2 sentences stating the exact 1–3 user/operator behaviors this slice delivers end-to-end.]

## 2. Rules & Constraints
- [Domain rule or boundary constraint this slice must honor.]
- [What stays deferred to later slices.]

## 3. Acceptance Criteria

### Happy Path
- **Given** [valid starting state], **When** [action runs], **Then** [observable success result].

### Failure / Safe-Stop Cases
- **Given** [invalid, duplicate, or missing upstream data], **When** [action runs], **Then** [explicit safe rejection or fail-closed result].

## 4. Linked Open Questions
- [Matching `OQ-0X` items from `open-questions.md` and safe default applied, or `None`.]

---

## Tactical Design (Pending — run `harden-slice`)

*(Populated by `harden-slice` right before coding this slice.)*

---

## Verification Proof (Pending — run `build-and-verify`)

*(Populated by `build-and-verify` with behavior test evidence and fresh-eyes diff check.)*
