#!/usr/bin/env python3
"""Pure-Python 3.12+ bundler producing self-contained `ui/explorer.html` with zero Node/npm dependency."""

from __future__ import annotations

import re
from pathlib import Path

UI_DIR = Path(__file__).resolve().parent
VENDOR_MJS = UI_DIR / "vendor" / "ext-apps-with-deps.mjs"
APP_CSS = UI_DIR / "app.css"
APP_MJS = UI_DIR / "app.mjs"
DEFAULT_OUTPUT = UI_DIR / "explorer.html"

_EXPORT_BLOCK_RE = re.compile(r"\bexport\s*\{([^}]+)\}\s*;?\s*$")
_IMPORT_VENDOR_RE = re.compile(
    r'import\s*\{([^}]+)\}\s*from\s*["\']\./vendor/ext-apps-with-deps\.mjs["\']\s*;?',
    re.MULTILINE,
)


def _wrap_vendor_iife(vendor_js: str) -> str:
    """Convert trailing `export{local as exported,...}` into an isolated scope returning `{exported: local}`."""
    trimmed = vendor_js.strip()
    match = _EXPORT_BLOCK_RE.search(trimmed)
    if not match:
        raise ValueError("Vendored ext-apps-with-deps.mjs is missing trailing `export { ... }` statement.")
    body = trimmed[: match.start()].rstrip()
    mappings: list[str] = []
    for raw_pair in match.group(1).split(","):
        pair = raw_pair.strip()
        if not pair:
            continue
        if " as " in pair:
            local_name, exported_name = [p.strip() for p in pair.split(" as ", 1)]
            mappings.append(f"{exported_name}: {local_name}")
        else:
            mappings.append(pair)
    return "const __MCP_EXT_APPS__ = (() => {\n" + body + "\nreturn {" + ", ".join(mappings) + "};\n})();"


def _prepare_app_js(app_js: str) -> str:
    """Replace relative vendor import with destructuring from `__MCP_EXT_APPS__` and strip top-level `export `."""
    if not _IMPORT_VENDOR_RE.search(app_js):
        raise ValueError("ui/app.mjs must import from './vendor/ext-apps-with-deps.mjs'.")
    replaced = _IMPORT_VENDOR_RE.sub(lambda m: f"const {{{m.group(1)}}} = __MCP_EXT_APPS__;", app_js, count=1)
    replaced = re.sub(r"^export\s+(?=(?:async\s+)?function\b|const\b|let\b)", "", replaced, flags=re.MULTILINE)
    return replaced


def _escape_inline_tag_close(code: str, tag_name: str) -> str:
    """Prevent literal `</script` or `</style` sequences inside strings/regexes from closing HTML tags early."""
    return re.sub(rf"</({re.escape(tag_name)})", r"<\/\1", code, flags=re.IGNORECASE)


def build_explorer_html(output_path: Path | None = DEFAULT_OUTPUT) -> str:
    """Assemble and optionally write the single-file `explorer.html` MCP App resource."""
    css_raw = _escape_inline_tag_close(APP_CSS.read_text(encoding="utf-8"), "style")
    vendor_wrapped = _wrap_vendor_iife(VENDOR_MJS.read_text(encoding="utf-8"))
    app_prepared = _prepare_app_js(APP_MJS.read_text(encoding="utf-8"))
    combined_js = _escape_inline_tag_close(f"{vendor_wrapped}\n\n{app_prepared}\n", "script")

    html = (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        "  <title>Knowledge Wiki</title>\n"
        "  <style>\n"
        f"{css_raw}\n"
        "  </style>\n"
        "</head>\n"
        "<body>\n"
        '  <div id="app"></div>\n'
        '  <script type="module">\n'
        f"{combined_js}"
        "  </script>\n"
        "</body>\n"
        "</html>\n"
    )
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html, encoding="utf-8", newline="\n")
    return html


if __name__ == "__main__":
    out = build_explorer_html(DEFAULT_OUTPUT)
    print(f"Built {DEFAULT_OUTPUT} ({len(out.encode('utf-8')):,} bytes)")
