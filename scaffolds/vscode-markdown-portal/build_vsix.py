#!/usr/bin/env python3
"""Pure-Python 3.11+ OPC `.vsix` packager & local installer for `vscode-markdown-portal` (zero Node/npm/vsce required)."""

from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

KIT_ROOT = Path(__file__).resolve().parent
EXT_DIR = KIT_ROOT / "extension"
DEFAULT_DIST_DIR = KIT_ROOT / "dist"

MIME_BY_EXT = {
    "vsixmanifest": "text/xml",
    "json": "application/json",
    "js": "application/javascript",
    "css": "text/css",
    "md": "text/markdown",
    "txt": "text/plain",
    "svg": "image/svg+xml",
    "png": "image/png",
}


def _read_package_json() -> dict:
    return json.loads((EXT_DIR / "package.json").read_text(encoding="utf-8"))


def _render_content_types_xml(extensions_seen: set[str]) -> str:
    exts = sorted(extensions_seen | {"vsixmanifest", "json"})
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
    ]
    for ext in exts:
        mime = MIME_BY_EXT.get(ext, "application/octet-stream")
        lines.append(f'  <Default Extension="{xml_escape(ext)}" ContentType="{xml_escape(mime)}" />')
    lines.append("</Types>\n")
    return "\n".join(lines)


def _render_vsixmanifest_xml(pkg: dict) -> str:
    publisher = xml_escape(str(pkg["publisher"]))
    name = xml_escape(str(pkg["name"]))
    version = xml_escape(str(pkg["version"]))
    display_name = xml_escape(str(pkg.get("displayName") or pkg["name"]))
    description = xml_escape(str(pkg.get("description") or ""))
    engine = xml_escape(str((pkg.get("engines") or {}).get("vscode") or "^1.85.0"))
    categories = xml_escape(",".join(pkg.get("categories") or ["Other"]))

    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<PackageManifest Version="2.0.0" '
        'xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011" '
        'xmlns:d="http://schemas.microsoft.com/developer/vsx-schema-design/2011">\n'
        "  <Metadata>\n"
        f'    <Identity Language="en-US" Id="{name}" Version="{version}" Publisher="{publisher}" />\n'
        f"    <DisplayName>{display_name}</DisplayName>\n"
        f'    <Description xml:space="preserve">{description}</Description>\n'
        f"    <Categories>{categories}</Categories>\n"
        "    <GalleryFlags>Public</GalleryFlags>\n"
        "    <Properties>\n"
        f'      <Property Id="Microsoft.VisualStudio.Code.Engine" Value="{engine}" />\n'
        '      <Property Id="Microsoft.VisualStudio.Code.ExtensionDependencies" Value="" />\n'
        '      <Property Id="Microsoft.VisualStudio.Code.ExtensionPack" Value="" />\n'
        '      <Property Id="Microsoft.VisualStudio.Code.ExtensionKind" Value="workspace" />\n'
        '      <Property Id="Microsoft.VisualStudio.Code.ExecutesCode" Value="true" />\n'
        "    </Properties>\n"
        "  </Metadata>\n"
        "  <Installation>\n"
        '    <InstallationTarget Id="Microsoft.VisualStudio.Code" />\n'
        "  </Installation>\n"
        "  <Dependencies />\n"
        "  <Assets>\n"
        '    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true" />\n'
        '    <Asset Type="Microsoft.VisualStudio.Services.Content.Details" Path="extension/README.md" Addressable="true" />\n'
        "  </Assets>\n"
        "</PackageManifest>\n"
    )


def build_vsix(output_path: Path | None = None) -> Path:
    pkg = _read_package_json()
    default_name = f"{pkg['name']}-{pkg['version']}.vsix"
    target = (output_path or (DEFAULT_DIST_DIR / default_name)).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    payload_files = sorted(
        [p for p in EXT_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts],
        key=lambda p: p.relative_to(EXT_DIR).as_posix(),
    )
    exts_seen: set[str] = set()
    for p in payload_files:
        suffix = p.suffix.lstrip(".").lower()
        if suffix:
            exts_seen.add(suffix)

    content_types_xml = _render_content_types_xml(exts_seen)
    manifest_xml = _render_vsixmanifest_xml(pkg)

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("extension.vsixmanifest", manifest_xml)
        for p in payload_files:
            rel_posix = p.relative_to(EXT_DIR).as_posix()
            zf.write(p, f"extension/{rel_posix}")

    return target


def install_extension_dir(extensions_root: Path | None = None) -> Path:
    pkg = _read_package_json()
    root = (extensions_root or (Path.home() / ".vscode" / "extensions")).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)

    folder_prefix = f"{pkg['publisher']}.{pkg['name']}-"
    for existing in root.iterdir():
        if existing.is_dir() and existing.name.startswith(folder_prefix):
            shutil.rmtree(existing)

    dest = root / f"{pkg['publisher']}.{pkg['name']}-{pkg['version']}"
    shutil.copytree(EXT_DIR, dest)
    (dest / ".vsixmanifest").write_text(_render_vsixmanifest_xml(pkg), encoding="utf-8", newline="\n")
    return dest


def main() -> int:
    parser = argparse.ArgumentParser(description="Build `.vsix` package (and optionally install) vscode-markdown-portal.")
    parser.add_argument("--output", default="", help="Custom output path for the built .vsix file.")
    parser.add_argument(
        "--install",
        action="store_true",
        help="Also copy directly into ~/.vscode/extensions (or --extensions-dir).",
    )
    parser.add_argument("--extensions-dir", default="", help="Custom VS Code extensions directory for --install.")
    args = parser.parse_args()

    out_path = Path(args.output) if args.output else None
    built = build_vsix(out_path)
    print(f"Built VSIX: {built} ({built.stat().st_size:,} bytes)")

    if args.install:
        ext_root = Path(args.extensions_dir) if args.extensions_dir else None
        installed = install_extension_dir(ext_root)
        print(f"Installed unpacked extension to: {installed}")
        print("Reload VS Code (`Developer: Reload Window`) to activate.")
    else:
        print("Install in VS Code via: Extensions (...) -> 'Install from VSIX...' -> select the .vsix file above")
        print("Or run with `--install` to copy directly into ~/.vscode/extensions/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
