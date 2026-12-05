---
name: webapp-playwright-testing
description: >-
  Live browser verification, UI reconnaissance, and local dev-server testing
  using Python Playwright. Use when starting or detecting local frontend/backend
  servers to verify rendered DOM state, test interactive forms or auth flows,
  capture console exceptions and failed network requests, check responsive
  viewports, or debug flaky web application behavior.
user-invocable: true
---

# Webapp Playwright Testing (`webapp-playwright-testing`)

## Core Purpose
Verify live web applications deterministically with **Python Playwright**—managing multi-server startup/teardown cleanly, discovering rendered selectors before acting, and capturing silent browser console or network failures without cluttering the project repository.

---

## Hard Hygiene & Execution Locks
- **Keep Scratch Artifacts Out of Git:** Write ad-hoc Playwright scripts and diagnostic screenshots into a subdirectory under Python's `tempfile.gettempdir()`—never hardcode POSIX-only `/tmp` paths and never drop scratch files into the project root unless explicitly asked to add permanent E2E tests.
- **Zero Orphaned Dev Servers:** When starting local servers for a test run, always wrap execution with `scripts/with_server.py` so the entire server process tree (`node`, `vite`, `uvicorn`, etc.) is terminated cleanly on Windows, macOS, and Linux.
- **Hydration Before Inspection:** Never scrape DOM selectors immediately after `page.goto()` on single-page apps. Wait for `page.wait_for_load_state("networkidle")` or a concrete root UI locator before inspecting or clicking.
- **Always Record Browser Telemetry:** Attach `page.on("console")`, `page.on("pageerror")`, and `page.on("requestfailed")` listeners on every diagnostic run so uncaught JS exceptions and HTTP `4xx`/`5xx` API failures are never missed.

---

## Approach Decision Tree

```text
Target Web Task
├── 1. Static local HTML file?
│      └── Inspect HTML source directly → open via Path.resolve().as_uri() in Playwright.
└── 2. Dynamic web app (SPA / SSR / API-backed)?
       ├── Check running local servers first:
       │     python scripts/with_server.py --detect-ports
       ├── Server already running on target port?
       │     └── Run Reconnaissance-Then-Action script directly against TARGET_URL.
       └── Server NOT running (needs 1 or more dev servers)?
             └── Wrap Playwright run with scripts/with_server.py (--server / --port).
```

---

## Four-Step Verification Protocol

### 1. Detect or Orchestrate Dev Servers
Run `--help` first, then either probe active local ports or wrap server lifecycle automatically:

```bash
# Probe common localhost dev ports (3000, 5173, 8000, etc.)
python scripts/with_server.py --detect-ports

# Single frontend server + Playwright check
python scripts/with_server.py \
  --server "npm run dev" --port 5173 \
  -- python "<temp_script_path>"

# Backend + Frontend multi-server stack with working directories
python scripts/with_server.py \
  --server "python -m uvicorn app:app --port 8000" --port 8000 --cwd backend \
  --server "npm run dev -- --port 5173" --port 5173 --cwd frontend \
  -- python "<temp_script_path>"
```

### 2. Reconnaissance-Then-Action *(Never Guess Selectors Blind)*
When testing an unfamiliar page, run [`examples/recon_and_audit.py`](./examples/recon_and_audit.py) (or follow [`references/playwright-patterns-and-diagnostics.md`](./references/playwright-patterns-and-diagnostics.md)) to inspect the live rendered state first:
1. Navigate to `TARGET_URL` and wait for `networkidle`.
2. Inventory visible interactive elements (`button`, `a`, `input`, `select`, `[role=...]`) and capture a baseline screenshot.
3. Prefer resilient accessible locators (`get_by_role`, `get_by_label`, `get_by_test_id`) over brittle CSS nth-child chains.

### 3. Execute Targeted Flows & Viewport Checks
Write a focused synchronous script (`from playwright.sync_api import sync_playwright`, headless by default unless the user asks for visible `headless=False` debugging):
- Parameterize `TARGET_URL = os.environ.get("TARGET_URL", "http://127.0.0.1:5173")`.
- Assert user-visible outcomes (URL transitions, toast/alert messages, table row counts, HTTP response statuses) rather than `time.sleep()` delays.
- When verifying layout or responsive behavior, sweep Desktop (`1440x900`), Tablet (`768x1024`), and Mobile (`390x844`) and check `document.documentElement.scrollWidth <= window.innerWidth` to catch horizontal overflow bugs.

### 4. Report Evidence Cleanly
Summarize what passed or failed with concrete evidence:
- **Verified Flows:** Exact user actions and assertions passed.
- **Console / Network Telemetry:** Count and details of any `pageerror`, `console.error`, `requestfailed`, or `HTTP >= 400` API responses.
- **Artifacts:** Clickable paths to any captured screenshots saved in the temp output directory.
