"""Unit and real VS Code CLI integration tests for `build_vsix.py`."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
BUILDER_PATH = KIT_ROOT / "build_vsix.py"


def _load_builder():
    spec = importlib.util.spec_from_file_location("build_vsix", BUILDER_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _find_vscode_cli() -> Path | None:
    server_glob = sorted(Path.home().glob(".vscode-server/cli/servers/*/server/bin/code-server"))
    if server_glob:
        return server_glob[-1]
    return None


class TestVsixPackaging(unittest.TestCase):
    def test_builds_valid_opc_vsix_and_installs_cleanly(self) -> None:
        builder = _load_builder()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            vsix_path = tmp_dir / "vscode-markdown-portal-1.0.0.vsix"
            built = builder.build_vsix(vsix_path)
            self.assertEqual(built, vsix_path)
            self.assertTrue(vsix_path.is_file())

            with zipfile.ZipFile(vsix_path, "r") as zf:
                names = set(zf.namelist())
                for name in names:
                    self.assertNotIn("\\", name, "ZIP entries must use POSIX forward slashes")
                self.assertIn("[Content_Types].xml", names)
                self.assertIn("extension.vsixmanifest", names)
                self.assertIn("extension/package.json", names)
                self.assertIn("extension/extension.js", names)
                self.assertIn("extension/slicer.js", names)
                self.assertIn("extension/media/reader.css", names)
                self.assertIn("extension/media/reader.js", names)

                pkg = json.loads(zf.read("extension/package.json").decode("utf-8"))
                self.assertEqual(pkg["name"], "vscode-markdown-portal")
                self.assertEqual(pkg["publisher"], "kits-local")

                manifest_xml = zf.read("extension.vsixmanifest").decode("utf-8")
                root = ET.fromstring(manifest_xml)
                self.assertIn("http://schemas.microsoft.com/developer/vsx-schema/2011", root.tag)

            # Direct directory installer mode
            ext_root = tmp_dir / "extensions"
            installed_dir = builder.install_extension_dir(ext_root)
            self.assertTrue((installed_dir / "package.json").is_file())
            self.assertTrue((installed_dir / "extension.js").is_file())

            # Real VS Code CLI VSIX validation & install test when code-server is present
            cli = _find_vscode_cli()
            if cli is not None:
                cli_ext_dir = tmp_dir / "vscode-cli-exts"
                cli_data_dir = tmp_dir / "vscode-cli-data"
                cli_ext_dir.mkdir()
                cli_data_dir.mkdir()
                proc = subprocess.run(
                    [
                        str(cli),
                        "--extensions-dir",
                        str(cli_ext_dir),
                        "--user-data-dir",
                        str(cli_data_dir),
                        "--install-extension",
                        str(vsix_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                combined = f"{proc.stdout}\n{proc.stderr}"
                self.assertEqual(proc.returncode, 0, f"VS Code VSIX install failed:\n{combined}")
                self.assertTrue(
                    (cli_ext_dir / "kits-local.vscode-markdown-portal-1.0.0" / "package.json").is_file(),
                    f"Expected installed folder inside {cli_ext_dir}; output:\n{combined}",
                )


if __name__ == "__main__":
    unittest.main()
