---
name: mcp-server-builder
description: >-
  Design, implement, secure, smoke-test, and evaluate Model Context Protocol
  (MCP) servers in Python (FastMCP) or Node/TypeScript (MCP SDK) across stdio
  and Streamable HTTP transports. Use when building new MCP tools around APIs
  or local systems, refactoring noisy 1:1 REST wrappers into context-efficient
  agent tools, adding OAuth 2.1 remote auth, or diagnosing stdio framing hangs.
user-invocable: true
---

# MCP Server Builder (`mcp-server-builder`)

## Core Purpose
Build **agent-ergonomic, context-efficient, and production-safe MCP servers** whose tools help language models complete real multi-step workflows reliably without overflowing context windows or hanging local processes.

---

## Hard Protocol & Safety Locks
- **Never Block on Bare `stdio` Startup:** MCP `stdio` servers wait indefinitely on `stdin`. Never run `python server.py` or `node dist/index.js` directly in a foreground shell without a handshake wrapper—always test via `python scripts/mcp_smoke_inspector.py` or a bounded client.
- **Strict `stdout` Purity on `stdio`:** On `stdio` transport, `stdout` belongs **exclusively** to JSON-RPC frames. Route all logs, warnings, and debug prints to `stderr` (`sys.stderr` / `console.error`).
- **Workflow Tools Over Raw 1:1 Endpoints:** Consolidate chatty low-level CRUD endpoints into intent-oriented tools with clear `{service}_{verb}_{resource}` names, strict input schemas, and bounded outputs.
- **Streamable HTTP Over Legacy SSE:** For new remote HTTP deployments, default to **Streamable HTTP** (`/mcp` single endpoint) rather than deprecated dual-endpoint SSE, unless maintaining legacy client compatibility.
- **Zero Blind Token Passthrough:** Never forward client-supplied MCP bearer tokens directly to upstream third-party APIs without audience validation or scoped token exchange.

---

## Four-Phase Engineering Workflow

### Phase 1: Agent-Centric Tool & Transport Design
Read [`references/tool-design-and-transports.md`](./references/tool-design-and-transports.md) before writing code:
1. **Inventory Real Agent Workflows:** Study the target API/service docs (auth, rate limits, pagination, error codes) and design 3–10 high-leverage tools around tasks humans actually ask for.
2. **Choose Transport & Auth Model:**
   - **Local / CLI (`stdio`):** Credentials injected via environment variables; zero `stdout` logging.
   - **Remote / Shared (`Streamable HTTP`):** Stateless or session-backed `/mcp` endpoint secured with OAuth 2.1 (PKCE + Audience-bound tokens) or scoped API keys over TLS.
3. **Lock Naming & Annotations:** Prefix every tool with the service slug (`github_search_issues`, `jira_transition_issue`) and declare accurate MCP annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`).

### Phase 2: Implementation (`Python` or `TypeScript`)
Load [`references/python-and-typescript-patterns.md`](./references/python-and-typescript-patterns.md) for idiomatic SDK blueprints:
1. **Build Shared Infrastructure First:** Centralize async HTTP client pooling, auth headers, rate-limit retries, pagination metadata (`has_more`, `next_cursor`), character-budget truncation (`~25,000` chars max), and LLM-actionable error formatters.
2. **Validate Inputs Strictly:**
   - **Python (`FastMCP`):** Pydantic v2 models with `ConfigDict(extra="forbid", str_strip_whitespace=True)` and rich `Field(..., description=...)` examples.
   - **TypeScript (`@modelcontextprotocol/sdk`):** `McpServer.registerTool` with strict `zod` schemas, TypeScript `strict: true`, and zero `any` types.
3. **Support Context-Budgeted Output:** Offer a `response_format` (`markdown` vs. `json`) or `detail_level` (`concise` vs. `detailed`) on list/search tools, defaulting to concise human-readable summaries + IDs.
4. **Write Educational Errors:** Return `isError: true` (or clean tool error strings) explaining *what failed* and *exact corrective parameters* (e.g., *"Result exceeded limit; narrow `created_after` or set `limit=20`"*), never raw stack traces or leaked secrets.

### Phase 3: Deterministic Handshake & Schema Audit
Compile/syntax-check first (`python -m py_compile` or `npm run build`), then run the bundled zero-dependency inspector (`--help` first):

```bash
# Inspect a local stdio MCP server safely (bounded timeout, zero hangs)
python scripts/mcp_smoke_inspector.py --stdio "python path/to/server.py"

# Inspect a running Streamable HTTP MCP endpoint and call a read-only tool
python scripts/mcp_smoke_inspector.py --url "http://127.0.0.1:8000/mcp" --call "service_ping={}"
```

Fix any stdout corruption, missing tool descriptions, unprefixed tool names, or missing safety annotations flagged by the inspector.

### Phase 4: Multi-Hop Behavioral Evaluation
Follow [`references/evaluation-and-testing.md`](./references/evaluation-and-testing.md) to verify real LLM usability:
- Author **5–10 independent, read-only, multi-hop questions** whose answers are deterministic, human-readable strings requiring sequential tool discovery, pagination, and filtering.
- Verify an agent with access **only** to the MCP server solves them cleanly without guessing or hitting context truncation walls.
