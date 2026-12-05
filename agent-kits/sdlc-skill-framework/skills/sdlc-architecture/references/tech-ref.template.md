# Technical Reference: [External System / API / Protocol Name]

| Metadata | Value |
| :--- | :--- |
| **External Target** | [API, SDK, CLI, or Protocol Name + Version] |
| **Consumed By** | [Adapter / Client Boundary in Our System] |
| **Verification Source** | [Live Lab Probe / Official Docs / Partner Contract] |

---

## 1. Environment & Lab vs. Production Differences

- **Local / Lab Behavior:** [How dev/OSS/sandbox behaves (ports, auth mode, missing enterprise features).]
- **Production Behavior:** [Namespaces, enterprise auth, rate limits, or network/TLS differences that code must account for.]

---

## 2. Connection, TLS & Authentication Contract

- **Base URL / Endpoint Pattern:** `[https://...]`
- **Authentication & Token Lifecycle:** [Required headers, token/session TTL, renewal behavior, and least-privilege identity.]
- **Health / Readiness Probe:** `[Exact lightweight endpoint or command + expected healthy status]`

---

## 3. Verified Operations & Payloads

| Operation | Method & Path / Command | Key Request Fields | Expected Status & Response Shape |
| :--- | :--- | :--- | :--- |
| **[Read / Lookup]** | `[GET /...]` | `[params / headers]` | `[200 JSON / 404 or 204 on missing]` |
| **[Create / Upsert]** | `[POST or PUT /...]` | `[body fields]` | `[200/204 — note replace vs. merge behavior]` |
| **[Delete / Retire]** | `[DELETE /...]` | `[id / version]` | `[204 — idempotent or 404 on repeat?]` |

---

## 4. Non-Obvious Quirks, Idempotency & Failure Modes

- **[Status Code / Empty-Body Quirk]:** [e.g., API returns `204 No Content` instead of `404` when a path has zero keys—parse empty body safely.]
- **[Mutation Semantics]:** [e.g., `POST` replaces the entire member array rather than appending—always read-modify-write or use patch.]
- **[Casing / Naming Rules]:** [Case sensitivity, reserved characters, or max length limits.]
- **[Retry & Rate-Limit Behavior]:** [Which errors are safe transient retries (`429`, `502`, `503`) vs. permanent failures (`400`, `403`).]

---

## 5. Minimum Service Permissions & Forbidden Scope

```text
# Required least-privilege permissions for our service identity:
[Exact policy / scopes / RBAC roles required]

# Explicitly excluded (never granted to this service):
[Sensitive paths, admin scopes, or destructive operations intentionally omitted]
```
