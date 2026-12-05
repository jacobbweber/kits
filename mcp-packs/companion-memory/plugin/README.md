# Companion Memory Antigravity Plugin (`companion-memory/plugin`)

Portable, zero-dependency **Antigravity client plugin** that pairs with the `companion-memory` v2 MCP server (`memory-mcp` federated behind `mcp-meta-broker`).

## What This Bundle Provides

1. **Turn-0 `SessionStart` Wakeup Hook (`hooks.json` + `scripts/session_wakeup.py`):**
   - Dynamically discovers your `meta-broker` (or direct `memory-mcp`) Streamable HTTP URL and auth headers from local `~/.gemini/config/mcp_config.json` (supporting both Desktop `"url"` and CLI `"serverUrl"`, plus `COMPANION_BROKER_URL` / `BROKER_MCP_TOKEN` overrides).
   - Fetches `memory_get_context` in `<100 ms` (`2.0s` socket timeout) and injects your active Soul, hot Facts, active Priorities, recent Lessons, and last 2 Episodes into Turn 0.
   - **Fails open (`{}`)** if offline or unconfigured so session startup never hangs.
   - Uses a cross-platform polyglot launcher (`scripts/run-wakeup.cmd`) compatible with Linux/macOS (`sh -c`) and Windows (`cmd /c`).
2. **Always-On Write & Boundary Rules (`rules/AGENTS.md`):**
   - Silent auto-capture + 1-line receipt when durable facts/preferences change (`memory_remember_fact`), priorities shift (`memory_upsert_focus`), lessons emerge (`memory_record_lesson`), or multi-step milestones finish (`memory_log_episode`), while keeping casual Q&A noise-free and enforcing `Wiki != Memory`.
3. **Bundled Check-In & Lifecycle Skill (`skills/companion-memory/SKILL.md`):**
   - On-demand procedures for Executive Check-Ins, Soul/tone switching, bi-temporal `ARCHIVE.md` search, and Petrov salience curation.

## Copy-Install to Any Host (Decoupled from `kits`)

Installing copies the self-contained plugin into your machine's permanent `~/.gemini/config/plugins/companion-memory/` directory so `kits` is never required at runtime:

```bash
# Linux / macOS
python3 mcp-packs/companion-memory/plugin/scripts/install_plugin.py

# Windows (PowerShell or CMD)
python mcp-packs\companion-memory\plugin\scripts\install_plugin.py
```

*(Prerequisite: register your `meta-broker` HTTP endpoint in `~/.gemini/config/mcp_config.json`, e.g. `agy mcp add meta-broker http://<broker-host>:8791/mcp`.)*
