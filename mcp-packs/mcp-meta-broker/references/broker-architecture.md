# 3-Tool MCP Meta-Broker — Architecture & Wire Contract

## 1. Why a 3-Tool Meta-Broker?

Directly mounting `N` domain MCP servers (`30–40+` tools on container/cloud packs, `12` on `wiki-mcp`, `12` on `memory-mcp`) injects `100+` JSON schemas (`4,000–10,000+` tokens) into the LLM's top-level `tools[]` array on every single turn. Conversely, dynamically adding/removing entries inside `tools[]` mid-conversation mutates the prompt prefix and invalidates KV-cache reuse (`--enable-prefix-caching` on vLLM / `q8_0` KV cache on Ollama).

The **3-Tool MCP Meta-Broker** keeps top-level `tools[]` **100% static (`~240` tokens)** across the entire conversation:

| Tool | Read-Only? | Role |
| :--- | :--- | :--- |
| `list_packs(probe_health?)` | `true` | Reads hot-reloaded `packs.json` and returns each pack's `id`, `title`, `when_to_use` trigger sentence, `transport`, `token_configured`, and optional live probe status. |
| `open_pack(pack, include_schemas?, resource_uri?)` | `true` | Connects to `pack`, fetches `<pack>://guide` (or a requested `resource_uri` such as `memory://soul`) plus `tools/list`, and returns them **as a tool result at the tail of chat**—preserving 100% of the prompt prefix KV cache. |
| `call_pack_tool(pack, tool, arguments?)` | `false` | Validates `pack`, forwards `tools/call` over persistent `stdio` or Streamable HTTP with Bearer injection, scrubs secrets, appends to `broker-audit.jsonl`, and returns the backend result (preserving 2-step `confirmation_token` payloads). |

## 2. State, Registry & Secret Precedence

All runtime state lives strictly inside gitignored `.state/mcp-meta-broker/` (never inside `wiki/` or `memory/`):

1. **Pack Registry (`packs.json`) Precedence:**
   - `--packs-file <path>` CLI flag
   - `ANTIGRAVITYX_PACKS_FILE` environment variable
   - `PLUGIN_DATA/packs.json`
   - `<workspace_root>/.state/mcp-meta-broker/packs.json`
   - Reloaded automatically in memory whenever `stat().st_mtime_ns` changes—registering a new server via `mcp_pack_manage.py register-pack` makes it immediately visible to `list_packs` and `open_pack` with zero restart.
2. **Secret Resolution (`token_env`):**
   - Each HTTP pack in `packs.json` stores only the *variable name* (`"token_env": "CONTAINER_OPS_MCP_TOKEN"`), never the raw token.
   - At call time, `SecretResolver` checks `os.environ[token_env]` first, then falls back to `<state_dir>/secrets.env` (`KEY=VALUE` lines, `#` comments ignored).
   - Every resolved secret string (`len >= 6`) plus standard token patterns (`Bearer ...`, `sk-...`, `ghp_...`, `hf_...`) is scrubbed from returned tool text, structured payloads, error strings, and `.state/mcp-meta-broker/broker-audit.jsonl`.

## 3. Backend Transport Semantics

- **`stdio` Packs (`StdioPackSession` Pool):**
  - Spawned lazily on first `open_pack` or `call_pack_tool` with workspace `cwd`, completed `initialize` + `notifications/initialized` handshake, and kept warm behind a per-pack `threading.RLock()`.
  - Keeping the child process alive across calls ensures in-memory `ConfirmationStore` single-use tokens (e.g., `wiki_trash_note` or `wiki_revert_curation` in `wiki-mcp`) remain valid between Step 1 (preview) and Step 2 (confirm). If a child process exits unexpectedly, the session automatically respawns on the next request.
- **`http` Packs (`HttpPackClient`):**
  - Sends JSON-RPC 2.0 `POST` requests with `Content-Type: application/json` and `Accept: application/json, text/event-stream` (compatible with both pure-stdlib `StdlibMcpServer` and Official MCP Python SDK / Starlette `StreamableHTTPSessionManager`).
  - Preserves `POST` body + `Authorization` across same-host `307`/`308` trailing-slash redirects, tracks `Mcp-Session-Id` when returned by stateful Streamable HTTP servers, and parses both `application/json` and SSE `text/event-stream` (`data: {...}`) responses.
