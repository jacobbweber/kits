# Worked OODA Loop Scenarios: Context-Calibrated `Act` in Practice

These four end-to-end scenarios demonstrate how `problem-triage` maintains **100% Action Clarity** while dynamically shifting **what `Act` means** (`Probe`, `Surface`, `Document`, `Propose & Gate`, `Execute`) based on the context of use.

---

## Scenario 1: Exploratory Investigation (`Probe` → `Surface` in Chat)

**User Prompt:**
> *"Users say dark-mode preferences reset on mobile Safari after refresh. Look into what's happening and tell me what our next steps should be."*

**Why Naive Agents Fail:** Immediately editing `theme.ts` before confirming whether the user wants a refactor or if SSR hydration is involved.

**Calibrated OODA Execution:**
1. *Internal Loop 1 (`Observe` → `Orient` → `Decide: Probe`):* Reads `theme-provider.tsx` and `middleware.ts` (read-only). Discovers cookie `SameSite=Strict` + client reading `localStorage` inside SSR guard that overwrites state with default `'light'` on initial mount before reading storage.
2. *External Output (`Decide: Surface` — User asked to look into it and explain next steps):*

```markdown
**Root Cause Identified:** `ThemeProvider` (`src/ui/theme-provider.tsx:28-41`) initializes `theme` to `'light'` and runs a `useEffect` that writes `theme` to `localStorage` **before** the hydration effect on line 44 reads the saved value—wiping stored preferences on slower mobile Safari mounts.

**Recommended Next Logical Steps:**
1. **Fix Effect Ordering *(Recommended First Step — AI ready on go-ahead)*:** Read `localStorage` inside a lazy `useState(() => ...)` initializer (with an inline `<head>` script if zero flash is needed) and remove the premature write on mount in `src/ui/theme-provider.tsx`.
2. **Add Regression Test:** Add a mount-reload test in `src/ui/theme-provider.test.tsx` asserting pre-populated `localStorage.getItem('theme') === 'dark'` survives initial render.

**Validation Signal:** Reloading mobile Safari (or running the unit test) preserves `'dark'` across consecutive page loads without storage overwrite. Say **"apply #1 and #2"** if you'd like me to implement and verify this now.
```

---

## Scenario 2: Strategic & Architectural Planning (`Probe` → `Document`)

**User Prompt:**
> *"/problem-triage plan Our monolithic webhook receiver is dropping bursts above 500 req/s. Map out the right architectural path in `docs/adr/004-webhook-ingestion.md`."*

**Calibrated OODA Execution:**
1. *Internal `Probe`:* Inspects current webhook route handler (`src/api/webhooks.ts`) and existing ADRs (`docs/adr/`). Finds synchronous Stripe/GitHub signature verification + synchronous Postgres + outbound Slack HTTP calls inside the request thread.
2. *Orient:* The bottleneck isn't HTTP ingress capacity—it's **synchronous downstream I/O inside the acknowledgement path** (violating webhook <2s ACK budgets).
3. *Decide (`Document`):* User asked for an architectural plan in `docs/adr/004-webhook-ingestion.md`, not live code edits.
4. *Act:* Writes a complete ADR comparing synchronous scaling vs. **Verify-Enqueue-Acknowledge** (durable queue + idempotent worker), then surfaces a concise OODA Brief in chat naming the exact **Next Logical Step** (prototype queue producer behind feature flag + load-test at 1,000 req/s).

---

## Scenario 3: High-Blast-Radius Operations (`Orient` → `Propose & Gate`)

**User Prompt:**
> *"/problem-triage Production `orders` table disk usage hit 88%. Clean up old `webhook_events` rows so we don't page tonight."*

**Why Naive Agents Fail:** Running `DELETE FROM webhook_events WHERE created_at < ...` directly—which in Postgres holds long row locks, bloats dead tuples without freeing OS disk space (`VACUUM FULL` locks tables!), and spikes WAL replication lag!

**Calibrated OODA Execution (`Decide: Propose & Gate`):**

```markdown
### OODA Brief: Safe Disk Relief on Production `orders` DB

- **Observe (Signal & Gaps):** Disk at 88%; `webhook_events` targeted for cleanup; current table bloat, index size, and active autovacuum state not yet confirmed.
- **Orient (Meaning & Assumptions):**
  - **Critical Assumption Falsified:** A plain `DELETE` in PostgreSQL **does not return disk space to the OS**—it marks dead tuples reusable internally while generating heavy WAL traffic that can push disk *over* 95% during execution!
  - **True Lever:** Check whether `webhook_events` is time-partitioned (`DROP TABLE` reclaims OS disk instantly with brief metadata lock) vs. unpartitioned (requires batched deletes + partition migration or `pg_repack`).
- **Decide (Hypothesis — Mode: `Propose & Gate`):** High production blast radius. Do **not** run destructive SQL yet; run a read-only partition/size check first, then gate the exact reclamation command.
- **Act (Staged Next Logical Step):** Run this read-only diagnostic on a read replica or psql session first:
  ```sql
  SELECT relkind, pg_size_pretty(pg_total_relation_size('webhook_events')) AS total_size
  FROM pg_class WHERE relname = 'webhook_events';
  ```
  - **If `relkind = 'p'` (Partitioned):** Next step is detaching and archiving/dropping the oldest partition (`ALTER TABLE webhook_events DETACH PARTITION ... CONCURRENTLY`).
  - **If `relkind = 'r'` (Single Heap Table):** Next step is expanding volume headroom first (fastest zero-lock relief) before batched retention cleanup.
- **Next Observe (Feedback Signal):** Share the `relkind` and `total_size` output (or confirm volume expansion) so we lock the exact zero-downtime command.
```

---

## Scenario 4: Breaking a Stalled Debugging Loop (`2-Strike Rule` → `Probe` → `Execute`)

**User Prompt:**
> *"We mocked `Date.now()` and added `jest.advanceTimersByTime(5000)`, tried twice, and `retryWithBackoff.test.ts` still hangs until timeout. Fix it."*

**Calibrated OODA Execution:**
1. *Orient (2-Strike Re-Orientation):* Two timer-advancement patches failed → falsifies *"not advancing clock far enough."* New hypothesis: `retryWithBackoff` awaits a Promise mixed with `jest.useFakeTimers()` where microtasks and fake macrotasks deadlock when `advanceTimersByTime` (synchronous) is used instead of `advanceTimersByTimeAsync`.
2. *Act Step 1 (`Probe`):* Reads `retryWithBackoff.ts` and `retryWithBackoff.test.ts`—confirms `async/await` loop awaiting `new Promise(r => setTimeout(r, delay))` paired with sync `jest.advanceTimersByTime`.
3. *Act Step 2 (`Execute` + Immediate `Observe`):* User explicitly said *"Fix it"*, certainty is 100%, blast radius is one local test file. Updates test to `await jest.advanceTimersByTimeAsync(...)`, runs `npm test -- retryWithBackoff.test.ts`, observes `1 passed (18ms)`, and reports the verified fix cleanly.
