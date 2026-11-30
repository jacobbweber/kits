# MCP Tool Design, Transports & Security Reference

## 1. Agent-Centric Tool Ergonomics

An MCP server's quality is measured by **how reliably an LLM with zero prior codebase context solves real tasks**, not by how many raw REST endpoints it mirrors.

| Anti-Pattern (1:1 API Mirror) | Agent-Ergonomic Pattern | Why It Matters |
| :--- | :--- | :--- |
| Separate `get_user_id`, `get_calendar_id`, `check_freebusy`, `post_event` tools | Consolidated `calendar_schedule_event` + `calendar_list_events` | Saves 3–4 round-trips and prevents intermediate ID hallucinations. |
| Dumping raw 200 KB API JSON payloads | Default `concise` view (`≤ 25,000` chars) returning names, key fields, and IDs + `has_more` | Protects the agent's context window across 10+ tool calls. |
| Generic tool names (`search`, `create`, `delete`) | Service-prefixed `snake_case` (`linear_search_issues`, `linear_create_issue`) | Prevents tool collisions when 5+ MCP servers are active simultaneously. |
| Cryptic `HTTP 400 Bad Request` stack trace | Actionable guidance: *"Invalid `status='closed'`. Valid values: `open`, `triaged`, `done`."* | Lets the model self-correct on the very next turn without human intervention. |

---

## 2. Mandatory Tool Annotations & Naming

### Naming Rules
- **Python server package/module:** `{service}_mcp` (e.g., `pagerduty_mcp`).
- **Node/TypeScript server package:** `{service}-mcp-server` (e.g., `pagerduty-mcp-server`).
- **Tool names:** `^[a-z][a-z0-9]*(_[a-z0-9]+)+$` starting with `{service}_` + action verb (`get`, `list`, `search`, `create`, `update`, `delete`).

### Behavioral Hints (`annotations`)
Attach accurate hints to **every** registered tool so host clients know when to require human confirmation:

| Annotation | Type | Meaning | Typical Setting |
| :--- | :---: | :--- | :--- |
| `readOnlyHint` | `bool` | Does **not** mutate state anywhere. | `true` for `get`/`list`/`search`; `false` for mutations. |
| `destructiveHint` | `bool` | Performs irreversible deletion, overwrite, or external blast-radius action. | `true` for `delete`/`purge`/`drop`; `false` for safe additive updates. |
| `idempotentHint` | `bool` | Repeating the identical call has no additional side effect. | `true` for `PUT`/upsert/read; `false` for `POST` append/send. |
| `openWorldHint` | `bool` | Interacts with external network APIs or dynamic third-party state. | `true` for SaaS/web APIs; `false` for deterministic local calculators/parsers. |

---

## 3. Pagination & Context-Budget Truncation

1. **Always Bound Lists:** Accept `limit` (default `20–50`, max `100`) and `cursor` (or `offset`).
2. **Always Return Pagination Envelope:** Include `count`, `has_more`, and `next_cursor` so the agent knows whether data was omitted.
3. **Hard Character Ceiling (`CHARACTER_LIMIT = 25_000`):** Before returning any string payload, check length. If exceeded, truncate cleanly at an item boundary and append:
   `"[Truncated at 25,000 chars (showing 18 of 94 items). Pass a narrower filter or next_cursor='...' to inspect more.]"`

---

## 4. Transport Selection & Modern Security Rules

| Transport | Best For | Critical Engineering Rules |
| :--- | :--- | :--- |
| **`stdio`** | Local IDE/CLI extensions, local filesystem/DB tools, single-user developer workflows | **Never write logs to `stdout`** (corrupts JSON-RPC frames). Read secrets from env vars (`os.environ`), never CLI flags visible in process lists. |
| **`Streamable HTTP`** (`/mcp`) | Remote team servers, serverless workers (Cloudflare Workers, Cloud Run, Container Apps), multi-user SaaS integrations | Single `/mcp` endpoint handling `POST` (JSON or chunked SSE stream) and optional `GET`/`DELETE` session management. Validate `Origin` headers on localhost bindings to block DNS-rebinding attacks. |
| **Legacy `SSE`** (`/sse` + `/messages`) | Backward compatibility with older MCP hosts only | Avoid for greenfield servers; prefer Streamable HTTP. |

### Remote Authentication & OAuth 2.1 Hygiene
When exposing a remote MCP server over Streamable HTTP:
1. **OAuth 2.1 + PKCE:** Authenticate callers via standard Authorization Server metadata (`/.well-known/oauth-protected-resource` + OAuth 2.1 PKCE). Return `401 Unauthorized` with `WWW-Authenticate` on missing/expired tokens.
2. **Audience Validation & No Confused Deputy:** Validate the `aud` claim matches **your MCP server**. Never blindly pass an incoming MCP client token upstream to third-party APIs; use separate server-managed credentials or explicit OBO/token-exchange scopes.
3. **Least-Privilege Tool Exposure:** Register destructive or admin tools only when the caller's scopes explicitly permit them, and redact tokens/PII from all error logs.
