# Software Archaeology Playbook (`codebase-xray`)

Read this reference during **Steps 1–3** to run systematic, top-down brownfield discovery without getting lost in random helper files.

---

## 1. The Three Layers of Code Reading
Never dive straight into random leaf classes. Excavate in order:

1. **Layer 1 — Current State *(Syntax & Wiring)*:** Build manifests, runtime versions, entrypoints, route maps, DI container wiring, database schemas/migrations, and container/CI definitions.
2. **Layer 2 — Historical Signal *(Git Evolution)*:** Safe read-only git checks reveal *why* strange code exists and which files break most often:
   - Recent direction: `git log -n 15 --oneline`
   - High-churn hotspots (most frequently patched files): `git log --format=format: --name-only -n 100 | sort | uniq -c | sort -rn | head -20` *(or PowerShell equivalent)*
   - Active migrations / half-finished refactors visible in commit messages.
3. **Layer 3 — Intent & Tribal Knowledge *(What Code Cannot Reveal)*:** Business rules, compliance constraints, undocumented external-team contracts, and dead features kept alive for one legacy client. **Never invent tribal intent—list these explicitly as Tribal Unknowns for the human.**

---

## 2. Top-Down C4 Discovery Order
Map the system from widest boundary inward (stopping before noisy code-level minutiae in `overview` mode):

1. **Context:** Who calls this system (users, APIs, schedules) and what external systems does it call (DBs, queues, IdPs, secret stores, SaaS APIs)?
2. **Containers:** What separate processes or deployable units run (Web app, Background Worker, Sync CLI, Database, Cache)?
3. **Components:** Inside each container, what are the real architectural layers or feature modules—and which direction do project references flow?

---

## 3. Doc-vs-Code Drift Probes
Always run these 5 quick cross-checks whenever `README.md`, `AGENTS.md`, or `docs/` exist:

| Check | Look in Docs | Verify in Live Code |
| :--- | :--- | :--- |
| **Frameworks & Libraries** | Mentioned brokers, ORMs, UI kits | Actual package manifests (`*.csproj`, `package.json`, `requirements.txt`) |
| **Routes & Entrypoints** | Documented endpoints / CLI flags | Actual router/endpoint registration files |
| **Auth & Permissions** | Claimed auth schemes / admin checks | Actual middleware, policies, and route guards |
| **Config & Secrets** | Documented env vars / JSON files | Actual options binding classes and `docker-compose` / `.env.example` |
| **Stubs & Demo Fakes** | Features claimed as "implemented" | Actual client methods (look for `NotImplementedException`, fake returns, or `TODO` paths) |

---

## 4. Michael Feathers' Seams & Characterization Tests (`seam` Mode)
A **seam** is a place where you can change or isolate behavior *without* rewriting surrounding legacy code (e.g., an interface/adapter boundary, dependency injection point, config/env switch, or pure helper function).

When preparing to extend or modify a brownfield area:
1. **Locate the Living Reference Pattern:** Find the cleanest *existing* feature of the same kind (e.g., an existing resource, endpoint, or background job) and list its exact files across every layer.
2. **Locate Isolation Seams:** Identify where external I/O (HTTP, DB, LDAP, filesystem, clock) can be swapped with a fake or stub so new logic runs offline.
3. **Recommend Characterization Tests:** If modifying untested legacy code, specify the 1–3 inputs/outputs to lock down in a characterization test *before* refactoring so current behavior cannot silently break.

---

## 5. Codebase Risk Zoning (`Green` / `Yellow` / `Red`)

| Zone | Characteristics | Safe Agent Autonomy |
| :--- | :--- | :--- |
| **Green** | Pure logic, well-tested helpers, isolated new feature slices following a clear reference pattern | High autonomy (standard design → implement → test) |
| **Yellow** | Shared services, database schemas/migrations, auth policies, multi-caller utilities | Careful design + mandatory human review + integration tests |
| **Red** | Untested legacy cores, billing/auth/crypto paths, production data wipes, undocumented tribal side-effects | Read-only archaeology + characterization tests first; strict human gating |
