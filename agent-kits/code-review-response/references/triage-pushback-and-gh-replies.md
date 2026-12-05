# Review Triage Matrix, Technical Pushback & GitHub Thread Mechanics

## 1. Multi-Comment Triage Matrix Template

Present this compact table whenever handling 2+ review items or any contested/ambiguous comment:

```markdown
### Inbound Review Triage

| # | Location | Reviewer Comment (Summary) | Codebase Verification | Disposition | Planned Action / Reply |
| :---: | :--- | :--- | :--- | :---: | :--- |
| 1 | `src/db.ts:48` | Close pool on startup error | Confirmed leak when migration throws | `Accept & Fix` | Wrap init in `try/finally` + unit test |
| 2 | `src/api.ts:112` | Add pagination + CSV export to `/metrics/raw` | `0` callers in repo; legacy debug route | `Push Back (YAGNI)` | Propose deleting unused `/metrics/raw` instead |
| 3 | `src/retry.ts:19` | "Tighten backoff cap" | Unclear target ceiling (5s vs 30s SLA) | `Clarify` | Ask target max retry window before editing |
```

---

## 2. Six Valid Grounds for Technical Pushback

Push back calmly with repository evidence whenever a review suggestion:
1. **Breaks Existing Callers or Contracts:** Downstream modules, API consumers, or DB schemas rely on the current behavior.
2. **Violates Platform / Version Floors:** Reviewer assumes an API, syntax, or OS feature newer than the project's declared minimum runtime target.
3. **Removes Load-Bearing Defensive Code:** `git blame` / tests show the "redundant" guard fixes a real edge case or third-party bug.
4. **Triggers YAGNI Bloat:** Adds abstractions, configuration knobs, or enterprise features for a code path with zero active callers or requirements.
5. **Degrades Performance or Blast Radius on Hot Paths:** Introduces N+1 queries, unbounded memory buffering, or network calls inside a transaction lock.
6. **Overrides User / Maintainer Architecture:** External reviewer suggests an architectural pivot that contradicts locked project decisions—surface the conflict to the user before acting.

### Tone Calibration: Sycophantic vs. Defensive vs. Rigorous

| Situation | Avoid (Sycophantic / Defensive) | Prefer (Factual & Direct) |
| :--- | :--- | :--- |
| **Valid bug caught** | *"You're absolutely right! Great catch, thanks so much! Fixing now!"* | *"Confirmed—`parseHeader` throws on empty `Bearer` value. Fixed in `auth.ts:31` with a unit test."* |
| **Unsafe suggestion** | *"I don't think we need that, the current code works fine for me."* | *"Checked `package.json` `engines.node >= 18`—`Promise.withResolvers()` requires Node 22+. Keep the manual deferred helper, or bump our Node floor?"* |
| **Retracting pushback** | *"So sorry for pushing back earlier, I misread the file because..."* | *"Re-checked `worker.go:94`—you're right, `ctx` is already canceled inside `defer`. Switched to a bounded cleanup context."* |

---

## 3. Anti-Rationalization Guardrails

| Common Agent Shortcut | Why It Causes Damage | Required Discipline |
| :--- | :--- | :--- |
| *"Reviewer is senior, so apply all 5 suggestions immediately."* | Reviewers read diffs in isolation and routinely miss indirect callers. | Verify every item against live callers and tests first. |
| *"Items 1–4 are clear; I'll code them now and ask about item 5 after."* | Item 5 often reshapes the exact interface touched by items 2 and 3. | Clarify coupled ambiguities **before** editing files. |
| *"Saying 'Great point!' is just polite teamwork."* | Sycophantic preambles train blind agreement and waste tokens. | Lead with evidence and code changes. |
| *"Batch all 6 fixes and run the test suite once at the end."* | When tests fail, mixed diffs obscure which review change broke behavior. | Apply and verify each logical fix sequentially. |

---

## 4. GitHub CLI (`gh`) Inline Review Thread Commands

When working against a live GitHub Pull Request, inspect inline review comments and reply **in-thread** rather than posting noisy top-level PR comments:

```bash
# 1. List all inline review comments with IDs, paths, lines, and bodies
gh api "repos/{owner}/{repo}/pulls/{pr_number}/comments" \
  --jq '.[] | {id: .id, path: .path, line: .line, user: .user.login, body: .body}'

# 2. Reply directly inside an existing inline comment thread
gh api "repos/{owner}/{repo}/pulls/{pr_number}/comments/{comment_id}/replies" \
  -X POST \
  -f body="Fixed in abc1234 — added null guard before slice and covered empty input in parser.test.ts."
```
