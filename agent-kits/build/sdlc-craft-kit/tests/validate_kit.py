#!/usr/bin/env python3
"""
Zero-dependency Python validation suite for sdlc-craft-kit.

Run from anywhere:
    python tests/validate_kit.py -v
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"

EXPECTED_SKILLS = {
    "altitude-coach",
    "assess-architecture",
    "build-and-verify",
    "code-mentor",
    "frame-product",
    "harden-slice",
    "slice-work",
    "whiteboard-product",
}

MANUAL_ONLY_SKILLS = {
    "code-mentor",
    "whiteboard-product",
}

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---", re.DOTALL)
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
MERMAID_BLOCK_RE = re.compile(r"```mermaid\r?\n(.*?)\r?\n```", re.DOTALL)
HTML_TAG_RE = re.compile(r"<(?:br|b|i|span)\b[^>]*>", re.IGNORECASE)

FORBIDDEN_HARNESS_TOKENS = (
    ".claude-plugin",
    ".antigravity-plugin",
    ".cursor-plugin",
    "claude-code",
    "copilot-instructions",
    ".cursorrules",
    "agents/openai.yaml",
)

BANNED_VAGUE_CLICHES = (
    "harder to maintain",
    "tighter coupling",
    "best practice",
    "cleaner",
)


def parse_frontmatter(text: str) -> dict[str, str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        raise AssertionError("Missing or malformed YAML frontmatter")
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


class SdlcCraftKitTests(unittest.TestCase):
    def test_expected_six_skills_and_sdo_frontmatter(self) -> None:
        actual = {p.name for p in SKILLS_DIR.iterdir() if p.is_dir()}
        self.assertEqual(actual, EXPECTED_SKILLS)

        for name in sorted(actual):
            skill_md = SKILLS_DIR / name / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing SKILL.md in {name}")
            fm = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
            self.assertEqual(fm.get("name"), name)
            self.assertEqual(fm.get("user-invocable"), "true")
            if name in MANUAL_ONLY_SKILLS:
                self.assertEqual(
                    fm.get("disable-model-invocation"),
                    "true",
                    f"{name} must set disable-model-invocation: true",
                )
            else:
                self.assertNotEqual(
                    fm.get("disable-model-invocation"),
                    "true",
                    f"Core skill {name} should not disable model invocation",
                )
            desc = fm.get("description", "")
            self.assertTrue(
                desc.startswith("Use when"),
                f"{name} description must start with 'Use when': {desc!r}",
            )
            self.assertLessEqual(
                len(desc),
                300,
                f"{name} description exceeds 300 chars ({len(desc)})",
            )

    def test_zero_harness_lock_in_and_zero_vague_cliches(self) -> None:
        md_files = [ROOT / "README.md"] + sorted(SKILLS_DIR.rglob("*.md"))
        for md_file in md_files:
            raw = md_file.read_text(encoding="utf-8")
            lower = raw.lower()
            for token in FORBIDDEN_HARNESS_TOKENS:
                self.assertNotIn(
                    token,
                    lower,
                    f"Harness lock-in token {token!r} found in {md_file.relative_to(ROOT)}",
                )
            for cliche in BANNED_VAGUE_CLICHES:
                self.assertNotIn(
                    cliche,
                    lower,
                    f"Banned vague cliche {cliche!r} found in {md_file.relative_to(ROOT)}",
                )

    def test_markdown_links_and_readme_index_parity(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for skill_name in sorted(EXPECTED_SKILLS):
            self.assertIn(skill_name, readme, f"{skill_name} missing from README.md")

        for template_file in sorted(SKILLS_DIR.rglob("*.template.md")):
            self.assertIn(
                template_file.name,
                readme,
                f"Template {template_file.name} not indexed in README.md",
            )

        md_files = [ROOT / "README.md"] + sorted(SKILLS_DIR.rglob("*.md"))
        for md_file in md_files:
            if md_file.name.endswith(".template.md"):
                continue
            raw = md_file.read_text(encoding="utf-8")
            prose = INLINE_CODE_RE.sub("", FENCED_CODE_RE.sub("", raw))
            for match in MD_LINK_RE.finditer(prose):
                target = match.group(1).strip()
                if (
                    not target
                    or target.startswith("#")
                    or target.startswith(("http://", "https://", "mailto:"))
                ):
                    continue
                rel = target.split("#", 1)[0]
                if not rel:
                    continue
                resolved = (md_file.parent / rel).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken link {target!r} in {md_file.relative_to(ROOT)}",
                )

    def test_mermaid_blocks_valid_and_html_free(self) -> None:
        md_files = [ROOT / "README.md"] + sorted(SKILLS_DIR.rglob("*.md"))
        for md_file in md_files:
            raw = md_file.read_text(encoding="utf-8")
            for idx, match in enumerate(MERMAID_BLOCK_RE.finditer(raw), start=1):
                body = match.group(1).strip()
                first_line = body.splitlines()[0].strip() if body else ""
                self.assertRegex(
                    first_line,
                    r"^(flowchart|sequenceDiagram)\b",
                    f"Unsupported Mermaid diagram in {md_file.relative_to(ROOT)} block {idx}: {first_line!r}",
                )
                self.assertIsNone(
                    HTML_TAG_RE.search(body),
                    f"HTML tag found inside Mermaid in {md_file.relative_to(ROOT)} block {idx}",
                )

    def test_manual_companions_remain_decoupled_from_core_skills(self) -> None:
        forbidden_in_core = (
            "whiteboard.md",
            "whiteboard-product",
            "code-mentor",
            "docs/lessons",
        )
        core_skills = sorted(EXPECTED_SKILLS - MANUAL_ONLY_SKILLS)
        for skill_name in core_skills:
            for md_file in sorted((SKILLS_DIR / skill_name).rglob("*.md")):
                lower = md_file.read_text(encoding="utf-8").lower()
                for token in forbidden_in_core:
                    self.assertNotIn(
                        token,
                        lower,
                        f"Core skill file {md_file.relative_to(ROOT)} must remain decoupled from {token!r}",
                    )


if __name__ == "__main__":
    unittest.main()
