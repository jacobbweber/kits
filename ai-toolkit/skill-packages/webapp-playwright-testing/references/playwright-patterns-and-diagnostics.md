# Playwright Patterns, Locator Hierarchy & Browser Diagnostics

## 1. Cross-Platform Scratch Directory Pattern

Never hardcode `/tmp/...` (breaks on native Windows Python). Always derive a clean scratch folder via `tempfile`:

```python
from pathlib import Path
import tempfile

ARTIFACT_DIR = Path(tempfile.gettempdir()) / "pw-webapp-audit"
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
```

---

## 2. Resilient Locator Priority

Select elements using user-facing semantics so minor styling changes do not break scripts:

| Priority | Locator API | When to Use |
| :---: | :--- | :--- |
| **1** | `page.get_by_role("button", name="Create Project")` | Buttons, links, headings, dialogs, tabs, checkboxes. |
| **2** | `page.get_by_label("Email address")` | Form inputs associated with `<label>` or `aria-label`. |
| **3** | `page.get_by_placeholder("Search...")` / `get_by_text(...)` | Inputs without visible labels or distinct copy blocks. |
| **4** | `page.get_by_test_id("checkout-submit")` | Stable explicit test hooks (`data-testid`). |
| **5** | `page.locator("form#login button[type='submit']")` | Fallback only when semantic attributes are absent. |

---

## 3. Mandatory Telemetry Collector (Console, Uncaught Errors & 4xx/5xx)

Attach listeners **before** calling `page.goto(...)` so boot-time hydration errors and failed API fetches are captured:

```python
def attach_diagnostics(page) -> dict[str, list[str]]:
    diag: dict[str, list[str]] = {
        "console_errors": [],
        "page_errors": [],
        "failed_requests": [],
        "http_errors": [],
    }
    page.on(
        "console",
        lambda msg: diag["console_errors"].append(f"[{msg.type}] {msg.text}")
        if msg.type == "error"
        else None,
    )
    page.on("pageerror", lambda err: diag["page_errors"].append(str(err)))
    page.on(
        "requestfailed",
        lambda req: diag["failed_requests"].append(f"{req.method} {req.url} -> {req.failure}"),
    )
    page.on(
        "response",
        lambda res: diag["http_errors"].append(f"HTTP {res.status} {res.request.method} {res.url}")
        if res.status >= 400
        else None,
    )
    return diag
```

---

## 4. Responsive Viewport & Overflow Audit

Catch mobile clipping and horizontal scroll regressions in 15 lines:

```python
VIEWPORTS = [
    ("desktop", 1440, 900),
    ("tablet", 768, 1024),
    ("mobile", 390, 844),
]

for label, width, height in VIEWPORTS:
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(200)  # allow CSS media-query reflow
    overflow_px = page.evaluate(
        "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    page.screenshot(path=str(ARTIFACT_DIR / f"viewport-{label}.png"), full_page=True)
    if overflow_px > 0:
        print(f"WARN [{label} {width}x{height}]: Horizontal overflow of {overflow_px}px detected")
```

---

## 5. Custom Headers, Auth State & Environment Knobs

- **Custom Auth / Bypass Headers:** Read optional headers from env vars (`PW_EXTRA_HEADERS='{"Authorization":"Bearer ..."}'`) and pass `browser.new_context(extra_http_headers=...)` so tokens are never hardcoded in script files.
- **SSE / WebSocket Apps Where `networkidle` Never Settles:** If a page holds open a long-polling or SSE stream, `wait_for_load_state("networkidle")` will time out. Use `page.goto(url, wait_until="domcontentloaded")` followed immediately by `page.get_by_role(...).wait_for(state="visible", timeout=15_000)`.
- **First-Time Browser Install Check:** If Chromium is missing, run `python -m playwright install chromium`.
