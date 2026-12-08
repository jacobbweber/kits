# Guided SDLC Doc Portal — VS Code Host (`hosts/vscode`)

Runs the shared **Guided SDLC Doc Portal** MCP App (`@modelcontextprotocol/ext-apps`) and Agent Skill (`SKILL.md`) natively inside **Visual Studio Code** (GitHub Copilot Chat / Agent Mode) on Windows, macOS, or Linux.

---

## Mode A: Global VS Code Agent Plugin *(Install Once Per Machine)*

1. Run the VS Code installer:
   ```powershell
   # Windows (PowerShell)
   python .\mcp-packs\sdlc-portal\hosts\vscode\install.py

   # Linux / macOS
   python3 mcp-packs/sdlc-portal/hosts/vscode/install.py
   ```
   This copies the shared core + VS Code manifests (`plugin.json`, `mcp.json`, `skills/sdlc-portal/SKILL.md`, `scripts/`, `templates/`, `ui/portal.html`) into `~/.copilot/plugins/sdlc-portal`.

2. Enable local Agent Plugins and MCP Apps UI rendering in your VS Code User `settings.json` (`Ctrl+Shift+P` -> **Preferences: Open User Settings (JSON)**):
   ```json
   {
     "chat.mcp.apps.enabled": true,
     "chat.plugins.enabled": true,
     "chat.pluginLocations": {
       "C:/Users/<you>/.copilot/plugins/sdlc-portal": true
     }
   }
   ```
   *(The installer prints the exact copy-pasteable JSON snippet with your OS path resolved.)*

3. **How to Open the UI in VS Code:**
   Unlike Antigravity (which adds a `+ -> SDLC Doc Portal` button to the Side Pane), VS Code renders MCP Apps **inline inside a Chat reply** whenever the agent calls `open_sdlc_portal`. In a chat thread, send:
   > `Open the SDLC Doc Portal for this project` *(or `Call #open_sdlc_portal`)*

---

## Mode B: Per-Workspace `.vscode/mcp.json` *(For Locked-Down Corporate Machines)*

If corporate policy restricts global user plugins (`chat.plugins.enabled`), pass `--workspace` to wire a specific repository directly using VS Code's built-in `.vscode/mcp.json` (`${workspaceFolder}`) and `.github/skills/sdlc-portal/SKILL.md`:

```powershell
python .\mcp-packs\sdlc-portal\hosts\vscode\install.py --workspace C:\path\to\your\repo
```

Because VS Code launches workspace `stdio` MCP servers with `"cwd": "${workspaceFolder}"` and `"SDLC_PORTAL_DEFAULT_PROJECT": "${workspaceFolder}"`, the Portal automatically binds to that open repo with zero hooks or path typing.
