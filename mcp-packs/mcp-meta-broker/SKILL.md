---
name: mcp-meta-broker
description: Dynamically discovers, opens, and invokes local stdio and remote Streamable HTTP MCP Capability Packs through a fixed 3-tool surface (list_packs, open_pack, call_pack_tool) backed by hot-reloaded packs.json. Activate whenever routing requests to registered MCP servers (such as wiki, memory, or container ops), starting or testing the unified MCP Meta-Broker server, inspecting pack guides and schemas without context bloat, or troubleshooting cross-host MCP federation.
---

# MCP Meta-Broker (`mcp-meta-broker`)

Exposes unlimited local (`stdio`) and remote (`Streamable HTTP`) Self-Documenting MCP Servers behind **three permanent tools** (`~240` tokens total) so AI clients never suffer always-on tool-schema bloat, manual plugin toggles, or prompt-prefix KV-cache invalidation (`--enable-prefix-caching`).

Read [references/broker-architecture.md](references/broker-architecture.md) for wire semantics, KV-cache math, `packs.json` hot-reloading, and secret-resolution rules.

## Core Operating Flow (`list_packs → open_pack → call_pack_tool`)

1. **Discover Available Packs (`list_packs`)**:
   - Inspects `.state/mcp-meta-broker/packs.json` (hot-reloaded automatically whenever `mtime` changes—zero broker restart required after `mcp-pack-authoring` registers a new pack).
   - Optionally pass `probe_health=true` (`--probe-health` on CLI) to test live reachability and auth status of every enabled pack.
2. **Progressively Disclose Domain Runbook & Tool Schemas (`open_pack`)**:
   - Connects on demand to `<pack>`, reads its `<pack>://guide` resource (or fallback `*guide*` tool) plus its enabled `tools/list` schemas and available secondary resources/prompts, and returns them **as a normal tool result at the tail of chat**.
   - Pass `resource_uri="<pack>://<sub-guide>"` (for example `memory://soul` or `wiki://templates`) to read any secondary MCP resource exposed by that pack without needing a 4th top-level tool.
3. **Execute Domain Tools Safely (`call_pack_tool`)**:
   - Validates `<pack>` is registered and enabled, injects Bearer credentials from environment or `.state/mcp-meta-broker/secrets.env` without ever exposing raw tokens, forwards `tools/call`, scrubs secrets from outputs, and logs an audit record in `.state/mcp-meta-broker/broker-audit.jsonl`.
   - Preserves persistent `stdio` child sessions during a broker run so stateful 2-step `confirmation_token` handshakes (`call #1` → human approval → `call #2`) work seamlessly across calls.

## CLI & MCP Server Usage (`scripts/mcp_meta_broker.py`)

### 1. Run as Unified MCP Server (for Antigravity `mcp_config.json` or Thin AI Clients)

```bash
# Default stdio MCP server (mounts 3 tools: list_packs, open_pack, call_pack_tool)
python3 .agents/skills/mcp-meta-broker/scripts/mcp_meta_broker.py

# Stateless Streamable HTTP MCP server (loopback or LAN with Bearer token; :8791 avoids voice sidecar on :8790)
python3 .agents/skills/mcp-meta-broker/scripts/mcp_meta_broker.py --http --host 127.0.0.1 --port 8791 --token-env BROKER_MCP_TOKEN
```

### 2. Direct Skill-Gated CLI Subcommands (Zero Always-On MCP Mount Needed)

```bash
# List hot-reloaded packs and probe live reachability
python3 .agents/skills/mcp-meta-broker/scripts/mcp_meta_broker.py list-packs --probe-health

# Open a pack's self-documenting guide + tool catalog (or a specific resource URI)
python3 .agents/skills/mcp-meta-broker/scripts/mcp_meta_broker.py open-pack --pack memory
python3 .agents/skills/mcp-meta-broker/scripts/mcp_meta_broker.py open-pack --pack wiki --resource-uri wiki://templates

# Invoke any backend pack tool with JSON arguments
python3 .agents/skills/mcp-meta-broker/scripts/mcp_meta_broker.py call-tool \
  --pack wiki \
  --tool wiki_search \
  --args '{"query": "meta-broker"}'
```

## Boundaries & Safety Rules

- **Never Put Build/Dev Tools in the Broker:** Authoring, scaffolding, testing, and registering new MCP servers belongs in `.agents/skills/mcp-pack-authoring/` and Antigravity's native builder tools—never inside `mcp-meta-broker`.
- **Never Print Raw Secrets:** Store remote pack tokens (such as `REMOTE_PACK_MCP_TOKEN`) in environment variables or `0600` `.state/mcp-meta-broker/secrets.env` (gitignored). The broker resolves `token_env` internally and scrubs raw secret values from all responses and audit logs.
- **Honor 2-Step Confirmations:** When `call_pack_tool` returns `status: "confirmation_required"` and a `confirmation_token`, stop and present the impact summary to the user before invoking call #2 with that exact `confirmation_token`.
