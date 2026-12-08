"""Unit and JSON-RPC integration tests for `sdlc-portal` (Policy, Adapters, Installer, and MCP App Server)."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

PACK_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PACK_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ag_installer = _load_module("ag_install", PACK_ROOT / "hosts" / "antigravity" / "install.py")
vs_installer = _load_module("vs_install", PACK_ROOT / "hosts" / "vscode" / "install.py")

from portal_adapters import PortalStateStore, WorkspaceDocsAdapter, confine_path  # noqa: E402
from portal_mcp_runtime import file_uri_to_path_str  # noqa: E402
from portal_policy import (  # noqa: E402
    compute_stage_gate_audit,
    parse_markdown_sections,
    splice_markdown_section,
    validate_and_normalize_card,
)
from sdlc_portal_mcp_server import APP_URI, build_sdlc_portal_mcp_server  # noqa: E402
from sync_workspace import extract_workspace_from_payload  # noqa: E402


class TestPortalPolicy(unittest.TestCase):
    def test_splice_replace_and_append_preserves_neighbors_and_fences(self) -> None:
        initial = (
            "# System Architecture — Demo\n\n"
            "## Macro Architecture & Layer Rules\n\n"
            "```mermaid\n"
            "flowchart TD\n"
            "  %% ## Fake Heading Inside Fence\n"
            "  A --> B\n"
            "```\n\n"
            "## Verified External System Facts\n\n"
            "- Fact 1: Token expires in 60s.\n"
        )
        appended = splice_markdown_section(
            initial,
            schema_key="architecture",
            fallback_title="System Architecture",
            section_heading="Verified External System Facts",
            new_content="- Fact 2: Refresh at <= 10s remaining.",
            mode="append",
        )
        parsed = parse_markdown_sections(appended, "architecture", "System Architecture")
        self.assertIn("flowchart TD", parsed["values"][0])
        self.assertIn("- Fact 1: Token expires in 60s.", parsed["values"][4])
        self.assertIn("- Fact 2: Refresh at <= 10s remaining.", parsed["values"][4])

        replaced = splice_markdown_section(
            appended,
            schema_key="architecture",
            fallback_title="System Architecture",
            section_heading="Error Handling & Observability",
            new_content="- Never log raw secret tokens.",
            mode="replace",
        )
        parsed2 = parse_markdown_sections(replaced, "architecture", "System Architecture")
        self.assertEqual(parsed2["values"][3], "- Never log raw secret tokens.")
        self.assertIn("- Fact 2:", parsed2["values"][4])

    def test_validate_card_enforces_three_options_and_single_recommended(self) -> None:
        with self.assertRaises(ValueError):
            validate_and_normalize_card(
                {
                    "card_type": "review",
                    "doc_path": "docs/product.md",
                    "section_heading": "Problem Statement",
                    "title": "Too few options",
                    "message": "Only 2 options.",
                    "options": [
                        {"label": "A", "recommended": True, "rationale": "r1", "proposed_markdown": "m1"},
                        {"label": "B", "recommended": False, "rationale": "r2", "proposed_markdown": "m2"},
                    ],
                }
            )

        valid = validate_and_normalize_card(
            {
                "card_type": "spike_fact",
                "doc_path": "docs/architecture.md",
                "section_heading": "Verified External System Facts",
                "title": "Spike result",
                "message": "Confirmed behavior.",
                "options": [
                    {"label": "A", "recommended": True, "rationale": "r1", "proposed_markdown": "- f1"},
                    {"label": "B", "recommended": False, "rationale": "r2", "proposed_markdown": "- f2"},
                    {"label": "C", "recommended": False, "rationale": "r3", "proposed_markdown": "- f3"},
                ],
            }
        )
        self.assertEqual(valid["options"][0]["mode"], "append")

    def test_stage_gate_catches_open_and_stage3_leaks(self) -> None:
        docs = [
            {
                "id": "product",
                "title": "Product Vision & Scope",
                "path": "docs/product.md",
                "schema": "product",
                "values": ["Goal text", "Problem text", "Scope text", "Success text"],
            },
            {
                "id": "f01-ov",
                "title": "F01 Feature Overview",
                "path": "docs/features/F01-demo/feature-overview.md",
                "schema": "overview",
                "values": [
                    "As an admin, I want checks.",
                    "| # | Given | When | Then |\n|---|---|---|---|\n| 1 | a | b | c |",
                    "Included: checks in private/core/Helper.ps1",
                    "- [OPEN] Should duplicates fail?",
                ],
            },
        ]
        audit = compute_stage_gate_audit(docs, [])
        self.assertFalse(audit["all_passed"])
        by_id = {c["id"]: c for c in audit["checks"]}
        self.assertTrue(by_id["completeness"]["passed"])
        self.assertFalse(by_id["decisions"]["passed"])
        self.assertFalse(by_id["purity"]["passed"])


class TestMcpServerAndInstaller(unittest.TestCase):
    def test_end_to_end_scaffold_cards_ui_actions_and_stage_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            proj_dir = tmp_root / "demo-project"
            state_dir = tmp_root / "state"

            # Path traversal confinement check
            proj_dir.mkdir()
            with self.assertRaises(ValueError):
                confine_path(proj_dir, "../outside.md")

            srv = build_sdlc_portal_mcp_server(
                mode="standard",
                state_dir=state_dir,
                templates_dir=PACK_ROOT / "templates",
                ui_html_path=PACK_ROOT / "ui" / "portal.html",
            )

            # 1. Initialize & check tools/list + resources/read
            init_res = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            self.assertIsNotNone(init_res)
            tools_res = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
            tools_by_name = {t["name"]: t for t in tools_res["result"]["tools"]}
            self.assertIn("open_sdlc_portal", tools_by_name)
            self.assertEqual(
                tools_by_name["open_sdlc_portal"]["_meta"]["ui"]["resourceUri"],
                APP_URI,
            )
            # Side-Pane ONLY (`aux_pane`), zero global sidebar clutter
            entrypoints = tools_by_name["open_sdlc_portal"]["_meta"]["com.google.antigravity/ui"]["entrypoints"]
            self.assertEqual(entrypoints, [{"type": "aux_pane", "title": "SDLC Doc Portal"}])
            self.assertEqual(
                tools_by_name["sdlc_ui_action"]["_meta"]["ui"]["visibility"],
                ["app"],
            )

            res_read = srv.handle_jsonrpc(
                {"jsonrpc": "2.0", "id": 3, "method": "resources/read", "params": {"uri": APP_URI}}
            )
            contents = res_read["result"]["contents"][0]
            self.assertEqual(contents["mimeType"], "text/html;profile=mcp-app")
            self.assertIn("__MCP_EXT_APPS__", contents["text"])

            # 2. Scaffold project
            scaf = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "sdlc_scaffold_project",
                        "arguments": {
                            "project_path": str(proj_dir),
                            "project_name": "VaultClient",
                            "first_feature_slug": "approle-health",
                        },
                    },
                }
            )
            self.assertFalse(scaf["result"]["isError"])
            self.assertTrue((proj_dir / "docs" / "features" / "F01-approle-health" / "feature-overview.md").is_file())

            # 3. Post a spike_fact card and adopt (append) via sdlc_ui_action
            srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {
                        "name": "sdlc_ui_action",
                        "arguments": {
                            "action": "save_section",
                            "project_path": str(proj_dir),
                            "doc_path": "docs/architecture.md",
                            "section_heading": "Verified External System Facts",
                            "content": "- Existing fact A.",
                        },
                    },
                }
            )
            post = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {
                        "name": "sdlc_post_guidance_card",
                        "arguments": {
                            "project_path": str(proj_dir),
                            "card_type": "spike_fact",
                            "doc_path": "docs/architecture.md",
                            "section_heading": "Verified External System Facts",
                            "title": "AppRole lease TTL",
                            "message": "Confirmed lease_duration field.",
                            "options": [
                                {
                                    "label": "(Recommended) Option A",
                                    "recommended": True,
                                    "rationale": "Best default.",
                                    "mode": "append",
                                    "proposed_markdown": "- Appended spike fact B.",
                                },
                                {
                                    "label": "Option B",
                                    "recommended": False,
                                    "rationale": "Short.",
                                    "mode": "append",
                                    "proposed_markdown": "- Short B.",
                                },
                                {
                                    "label": "Option C",
                                    "recommended": False,
                                    "rationale": "Strict.",
                                    "mode": "append",
                                    "proposed_markdown": "- Strict B.",
                                },
                            ],
                        },
                    },
                }
            )
            card_id = post["result"]["structuredContent"]["card"]["id"]

            adopt = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {
                        "name": "sdlc_ui_action",
                        "arguments": {
                            "action": "adopt_option",
                            "project_path": str(proj_dir),
                            "card_id": card_id,
                            "option_index": 0,
                        },
                    },
                }
            )
            self.assertFalse(adopt["result"]["isError"])
            arch_disk = (proj_dir / "docs" / "architecture.md").read_text(encoding="utf-8")
            self.assertIn("- Existing fact A.", arch_disk)
            self.assertIn("- Appended spike fact B.", arch_disk)

            # 4. Verify workspace sync hook logic (new window switches; monorepo child subproject preserved)
            store = PortalStateStore(state_dir)
            monorepo = tmp_root / "monorepo"
            child_proj = monorepo / "sandbox" / "child-app"
            other_window = tmp_root / "standalone-repo"
            child_proj.mkdir(parents=True)
            other_window.mkdir(parents=True)

            self.assertEqual(
                extract_workspace_from_payload({"workspacePaths": [f"file://{monorepo}"]}),
                str(monorepo),
            )
            store.sync_workspace_root(monorepo)
            self.assertEqual(store.load()["active_project_path"], str(monorepo.resolve()))

            # User clicks into child_proj inside monorepo; next turn in monorepo preserves child_proj!
            store.remember_project(child_proj)
            store.sync_workspace_root(monorepo)
            self.assertEqual(store.load()["active_project_path"], str(child_proj.resolve()))

            # User opens a separate Antigravity window on standalone-repo -> switches immediately!
            store.sync_workspace_root(other_window)
            self.assertEqual(store.load()["active_project_path"], str(other_window.resolve()))

            # 5. Verify visual directory browser action
            browse_res = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {
                        "name": "sdlc_ui_action",
                        "arguments": {"action": "browse_dir", "browse_path": str(monorepo)},
                    },
                }
            )
            self.assertFalse(browse_res["result"]["isError"])
            b_info = browse_res["result"]["structuredContent"]["browser"]
            self.assertEqual(b_info["current_path"], str(monorepo.resolve()))
            self.assertTrue(any(d["name"] == "sandbox" for d in b_info["subdirs"]))

            # 6. Verify Antigravity host installer copies shared core + Antigravity hooks cleanly
            ag_dest = tmp_root / "installed-antigravity"
            ag_installer.install_antigravity_plugin(ag_dest)
            self.assertTrue((ag_dest / "plugin.json").is_file())
            self.assertTrue((ag_dest / "hooks.json").is_file())
            self.assertTrue((ag_dest / "mcp_config.json").is_file())
            self.assertFalse((ag_dest / "mcp.json").exists())
            self.assertTrue((ag_dest / "ui" / "portal.html").is_file())
            self.assertTrue((ag_dest / "scripts" / "run-workspace-sync.cmd").is_file())
            self.assertTrue((ag_dest / "scripts" / "sync_workspace.py").is_file())
            self.assertTrue((ag_dest / "skills" / "sdlc-portal" / "SKILL.md").is_file())

            # 7. Verify VS Code host installer stays isolated (no Antigravity hooks) + supports --workspace
            vs_dest = tmp_root / "installed-vscode"
            vs_repo = tmp_root / "work-repo"
            vs_res = vs_installer.install_vscode_plugin(vs_dest, workspace_dir=vs_repo)
            self.assertTrue((vs_dest / "plugin.json").is_file())
            self.assertTrue((vs_dest / "mcp.json").is_file())
            self.assertFalse((vs_dest / "hooks.json").exists())
            self.assertFalse((vs_dest / "mcp_config.json").exists())
            self.assertFalse((vs_dest / "scripts" / "sync_workspace.py").exists())
            self.assertTrue((vs_dest / "ui" / "portal.html").is_file())
            self.assertTrue((vs_dest / "skills" / "sdlc-portal" / "SKILL.md").is_file())

            vs_mcp = json.loads((vs_dest / "mcp.json").read_text(encoding="utf-8"))
            self.assertNotIn("$schema", vs_mcp)
            self.assertNotIn("cwd", vs_mcp["mcpServers"]["sdlc-portal"])
            self.assertNotIn("env", vs_mcp["mcpServers"]["sdlc-portal"])

            ws_mcp = json.loads(Path(vs_res["workspace_mcp_json"]).read_text(encoding="utf-8"))
            self.assertEqual(ws_mcp["servers"]["sdlc-portal"]["type"], "stdio")
            self.assertEqual(ws_mcp["servers"]["sdlc-portal"]["cwd"], "${workspaceFolder}")
            self.assertTrue(Path(vs_res["workspace_skill"]).is_file())

            # 8. Verify Windows/POSIX `file://` URI decoding and MCP `roots/list` workspace auto-binding
            self.assertEqual(
                file_uri_to_path_str("file:///c%3A/Users/demo/vscodedemo"),
                "c:/Users/demo/vscodedemo",
            )
            self.assertEqual(
                file_uri_to_path_str("file:///home/user/project"),
                "/home/user/project",
            )

            roots_proj = tmp_root / "vscode-roots-project"
            roots_proj.mkdir()
            srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 90,
                    "method": "initialize",
                    "params": {"capabilities": {"roots": {"listChanged": True}}},
                }
            )
            srv.handle_jsonrpc({"jsonrpc": "2.0", "method": "notifications/initialized"})
            outbound = srv.drain_outbound_requests()
            self.assertEqual(len(outbound), 1)
            self.assertEqual(outbound[0]["method"], "roots/list")

            srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": outbound[0]["id"],
                    "result": {"roots": [{"uri": f"file://{roots_proj}", "name": "vscode-roots-project"}]},
                }
            )
            self.assertEqual(store.load()["active_project_path"], str(roots_proj.resolve()))

            # 9. Verify theme persistence across `sdlc_ui_action(action="set_theme")` & dropped theme fallback
            self.assertEqual(store.load()["theme"], "dark-slate")
            for chosen_theme in ("midnight-blue", "paper-on-dark"):
                theme_res = srv.handle_jsonrpc(
                    {
                        "jsonrpc": "2.0",
                        "id": 91,
                        "method": "tools/call",
                        "params": {
                            "name": "sdlc_ui_action",
                            "arguments": {
                                "action": "set_theme",
                                "project_path": str(proj_dir),
                                "theme": chosen_theme,
                            },
                        },
                    }
                )
                self.assertFalse(theme_res["result"]["isError"])
                self.assertEqual(theme_res["result"]["structuredContent"]["theme"], chosen_theme)
                self.assertEqual(store.load()["theme"], chosen_theme)
            store.set_theme("warm-paper")
            self.assertEqual(store.load()["theme"], "dark-slate")


if __name__ == "__main__":
    unittest.main()
