# Knowledge Wiki Antigravity MCP App Plugin (`knowledge-wiki/plugin`)

Portable, zero-dependency **Antigravity client plugin** that connects the Antigravity App (`v2.34+`) to the read-only **Knowledge Wiki Explorer MCP App (`wiki_ui_mcp_server.py`)** over Streamable HTTP.

## What This Bundle Provides

1. **Side Panel & Full-Page Explorer (`aux_pane` + `global` entrypoints):**
   - Launch **Knowledge Wiki** beside any conversation from **Overview → Plugins** / **`+` New Tab**, or open it full-screen from **Plugins** in the left sidebar.
   - Collapsible 4-folder warehouse tree (`01_inbox`, `02_knowledge`, `03_resources`, `04_archive`) + instant FTS5/tag/ontology search.
   - Clean rendered Markdown (headings, GFM tables, code blocks, GitHub alerts, and clickable `[[wikilinks]]`).
   - **`Metadata: Off` by default:** Hides YAML frontmatter clutter while reading; toggle **`Metadata: On`** anytime to inspect domain, author, staleness, clickable tag filters, and backlinks.
   - **`Attach` to Prompt:** One click clips the open note onto your next Antigravity chat prompt (`updateModelContext`).
2. **Zero-Daemon Client Footprint ("One Wiki, Two Doors"):**
   - Your 24/7 host runs `scripts/wiki_ui_mcp_server.py --http --port 8795 --trust-loopback-and-tailscale` alongside `wiki_mcp_server.py` (which stays federated behind `mcp-meta-broker` so its 10+ AI curation tools never bloat chat context).
   - Client workstations (Linux, macOS, or Windows) host **no local processes**—the installed plugin is a lightweight HTTP config pointing to `<wiki-host>:8795/mcp`.

## Copy-Install to Any Workstation (Decoupled from `kits`)

`install_plugin.py` copies the plugin into `~/.gemini/config/plugins/knowledge-wiki/` (`%USERPROFILE%\.gemini\config\plugins\knowledge-wiki` on Windows) and automatically derives `<wiki-host>:8795/mcp` (plus any `Authorization` header) from your existing `meta-broker` entry in `~/.gemini/config/mcp_config.json`:

```bash
# Linux / macOS (auto-discovers host from ~/.gemini/config/mcp_config.json, or pass --url)
python3 mcp-packs/knowledge-wiki/plugin/scripts/install_plugin.py

# Windows (PowerShell or CMD — zero local hosting required)
python mcp-packs\knowledge-wiki\plugin\scripts\install_plugin.py
```

To specify a custom URL or port explicitly:

```bash
python3 mcp-packs/knowledge-wiki/plugin/scripts/install_plugin.py --url http://<wiki-host>:8795/mcp
```
