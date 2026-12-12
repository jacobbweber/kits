"""Unit tests for the self-contained Knowledge Wiki Explorer MCP App bundle (`ui/`)."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

UI_DIR = Path(__file__).resolve().parent.parent / "ui"
SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
for p in (UI_DIR, SCRIPTS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import build_ui  # noqa: E402
import wiki_ui_mcp_server as ui_srv  # noqa: E402


class TestWikiUiBundle(unittest.TestCase):
    def test_build_explorer_html_is_self_contained_and_deterministic(self) -> None:
        html_out = build_ui.build_explorer_html(output_path=None)
        disk_path = UI_DIR / "explorer.html"
        self.assertTrue(disk_path.is_file(), "ui/explorer.html must exist on disk")
        self.assertEqual(html_out, disk_path.read_text(encoding="utf-8"))

        raw_size = len(html_out.encode("utf-8"))
        self.assertGreater(raw_size, 50_000)
        self.assertLess(raw_size, 10 * 1024 * 1024)

        # Strict CSP default-src 'none' compliance: no external scripts, stylesheets, CSS url(http...), or fetch()
        style_block = re.search(r"<style>(.*?)</style>", html_out, re.DOTALL)
        self.assertIsNotNone(style_block)
        assert style_block is not None
        self.assertIsNone(re.search(r"<script\b[^>]*\bsrc\s*=", html_out, re.IGNORECASE))
        self.assertIsNone(re.search(r"<link\b[^>]*\bhref\s*=", html_out, re.IGNORECASE))
        self.assertIsNone(re.search(r"url\(\s*['\"]?https?:", style_block.group(1), re.IGNORECASE))
        self.assertIsNone(re.search(r"\bfetch\s*\(", (UI_DIR / "app.mjs").read_text(encoding="utf-8")))

        # Exactly one `<script type="module">` and one closing `</script>` so embedded JS never terminates early
        self.assertEqual(len(re.findall(r"<script\b", html_out, re.IGNORECASE)), 1)
        self.assertEqual(len(re.findall(r"</script\s*>", html_out, re.IGNORECASE)), 1)

    def test_app_source_enforces_lifecycle_metadata_default_off_and_security_guards(self) -> None:
        app_js = (UI_DIR / "app.mjs").read_text(encoding="utf-8")

        # 1. Handlers registered BEFORE `await app.connect()`
        idx_input = app_js.find("app.ontoolinput")
        idx_result = app_js.find("app.ontoolresult")
        idx_theme = app_js.find("app.onhostcontextchanged")
        idx_connect = app_js.find("app.connect(")
        self.assertGreater(idx_input, 0)
        self.assertGreater(idx_result, 0)
        self.assertGreater(idx_theme, 0)
        self.assertGreater(idx_connect, max(idx_input, idx_result, idx_theme))

        # 2. Metadata toggle defaults strictly to OFF (`metadataOpen: false` + `Metadata: Off` label)
        self.assertIn("metadataOpen: false", app_js)
        self.assertIn("Metadata: Off", app_js)
        self.assertIn("Metadata: On", app_js)

        # 3. Default expanded folders: 01_inbox and 02_knowledge
        self.assertIn('"01_inbox"', app_js)
        self.assertIn('"02_knowledge"', app_js)

        # 4. Capability-gated Attach (`updateModelContext`) + safe external link opening (`openLink`)
        self.assertIn("updateModelContext", app_js)
        self.assertIn("openLink", app_js)

        # 5. HTML escaping & unsafe URL scheme blocking (`javascript:`, `data:`) + wikilink parsing
        self.assertIn("escapeHtml", app_js)
        self.assertIn("sanitizeHref", app_js)
        self.assertIn("parseWikilink", app_js)

    def test_table_row_splitter_preserves_piped_wikilinks_code_spans_and_escaped_pipes(self) -> None:
        app_js = (UI_DIR / "app.mjs").read_text(encoding="utf-8")
        # Must NOT use naive `trimmed.split("|")` which corrupts `[[note|Label]]` and `` `a | b` `` inside GFM tables
        self.assertNotIn('trimmed.split("|")', app_js)
        self.assertIn("inWikilink", app_js)
        self.assertIn("inBacktick", app_js)

    def test_mcp_server_serves_built_explorer_html_with_mcp_app_mime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            srv = ui_srv.build_wiki_ui_mcp_server(
                wiki_dir=root / "wiki",
                state_dir=root / ".state",
                ui_html_path=UI_DIR / "explorer.html",
            )
            resp = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "resources/read",
                    "params": {"uri": "ui://knowledge-wiki/explorer.html"},
                }
            )
            assert resp is not None
            item = resp["result"]["contents"][0]
            self.assertEqual(item["mimeType"], "text/html;profile=mcp-app")
            self.assertEqual(item["_meta"], {"ui": {"prefersBorder": False}})
            self.assertEqual(item["text"], (UI_DIR / "explorer.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
