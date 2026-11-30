#!/usr/bin/env python3
"""
Scaffold a clean, portable, self-contained agent skill package.

Examples:
    python scripts/scaffold_skill.py my-new-skill --path ./ai-toolkit/skill-packages
    python scripts/scaffold_skill.py api-validator --path . --with-scripts --with-examples
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def to_title(slug: str) -> str:
    return " ".join(part.capitalize() for part in slug.split("-"))


def build_skill_md(name: str, title: str, with_scripts: bool, with_examples: bool) -> str:
    script_bullet = (
        "\n- Run `python scripts/<tool>.py --help` for deterministic checks."
        if with_scripts
        else ""
    )
    example_note = (
        "\n\n*(See [`examples/worked-scenarios.md`](./examples/worked-scenarios.md) for end-to-end examples.)*"
        if with_examples
        else ""
    )
    return f"""---
name: {name}
description: >-
  TODO: State what domain capability this skill provides and specific triggering
  conditions ("Use when..."). Do NOT summarize the step-by-step workflow here.
user-invocable: true
---

# {title} (`{name}`)

## Core Purpose
TODO: State the concrete outcome this skill delivers in 1–2 crisp sentences.

---

## Hard Safety Locks
- **TODO Lock 1:** State the primary non-negotiable boundary (e.g., read-only default, verification before mutation).
- **75–90% Simplified Technical English (STE):** Keep outputs concise, active-voice, and free of filler.

---

## Execution Protocol

### 1. Ground on Context
Inspect relevant workspace files and read [`references/domain-guide.md`](./references/domain-guide.md) when detailed rules apply.{script_bullet}

### 2. Execute Core Workflow
1. TODO: Step 1 (imperative verb-first instruction).
2. TODO: Step 2 (decision check or transformation).
3. TODO: Step 3 (output or verification gate).

### 3. Exit Verification
Confirm every requirement and safety lock holds before returning the final result.{example_note}
"""


def build_readme_md(name: str, title: str, with_scripts: bool, with_examples: bool) -> str:
    tree_lines = [
        f"{name}/",
        "├── README.md                        # Overview, installation & optional helper prompts",
        "├── SKILL.md                         # Self-contained Agent Skill (<= 150 lines)",
        "└── references/",
        "    └── domain-guide.md              # Detailed rubrics, schemas, or templates",
    ]
    if with_scripts or with_examples:
        tree_lines[3] = "├── references/"
    if with_scripts:
        branch = "├──" if with_examples else "└──"
        sub = "│  " if with_examples else "   "
        tree_lines.append(f"{branch} scripts/")
        tree_lines.append(f"{sub} └── main.py                      # Cross-platform CLI helper (--help)")
    if with_examples:
        tree_lines.append("└── examples/")
        tree_lines.append("    └── worked-scenarios.md          # Concrete end-to-end walkthroughs")
    tree_block = "\n".join(tree_lines)

    return f"""# {title} (`{name}`)

TODO: 1–2 sentence summary of what `{name}` does and why it exists.

---

## Package Contents

```text
{tree_block}
```

---

## Installation

Copy this self-contained skill folder into your target environment (no `.prompt.md` shims needed):

- **`.agents`-compatible tools (Antigravity, etc.):** `.agents/skills/{name}/` or `~/.agents/skills/{name}/`
- **VS Code / GitHub Copilot:** `.github/skills/{name}/`
- **Cursor / Claude Code / Codex:** `.cursor/skills/{name}/`, `.claude/skills/{name}/`, or `.codex/skills/{name}/`

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/{name}` or paste directly into chat:

- **Standard Run:**
  `"Use {name} to [describe concrete task and target path]."`
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold a portable agent skill package.")
    parser.add_argument("name", help="Lowercase kebab-case skill name (e.g., api-contract-auditor)")
    parser.add_argument("--path", default=".", help="Parent directory where the skill folder will be created")
    parser.add_argument("--with-scripts", action="store_true", help="Include a scripts/ starter utility")
    parser.add_argument("--with-examples", action="store_true", help="Include an examples/worked-scenarios.md file")
    args = parser.parse_args()

    if not KEBAB_RE.match(args.name):
        print(f"ERROR: Skill name '{args.name}' must be lowercase kebab-case (a-z, 0-9, single hyphens).", file=sys.stderr)
        return 1

    target_dir = Path(args.path).resolve() / args.name
    if target_dir.exists():
        print(f"ERROR: Target directory already exists: {target_dir}", file=sys.stderr)
        return 1

    title = to_title(args.name)
    (target_dir / "references").mkdir(parents=True)
    (target_dir / "SKILL.md").write_text(
        build_skill_md(args.name, title, args.with_scripts, args.with_examples), encoding="utf-8"
    )
    (target_dir / "README.md").write_text(
        build_readme_md(args.name, title, args.with_scripts, args.with_examples), encoding="utf-8"
    )
    (target_dir / "references" / "domain-guide.md").write_text(
        f"# {title} — Reference Guide\n\nTODO: Add detailed tables, schemas, or templates loaded on demand.\n",
        encoding="utf-8",
    )

    if args.with_scripts:
        scripts_dir = target_dir / "scripts"
        scripts_dir.mkdir()
        (scripts_dir / "main.py").write_text(
            '#!/usr/bin/env python3\n"""TODO: Describe deterministic helper CLI."""\nimport argparse\n\n'
            "def main() -> int:\n    parser = argparse.ArgumentParser(description=__doc__)\n"
            "    parser.parse_args()\n    return 0\n\nif __name__ == '__main__':\n    raise SystemExit(main())\n",
            encoding="utf-8",
        )

    if args.with_examples:
        examples_dir = target_dir / "examples"
        examples_dir.mkdir()
        (examples_dir / "worked-scenarios.md").write_text(
            f"# {title} — Worked Scenarios\n\n## Scenario 1: TODO\n\n- **Input:** TODO\n- **Output:** TODO\n",
            encoding="utf-8",
        )

    print(f"OK: Scaffolded skill package at {target_dir}")
    print("Next: Fill in TODO sections and run validate_skill.py --strict-portable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
