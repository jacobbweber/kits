#!/usr/bin/env python3
"""
Deterministic validator for portable agent skill packages.

Checks:
  1. SKILL.md existence, UTF-8 validity, and line-count budget (default <= 150 lines)
  2. YAML frontmatter structure, kebab-case name matching folder name, description <= 1024 chars,
     no leftover TODO placeholders, and valid user-invocable boolean (when present)
  3. Zero .prompt.md wrapper shims or empty subdirectories inside the package
  4. Relative Markdown file links in SKILL.md and README.md resolve cleanly on disk
  5. Optional --strict-portable check flagging vendor-coupled artifacts (CLAUDE.md, TodoWrite, superpowers:)

Usage:
    python scripts/validate_skill.py <path/to/skill-dir> [--strict-portable] [--max-lines 150]
    python scripts/validate_skill.py --all <path/to/skill-packages-dir> [--strict-portable]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
FORBIDDEN_PORTABLE_PATTERNS = [
    (re.compile(r"\bCLAUDE\.md\b"), "Hardcoded 'CLAUDE.md' reference (use portable workspace instruction wording)"),
    (re.compile(r"\bTodoWrite\b"), "Hardcoded 'TodoWrite' tool reference"),
    (re.compile(r"\bsuperpowers:[a-z0-9-]+"), "Hardcoded 'superpowers:' plugin namespace dependency"),
]


def parse_simple_frontmatter(raw_fm: str) -> dict[str, str]:
    """Lightweight zero-dependency YAML frontmatter parser for flat/folded scalar fields."""
    data: dict[str, str] = {}
    lines = raw_fm.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        match = re.match(r"^([a-zA-Z0-9_-]+):\s*(.*)$", line)
        if not match:
            i += 1
            continue
        key, val = match.group(1), match.group(2).strip()
        if val in (">-", ">", "|", "|-"):
            folded: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or not lines[i].strip()):
                if lines[i].strip():
                    folded.append(lines[i].strip())
                elif not val.startswith(">"):
                    folded.append("")
                i += 1
            joiner = " " if val.startswith(">") else "\n"
            data[key] = joiner.join(folded).strip()
            continue
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        data[key] = val
        i += 1
    return data


def strip_fenced_code(markdown: str) -> str:
    """Remove fenced code blocks before scanning links so template/example placeholders are not misread."""
    return re.sub(r"```.*?```", "", markdown, flags=re.DOTALL)


def check_relative_links(md_file: Path, skill_root: Path) -> list[str]:
    errors: list[str] = []
    text = strip_fenced_code(md_file.read_text(encoding="utf-8"))
    for raw_target in MD_LINK_RE.findall(text):
        target = raw_target.strip().split()[0]
        if target.startswith(("http://", "https://", "mailto:", "#", "file://", "conversation://", "sidecar://")):
            continue
        clean_target = target.split("#")[0]
        if not clean_target:
            continue
        resolved = (md_file.parent / clean_target).resolve()
        if not resolved.exists():
            errors.append(f"{md_file.relative_to(skill_root)}: Broken relative link '{raw_target}'")
    return errors


def validate_skill_dir(skill_dir: Path, max_lines: int = 150, strict_portable: bool = False) -> list[str]:
    errors: list[str] = []
    skill_dir = skill_dir.resolve()

    if not skill_dir.is_dir():
        return [f"Not a directory: {skill_dir}"]

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return [f"{skill_dir.name}: Missing required SKILL.md"]

    try:
        content = skill_md.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return [f"{skill_dir.name}/SKILL.md: Invalid UTF-8 encoding ({exc})"]

    line_count = len(content.splitlines())
    if line_count > max_lines:
        errors.append(f"SKILL.md has {line_count} lines (exceeds max budget of {max_lines} lines)")

    fm_match = FRONTMATTER_RE.match(content)
    if not fm_match:
        errors.append("SKILL.md is missing valid opening/closing YAML frontmatter ('---')")
    else:
        fm = parse_simple_frontmatter(fm_match.group(1))
        name = fm.get("name", "")
        desc = fm.get("description", "")

        if not name:
            errors.append("Frontmatter missing required 'name' field")
        else:
            if not KEBAB_RE.match(name):
                errors.append(f"Frontmatter name '{name}' must be lowercase kebab-case")
            if name != skill_dir.name:
                errors.append(f"Frontmatter name '{name}' does not match directory name '{skill_dir.name}'")

        if not desc:
            errors.append("Frontmatter missing required 'description' field")
        else:
            if len(desc) > 1024:
                errors.append(f"Frontmatter description is {len(desc)} chars (max 1024)")
            if "<" in desc or ">" in desc:
                errors.append("Frontmatter description contains raw '<' or '>' angle brackets")
            if "TODO" in desc:
                errors.append("Frontmatter description still contains a 'TODO' placeholder")

        if "user-invocable" in fm and fm["user-invocable"].lower() not in ("true", "false"):
            errors.append(f"Frontmatter 'user-invocable' must be true or false (got '{fm['user-invocable']}')")

    if re.search(r"\bTODO:", content):
        errors.append("SKILL.md body still contains unresolved 'TODO:' placeholders")

    # Check for forbidden .prompt.md files and empty directories
    for item in skill_dir.rglob("*"):
        if "__pycache__" in item.parts:
            continue
        if item.is_file() and item.name.endswith(".prompt.md"):
            errors.append(f"Forbidden IDE wrapper shim found: {item.relative_to(skill_dir)}")
        if item.is_dir() and not any(p for p in item.iterdir() if p.name != "__pycache__"):
            errors.append(f"Empty placeholder directory found: {item.relative_to(skill_dir)}")

    # Check relative links in SKILL.md and README.md
    errors.extend(check_relative_links(skill_md, skill_dir))
    readme_md = skill_dir / "README.md"
    if readme_md.exists():
        errors.extend(check_relative_links(readme_md, skill_dir))

    # Optional strict portability check on SKILL.md
    if strict_portable:
        stripped = strip_fenced_code(content)
        for pattern, message in FORBIDDEN_PORTABLE_PATTERNS:
            if pattern.search(stripped):
                errors.append(f"SKILL.md portability check: {message}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate one or more portable agent skill packages.")
    parser.add_argument("skill_dir", nargs="?", help="Path to a single skill directory containing SKILL.md")
    parser.add_argument("--all", dest="all_dir", help="Validate every skill folder containing SKILL.md under this parent path")
    parser.add_argument("--max-lines", type=int, default=150, help="Maximum allowed lines in SKILL.md (default: 150)")
    parser.add_argument("--strict-portable", action="store_true", help="Fail on vendor-coupled prose tokens in SKILL.md")
    args = parser.parse_args()

    if bool(args.skill_dir) == bool(args.all_dir):
        parser.error("Provide either a single <skill_dir> OR --all <parent_dir>.")

    targets: list[Path] = []
    if args.skill_dir:
        targets = [Path(args.skill_dir)]
    else:
        parent = Path(args.all_dir).resolve()
        targets = sorted(p.parent for p in parent.rglob("SKILL.md"))
        if not targets:
            print(f"ERROR: No SKILL.md files found under {parent}", file=sys.stderr)
            return 1

    total_failed = 0
    for target in targets:
        errs = validate_skill_dir(target, max_lines=args.max_lines, strict_portable=args.strict_portable)
        line_ct = len((target / "SKILL.md").read_text(encoding="utf-8").splitlines()) if (target / "SKILL.md").exists() else 0
        if errs:
            total_failed += 1
            print(f"FAIL [{target.name}] ({line_ct} lines):")
            for err in errs:
                print(f"  - {err}")
        else:
            print(f"PASS [{target.name}] ({line_ct} lines)")

    if total_failed:
        print(f"\nValidation failed: {total_failed}/{len(targets)} skill(s) reported issues.", file=sys.stderr)
        return 1

    print(f"\nAll {len(targets)} skill(s) passed validation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
