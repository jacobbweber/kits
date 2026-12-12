#!/usr/bin/env python3
"""
Zero-dependency Python validation and regression suite for sdlc-skill-framework.

Run from anywhere:
    python tests/validate_framework.py -v
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
VALIDATE_CANVAS = SKILLS_DIR / "sdlc-design-canvas" / "scripts" / "validate_canvas.py"

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---", re.DOTALL)
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")

FORBIDDEN_HARNESS_OR_BROKEN_TOKENS = (
    ".claude-plugin",
    ".antigravity-plugin",
    ".cursor-plugin",
    "../sdlc-",
    "../work-breakdown/",
)


def parse_frontmatter(text: str) -> dict[str, str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        raise AssertionError("Missing or malformed YAML frontmatter block")
    fields: dict[str, str] = {}
    current_key: str | None = None
    buf: list[str] = []
    for line in match.group(1).splitlines():
        key_match = re.match(r"^([a-zA-Z0-9_-]+):\s*(.*)$", line)
        if key_match and not line.startswith((" ", "\t")):
            if current_key is not None:
                fields[current_key] = " ".join(buf).strip()
            current_key = key_match.group(1)
            val = key_match.group(2).strip()
            buf = [] if val in (">-", ">", "|", "|-") else [val]
        elif current_key is not None and line.startswith((" ", "\t")):
            buf.append(line.strip())
    if current_key is not None:
        fields[current_key] = " ".join(buf).strip()
    return fields


class FrameworkIntegrityTests(unittest.TestCase):
    def test_all_skills_have_valid_frontmatter_and_neutral_paths(self) -> None:
        skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
        self.assertGreaterEqual(len(skill_dirs), 13)

        for skill_dir in skill_dirs:
            skill_md = skill_dir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing SKILL.md in {skill_dir.name}")
            raw = skill_md.read_text(encoding="utf-8")
            fm = parse_frontmatter(raw)
            self.assertEqual(
                fm.get("name"),
                skill_dir.name,
                f"Frontmatter 'name' must match directory '{skill_dir.name}'",
            )
            desc = fm.get("description", "")
            self.assertGreaterEqual(
                len(desc),
                30,
                f"Description too short in {skill_dir.name}",
            )
            self.assertLessEqual(
                len(desc),
                500,
                f"Description exceeds 500 chars in {skill_dir.name} ({len(desc)} chars)",
            )
            for forbidden in FORBIDDEN_HARNESS_OR_BROKEN_TOKENS:
                self.assertNotIn(
                    forbidden,
                    raw,
                    f"Forbidden token '{forbidden}' found in {skill_md.relative_to(ROOT)}",
                )

    def test_root_docs_are_harness_neutral_and_link_cleanly(self) -> None:
        md_files = [ROOT / "README.md", ROOT / "instructions.md"]
        md_files.extend(sorted(SKILLS_DIR.rglob("*.md")))

        for md_file in md_files:
            raw = md_file.read_text(encoding="utf-8")
            for forbidden in FORBIDDEN_HARNESS_OR_BROKEN_TOKENS:
                self.assertNotIn(
                    forbidden,
                    raw,
                    f"Forbidden token '{forbidden}' found in {md_file.relative_to(ROOT)}",
                )

            # Template files contain example links relative to a target project's docs/ folder
            if md_file.name.endswith(".template.md"):
                continue

            # Strip fenced code blocks and inline code spans before inspecting markdown links
            prose = FENCED_CODE_RE.sub("", raw)
            prose = INLINE_CODE_RE.sub("", prose)
            for match in MD_LINK_RE.finditer(prose):
                target = match.group(1).strip()
                if (
                    not target
                    or target.startswith("#")
                    or target.startswith(("http://", "https://", "mailto:"))
                ):
                    continue
                rel_path = target.split("#", 1)[0]
                if not rel_path:
                    continue
                resolved = (md_file.parent / rel_path).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken relative markdown link '{target}' in {md_file.relative_to(ROOT)}",
                )

    def test_cross_doc_catalog_parity(self) -> None:
        skill_names = sorted(p.name for p in SKILLS_DIR.iterdir() if p.is_dir())
        readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
        instructions_text = (ROOT / "instructions.md").read_text(encoding="utf-8")
        blueprint_text = (ROOT / "sdlc-blueprint.html").read_text(encoding="utf-8")

        for name in skill_names:
            self.assertIn(name, readme_text, f"{name} missing from README.md")
            self.assertIn(name, instructions_text, f"{name} missing from instructions.md")
            self.assertIn(name, blueprint_text, f"{name} missing from sdlc-blueprint.html")


class CanvasValidatorRegressionTests(unittest.TestCase):
    def _run_validator(self, path: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATE_CANVAS), str(path), "--strict"],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_valid_obsidian_canvas_passes_strict(self) -> None:
        payload = {
            "nodes": [
                {
                    "id": "grp-folders",
                    "type": "group",
                    "label": "Repo Folder Scaffold (WHERE)",
                    "x": 0,
                    "y": 0,
                    "width": 440,
                    "height": 340,
                    "color": "2",
                },
                {
                    "id": "grp-core",
                    "type": "group",
                    "label": "Pure Logic (Zero I/O)",
                    "x": 520,
                    "y": 0,
                    "width": 570,
                    "height": 384,
                    "color": "5",
                },
                {
                    "id": "card-folders",
                    "type": "text",
                    "text": "**src/Core/**\n- `Rules.cs`",
                    "x": 28,
                    "y": 56,
                    "width": 384,
                    "height": 256,
                    "color": "2",
                },
                {
                    "id": "node-rules",
                    "type": "text",
                    "text": "### PathRules\n`src/Core/Rules.cs`\n\nPure URL builder.\n\n**Breaks without it:** Stored links break after DNS changes.",
                    "x": 548,
                    "y": 56,
                    "width": 514,
                    "height": 300,
                    "color": "5",
                },
            ],
            "edges": [
                {
                    "id": "edge-folder-rule",
                    "fromNode": "card-folders",
                    "fromSide": "right",
                    "toNode": "node-rules",
                    "toSide": "left",
                    "label": "maps",
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "valid.canvas"
            p.write_text(json.dumps(payload), encoding="utf-8")
            proc = self._run_validator(p)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_broken_obsidian_canvas_fails_strict(self) -> None:
        payload = {
            "nodes": [
                {
                    "id": "grp-1",
                    "type": "group",
                    "label": "Layer",
                    "x": 0,
                    "y": 0,
                    "width": 200,
                    "height": 200,
                    "color": "2",
                },
                {
                    "id": "card-bleed",
                    "type": "text",
                    "text": "Overlaps border",
                    "x": 150,
                    "y": 50,
                    "width": 200,
                    "height": 200,
                    "color": "4",
                },
            ],
            "edges": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "broken.canvas"
            p.write_text(json.dumps(payload), encoding="utf-8")
            proc = self._run_validator(p)
            self.assertNotEqual(proc.returncode, 0, "Broken canvas unexpectedly passed")

    def _build_html(self, data: dict[str, object], extra_head: str = "") -> str:
        json_text = json.dumps(data).replace("</", "<\\/")
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Canvas Fixture</title>
{extra_head}
<style>
.connector-overlay {{ position: absolute; inset: 0; pointer-events: none; }}
</style>
</head>
<body>
<div id="app"></div>
<script id="canvas-data" type="application/json">{json_text}</script>
<script>
function escapeHtml(s) {{
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}}
const data = JSON.parse(document.getElementById("canvas-data").textContent);
document.getElementById("app").textContent = escapeHtml(data.meta.title);
</script>
</body>
</html>
"""

    def _valid_html_model(self) -> dict[str, object]:
        nodes = [
            {
                "id": "n-entry",
                "title": "HttpEndpoint",
                "layer": "entry",
                "layerLabel": "Entry Surface",
                "kind": "engineering",
                "kindLabel": "Engineering",
                "status": "projected",
                "file": "src/Entry/HttpEndpoint.py",
                "folderGroup": "src/Entry",
                "shortFile": "HttpEndpoint.py",
                "summary": "Accepts HTTP input and delegates to coordinator.",
                "why": "Keeps HTTP parsing out of domain workflows.",
                "breaks": "Malformed HTTP payloads crash domain handlers directly.",
                "code": "def handle(req): return coord.run(req)",
                "plugsFrom": [],
                "plugsTo": ["n-coord"],
            },
            {
                "id": "n-coord",
                "title": "RunCoordinator",
                "layer": "coord",
                "layerLabel": "Coordinator",
                "kind": "engineering",
                "kindLabel": "Engineering",
                "status": "projected",
                "file": "src/Coord/RunCoordinator.py",
                "folderGroup": "src/Coord",
                "shortFile": "RunCoordinator.py",
                "summary": "Sequences adapter reads and pure validation rules.",
                "why": "Coordinates I/O and pure domain logic cleanly.",
                "breaks": "Duplicate requests mutate external state twice on retry.",
                "code": "def run(req): return rules.validate(req)",
                "plugsFrom": ["n-entry"],
                "plugsTo": ["n-req", "n-rules", "n-port"],
            },
            {
                "id": "n-req",
                "title": "RunRequest",
                "layer": "core",
                "layerLabel": "Pure Core",
                "kind": "design",
                "kindLabel": "Design",
                "status": "projected",
                "file": "src/Core/Models.py",
                "folderGroup": "src/Core",
                "shortFile": "Models.py",
                "summary": "Typed request contract for execution.",
                "why": "Locks exact field names before Stage 5 coding.",
                "breaks": "Missing correlation IDs make incident logs untraceable.",
                "code": "class RunRequest: pass",
                "plugsFrom": ["n-coord"],
                "plugsTo": [],
            },
            {
                "id": "n-rules",
                "title": "SafetyRules",
                "layer": "core",
                "layerLabel": "Pure Core",
                "kind": "design",
                "kindLabel": "Design",
                "status": "projected",
                "file": "src/Core/SafetyRules.py",
                "folderGroup": "src/Core",
                "shortFile": "SafetyRules.py",
                "summary": "Pure domain validation invariants.",
                "why": "Runs offline unit tests with zero network mocks.",
                "breaks": "Invalid targets reach external write calls unblocked.",
                "code": "def validate(req): return True",
                "plugsFrom": ["n-coord"],
                "plugsTo": [],
            },
            {
                "id": "n-port",
                "title": "StorePort",
                "layer": "core",
                "layerLabel": "Pure Core",
                "kind": "design",
                "kindLabel": "Design",
                "status": "projected",
                "file": "src/Core/Ports.py",
                "folderGroup": "src/Core",
                "shortFile": "Ports.py",
                "summary": "Adapter interface separating state reads from domain.",
                "why": "Allows deterministic offline fakes during verification.",
                "breaks": "Unit tests require live database credentials to execute.",
                "code": "class StorePort: pass",
                "plugsFrom": ["n-coord"],
                "plugsTo": ["n-adapter"],
            },
            {
                "id": "n-adapter",
                "title": "SqlStoreAdapter",
                "layer": "infra",
                "layerLabel": "External Adapter",
                "kind": "engineering",
                "kindLabel": "Engineering",
                "status": "projected",
                "file": "src/Infra/SqlStoreAdapter.py",
                "folderGroup": "src/Infra",
                "shortFile": "SqlStoreAdapter.py",
                "summary": "Executes parameterized database queries.",
                "why": "Isolates SQL driver quirks and connection cleanup.",
                "breaks": "Connection leaks exhaust pool capacity under load.",
                "code": "class SqlStoreAdapter: pass",
                "plugsFrom": ["n-port"],
                "plugsTo": [],
            },
        ]
        return {
            "meta": {
                "title": "Valid Canvas Fixture",
                "scope": "spec",
                "defaultSelectedId": "n-coord",
            },
            "rows": [
                {"layout": "full", "layers": [{"id": "entry", "title": "Entry Surface"}]},
                {"layout": "split", "layers": [{"id": "coord", "title": "Coordinator"}, {"id": "core", "title": "Pure Core"}]},
                {"layout": "full", "layers": [{"id": "infra", "title": "External Adapter"}]},
            ],
            "folderGroups": ["src/Entry", "src/Coord", "src/Core", "src/Infra"],
            "nodes": nodes,
            "seams": [
                {
                    "afterRow": 1,
                    "items": [{"nodeId": "n-port", "label": "StorePort seam"}],
                }
            ],
            "flows": [
                {
                    "id": "flow-happy",
                    "title": "Happy Path",
                    "order": ["n-entry", "n-coord", "n-rules", "n-adapter"],
                    "narrative": [
                        "Entry parses request",
                        "Coordinator orchestrates validation",
                        "Pure rules approve request",
                        "Adapter commits safely",
                    ],
                }
            ],
        }

    def test_valid_html_canvas_passes_strict(self) -> None:
        html = self._build_html(self._valid_html_model())
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "valid.html"
            p.write_text(html, encoding="utf-8")
            proc = self._run_validator(p)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_broken_html_canvas_with_cdn_and_vague_cliche_fails_strict(self) -> None:
        model = self._valid_html_model()
        nodes = model["nodes"]
        assert isinstance(nodes, list)
        nodes[0]["breaks"] = "Makes the codebase harder to maintain over time."
        html = self._build_html(
            model,
            extra_head='<script src="https://cdn.tailwindcss.com"></script>',
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "broken.html"
            p.write_text(html, encoding="utf-8")
            proc = self._run_validator(p)
            self.assertNotEqual(proc.returncode, 0, "Broken HTML unexpectedly passed")


if __name__ == "__main__":
    unittest.main()
