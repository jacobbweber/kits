# Routing, Hygiene & Sanitization Rubric (`lesson-distiller`)

Read this reference during **Step 2 (Filter & Route)**, **Step 4 (Sanitize & Persist)**, or **Prune & Consolidate Mode**.

---

## 1. The 6-Tier Routing Decision Tests

Always start at **Tier 0** and stop at the **lowest tier** that reliably prevents the class of failure from returning:

### Tier 0 — Drop *(Do Not Persist)*
Discard the candidate if **any** of these are true:
- It was a one-off typo, copy-paste slip, or transient external outage.
- It describes *what happened* on a specific day (episodic log) with no reusable future rule.
- Modern base models already follow this rule reliably without being told.

### Tier 1 — Deterministic Guardrail *(Test / Linter / Compiler / Script)*
**The Linter Litmus Test:** Ask *"Can a unit test, linter rule, compiler warning, schema constraint, or validation script catch this automatically?"*
- If **YES** → Write the test, linter config, or script instead of adding English prose to `AGENTS.md`.
- *"The Second Time Is a Bug in the Harness"*: If an agent makes the same mechanical mistake twice, harden the automated check—never rely on prose reminders alone.

### Tier 2 — Atomic Reference or Solution Note (`docs/solutions/<slug>.md` or `docs/references/`)
Use when the lesson is a **domain-specific fact, API quirk, or solved root cause** that is *not* needed on every prompt:
- Examples: an external API returning `204 No Content` instead of `404` on missing lookup; a library auto-parsing raw request bodies and breaking webhook HMAC verification; a Kerberos/TLS flag required on Linux containers.
- Keeps global prompt token cost at **0** until an agent actually works in that domain.

### Tier 3 — Surgical Patch to an Existing Skill (`skills/<name>/SKILL.md`)
Use when a skill already covers the workflow, but missed a step, edge case, craft heuristic, or verification check:
- Prefer a **1–3 line surgical edit** over creating a new overlapping skill (overlapping skills cause trigger collisions).
- If patching pushes `SKILL.md` past `150` lines, move bulky tables or examples into that skill's `references/` folder.

### Tier 4 — Thin Guardrail in `AGENTS.md` / `instructions.md`
Use **only** for universal repository invariants that apply across nearly *every* task and cannot be enforced purely by a linter:
- Examples: layer dependency direction, forbidden hardcoded secrets, required identity helper, non-negotiable naming or auth policy.
- **Line Budget:** Target `50–120` lines; hard ceiling **`150` lines**. If a rule needs > 3 lines of explanation, store the detail in `docs/` and keep a 1-line index link in `AGENTS.md`.

### Tier 5 — New Atomic Skill Package (`skills/<slug>/`)
Create a brand-new skill **only** when the lesson is a **repeatable multi-step workflow** (3+ ordered steps with branching decisions, gates, or templates) that you will reuse across features or repositories:
- Must pass the **Trigger Clarity Test:** Can you describe *exactly when* an agent should activate it in 1–2 sentences without colliding with existing skills?
- Package cleanly as a self-contained skill: `SKILL.md` (`≤ 150` lines), `README.md` (with optional copy-paste helper prompts for humans—never `.prompt.md` integration shims), `references/`, `examples/`, and `scripts/` (for deterministic checks).

---

## 2. Line & Attention Budgets

| Artifact | Target Size | Hard Ceiling | Action When Exceeded |
| :--- | :---: | :---: | :--- |
| `companion.md` / Global Persona Rules | `40–70` lines | **`80` lines** | Enforce Two-File Split: keep imperative rules in `companion.md`, move rationale/citations/setup to sibling `README.md`. |
| `AGENTS.md` / `instructions.md` | `40–100` lines | **`150` lines** | Run `Prune` mode; move deep details to `docs/` and keep 1-line index pointers. |
| `skills/<slug>/SKILL.md` | `60–120` lines | **`150` lines** | Move heavy tables, templates, and rubrics to `references/` (Level-3 disclosure). |
| `docs/solutions/<slug>.md` | `20–45` lines | **`60` lines** | Split into two atomic notes if covering two unrelated gotchas. |

---

## 3. Work-to-Personal Sanitization Checklist *(Mandatory for `Portable` Scope)*

Before writing a lesson into a personal toolkit or outputting a **Sanitized Portable Export Block**, verify **zero** occurrences of all 8 categories:

1. **Organization & Team Names:** Employer name, subsidiary names, department names, internal team acronyms.
2. **Internal App & Project Names:** Proprietary system names, codenames, internal repo names, internal package scopes.
3. **Network & Infrastructure Identifiers:** Internal FQDNs, private IPs, corporate CA URLs, private registry paths, internal cluster names.
4. **Directory & Cloud Tenant Paths:** AD domain names, custom LDAP attributes, corporate Vault namespaces, cloud subscription/account IDs.
5. **People & Identities:** Employee names, emails, UPNs, usernames, bot IDs, group names.
6. **Tracking & Governance IDs:** Application IDs, BA/AS codes, Jira/ServiceNow ticket prefixes, internal compliance policy numbers.
7. **Credentials & Payloads:** Tokens, API keys, passwords, certificates, auth headers, real log excerpts.
8. **Proprietary Business Data:** Customer names, internal pricing, internal SLA metrics, proprietary schemas.
9. **Public-Safe Personal & Harness Locks *(Personal Companion / Public GitHub Exports)*:** Author first names/handles, personal clinical or identity labels (reframe as universal cognitive/learning mechanics), and vendor AI harness brand names.

Replace any scrubbed identifier with clear generic placeholders (`<org>`, `<service>`, `<tenant>`, `https://api.example.test`, `team-alpha`) while preserving 100% of the generic technical pattern.

---

## 4. Quarterly Pruning & Consolidation Rubric (`Prune` Mode)

When running **`Prune & Consolidate`** against a repository, flag every rule or file matching these signals:

| Pruning Signal | Action |
| :--- | :--- |
| **Enforceable by Tooling** *(formatting, lint, type check, unit test)* | Replace prose rule with an automated test or linter rule, then delete the prose line. |
| **Duplicate / Near-Duplicate Across Files** | Keep one canonical source; replace copies with a 1-line link. |
| **Contradicts Newer ADR or Codebase Reality** *(e.g., old framework name after migration)* | Update or delete the stale rule immediately. |
| **Model Outgrew the Hack** *(workaround written for older model behavior)* | Remove from `AGENTS.md` to reclaim attention budget. |
| **Section Grown > 25 Lines Inside `AGENTS.md`** | Extract into `docs/solutions/`, `docs/references/`, or a targeted `SKILL.md`, leaving a 1-line pointer. |
| **3+ Related Notes in `docs/solutions/` Form One Workflow** | Consolidate into a single clean `SKILL.md` package with `references/`. |
