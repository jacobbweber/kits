CodeSpace 2050 — Zero-Admin Portable Bundle
===========================================

Requirements: Node.js 18+ (NO npm install, NO admin rights, NO node_modules, ZERO native binaries).

Supports 6 languages: TypeScript/JavaScript, C#, C++/Unreal, PowerShell, Python, and Rust.
Includes Branch Diff / Branch-Only Focus, the 5-Lab Architecture Field Course, and a 13-tool stdio MCP server.

Optional One-Time Setup (Deploy + PS 5.1 / PS 7 Profile Function):
  .\setup-codespace.ps1
  Prompts to copy to $HOME\workshop\services\prod\codespace (or custom path) and
  safely adds/updates a marker-scoped Start-CodeSpace function ONLY for installed shells.
  Pass -UninstallProfile to cleanly remove the Start-CodeSpace block later.

Quick Start (PowerShell):
  .\start-codespace.ps1 -Path "C:\path\to\your-repo" -Open
  (Scans first in Yellow, prints Ready in Green, then opens http://127.0.0.1:5179/)

Options:
  -Port 5180   Use a different local port
  -NoTests     Skip test files on huge repos for faster rescans
  -HostTools   Enable opt-in installed CLI diagnostics
  -Open        Auto-open your default browser AFTER scanning completes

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
