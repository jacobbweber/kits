# Field Guide: From Script Thinking & Big-Picture Specs to Component Engineering

Most self-taught engineers learn two altitudes that sit far apart:
1. **100-Foot Scripting:** Writing linear scripts (`do step 1, then step 2, then step 3`) that get an operational job done right now.
2. **30,000-Foot Product & Architecture Planning:** Writing vision docs, user stories, state diagrams, and Architecture Decision Records (ADRs).

Between those two altitudes sits **1,000-Foot Component & Seam Engineering**—how to look at a software feature, recognize the small black-box pieces inside a codebase, know when to investigate vs. build, order those pieces so unknowns do not paralyze you, and write clean, isolated code for one ticket at a time.

This guide explains that missing middle layer from first principles.

---

## 1. Why "Big Design Up Front" Derails Real Engineering Work

When you start from a broad business goal inside an unfamiliar codebase, trying to answer every product, architecture, and edge-case question *before* writing code creates a trap:

```text
Broad Goal ──► Write Big Spec ──► Spot 15 Edge Cases ──► Add 20 Open Questions
                     ▲                                            │
                     └────── Stall Waiting on Answers / Guesses ◄─┘
                                 (0 lines of code merged)
```

### What Breaks When You Over-Design on Paper
1. **Prose cannot answer runtime questions:** No amount of Markdown will tell you that an external API silently truncates pages above 1,000 rows or rejects timestamps missing `:ss` seconds. Only contact with the real system reveals those facts.
2. **Bundling the whole lifecycle multiplies blockers:** If you bundle *Discover + Create + Request Access + Edit + Sync + Delete/Retire* into "Feature 1," a single unanswered policy question about *Delete* makes the entire feature feel unfinished and blocked.
3. **Speculative details rot immediately:** Designing Ticket 5 in detail before Ticket 1 meets the compiler guarantees rework, because Ticket 1 always uncovers existing helpers, naming rules, or database constraints in the host repo that change Tickets 2–5.

**The Antidote:** Shrink your first feature to **one coherent capability** (often *Read / Sync* or *one narrow happy-path action*), design **only the next 1–2 days of work** in full detail, and leave downstream tickets as 1-line placeholders until earlier code merges.

---

## 2. From Linear Scripts to Black-Box Components (`Public`, `Private`, and Seams)

### How a Script Thinks (Chronological Pipeline)
In an automation script (like PowerShell, Bash, or a one-file Python utility), code is organized **in time order**:

```text
[Read Args] ──► [Validate Name] ──► [Fetch Auth Token] ──► [Call REST API] ──► [Write to SQL] ──► [Print Output]
```

If you split a big script into 8 smaller functions inside a module without changing how you think, those 8 functions still act like **8 chronological sub-scripts sharing assumptions**. Making one `public` vs. `private` feels arbitrary because you are the only caller.

### What Breaks When a Script Grows Into an Application
1. **Untestable logic:** If naming/cutoff rules live inside the same function that calls `Invoke-RestMethod` or `fetch()`, you cannot test an edge-case date calculation without live network credentials and a test server.
2. **Blast-radius fragility:** If 12 files construct vendor URLs and parse raw vendor JSON directly, one vendor API tweak breaks 12 files across the app.
3. **Locked-in internals:** If every helper function (`BuildAuthHeader`, `ParsePageToken`, `NormalizeJsonKey`) is `public`, other parts of the codebase start calling them directly. Six months later, you cannot change how token caching works without breaking callers you never knew existed.

### How Software Engineering Organizes Code Instead (Black Boxes With Contracts)
Instead of slicing by *step 1, step 2, step 3*, applications slice code into **single-purpose black boxes** separated by **boundaries (seams)**:

```text
                   ┌──────────────────────────────────────────┐
                   │        CloudBucketClient (Box)           │
 Caller ──────────►│ PUBLIC Front Door:                       │
 (Job / Handler)   │   GetBucketPagesAsync(accountId, since)  │
                   │──────────────────────────────────────────│
                   │ PRIVATE Hidden Wiring:                   │
                   │   - AcquireCachedBearerTokenAsync()      │
                   │   - BuildPageRequestBody()               │
                   │   - ParseRawBucketRow()                  │
                   │   - IsEmptyResultErrorCode()             │
                   └──────────────────────────────────────────┘
```

| Concept | What Breaks Without It | What It Owns vs. Refuses to Own |
| :--- | :--- | :--- |
| **`public` (The Promise)** | Callers reach into internal steps and couple themselves to temporary implementation details. | Owns **what** this component guarantees to callers—kept as small as possible (1–3 methods/types named in domain language). |
| **`private` (The How)** | Every internal refactor becomes a breaking change across the repository. | Owns **how** the work happens (HTTP headers, offset math, token refresh, JSON quirks). Hidden so you can rewrite internals anytime with zero outside impact. |
| **Interface Seam (`ICloudBucketClient`)** | Testing the background sync job requires hitting a live cloud API over the network. | Defines the exact plug shape between the **Coordinator** and the **HTTP Client**, so unit tests can plug in a 20-line fake client and test crash/retry scenarios in milliseconds. |

**Rule of Thumb:** Whenever you write a function or class, ask two questions:
1. *"What single responsibility does this box shield the rest of the codebase from knowing about?"* (e.g., *"Nobody outside `CloudBucketClient` ever has to know how the cloud vendor paginates or authenticates."*)
2. *"Does anyone outside this file genuinely need to call this method?"* If **no**, make it `private`. Start everything `private` and promote to `public` only when an outside caller needs the front door.

---

## 3. How to Recognize the Engineering Pieces Inside Any Feature

When handed a feature goal (*"Sync cloud storage buckets into our portal so admins and owners can see them"*), never stare at a blank page inventing tickets from thin air.

### Step 1: Trace ONE Existing Sibling Feature in the Repo
Find one feature already running in your codebase that does something structurally similar (for example, an existing directory sync or account integration). Follow **one real execution path** from trigger to database:
- What file defines its config settings and startup validation?
- What file holds its pure business decisions?
- What file wraps the external HTTP API, and how do its unit tests fake HTTP responses?
- What table stores its rows, and how does the UI query them?

That trace hands you the **exact blueprint of boxes** your team's architecture expects.

### Step 2: Check the 5 Universal Engineering Seams
Compare your new feature goal against these five standard boxes. Not every feature needs all five—reuse whatever already exists, and turn each **new or modified box** into a candidate ticket:

| Seam / Box | Responsibility | How It Is Tested |
| :--- | :--- | :--- |
| **1. Pure Core (`Core`)** | Plain data records, config models, naming/URL builders, and pure decision rules (*e.g., "Should this run do a Full load or a Delta load?"*). **Zero HTTP, zero SQL, zero system clock.** | Fast, zero-mock unit tests passing inputs in and asserting outputs. |
| **2. External Client (`Infrastructure`)** | Stateless HTTP/SDK client, token caching, paging loop, retry classification, and startup config validation. | Unit tests injecting a fake HTTP handler with synthetic JSON fixtures (testing paging, 401s, timeouts, malformed rows). |
| **3. Persistence (`Infrastructure`)** | Database table entities, schema migrations, indexes, and upsert/query methods. | Integration tests against a disposable local/container database verifying constraints, upserts, and filtering. |
| **4. Coordinator (`Application / Worker`)** | Background job, command handler, or service that calls `Core` → `Client` → `Persistence` in order. | Unit tests replacing `Client` / `Persistence` interfaces with fakes to verify orchestration and failure handling. |
| **5. Entry Surface (`Web / API / CLI`)** | Thin UI page, admin status toggle, or HTTP endpoint calling Application query/command services. | Route/auth tests and focused component rendering checks. |

### Vertical Slices vs. Component Tickets: Which Should You Use?
You will often hear agile advice saying *"Always slice vertically from UI to DB; never make layer tickets."* Here is why dogmatic adherence to either rule fails—and how experienced teams actually blend them:

- **At the Feature Level → Slice Vertically by Capability:** Deliver *Bucket Sync & Read View* end-to-end before starting *Create Bucket* or *Retire Bucket*. Never spend 2 months building database tables for 8 future features before shipping Feature 1.
- **Inside One Feature → Allow Independent Component Tickets:** If a single end-to-end feature touches 18 files across `Core`, `Client`, `Migrations`, `Worker`, and `Web`, cramming all 5 seams into one PR creates an unreviewable monster blocked on every open UI and API question. Carving **1 seam = 1 focused, independently tested PR** (`Client PR`, `Persistence PR`, `Core Rules PR` → `Job PR` → `UI PR`) lets you merge clean 200-line PRs every 1–2 days!

---

## 4. Navigating What You Don't Know: `Confirmed`, `Proposed`, `Unknown` & Spikes

### Three Labels That Prevent Architecture Hallucination
Whenever you map a feature or refine a ticket, sort every statement into one of three buckets:
1. **Confirmed Fact:** Verified directly in the codebase (cite the file/class) or observed against a live system.
2. **Proposal:** A reasonable engineering or product recommendation marked `Proposed` until the person with authority confirms it.
3. **Unknown:** A gap you leave **visibly open**—never invent a fake queue, table, or rule just to make a diagram look complete.

### Recognizing When to Run a `Spike`
A **Spike** is a short, time-boxed investigation ticket (`2 hours` to `2 days`) whose output is **verified evidence in a table—not production code**.

Use this decision tree whenever an unknown blocks you:

```text
Hit an "I don't know"
  │
  ├─► Can I answer it by reading our own Git repo?
  │     └── YES ──► Just read/search the codebase (15–30 min). Not a Spike.
  │
  ├─► Is it a business, security, or governance policy rule?
  │     └── YES ──► Log an Open Question + decision owner. Not a Spike.
  │                 (Defer the affected ticket; build unblocked pieces first!)
  │
  └─► Is it an external API, SDK, performance, or runtime behavior where
      guessing wrong will break our data types, table columns, or client loop?
        └── YES ──► RUN A SPIKE!
```

**Anatomy of a Good Spike:**
- **Clear Decision Target:** *"Confirm the cloud vendor's `/list-buckets` pagination fields, max safe page size before gateway timeout, and `updated_at` timezone against `dev`."*
- **Hard Timebox & Safety Boundary:** Read-only queries against `dev`/sandbox only; never mutate live production systems; scrub real IDs, emails, and tokens out of recorded examples.
- **Concrete Exit:** Every question in the Spike table has either an **observed answer** or **`Unknown` + exact reason**, and downstream draft tickets are updated with the real field names and limits.

---

## 5. Rolling-Wave Planning: Putting Work in the Right Order

Beginners order tickets by **how a user clicks through the product** (*1. Build Creation Form → 2. Build Approval Routing → 3. Provision Resource → 4. Sync & View*). That order maximizes pain because **creation forms and approval rules carry the highest stakeholder politics and uncertainty**.

Instead, plan in **Rolling Waves** ordered by **Certainty and Dependency**:

```text
Certainties First                                              Policy-Heavy Work Last
─────────────────────────────────────────────────────────────────────────────────────►
[Wave 0: Spike] ──► [Wave 1: Leaf Boxes] ──► [Wave 2: Wire & View] ──► [Wave 3: Governance]
 (1–2 days)          • Core Rules (PR 1)       • Sync Job (PR 4)         • Create / Mutate
                     • API Client (PR 2)       • Read UI  (PR 5)         • Approvals
                     • DB Table   (PR 3)                                 • Retire / Cleanup
                    ▲                         ▲                         ▲
             Full detail NOW           1-line titles for now     Parked until Wave 2 ships
```

### Why This Order Unlocks Immediate Momentum
1. **Zero policy blockers in Wave 1:** Nobody argues about policy inside a stateless `GetBucketsAsync` HTTP client or a pure URL-builder test. You can write and merge PRs 1, 2, and 3 **this week** while Product and Security are still scheduling meetings about Wave 3 approvals!
2. **Parallel, fearless PRs:** Because `Core Rules`, `API Client`, and `DB Table` do not depend on each other (only on the data shapes confirmed in Wave 0's Spike), each PR touches 2–4 files, has 100% isolated tests, and takes reviewers 5 minutes to approve.
3. **Tickets 4–5 practically write themselves:** By the time you refine Wave 2 (`Sync Job`), the exact `Core`, `Client`, and `Persistence` interfaces already sit in `main`—turning orchestration into a small, deterministic 150-line glue ticket.

---

## 6. Worked Example: Breaking Down One Feature End-to-End

**Vague Request Arrives:**
> *"Teams manage cloud storage buckets manually via support tickets today. We want self-service bucket creation, member management, periodic sync, orphan detection, and retirement inside our internal developer portal."*

### Step A: Shrink to Engineering Feature 1 (Stop BDUF Immediately)
Instead of designing all five workflows upfront, split the Product Goal into candidate features and pick the **highest-certainty foundation** as **Engineering Feature 1**:
- **Feature 1 *(Build Now)*:** **Cloud Bucket Sync & Read-Only Directory** — Periodically sync existing buckets and their owners from the cloud API into PostgreSQL, show job health in Admin, and let users browse/search synced buckets. *(Zero approval workflows, zero destructive writes, immediate visibility value!)*
- **Feature 2 *(Parked)*:** **Create Cloud Bucket** *(requires naming governance & approval rules).*
- **Feature 3 *(Parked)*:** **Manage Bucket Members & Retire** *(requires soft-delete & orphan escalation policies).*

### Step B: Trace a Sibling Feature & Map Tickets for Feature 1
Tracing an existing sync feature in the portal reveals the repo's standard pattern (`*Config`, `*Rules`, `I*Client`, EF entity + sync-state watermark, recurring worker job, read query service + table view).

Wait—we have never called the vendor's `/v2/buckets` endpoint before! We don't know its cursor format, rate limits, or how owner identities are formatted. **That triggers Wave 0 (Spike).**

| Ticket | Layer / Box | Depends On | Detail Level Today |
| :--- | :--- | :--- | :--- |
| **`00` — Spike: Cloud `/v2/buckets` API Contract** | Investigation (`dev` only) | None | **Full detail** *(run first — 1 day)* |
| **`01` — Cloud Bucket Config & Stateless Read Client** | `Core` (config) + `Infrastructure` (HTTP client) | `00` | **Refine right after `00`** |
| **`02` — Bucket & Sync-Watermark Persistence** | `Infrastructure` (EF entity + migration) | `00` | **1-line placeholder** *(refine after `00`)* |
| **`03` — Full vs. Delta Sync Window Rules** | `Core` (pure logic) | `00` | **1-line placeholder** *(refine after `00`)* |
| **`04` — Scheduled Bucket Sync Worker Job** | `Worker` / `Application` | `01, 02, 03` | **1-line placeholder** |
| **`05` — Read-Only Bucket Directory Page** | `Application` (query) + `Web` (UI) | `02` (`04` for live data) | **1-line placeholder** |

### Step C: Look Inside Ticket `01` (Seeing `Public` vs. `Private` in Action)
After Spike `00` confirms `/v2/buckets` uses `next_cursor` tokens and returns up to `500` items per page:
- **What Ticket `01` builds:**
  - `CloudBucketConfig` record + startup validator (rejects non-HTTPS URLs or out-of-range `PageSize`).
  - `public interface ICloudBucketClient` with **one** public method: `GetBucketPagesAsync(...)`.
  - `public sealed class CloudBucketClient` implementing that method, with **`private` helpers** for `AcquireBearerTokenAsync()`, `BuildRequestUri()`, and `MapBucketRecord()`.
- **What Ticket `01` explicitly refuses to do:** No database tables, no background scheduler, no UI pages.
- **How Ticket `01` proves it works:** Unit tests pass a fake `HttpMessageHandler` returning 2 synthetic JSON pages + an empty final page, asserting cursor advancement, case-insensitive field parsing, and zero credential leakage in logs.

Ticket `01` merges cleanly in a single day. You have real, tested production code in `main`, your mental model of the codebase is sharper, and you repeat the exact same calm loop for Ticket `02`.
