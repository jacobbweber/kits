CodeSpace 2050 — Zero-Admin Portable Bundle
===========================================

Requirements: Node.js 18+ (NO npm install, NO admin rights, NO node_modules, ZERO native binaries).

Supports 6 languages: TypeScript/JavaScript, C#, C++/Unreal, PowerShell, Python, and Rust.
Includes the 5-Lab Interactive Architecture Field Course and a 13-tool stdio MCP server.

Quick Start (PowerShell):
  .\start-codespace.ps1 "C:\path\to\your-repo"
  Then open: http://127.0.0.1:5179/

Options:
  -Port 5180   Use a different local port
  -NoTests     Skip test files on huge repos for faster rescans
  -Open        Auto-open your default browser after 1s

Quick Start (CMD / Double-click):
  start-codespace.cmd "C:\path\to\your-repo" 5179

Direct Node.js:
  node scripts/companion-server.mjs --dir "C:\path\to\your-repo" --port 5179

Stdio MCP Server (13 tools — see Display -> Architecture Brief -> MCP Setup in UI):
  node scripts/mcp-server.mjs --dir "C:\path\to\your-repo"

Data isolation: AI Semantic Overlay notes and MCP Ghost Diff proposals are stored
outside target repositories under ~/.codespace/ (override via CODESPACE_OVERLAY_DIR
and CODESPACE_GHOST_DIR).

Tip for slower laptops / integrated GPUs / RDP:
  Click "Display" in the top bar and turn on "Eco / Perf Mode".
