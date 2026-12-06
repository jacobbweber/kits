"""Unit tests for UI-safe note reading (`read_note_for_ui`) and `wiki_ui_mcp_server`."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from wiki_engine import WikiEngine  # noqa: E402
from wiki_frontmatter import render_frontmatter  # noqa: E402
from wiki_manage import execute_wiki_action  # noqa: E402
import wiki_ui_mcp_server as ui_srv  # noqa: E402


class TestWikiUiMcpServer(unittest.TestCase):
    def _seed_warehouse(self, root: Path) -> tuple[Path, Path]:
        wiki_dir = root / "wiki"
        state_dir = root / ".state" / "knowledge-wiki"
        wk = WikiEngine(wiki_dir=wiki_dir, state_dir=state_dir)
        try:
            wk.ensure_warehouse()
            hub_dir = wiki_dir / "02_knowledge" / "architecture"
            hub_dir.mkdir(parents=True, exist_ok=True)

            hub_path = hub_dir / "system-hub.md"
            hub_meta = {
                "uid": "wk-20261205-000001",
                "title": "System Architecture Hub",
                "summary": "Map of Content for architecture notes.",
                "author": "user",
                "status": "active",
                "template": "concept-map-system-hub",
                "document_type": "hub",
                "domain": "architecture",
                "tags": ["architecture", "moc"],
                "ontology": ["system-topology"],
                "created_at": "2026-12-05T00:00:00Z",
                "updated_at": "2026-12-05T00:00:00Z",
                "last_verified_at": "2026-12-05T00:00:00Z",
                "review_after_days": 365,
            }
            hub_body = "# System Architecture Hub\n\n## Overview\nSee [[api-contracts#endpoints|API Contracts]].\n"
            hub_path.write_text(render_frontmatter(hub_meta, hub_body), encoding="utf-8")

            api_path = hub_dir / "api-contracts.md"
            api_meta = {
                "uid": "wk-20261205-000002",
                "title": "API Contracts Reference",
                "summary": "Core HTTP and RPC boundary contracts.",
                "author": "companion",
                "status": "active",
                "template": "standard-note",
                "document_type": "reference",
                "domain": "architecture",
                "tags": ["architecture", "api"],
                "ontology": ["system-topology"],
                "created_at": "2026-12-05T00:00:00Z",
                "updated_at": "2026-12-05T00:00:00Z",
                "last_verified_at": "2026-12-05T00:00:00Z",
                "review_after_days": 90,
            }
            api_body = "# API Contracts Reference\n\n## Endpoints\nClean black-box boundaries.\n"
            api_path.write_text(render_frontmatter(api_meta, api_body), encoding="utf-8")

            asset_path = wiki_dir / "03_resources" / "assets" / "diagram.png"
            asset_path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")

            wk.ensure_synced_index()
        finally:
            wk.close()
        return wiki_dir, state_dir

    def test_two_tool_contract_and_default_hub_landing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wiki_dir, state_dir = self._seed_warehouse(Path(tmp))
            srv = ui_srv.build_wiki_ui_mcp_server(wiki_dir=wiki_dir, state_dir=state_dir)

            t_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
            assert t_resp is not None
            tools = {t["name"]: t for t in t_resp["result"]["tools"]}
            self.assertEqual(set(tools.keys()), {"open_wiki", "wiki_ui_fetch"})

            open_meta = tools["open_wiki"]["_meta"]
            self.assertEqual(open_meta["ui"]["resourceUri"], "ui://knowledge-wiki/explorer.html")
            ep_types = [e["type"] for e in open_meta["com.google.antigravity/ui"]["entrypoints"]]
            self.assertEqual(ep_types, ["aux_pane", "global"])
            self.assertEqual(tools["wiki_ui_fetch"]["_meta"], {"ui": {"visibility": ["app"]}})

            # Manual launch passes `{}` -> selects the `hub` note in `02_knowledge/` and stays well under 1 MiB
            call_resp = srv.handle_jsonrpc(
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "open_wiki", "arguments": {}}}
            )
            assert call_resp is not None
            raw_bytes = len(json.dumps(call_resp).encode("utf-8"))
            self.assertLess(raw_bytes, 1024 * 1024)
            sc = call_resp["result"]["structuredContent"]
            self.assertTrue(sc["ok"])
            self.assertIsNotNone(sc["selected_note"])
            self.assertEqual(sc["selected_note"]["path"], "02_knowledge/architecture/system-hub.md")
            self.assertNotIn("uid:", sc["selected_note"]["body"])

    def test_anchor_stripping_backlinks_and_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wiki_dir, state_dir = self._seed_warehouse(Path(tmp))
            srv = ui_srv.build_wiki_ui_mcp_server(wiki_dir=wiki_dir, state_dir=state_dir)

            read_resp = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "wiki_ui_fetch",
                        "arguments": {"subaction": "read", "path": "api-contracts#endpoints"},
                    },
                }
            )
            assert read_resp is not None
            note = read_resp["result"]["structuredContent"]
            self.assertTrue(note["ok"])
            self.assertEqual(note["path"], "02_knowledge/architecture/api-contracts.md")
            self.assertEqual(note["anchor"], "endpoints")
            self.assertIn("02_knowledge/architecture/system-hub.md", note["backlinks"])
            self.assertEqual(note["frontmatter"]["domain"], "architecture")

            search_resp = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "wiki_ui_fetch",
                        "arguments": {"subaction": "search", "query": "black-box boundaries"},
                    },
                }
            )
            assert search_resp is not None
            s_data = search_resp["result"]["structuredContent"]
            self.assertTrue(s_data["ok"])
            hit_paths = [h["rel_path"] for h in s_data["hits"]]
            self.assertIn("02_knowledge/architecture/api-contracts.md", hit_paths)

    def test_ui_reads_do_not_contaminate_curation_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wiki_dir, state_dir = self._seed_warehouse(Path(tmp))
            # Stage an overlapping inbox note and open a curation session
            execute_wiki_action(
                "capture_inbox",
                wiki_dir=wiki_dir,
                state_dir=state_dir,
                title="API Contracts Update",
                content="Additional HTTP and RPC boundary contracts details.",
                domain="architecture",
                tags="architecture,api",
                ontology="system-topology",
            )
            insp = execute_wiki_action("inspect_graduation", wiki_dir=wiki_dir, state_dir=state_dir)
            self.assertTrue(insp["ok"])
            curation_id = insp["curation_id"]

            wk_before = WikiEngine(wiki_dir=wiki_dir, state_dir=state_dir)
            try:
                before_reads = json.loads(
                    wk_before.store.fetch_rows(
                        "SELECT read_paths_json FROM wiki_curation_sessions WHERE curation_id = ?",
                        (curation_id,),
                    )[0][0]
                )
            finally:
                wk_before.close()

            # Human browses both 02_knowledge notes in the UI server
            srv = ui_srv.build_wiki_ui_mcp_server(wiki_dir=wiki_dir, state_dir=state_dir)
            srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "open_wiki", "arguments": {"path": "api-contracts"}},
                }
            )
            srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {
                        "name": "wiki_ui_fetch",
                        "arguments": {"subaction": "read", "path": "02_knowledge/architecture/system-hub.md"},
                    },
                }
            )

            # Verify curation session `read_paths_json` is unchanged by human UI reads!
            wk = WikiEngine(wiki_dir=wiki_dir, state_dir=state_dir)
            try:
                rows = wk.store.fetch_rows(
                    "SELECT read_paths_json FROM wiki_curation_sessions WHERE curation_id = ?",
                    (curation_id,),
                )
                self.assertEqual(len(rows), 1)
                after_reads = json.loads(rows[0][0])
                self.assertEqual(after_reads, before_reads)
                self.assertNotIn("02_knowledge/architecture/api-contracts.md", after_reads)
                self.assertNotIn("02_knowledge/architecture/system-hub.md", after_reads)
            finally:
                wk.close()

    def test_security_traversal_missing_note_and_binary_asset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wiki_dir, state_dir = self._seed_warehouse(Path(tmp))
            srv = ui_srv.build_wiki_ui_mcp_server(wiki_dir=wiki_dir, state_dir=state_dir)

            # 1. Path traversal & absolute paths rejected on both wiki_ui_fetch and open_wiki
            for bad_path in ("../../etc/passwd", "/etc/passwd", "/system-hub", "C:\\Windows\\win.ini"):
                trav = srv.handle_jsonrpc(
                    {
                        "jsonrpc": "2.0",
                        "id": 7,
                        "method": "tools/call",
                        "params": {"name": "wiki_ui_fetch", "arguments": {"subaction": "read", "path": bad_path}},
                    }
                )
                assert trav is not None
                self.assertTrue(trav["result"]["isError"], f"Expected error for {bad_path}")
                self.assertFalse(trav["result"]["structuredContent"]["ok"], f"Expected ok=False for {bad_path}")

                open_bad = srv.handle_jsonrpc(
                    {
                        "jsonrpc": "2.0",
                        "id": 70,
                        "method": "tools/call",
                        "params": {"name": "open_wiki", "arguments": {"path": bad_path}},
                    }
                )
                assert open_bad is not None
                self.assertTrue(open_bad["result"]["isError"], f"Expected open_wiki error for {bad_path}")
                self.assertFalse(open_bad["result"]["structuredContent"]["ok"], f"Expected open_wiki ok=False for {bad_path}")

            # 2. Missing wikilink target returns clean ok=False
            missing = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {"name": "wiki_ui_fetch", "arguments": {"subaction": "read", "path": "missing-target"}},
                }
            )
            assert missing is not None
            self.assertTrue(missing["result"]["isError"])
            self.assertFalse(missing["result"]["structuredContent"]["ok"])

            # 3. Binary asset under 03_resources/assets/ returns clean asset card metadata
            asset = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 9,
                    "method": "tools/call",
                    "params": {
                        "name": "wiki_ui_fetch",
                        "arguments": {"subaction": "read", "path": "03_resources/assets/diagram.png"},
                    },
                }
            )
            assert asset is not None
            sc = asset["result"]["structuredContent"]
            self.assertTrue(sc["ok"])
            self.assertTrue(sc["is_asset"])
            self.assertEqual(sc["name"], "diagram.png")
            self.assertEqual(sc["suffix"], ".png")


if __name__ == "__main__":
    unittest.main()
