# MCP Server Builder (`mcp-server-builder`)

A portable, protocol-current **Model Context Protocol (MCP) server engineering kit** for designing, building, smoke-testing, and evaluating MCP servers in **Python (`FastMCP`)** or **Node/TypeScript (`@modelcontextprotocol/sdk`)** across **`stdio`** and **Streamable HTTP** transports.

---

## Why This Skill Exists

Most first-draft MCP servers fail in real agent loops for predictable reasons:
- **1:1 REST Endpoint Dumping:** Wrapping 40 granular CRUD endpoints forces models into 6-step ID-chasing chains and burns context windows on raw JSON dumps.
- **`stdio` Framing Corruption & Shell Hangs:** One stray `print()` / `console.log()` breaks JSON-RPC framing, and running `python server.py` directly hangs agent terminals forever.
- **Outdated Transport & Auth Defaults:** Building deprecated dual-endpoint SSE servers or forwarding client tokens blindly without OAuth 2.1 audience checks.

`mcp-server-builder` enforces **workflow-level tool design**, **context-budgeted outputs (`<= 25,000` chars)**, **mandatory tool safety annotations**, and **bounded, zero-dependency protocol smoke inspection**.

---

## Package Contents

```text
mcp-server-builder/
├── README.md                                       # Overview, inspector CLI usage, installation & helper prompts
├── SKILL.md                                        # Self-contained 4-phase MCP engineering skill (<= 150 lines)
├── references/
│   ├── tool-design-and-transports.md               # Workflow tools, naming, annotations, pagination, Streamable HTTP & OAuth 2.1
│   ├── python-and-typescript-patterns.md           # Idiomatic FastMCP (Pydantic v2) & McpServer (Zod) production skeletons
│   └── evaluation-and-testing.md                   # Non-hanging smoke checklist + 10-question multi-hop eval specification
└── scripts/
    └── mcp_smoke_inspector.py                      # Zero-dependency stdio & Streamable HTTP handshake + schema/stdout linter
```

---

## Bounded Smoke Inspector CLI

No extra `pip` packages required—runs on Python 3 standard library across Windows, macOS, and Linux:

```bash
# Handshake + stdout purity + tool naming/annotation audit on a local stdio server
python scripts/mcp_smoke_inspector.py --stdio "python path/to/server.py" --strict

# Test a Streamable HTTP server and invoke a read-only tool
python scripts/mcp_smoke_inspector.py --url "http://127.0.0.1:8000/mcp" --call 'service_search_items={"query":"timeout"}'
```

---

## Installation

Copy `mcp-server-builder/` into your target environment (zero `.prompt.md` shims required):

- **`.agents`-compatible tools (Antigravity, etc.):** `.agents/skills/mcp-server-builder/` or `~/.agents/skills/mcp-server-builder/`
- **VS Code / GitHub Copilot:** `.github/skills/mcp-server-builder/`
- **Cursor / Claude Code / Codex:** `.cursor/skills/mcp-server-builder/`, `.claude/skills/mcp-server-builder/`, or `.codex/skills/mcp-server-builder/`

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/mcp-server-builder` or paste directly into chat:

- **Build a New MCP Server (`Python` or `TypeScript`):**
  `"Use mcp-server-builder to design and build a Python FastMCP server for [API/service]—group chatty endpoints into workflow tools, enforce character budgets and tool annotations, and verify it with mcp_smoke_inspector.py."`
- **Audit & Refactor an Existing MCP Server:**
  `"Use mcp-server-builder to audit [path/to/mcp-server] for stdout framing leaks, missing safety annotations, unbounded list responses, and weak error messages."`
- **Create a Multi-Hop MCP Eval Suite:**
  `"Use mcp-server-builder to design 10 read-only, multi-hop evaluation questions for [mcp-server] and test them with a fresh subagent."`
