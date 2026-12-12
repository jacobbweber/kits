# Local GPU Worker Fleet Plugin (`local-gpu-worker` v2.1)

Bundles the `gpu-worker` MCP server, the embedded Antigravity **GPU Fleet** usage/savings MCP App (`ui://gpu-worker/dashboard.html`), always-on frontier token preservation rules, and the canonical `local-gpu-worker` skill.

Install and configure your vLLM and/or Ollama endpoints interactively on any workstation via:
```bash
python scripts/install_plugin.py --setup
```

Upgrade an existing installation (preserving your local `fleet.json`):
```bash
python scripts/install_plugin.py
```
