#!/usr/bin/env python3
"""
Reusable Reconnaissance-and-Audit Playwright script.

Navigates to TARGET_URL, captures console/page/HTTP errors, inventories interactive
DOM elements (buttons, links, inputs), checks desktop & mobile horizontal overflow,
and saves screenshots + JSON report into OS temp storage.

Usage:
    TARGET_URL=http://127.0.0.1:5173 python examples/recon_and_audit.py
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright


def run_recon(target_url: str) -> int:
    out_dir = Path(tempfile.gettempdir()) / "pw-webapp-audit"
    out_dir.mkdir(parents=True, exist_ok=True)

    diagnostics: dict[str, list[str]] = {
        "console_errors": [],
        "page_errors": [],
        "failed_requests": [],
        "http_errors": [],
    }

    headless = os.environ.get("HEADLESS", "true").lower() != "false"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        page.on(
            "console",
            lambda msg: diagnostics["console_errors"].append(msg.text) if msg.type == "error" else None,
        )
        page.on("pageerror", lambda err: diagnostics["page_errors"].append(str(err)))
        page.on(
            "requestfailed",
            lambda req: diagnostics["failed_requests"].append(f"{req.method} {req.url} ({req.failure})"),
        )
        page.on(
            "response",
            lambda res: diagnostics["http_errors"].append(f"HTTP {res.status} {res.url}")
            if res.status >= 400
            else None,
        )

        page.goto(target_url, wait_until="domcontentloaded", timeout=30_000)
        try:
            page.wait_for_load_state("networkidle", timeout=10_000)
        except Exception:
            pass  # Apps with live SSE/WebSocket streams may stay active; continue safely

        title = page.title()
        desktop_shot = out_dir / "desktop-1440x900.png"
        page.screenshot(path=str(desktop_shot), full_page=True)

        elements = page.evaluate(
            """() => {
                const pick = (sel) => Array.from(document.querySelectorAll(sel))
                    .filter(el => el.offsetParent !== null)
                    .slice(0, 30)
                    .map(el => ({
                        tag: el.tagName.toLowerCase(),
                        role: el.getAttribute('role') || '',
                        text: (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').trim().slice(0, 80),
                        id: el.id || '',
                        name: el.getAttribute('name') || '',
                        type: el.getAttribute('type') || ''
                    }));
                return {
                    buttons: pick('button, [role="button"], input[type="submit"]'),
                    links: pick('a[href]'),
                    inputs: pick('input:not([type="hidden"]), textarea, select')
                };
            }"""
        )

        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(200)
        mobile_overflow = page.evaluate(
            "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
        )
        mobile_shot = out_dir / "mobile-390x844.png"
        page.screenshot(path=str(mobile_shot), full_page=True)

        browser.close()

    report = {
        "url": target_url,
        "title": title,
        "mobile_horizontal_overflow_px": mobile_overflow,
        "interactive_elements": elements,
        "diagnostics": diagnostics,
        "screenshots": [str(desktop_shot), str(mobile_shot)],
    }
    report_path = out_dir / "recon-report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Title: {title}")
    print(f"Buttons: {len(elements['buttons'])} | Links: {len(elements['links'])} | Inputs: {len(elements['inputs'])}")
    print(f"Mobile overflow (px): {mobile_overflow}")
    print(f"Errors -> pageerror: {len(diagnostics['page_errors'])}, console.error: {len(diagnostics['console_errors'])}, HTTP>=400: {len(diagnostics['http_errors'])}")
    print(f"Saved report: {report_path}")
    return 1 if diagnostics["page_errors"] else 0


if __name__ == "__main__":
    url = os.environ.get("TARGET_URL", "http://127.0.0.1:5173")
    raise SystemExit(run_recon(url))
