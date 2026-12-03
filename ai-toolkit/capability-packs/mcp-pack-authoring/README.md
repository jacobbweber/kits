# Self-Documenting MCP Pack Authoring (`mcp-pack-authoring`)

A zero-dependency Python 3.12+ **authoring, scaffolding, mechanical compliance verification, and registry kit** for building **5-Rule Self-Documenting MCP Servers** (`stdio` and `Streamable HTTP`) that plug cleanly into `mcp-meta-broker` or any standard MCP client.

---

## Why This Pack Exists

Traditional MCP servers ship tools without operational judgment—forcing every connecting AI client to maintain custom system-prompt instructions, or risking unsafe parameter guessing and unconfirmed destructive calls.

Every server scaffolded and verified by `mcp-pack-authoring` enforces the **5-Rule Self-Documenting Pack Standard**:
1. **Minimal Handshake Pointer (`instructions`):** `10–280` chars directing the model to `<pack>://guide`.
2. **Server-Hosted Runbook (`<pack>://guide` + Fallback Guide Tool):** Dynamic Markdown guide teaching domain mental models, mode permissions, and multi-step procedures on demand.
3. **Self-Teaching Tool Schemas & Actionable Refusals:** Explicit MCP safety annotations (`readOnlyHint`, `destructiveHint`) and structured `violations` JSON on invalid inputs.
4. **Mode Tiering & Argument-Bound 2-Step Confirmations:** `read_only`, `standard`, and `full` modes with single-use 120s `ConfirmationStore` tokens bound to `(action, args)`.
5. **Declarative `packs.json` Registration:** One-command hot-registration for `mcp-meta-broker`.

---

## Package Contents

```text
mcp-pack-authoring/
├── README.md                              # Overview, CLI commands, installation & helper prompts
├── SKILL.md                               # Progressive-disclosure authoring skill (<= 150 lines)
├── references/
│   ├── pack-standard-and-protocol.md      # Full 5-Rule specification & JSON-RPC 2.0 wire contract
│   └── server_template.py                 # Pure-stdlib starter MCP server (--stdio & --http)
└── scripts/
    └── mcp_pack_manage.py                 # Deterministic scaffold, live 5-Rule verify & register-pack CLI
```

---

## Quick Start CLI

100% Python 3.12+ standard library (`zero pip install`):

```bash
# 1. Scaffold a new pure-stdlib 5-Rule MCP server
python3 scripts/mcp_pack_manage.py scaffold \
  --pack-id docker-ops --output ./docker_ops_mcp.py --title "Docker Ops"

# 2. Mechanically verify Rules 1-4 over live stdio (including read_only tier isolation)
python3 scripts/mcp_pack_manage.py verify \
  --pack-id docker-ops \
  --stdio-cmd "python3 ./docker_ops_mcp.py --mode full" \
  --readonly-cmd "python3 ./docker_ops_mcp.py --mode read_only"

# 3. Hot-register into packs.json for mcp-meta-broker
python3 scripts/mcp_pack_manage.py register-pack \
  --pack-id docker-ops --title "Docker Ops" \
  --when-to-use "Inspect and restart Docker Compose stacks safely." \
  --transport stdio --command python3 --arg ./docker_ops_mcp.py
```

---

## Installation

Copy `mcp-pack-authoring/` into your skill root:
- `.agents/skills/mcp-pack-authoring/`, `.claude/skills/mcp-pack-authoring/`, or `.cursor/skills/mcp-pack-authoring/`

---

## Optional Helper Prompts

- **Scaffold & Verify a New Capability Pack:**
  `"Use mcp-pack-authoring to wrap [CLI/API] as a pure-stdlib 5-Rule Self-Documenting MCP server, verify it across full and read_only modes, and register it in packs.json."`
- **Audit an Existing MCP Endpoint:**
  `"Run mcp_pack_manage.py verify against [stdio command or http://.../mcp URL] and fix any 5-Rule compliance violations."`
