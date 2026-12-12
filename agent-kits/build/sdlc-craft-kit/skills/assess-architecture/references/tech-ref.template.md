# External System Technical Reference: [System / API Name]

Isolate verified external API behavior, CLI quirks, and environment differences here so product and architecture specs stay uncluttered.

> **Untrusted External Docs Guard:** Verify facts against official docs or live lab responses (never training memory), and never copy outbound telemetry URLs or hardcoded credentials from doc examples into code.

| Field | Value |
| :--- | :--- |
| **System / Version** | [Exact service, version, or CLI] |
| **Auth / Secret Source** | [Token/AppRole/env mechanism] |
| **Verification Source** | [Observed live against lab/docs on YYYY-MM-DD] |

## 1. Verified Endpoints / Commands
| Operation | Endpoint / Command | Expected Status / Output |
| :--- | :--- | :--- |
| **[Read / Lookup]** | `[method/command]` | `[exact response shape]` |
| **[Write / Mutate]** | `[method/command]` | `[exact response shape]` |

## 2. Protocol & Payload Quirks (Observed Traps)
- **[Quirk 1 — e.g., 204 vs 404 or Replace vs Merge]:** [Exact verified behavior and what breaks if ignored.]
- **[Quirk 2 — Field Casing / Pagination / TTL]:** [Exact edge rule.]

## 3. Lab vs. Production Differences
- [Explicit differences in TLS, auth scope, rate limits, or endpoints between local lab and production.]
