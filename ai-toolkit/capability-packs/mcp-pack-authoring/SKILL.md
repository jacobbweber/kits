---
name: mcp-pack-authoring
description: Designs, scaffolds, mechanically verifies, and registers Self-Documenting MCP Servers (Capability Packs) that follow the 5-Rule Pack Standard (pack://guide runbook resource, fallback guide tool, self-teaching tool schemas, mode tiers with 2-step argument-bound confirmation tokens, and hot-reloadable packs.json manifest entries). Activate whenever creating a new MCP server, wrapping a local CLI or remote host service as MCP, auditing MCP pack compliance, or registering packs for the MCP Meta-Broker.
---

# Self-Documenting MCP Pack Authoring (`mcp-pack-authoring`)

Author, verify, and register focused, zero-bloat MCP Capability Packs (`stdio` or Streamable HTTP `/mcp`) through the deterministic stdlib CLI:

```bash
python3 .agents/skills/mcp-pack-authoring/scripts/mcp_pack_manage.py <subcommand> [options]
```

Read [references/pack-standard-and-protocol.md](references/pack-standard-and-protocol.md) for the complete **5-Rule Self-Documenting MCP Pack Standard**, JSON-RPC 2.0 wire rules, and `packs.json` schema. Use [references/server_template.py](references/server_template.py) (or `scaffold`) as the pure-stdlib Python 3.12+ starting point.

## The 5 Mandatory Rules (Enforced Mechanically by `verify`)

1. **Minimal Handshake Pointer (`instructions`):** `initialize` returns `1–2` sentences (`10..280` chars) naming the domain and pointing the agent to `<pack>://guide`.
2. **Server-Hosted Runbook (`<pack>://guide` + Fallback Tool):** Serve `<pack>://guide` via `resources/list` & `resources/read` **and** expose a read-only `get_<pack>_guide` (or `get_guide`) tool so clients that only support `tools/call` still load the runbook progressively on demand.
3. **Self-Teaching Schemas & Actionable Refusals (*Code Owns Control*):** Keep tool counts tight (prefer coarse action-multiplexed tools over dozens of micro-tools). Every tool must declare a `>=25`-char `description`, `inputSchema: {"type": "object", ...}`, boolean `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`), and return structured `violations` / remediation hints on invalid input.
4. **Mode Tiers (`read_only` | `standard` | `full`) & 2-Step Confirmations:** Omit mutating tools in `read_only` mode and omit destructive tools outside `full` mode. Every `destructiveHint: true` tool must accept `confirmation_token` and enforce single-use, TTL-bounded, `(action, args)`-bound two-step confirmation.
5. **Declarative `packs.json` Registration:** Register completed packs in `.state/mcp-meta-broker/packs.json` via `register_pack` so the 3-Tool MCP Meta-Broker hot-discovers them with zero restarts and zero manual toggles.

## Step-by-Step Authoring Workflow

1. **Design or Scaffold:**
   - Wrap an existing pure-stdlib engine (like [wiki_mcp_server.py](../knowledge-wiki/scripts/wiki_mcp_server.py)) or scaffold a fresh pack:
     ```bash
     python3 .agents/skills/mcp-pack-authoring/scripts/mcp_pack_manage.py scaffold \
       --pack-id docker-ops --title "Homelab Docker Ops" \
       --summary "Inspects and manages Docker containers and Compose stacks safely." \
       --output /path/to/docker_ops_mcp.py
     ```
2. **Customize Domain Tools & `<pack>://guide`:**
   - Replace starter handlers with real deterministic Python functions, keeping modules `<600` lines and `100%` stdlib (unless the target remote service explicitly manages its own isolated virtualenv).
3. **Run Mechanical 5-Rule Compliance Gate (*Never Self-Grade*):**
   - Verify over `stdio` (and `--readonly-cmd` to confirm tier isolation) or against a live Streamable HTTP `/mcp` URL:
     ```bash
     python3 .agents/skills/mcp-pack-authoring/scripts/mcp_pack_manage.py verify \
       --pack-id wiki --stdio-cmd "python3 .agents/skills/knowledge-wiki/scripts/wiki_mcp_server.py --mode full" \
       --readonly-cmd "python3 .agents/skills/knowledge-wiki/scripts/wiki_mcp_server.py --mode read_only"
     ```
   - Fix every reported violation until `verify` exits `0` (`"ok": true`).
4. **Register in `packs.json` & Add Isolated `unittest` Coverage:**
   - Run `register_pack` (`--transport stdio` or `--transport http`) and add isolated tests under `tests/`.
