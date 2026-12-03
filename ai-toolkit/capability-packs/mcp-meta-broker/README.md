# 3-Tool MCP Meta-Broker (`mcp-meta-broker`)

A zero-dependency Python 3.12+ **dynamic Model Context Protocol (MCP) capability router** that exposes unlimited local (`stdio`) and remote (`Streamable HTTP`) MCP servers behind **three static tools** (`list_packs`, `open_pack`, `call_pack_tool` — `~250` tokens total), eliminating always-on tool-schema bloat, manual plugin toggles, and prompt-prefix KV-cache invalidation.

---

## Why This Pack Exists

Mounting `N` domain MCP servers directly in an AI client's `mcp_config.json` injects `50–200+` tool JSON schemas (`10,000+` tokens) into the prompt header on every turn. Conversely, dynamically adding/removing entries inside `tools[]` mid-conversation mutates the prompt prefix and busts prefix KV-cache reuse (`--enable-prefix-caching` on vLLM / `q8_0` KV cache on Ollama).

`mcp-meta-broker` keeps top-level `tools[]` **100% static across turns**:
1. **`list_packs(probe_health?)`** — Reads hot-reloaded `packs.json` (`mtime_ns`) with zero restarts.
2. **`open_pack(pack, include_schemas?, resource_uri?)`** — Loads `<pack>://guide` and compact tool parameter signatures **as a normal tool result at the tail of chat** (`~93%` lower idle token cost, `100%` KV-cache safe).
3. **`call_pack_tool(pack, tool, arguments?)`** — Injects Bearer tokens from env or `0600` `secrets.env`, scrubs secrets from outputs/audit logs, and pools child `stdio` processes so stateful 2-step `confirmation_token` handshakes survive across calls.

---

## Package Contents

```text
mcp-meta-broker/
├── README.md                              # Overview, server/CLI usage, installation & helper prompts
├── SKILL.md                               # Progressive-disclosure agent skill (<= 150 lines)
├── references/
│   └── broker-architecture.md             # Wire semantics, KV-cache math, hot-reload & secret scrubbing
└── scripts/
    ├── broker_transports.py               # Registry hot-reload, SecretResolver, stdio pool & HTTP client
    ├── broker_client.py                   # BrokerEngine (list_packs, open_pack, call_pack_tool)
    ├── mcp_meta_broker.py                 # 3-tool MCP server (--stdio / --http) + direct CLI subcommands
    └── mcp_http_bridge.py                 # Optional cross-OS stdio -> Streamable HTTP relay
```

---

## Quick Start (MCP Server & CLI)

100% Python 3.12+ standard library (`zero pip install`):

```bash
# Run as local stdio MCP server (for mcp_config.json)
python3 scripts/mcp_meta_broker.py --packs-file ~/.companion/.state/mcp-meta-broker/packs.json

# Host multi-client Streamable HTTP server (with optional loopback/Tailscale convenience flag)
python3 scripts/mcp_meta_broker.py --http --host 0.0.0.0 --port 8791 \
  --token-env BROKER_MCP_TOKEN --trust-loopback-and-tailscale

# Direct CLI queries
python3 scripts/mcp_meta_broker.py list-packs --probe-health
python3 scripts/mcp_meta_broker.py open-pack --pack wiki
python3 scripts/mcp_meta_broker.py call-tool --pack wiki --tool wiki_search --args '{"query": "topology"}'
```

---

## Installation

Copy `mcp-meta-broker/` into any target runtime or skill root (zero `.prompt.md` shims required):
- **Standalone Host Service:** `~/companion/packs/mcp-meta-broker/` or `/opt/mcp/mcp-meta-broker/`
- **Agent Skill Roots:** `.agents/skills/mcp-meta-broker/`, `.claude/skills/mcp-meta-broker/`, or `.cursor/skills/mcp-meta-broker/`

---

## Optional Helper Prompts

- **Inspect Registered Packs & Health:**
  `"Call list_packs(probe_health=true) to check which local and remote MCP capability packs are online."`
- **Route a Multi-Pack Request Cleanly:**
  `"Open the wiki pack first to read its guide and tool signatures, then search for our network architecture notes."`
