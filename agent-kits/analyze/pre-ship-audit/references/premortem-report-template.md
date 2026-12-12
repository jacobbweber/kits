# Pre-Ship Audit Report Template (`pre-ship-audit`)

Format every review using this compact **75–90% Simplified Technical English** structure. Never pad with generic filler.

```markdown
# Pre-Ship Audit: [Artifact / PR / Demo Name] (`[design | pr | infra | demo]`)

**Verdict:** **`[GO | GO WITH MITIGATIONS (Fix N Tigers) | NO-GO (Critical Blocker)]`**

---

## 1. Failure Obituary *(Prospective Hindsight)*
> *It is [tomorrow / 6 months post-launch], and **[Artifact]** failed publicly. [2–3 crisp sentences narrating the single most realistic catastrophic breakdown based on observed evidence.]*

---

## 2. Tigers *(Must Fix Before Shipping / Presenting)*

| # | Lens | Exact Trigger & Concrete Wreckage | Minimal Fix |
| :---: | :---: | :--- | :--- |
| **T1** | `FMEA / T` | **[File or Step]:** [Exact input/crash/race] → [Exact damage caused] | [Smallest concrete code, config, or workflow fix] |
| **T2** | `STRIDE / I` | **[File or Step]:** [Exact exposure path] → [Exact secret/data leaked] | [Smallest concrete fix] |

---

## 3. Paper Tigers *(Safe to Ignore — Do Not Over-Engineer)*
- **[Worry 1]:** Already mitigated by [existing check/constraint]—no extra work needed.
- **[Worry 2]:** Out of realistic threat scope for this stage.

---

## 4. Elephants *(Unspoken Organizational / Dependency Risks)*
- **[Elephant 1]:** [Unconfirmed partner assumption, missing sign-off, or external bottleneck] → *Defuse by:* [1 concrete question or scope fence].

---

## 5. Pre-Flight Sign-Off Checklist
- [ ] Fix **T1** ([1-line verification check])
- [ ] Fix **T2** ([1-line verification check])
```
