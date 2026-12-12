# Load-Bearing Checks

Run these checks first. Each one is a single targeted search. Every claim in the draft depends on at least one of
them. Record the evidence (file and symbol) for each result.

## 1. Code (what exists)

| Check | Search for | Typical surprise |
| :--- | :--- | :--- |
| Resource or entity storage | The table or entity the draft names; the shared resource and reference tables | The named table was removed or renamed |
| Identity key and uniqueness | Unique indexes on external references (provider, instance, external ID) | The catalog the draft wants to build already exists |
| Relationship kinds | Enums for person-to-object links (owns, manages, member, viewer) | A role in the draft has no enum value |
| Per-type detail slots | Closed records or switch statements that list every resource type | A new type must touch shared code |
| Operation pipeline | Submission service, approval provider interface, job handler interface, outbox | Approvers need an internal user ID, not an email |
| Operations on existing objects | Any operation that changes, not creates, a resource | None exist yet; the new feature is the first |
| Authorization for actions | Owner or member checks before an operation is submitted | No generic resource-owner check exists |
| Existing UI for the concept | Pages that read the resource tables | Similar pages read a different data source |
| Demo or mock code in the same area | Hard-coded pages, demo-mode flags, fake clients | Wording or flows the draft forbids |
| Configuration shape | Integration instance options and registries | Environments are configured instances, not an enum |

## 2. Repo rules (what is required)

| Check | Where to look | Typical surprise |
| :--- | :--- | :--- |
| Object visibility | Core visibility rules | Managers of owners can also see the object |
| Approver order | Core approver rules | A fallback approver (for example a manager) already exists |
| Cross-user views | Agent rules on user scoping | Views of other users' data are allowed only in admin areas |
| Ownership sources | Domain model docs on links and sources | Each source reconciles only its own links |
| Layer placement | Architecture rules | Pure rules must live in the core layer |
| Doc conventions | Existing feature folders, ADR folder and numbering | The repo already has a feature-doc layout |
| Doc vs. code drift | Docs that describe the analog feature | Docs and code disagree about who becomes owner |

## 3. External platform (what is possible)

| Check | Question | Typical surprise |
| :--- | :--- | :--- |
| Write semantics | Does a write replace the whole list or patch it? | Concurrent writes lose changes even when each reads first |
| Group or membership type | Can the API change membership, or does an identity provider own it? | External groups cannot be edited through the API |
| Identity existence | Does a user exist in the platform before first sign-in? | Lookup returns an empty result for new users |
| Least privilege | What is the narrowest permission set for the management identity? | The draft baseline can grant itself more access |
| Human vs. workload members | How does the platform mark the member type? | An auth-method field already tells them apart |
| Events vs. polling | Can the platform push changes? | Only polling is available |
| Name rules | Case, characters, and scoping of names | Names are lowercased or scoped per namespace |
