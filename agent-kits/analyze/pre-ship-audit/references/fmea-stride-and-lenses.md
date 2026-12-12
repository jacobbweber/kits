# FMEA × STRIDE Matrix, Specialist Lenses & Tiger Rubric (`pre-ship-audit`)

Read this reference during **Steps 3–4** to run systematic adversarial stress-testing without generic filler.

---

## 1. Dual-Lens Attack Matrix (`FMEA` × `STRIDE`)

Every review tests **both** accidental operational failures (FMEA) and intentional/blast-radius threats (STRIDE):

| Letter | Reliability / Scale Failure (`FMEA`) | Security / Blast-Radius Threat (`STRIDE`) | Concrete Probes to Run |
| :---: | :--- | :--- | :--- |
| **S** | **Identity / Token Failure:** Cached token expires mid-job; IdP unreachable; clock skew. | **Spoofing:** Caller spoofs user ID in JSON body; missing auth check on client route. | Where does caller identity come from? What happens on `401`/`403` mid-loop? |
| **T** | **State Corruption / Races:** Crash at step 3 leaves half-created state; concurrent duplicate submit. | **Tampering:** Unvalidated path slugs (`../`, case mismatch); overwriting live external edits. | What happens if a job retries 60s later? Does it read live state before writing? |
| **R** | **Blind Ops / Missing Trail:** Background job fails silently; no correlation ID linking UI to worker. | **Repudiation:** Privileged delete/approval occurs with zero immutable audit record. | At 2 AM, what single ID traces the whole action end-to-end? |
| **I** | **Accidental Exposure:** Stack trace or raw HTTP body logs credentials; DB entity leaks extra columns to UI. | **Information Disclosure:** Over-broad read policy; unauthorized user views another team's rows. | Can raw provider errors leak tokens? Are DTOs scoped per user on the server? |
| **D** | **Exhaustion / Deadlocks:** Loading whole DB table into RAM; holding DB tx open during HTTP call; missing timeout. | **Denial of Service:** Unbounded pagination, missing rate limits, infinite retry storm on `400`/`403`. | What happens if an external API hangs for 5 minutes or returns 10,000 rows? |
| **E** | **Unsafe Defaults:** Missing env config falls back to prod or demo silently; destructive action lacks dry-run. | **Elevation of Privilege:** Shared management identity has secret read/write; universal group expands blast radius. | If a required check returns empty/null, does the system **fail closed** or fail open? |

---

## 2. Specialist Checklist: `infra` Lens *(IaC, Scripts, Migrations, CI/CD)*
- **Destructive Blast Radius:** Can a bad variable, empty filter, or Terraform replacement wipe unintended production resources? Is preview/dry-run enforced first?
- **Non-Interactive Hangs:** Will any CLI prompt for confirmation, MFA, or host-key trust and hang indefinitely in CI or a worker?
- **Permissions Split:** Are DDL/deployment privileges kept strictly separate from runtime application credentials?
- **2 AM Rollback:** If step 4 of 6 fails, is rollback documented and tested—or is state irreversibly stranded?
- **Certs, DNS & Ports:** Are TLS certificates verified (never disabled) and all required firewall ports (e.g., LDAPS `636`, Kerberos `88`, OTLP `4317`) confirmed?

---

## 3. Specialist Checklist: `demo` Lens *(Live Presentations & Stakeholder Demos)*
- **Cold-Start / Sealed State:** Are local databases migrated, containers healthy, local secret stores unsealed, and fresh auth tokens verified 15 minutes before start?
- **Network / VPN Fragility:** What happens if corporate VPN drops or an external sandbox API times out live on screen? Is an offline/demo fallback ready?
- **Dirty State Reset:** If you click "Create" during a dry run, does the resource already exist when the real demo begins—breaking the happy path?
- **Unscripted Clicks & Visible Scars:** Are placeholder buttons, old mock-up labels, or forbidden terminology still visible on screen?
- **Executive Q&A Traps:** What are the top 2 hard questions leadership or security will ask (*"Can your app read our passwords?"*, *"What if a team leaves?"*)—and is the crisp 1-sentence answer ready?

---

## 4. Tiger / Paper Tiger / Elephant Grading Rubric

| Category | Definition | How to Report |
| :--- | :--- | :--- |
| **Tiger** *(Fix Now)* | **Real, realistic, high-impact failure** with no current defense. Will cause outage, security breach, data corruption, or visible demo crash. | Cite exact file/step + concrete failure trace + **smallest fix** that kills the risk. Cap at top 3–6 Tigers. |
| **Paper Tiger** *(Dismissed)* | Sounds scary in theory, but is **already mitigated**, unreachable in this scope, or low impact. | List briefly (1 line each) with *why it is safe to ignore* so the team avoids wasted over-engineering. |
| **Elephant** *(Unspoken Risk)* | **Structural, organizational, or assumption risk** nobody wants to say aloud (unconfirmed partner team rules, unbuilt external dependency, unrealistic deadline). | Name plainly with the single conversation or decision needed to defuse it. |
