# Webapp Playwright Testing (`webapp-playwright-testing`)

A cross-platform **live browser verification, UI reconnaissance, and multi-server Playwright toolkit** for testing local web applications cleanly across Windows, macOS, and Linux.

---

## Why This Skill Exists

Ad-hoc browser automation scripts frequently create three headaches:
1. **Orphaned Server Processes:** Spawning `npm run dev` with `shell=True` and calling `.terminate()` leaves orphaned `node`/`vite` child processes holding ports open—especially on Windows.
2. **Blind Selector Guessing & Hydration Races:** Scraping SPAs before `networkidle` or guessing brittle CSS selectors before inspecting the live rendered DOM.
3. **Silent Browser Failures & Repo Clutter:** Missing uncaught `pageerror` / HTTP `500` API responses while littering the git workspace with temporary screenshots and scripts.

`webapp-playwright-testing` combines **port auto-detection**, **process-tree-safe multi-server orchestration (`with_server.py`)**, **Reconnaissance-Then-Action DOM discovery**, and **automatic console/network error capture**.

---

## Package Contents

```text
webapp-playwright-testing/
├── README.md                                            # Overview, CLI usage, installation & helper prompts
├── SKILL.md                                             # Self-contained 4-step Playwright verification skill (<= 150 lines)
├── references/
│   └── playwright-patterns-and-diagnostics.md           # Temp-dir hygiene, semantic locators, telemetry & viewport sweeps
├── scripts/
│   └── with_server.py                                   # Port detector + Windows/POSIX process-tree multi-server wrapper
└── examples/
    └── recon_and_audit.py                               # Ready-to-run DOM reconnaissance, overflow & error-audit script
```

---

## Prerequisites & Quick CLI Usage

Requires Python 3 and Playwright (`pip install playwright && python -m playwright install chromium`):

```bash
# 1. Detect already-running localhost dev servers
python scripts/with_server.py --detect-ports

# 2. Boot a local dev server, run DOM/error reconnaissance, and kill the entire server tree on exit
python scripts/with_server.py \
  --server "npm run dev" --port 5173 \
  -- python examples/recon_and_audit.py
```

---

## Installation

Copy `webapp-playwright-testing/` into your target environment (zero `.prompt.md` shims required):

- **`.agents`-compatible tools (Antigravity, etc.):** `.agents/skills/webapp-playwright-testing/` or `~/.agents/skills/webapp-playwright-testing/`
- **VS Code / GitHub Copilot:** `.github/skills/webapp-playwright-testing/`
- **Cursor / Claude Code / Codex:** `.cursor/skills/webapp-playwright-testing/`, `.claude/skills/webapp-playwright-testing/`, or `.codex/skills/webapp-playwright-testing/`

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/webapp-playwright-testing` or paste directly into chat:

- **Recon & Smoke Audit of a Local App:**
  `"Use webapp-playwright-testing to start our dev server, run DOM/error reconnaissance, check desktop and mobile viewports for overflow, and report any console or HTTP errors."`
- **Verify an End-to-End Interactive Flow:**
  `"Use webapp-playwright-testing with with_server.py to test the [login / form submission / filter] flow end-to-end without leaving scratch files in the repo."`
