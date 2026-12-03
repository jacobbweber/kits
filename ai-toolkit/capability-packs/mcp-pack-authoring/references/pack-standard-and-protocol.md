# Self-Documenting MCP Pack Standard & Protocol Reference

## 1. Architectural Role

Your coding/builder harness owns build-time engineering (code authoring, tests, git, SSH deployment), while **Self-Documenting MCP Packs** deliver runtime domain capabilities that plug into the **3-Tool MCP Meta-Broker** (`list_packs` / `open_pack` / `call_pack_tool`) or any standard MCP client.

By bundling `<pack>://guide` inside each MCP server and routing through the Meta-Broker:
- Top-level `tools[]` stays frozen at ~3 broker tools (`~250` tokens total, zero KV-cache invalidation).
- Domain runbooks and tool schemas both load dynamically on demand when `open_pack("<id>")` is called.
- Any external client (desktop, mobile, or local `vLLM` / `Ollama` harness with zero built-in tools) inherits identical domain guardrails.

---

## 2. The 5-Rule Self-Documenting MCP Pack Standard

### Rule 1 — Minimal Handshake Pointer (`instructions`)
- Returned in the `initialize` result (`result.instructions`).
- Length: `10` to `280` characters (`1–2` crisp sentences).
- Must state what the pack manages and name the canonical `<pack>://guide` URI (e.g., `"Read resource wiki://guide (or call get_wiki_guide) first."`).

### Rule 2 — Server-Hosted Runbook (`<pack>://guide` + Fallback Guide Tool)
- **`resources/list` & `resources/read`:** Must expose `<pack>://guide` (`mimeType: "text/markdown"`, `>=80` chars) dynamically reflecting the active `mode` (`read_only`, `standard`, `full`), enabled tool names, domain mental models, standard multi-step flows, and confirmation rules.
- **Fallback Read-Only Tool (`get_<pack>_guide` or `get_guide`):** Must appear in `tools/list` (`annotations.readOnlyHint == true`) and return the same Markdown guide via `tools/call` so tool-only MCP clients still receive progressive-disclosure instructions.

### Rule 3 — Self-Teaching Tool Schemas & Actionable Refusals
- Keep tool counts focused (`3–12` coarse, high-signal tools rather than `30+` micro-tools).
- Every entry in `tools/list` must include:
  - `name`: `snake_case` identifier
  - `description`: `>=25` chars explaining preconditions, state nuances (e.g. `running` vs. `ready`), and side effects
  - `inputSchema`: `{"type": "object", "properties": {...}, ...}`
  - `annotations`: `{"readOnlyHint": bool, "destructiveHint": bool, "idempotentHint": bool, "openWorldHint": bool}`
- On domain/validation refusal, `tools/call` returns `isError: true` with structured JSON `{"ok": false, "error": "...", "violations": [...]}` naming exact allowed values or next steps.

### Rule 4 — Mode Tiering & Argument-Bound 2-Step Confirmations
- Support `--mode read_only|standard|full` (and `<UPPER_PACK>_MCP_MODE` env var):
  - `read_only`: Only `readOnlyHint: true` tools are registered.
  - `standard` *(recommended default)*: Read-only + governed state-change tools; `destructiveHint: true` tools are omitted.
  - `full`: Includes `destructiveHint: true` tools behind a 2-step confirmation gate.
- **Two-Step Confirmation Contract (`ConfirmationStore`):**
  1. Call #1 (no `confirmation_token`): Mutates nothing; returns `{"ok": true, "status": "confirmation_required", "summary": "...", "confirmation_token": "<single-use-token>", "expires_in_seconds": 120}`.
  2. Human approves the plain-English `summary`.
  3. Call #2 (same tool + identical arguments + `confirmation_token`): Token is popped on first check (single-use) and verified against canonical `json.dumps({"action": tool, "args": clean_args}, sort_keys=True)`. Any parameter mismatch, reuse, or expiry fails safely.

### Rule 5 — Declarative `packs.json` Manifest Entry
Stored at `<workspace_root>/.state/mcp-meta-broker/packs.json` (gitignored machine state):

```json
{
  "version": 1,
  "packs": {
    "wiki": {
      "id": "wiki",
      "title": "Knowledge Wiki 3.0",
      "when_to_use": "Search, read, stage, validate, and curate durable Markdown notes, host specs, runbooks, and ADRs.",
      "guide_uri": "wiki://guide",
      "transport": "stdio",
      "command": "python3",
      "args": [".agents/skills/knowledge-wiki/scripts/wiki_mcp_status_or_server.py", "--mode", "standard"],
      "env": {},
      "enabled": true
    },
    "container-ops": {
      "id": "container-ops",
      "title": "Container Service Manager",
      "when_to_use": "Inspect, deploy, back up, configure, and troubleshoot remote Dockerized services.",
      "guide_uri": "container-ops://guide",
      "transport": "http",
      "url": "http://192.0.2.10:8100/mcp",
      "token_env": "CONTAINER_OPS_MCP_TOKEN",
      "enabled": true
    }
  }
}
```

---

## 3. Pure-Stdlib Wire Protocol Checklist (`2025-03-26` & `2024-11-05`)

- **Stdio (`--stdio`):** Read newline-delimited UTF-8 JSON-RPC 2.0 messages on `stdin`; write newline-delimited JSON-RPC responses on `stdout` (`flush=True`). **Never** emit stdout responses for JSON-RPC notifications (`id` absent or `null`, such as `notifications/initialized`), and send any debug logs strictly to `stderr` or `.state/`.
- **Streamable HTTP (`--http`):**
  - `POST /mcp`: Accept single or batch JSON-RPC 2.0 requests; return `200 application/json` for requests and `202 Accepted` (empty body) for notifications. Enforce loopback `Host`/`Origin` checks and constant-time `hmac.compare_digest` Bearer token auth when `--token-env` is set.
  - `GET /health`: Return `200 {"ok": true, "name": "...", "version": "...", "mode": "..."}`.
  - `GET /api/mcp/info`: Return active `mode`, `guide_resource`, `tools`, and `confirmation_ttl_seconds`.
