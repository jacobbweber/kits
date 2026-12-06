"""Unit tests for the Knowledge Wiki Antigravity plugin installer and public-repo sanitization."""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KIT_ROOT = Path(__file__).resolve().parent.parent
KITS_REPO_ROOT = KIT_ROOT.parent.parent
PLUGIN_SCRIPTS_DIR = KIT_ROOT / "plugin" / "scripts"
if str(PLUGIN_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_SCRIPTS_DIR))

import install_plugin as inst  # noqa: E402


class TestInstallPlugin(unittest.TestCase):
    def test_derive_endpoint_from_desktop_url_and_preserve_auth_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "mcp_config.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "meta-broker": {
                                "url": "http://100.64.1.2:8791/mcp",
                                "headers": {"Authorization": "Bearer sample-secret"},
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {}, clear=True):
                url, headers = inst.derive_wiki_ui_endpoint(cfg_path, default_port=8795)
            self.assertEqual(url, "http://100.64.1.2:8795/mcp")
            self.assertEqual(headers, {"Authorization": "Bearer sample-secret"})

    def test_derive_endpoint_from_cli_server_url_and_ipv6_brackets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "mcp_config.json"
            cfg_path.write_text(
                json.dumps({"mcpServers": {"meta-broker": {"serverUrl": "http://[::1]:8791/mcp/"}}}),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {}, clear=True):
                url, headers = inst.derive_wiki_ui_endpoint(cfg_path, default_port=8795)
            self.assertEqual(url, "http://[::1]:8795/mcp")
            self.assertEqual(headers, {})

    def test_explicit_overrides_and_missing_config_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_cfg = Path(tmp) / "does_not_exist.json"
            with mock.patch.dict(os.environ, {}, clear=True):
                url, headers = inst.derive_wiki_ui_endpoint(missing_cfg)
            self.assertEqual(url, "http://127.0.0.1:8795/mcp")
            self.assertEqual(headers, {})

            with mock.patch.dict(
                os.environ,
                {"WIKI_UI_MCP_URL": "https://wiki.example.com/custom/mcp/", "BROKER_MCP_TOKEN": "env-tok"},
                clear=True,
            ):
                url_env, hdr_env = inst.derive_wiki_ui_endpoint(missing_cfg)
            self.assertEqual(url_env, "https://wiki.example.com/custom/mcp")
            self.assertEqual(hdr_env, {"Authorization": "Bearer env-tok"})

            url_flag, hdr_flag = inst.derive_wiki_ui_endpoint(
                missing_cfg,
                explicit_url="http://100.64.9.9:9000/mcp",
                explicit_token="flag-tok",
            )
            self.assertEqual(url_flag, "http://100.64.9.9:9000/mcp")
            self.assertEqual(hdr_flag, {"Authorization": "Bearer flag-tok"})

    def test_install_plugin_copies_bundle_and_keeps_source_mcp_config_generic(self) -> None:
        src_mcp_cfg = KIT_ROOT / "plugin" / "mcp_config.json"
        before_src = src_mcp_cfg.read_text(encoding="utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_mcp = tmp_path / "user_mcp_config.json"
            user_mcp.write_text(
                json.dumps({"mcpServers": {"meta-broker": {"url": "http://100.64.5.10:8791/mcp"}}}),
                encoding="utf-8",
            )
            dest_dir = tmp_path / "installed-plugin"
            with mock.patch.dict(os.environ, {}, clear=True):
                res = inst.install_plugin(dest_dir, mcp_config_path=user_mcp)

            self.assertEqual(Path(res["target_dir"]), dest_dir.resolve())
            self.assertEqual(res["endpoint_url"], "http://100.64.5.10:8795/mcp")
            self.assertTrue((dest_dir / "plugin.json").is_file())
            self.assertTrue((dest_dir / "assets" / "logo.svg").is_file())

            manifest = json.loads((dest_dir / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], "knowledge-wiki")
            self.assertEqual(manifest["logo"], "assets/logo.svg")

            stamped = json.loads((dest_dir / "mcp_config.json").read_text(encoding="utf-8"))
            self.assertEqual(stamped["mcpServers"]["ui"]["url"], "http://100.64.5.10:8795/mcp")

            # Source template in kits/ must remain untouched and generic
            self.assertEqual(src_mcp_cfg.read_text(encoding="utf-8"), before_src)
            src_parsed = json.loads(before_src)
            self.assertEqual(src_parsed["mcpServers"]["ui"]["url"], "http://127.0.0.1:8795/mcp")

            # Re-running the installed script in-place (`dest_dir/scripts/install_plugin.py`) must NOT self-delete `dest_dir`!
            import importlib.util

            installed_script = dest_dir / "scripts" / "install_plugin.py"
            spec = importlib.util.spec_from_file_location("installed_plugin_mod", installed_script)
            assert spec is not None and spec.loader is not None
            installed_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(installed_mod)
            rerun_res = installed_mod.install_plugin(dest_dir, explicit_url="http://100.64.8.8:8795/mcp")
            self.assertEqual(rerun_res["endpoint_url"], "http://100.64.8.8:8795/mcp")
            self.assertTrue((dest_dir / "plugin.json").is_file())
            self.assertTrue((dest_dir / "assets" / "logo.svg").is_file())
            restamped = json.loads((dest_dir / "mcp_config.json").read_text(encoding="utf-8"))
            self.assertEqual(restamped["mcpServers"]["ui"]["url"], "http://100.64.8.8:8795/mcp")

    def test_non_dict_mcp_config_json_falls_back_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for idx, payload in enumerate(("null", "[]", '"just-a-string"')):
                cfg = Path(tmp) / f"cfg_{idx}.json"
                cfg.write_text(payload, encoding="utf-8")
                with mock.patch.dict(os.environ, {}, clear=True):
                    url, headers = inst.derive_wiki_ui_endpoint(cfg)
                self.assertEqual(url, "http://127.0.0.1:8795/mcp")
                self.assertEqual(headers, {})

    def test_public_repo_sanitization_across_kit(self) -> None:
        local_host = socket.gethostname().strip().lower()
        local_home = Path.home().as_posix().lower()
        forbidden_tokens = [tok for tok in (local_host, local_home) if len(tok) >= 4]

        repo_readme = KITS_REPO_ROOT / "README.md"
        targets = [
            *[p for p in KIT_ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts],
            *([repo_readme] if repo_readme.is_file() else []),
        ]
        for file_path in targets:
            text = file_path.read_text(encoding="utf-8", errors="replace").lower()
            for tok in forbidden_tokens:
                self.assertNotIn(
                    tok,
                    text,
                    f"Public-repo sanitization failure: local identifier found in {file_path}",
                )


if __name__ == "__main__":
    unittest.main()
