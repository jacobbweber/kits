"""Filesystem & State Adapters for the Guided SDLC Doc Portal (`sdlc-portal`).

Isolates all workspace `.md` file reads/writes, template scaffolding, `docs/.sdlc-reviews.json` persistence,
and `${PLUGIN_DATA}/portal_state.json` recent-projects memory.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from portal_models import (
    FOUNDATION_DOC_SPECS,
    SCHEMA_VERSION,
    SECTION_SCHEMAS,
    format_feature_group_title,
)
from portal_policy import (
    parse_markdown_sections,
    splice_markdown_section,
    validate_and_normalize_card,
)

REVIEWS_REL_PATH = "docs/.sdlc-reviews.json"
_FEATURE_DIR_RE = re.compile(r"^F(\d{2,})-[A-Za-z0-9_-]+$", re.IGNORECASE)
_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def sanitize_slug(raw: str) -> str:
    cleaned = _SLUG_CLEAN_RE.sub("-", (raw or "").strip().lower()).strip("-")
    return cleaned or "first-feature"


def confine_path(project_root: Path, rel_path: str) -> Path:
    """Resolve `rel_path` strictly inside `project_root`, blocking `..` traversal or symlink escapes."""
    root_resolved = project_root.expanduser().resolve()
    candidate = (root_resolved / rel_path.replace("\\", "/").lstrip("/")).resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise ValueError(f"Path `{rel_path}` escapes project root `{root_resolved}`.")
    return candidate


class PortalStateStore:
    """Tracks `workspace_root`, `active_project_path`, and `recent_projects` inside `${PLUGIN_DATA}/portal_state.json`."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = state_dir.expanduser().resolve()
        self.state_file = self.state_dir / "portal_state.json"

    VALID_THEMES = {"dark-slate", "paper-on-dark", "midnight-blue"}

    def load(self) -> dict[str, Any]:
        if not self.state_file.is_file():
            return {"workspace_root": "", "active_project_path": "", "recent_projects": [], "theme": "dark-slate"}
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                raw_theme = str(data.get("theme") or "dark-slate").strip().lower()
                theme = raw_theme if raw_theme in self.VALID_THEMES else "dark-slate"
                return {
                    "workspace_root": str(data.get("workspace_root") or ""),
                    "active_project_path": str(data.get("active_project_path") or ""),
                    "recent_projects": [str(p) for p in (data.get("recent_projects") or []) if p],
                    "theme": theme,
                }
        except (OSError, json.JSONDecodeError):
            pass
        return {"workspace_root": "", "active_project_path": "", "recent_projects": [], "theme": "dark-slate"}

    def _save(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
        tmp.replace(self.state_file)
        return payload

    def set_theme(self, theme: str) -> dict[str, Any]:
        chosen = theme.strip().lower() if theme else "dark-slate"
        if chosen not in self.VALID_THEMES:
            chosen = "dark-slate"
        cur = self.load()
        cur["theme"] = chosen
        return self._save(cur)

    def sync_workspace_root(self, workspace_path: Path) -> dict[str, Any]:
        """Auto-bind to the active Antigravity window's workspace root (preserving child sub-projects inside a monorepo)."""
        ws_resolved = workspace_path.expanduser().resolve()
        ws_str = str(ws_resolved)
        cur = self.load()
        old_ws = cur.get("workspace_root") or ""
        old_active = cur.get("active_project_path") or ""

        keep_child_active = False
        if old_ws == ws_str and old_active and old_active != ws_str:
            try:
                act_p = Path(old_active).resolve()
                if act_p.is_dir() and ws_resolved in act_p.parents:
                    keep_child_active = True
            except OSError:
                keep_child_active = False

        new_active = old_active if keep_child_active else ws_str
        recents = [p for p in cur["recent_projects"] if p != new_active]
        recents.insert(0, new_active)
        return self._save(
            {
                "workspace_root": ws_str,
                "active_project_path": new_active,
                "recent_projects": recents[:12],
                "theme": cur.get("theme") or "dark-slate",
            }
        )

    def remember_project(self, project_path: Path) -> dict[str, Any]:
        resolved = str(project_path.expanduser().resolve())
        cur = self.load()
        recents = [p for p in cur["recent_projects"] if p != resolved]
        recents.insert(0, resolved)
        return self._save(
            {
                "workspace_root": cur.get("workspace_root") or resolved,
                "active_project_path": resolved,
                "recent_projects": recents[:12],
                "theme": cur.get("theme") or "dark-slate",
            }
        )

    def resolve_project_path(self, requested_path: str = "") -> Path | None:
        if requested_path and requested_path.strip():
            p = Path(requested_path.strip()).expanduser().resolve()
            if p.is_dir():
                self.remember_project(p)
                return p
            return p

        st = self.load()
        if st["active_project_path"]:
            active = Path(st["active_project_path"])
            if active.is_dir():
                return active

        env_default = os.environ.get("SDLC_PORTAL_DEFAULT_PROJECT", "").strip()
        if env_default:
            env_p = Path(env_default).expanduser().resolve()
            if env_p.is_dir():
                self.remember_project(env_p)
                return env_p

        cwd = Path.cwd().resolve()
        if (cwd / "docs" / "product.md").is_file() or (cwd / "docs" / "architecture.md").is_file():
            self.remember_project(cwd)
            return cwd

        for recent in st["recent_projects"]:
            rp = Path(recent)
            if rp.is_dir():
                return rp
        return None


class WorkspaceDocsAdapter:
    """Reads, slices, scaffolds, and updates governed SDLC Markdown files + `docs/.sdlc-reviews.json`."""

    def __init__(self, templates_dir: Path) -> None:
        self.templates_dir = templates_dir.expanduser().resolve()

    @staticmethod
    def is_initialized_project(project_root: Path) -> bool:
        return project_root.is_dir() and (
            (project_root / "docs" / "product.md").is_file()
            or (project_root / "docs" / "architecture.md").is_file()
            or (project_root / "docs" / "features" / "00-backlog.md").is_file()
        )

    def browse_directory(self, base_path: Path | None, workspace_root: Path | None = None) -> dict[str, Any]:
        """List clickable folders and auto-detected child SDLC projects so users never have to type raw disk paths."""
        skip_names = {
            ".git",
            ".gemini",
            ".agents",
            ".agent",
            ".vscode",
            ".idea",
            "node_modules",
            "__pycache__",
            ".venv",
            "venv",
            "bin",
            "obj",
            "archive",
            "trash",
            "04_archive",
        }
        target = (base_path or workspace_root or Path.home()).expanduser().resolve()
        if not target.is_dir():
            target = Path.home().resolve()

        parent = str(target.parent) if target.parent != target else ""
        subdirs: list[dict[str, Any]] = []
        try:
            entries = sorted(
                [
                    d
                    for d in target.iterdir()
                    if d.is_dir() and not d.name.startswith(".") and d.name.lower() not in skip_names
                ],
                key=lambda d: d.name.lower(),
            )
            for d in entries[:60]:
                subdirs.append(
                    {
                        "name": d.name,
                        "path": str(d),
                        "initialized": self.is_initialized_project(d),
                    }
                )
        except OSError:
            pass

        # Discover initialized SDLC projects or candidate repos up to 2 levels under workspace_root / target
        scan_root = (workspace_root if (workspace_root and workspace_root.is_dir()) else target).resolve()
        detected: list[dict[str, Any]] = []
        seen_paths: set[str] = set()

        def _consider(cand: Path, depth: int) -> None:
            if depth > 3 or len(detected) >= 18:
                return
            try:
                children = sorted(
                    [
                        c
                        for c in cand.iterdir()
                        if c.is_dir() and not c.name.startswith(".") and c.name.lower() not in skip_names
                    ],
                    key=lambda c: c.name.lower(),
                )
            except OSError:
                return
            for child in children:
                c_str = str(child)
                is_init = self.is_initialized_project(child)
                has_repo_marker = (
                    is_init
                    or (child / ".git").exists()
                    or (child / "docs").is_dir()
                    or (depth == 2 and cand.name.lower() in ("sandbox", "development", "scratch", "projects"))
                )
                if has_repo_marker and c_str not in seen_paths:
                    seen_paths.add(c_str)
                    try:
                        rel = str(child.relative_to(scan_root)).replace("\\", "/")
                    except ValueError:
                        rel = child.name
                    detected.append(
                        {
                            "name": child.name,
                            "rel_path": rel,
                            "path": c_str,
                            "initialized": is_init,
                        }
                    )
                if not is_init and depth < 3:
                    _consider(child, depth + 1)

        _consider(scan_root, 1)
        detected.sort(key=lambda x: (0 if x["initialized"] else 1, x["rel_path"].lower()))

        return {
            "current_path": str(target),
            "parent_path": parent,
            "workspace_root": str(scan_root),
            "subdirs": subdirs,
            "detected_projects": detected[:16],
        }

    def discover_doc_specs(self, project_root: Path) -> list[dict[str, str]]:
        specs = [dict(item) for item in FOUNDATION_DOC_SPECS]
        features_dir = project_root / "docs" / "features"
        if features_dir.is_dir():
            feat_dirs = sorted(
                [d for d in features_dir.iterdir() if d.is_dir() and _FEATURE_DIR_RE.match(d.name)],
                key=lambda d: d.name.lower(),
            )
            for f_dir in feat_dirs:
                code, group_label = format_feature_group_title(f_dir.name)
                low_code = code.lower()
                specs.append(
                    {
                        "id": f"{low_code}-ov",
                        "group": group_label,
                        "stage_badge": "Stage 3",
                        "title": f"{code} Feature Overview",
                        "rel_path": f"docs/features/{f_dir.name}/feature-overview.md",
                        "schema": "overview",
                    }
                )
                specs.append(
                    {
                        "id": f"{low_code}-ed",
                        "group": group_label,
                        "stage_badge": "Stage 4",
                        "title": f"{code} Engineering Design",
                        "rel_path": f"docs/features/{f_dir.name}/engineering-design.md",
                        "schema": "design",
                    }
                )
        return specs

    def inspect_project(self, project_root: Path) -> dict[str, Any]:
        root = project_root.expanduser().resolve()
        exists = root.is_dir()
        initialized = self.is_initialized_project(root)
        if not exists or not initialized:
            return {
                "project_path": str(root),
                "project_name": root.name,
                "dir_exists": exists,
                "initialized": False,
                "docs": [],
                "cards": [],
            }

        specs = self.discover_doc_specs(root)
        docs: list[dict[str, Any]] = []
        for spec in specs:
            f_path = confine_path(root, spec["rel_path"])
            raw = f_path.read_text(encoding="utf-8") if f_path.is_file() else ""
            parsed = parse_markdown_sections(raw, spec["schema"], spec["title"])
            docs.append(
                {
                    "id": spec["id"],
                    "group": spec["group"],
                    "stage_badge": spec["stage_badge"],
                    "title": spec["title"],
                    "h1_title": parsed["h1_title"],
                    "path": spec["rel_path"],
                    "abs_path": str(f_path),
                    "exists": f_path.is_file(),
                    "schema": spec["schema"],
                    "values": parsed["values"],
                }
            )

        cards = self.load_open_cards(root)
        return {
            "project_path": str(root),
            "project_name": root.name,
            "dir_exists": True,
            "initialized": True,
            "docs": docs,
            "cards": cards,
        }

    def _build_blank_governed_markdown(self, schema_key: str, h1_title: str) -> str:
        lines = [f"# {h1_title}", ""]
        for sec in SECTION_SCHEMAS[schema_key]:
            lines.append(f"## {sec.heading}")
            lines.append("")
            lines.append(f"<!-- {sec.purpose} -->")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    def scaffold_project(
        self,
        project_root: Path,
        *,
        project_name: str = "",
        first_feature_slug: str = "first-feature",
    ) -> dict[str, Any]:
        """Idempotently initialize governed SDLC Markdown files inside `project_root` (never overwrites existing files)."""
        root = project_root.expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        p_name = (project_name or root.name or "Project").strip()
        clean_slug = sanitize_slug(first_feature_slug)
        if clean_slug.startswith("f01-"):
            clean_slug = clean_slug[4:] or "first-feature"

        created: list[str] = []
        skipped: list[str] = []

        foundation_targets = [
            ("AGENTS.md", "agents", f"AGENTS.md — {p_name}"),
            ("docs/product.md", "product", f"Product Overview — {p_name}"),
            ("docs/architecture.md", "architecture", f"System Architecture — {p_name}"),
            ("docs/features/00-backlog.md", "backlog", f"Feature Backlog & Global Rules — {p_name}"),
        ]

        for rel_path, schema_key, h1_title in foundation_targets:
            dest = confine_path(root, rel_path)
            if dest.is_file() and dest.stat().st_size > 0:
                skipped.append(rel_path)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(self._build_blank_governed_markdown(schema_key, h1_title), encoding="utf-8", newline="\n")
            created.append(rel_path)

        features_dir = root / "docs" / "features"
        existing_feats = (
            [d for d in features_dir.iterdir() if d.is_dir() and _FEATURE_DIR_RE.match(d.name)]
            if features_dir.is_dir()
            else []
        )
        if not existing_feats:
            f_folder = f"F01-{clean_slug}"
            _, group_label = format_feature_group_title(f_folder)
            for fname, schema_key, suffix in (
                ("feature-overview.md", "overview", "Feature Overview"),
                ("engineering-design.md", "design", "Engineering Design"),
            ):
                rel = f"docs/features/{f_folder}/{fname}"
                dest = confine_path(root, rel)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(
                    self._build_blank_governed_markdown(schema_key, f"{group_label} — {suffix}"),
                    encoding="utf-8",
                    newline="\n",
                )
                created.append(rel)

        reviews_file = confine_path(root, REVIEWS_REL_PATH)
        if not reviews_file.is_file():
            reviews_file.parent.mkdir(parents=True, exist_ok=True)
            reviews_file.write_text(
                json.dumps({"schema_version": SCHEMA_VERSION, "project": p_name, "reviews": []}, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            created.append(REVIEWS_REL_PATH)

        return {"created": created, "skipped": skipped, "project_path": str(root)}

    def add_feature_slice(self, project_root: Path, slug: str = "", title: str = "") -> dict[str, Any]:
        root = project_root.expanduser().resolve()
        features_dir = root / "docs" / "features"
        features_dir.mkdir(parents=True, exist_ok=True)

        max_num = 0
        for d in features_dir.iterdir():
            if d.is_dir():
                m = _FEATURE_DIR_RE.match(d.name)
                if m:
                    max_num = max(max_num, int(m.group(1)))

        next_num = f"{max_num + 1:02d}"
        raw_slug = slug.strip() or title.strip() or "new-feature"
        clean_slug = re.sub(rf"^f0*{int(next_num)}-", "", sanitize_slug(raw_slug)) or "new-feature"
        folder_name = f"F{next_num}-{clean_slug}"
        code, auto_group = format_feature_group_title(folder_name)
        human_title = title.strip() or auto_group.split(": ", 1)[-1]

        ov_rel = f"docs/features/{folder_name}/feature-overview.md"
        ed_rel = f"docs/features/{folder_name}/engineering-design.md"

        ov_file = confine_path(root, ov_rel)
        ed_file = confine_path(root, ed_rel)
        ov_file.parent.mkdir(parents=True, exist_ok=True)

        if not ov_file.is_file():
            ov_file.write_text(
                self._build_blank_governed_markdown("overview", f"{code}: {human_title} — Feature Overview"),
                encoding="utf-8",
                newline="\n",
            )
        if not ed_file.is_file():
            ed_file.write_text(
                self._build_blank_governed_markdown("design", f"{code}: {human_title} — Engineering Design"),
                encoding="utf-8",
                newline="\n",
            )

        return {
            "feature_code": code,
            "folder_name": folder_name,
            "overview_path": ov_rel,
            "design_path": ed_rel,
        }

    def infer_schema_for_doc_path(self, rel_path: str) -> tuple[str, str]:
        norm = rel_path.replace("\\", "/").strip("/")
        if norm == "AGENTS.md":
            return "agents", "AGENTS.md"
        if norm == "docs/product.md":
            return "product", "Product Vision & Scope"
        if norm == "docs/architecture.md":
            return "architecture", "System Architecture"
        if norm == "docs/features/00-backlog.md":
            return "backlog", "Feature Backlog & Rules"
        if norm.endswith("/feature-overview.md"):
            folder = Path(norm).parent.name
            _, grp = format_feature_group_title(folder)
            return "overview", f"{grp} — Feature Overview"
        if norm.endswith("/engineering-design.md"):
            folder = Path(norm).parent.name
            _, grp = format_feature_group_title(folder)
            return "design", f"{grp} — Engineering Design"
        raise ValueError(
            f"Unsupported governed document path `{rel_path}`. Expected AGENTS.md, docs/product.md, "
            "docs/architecture.md, docs/features/00-backlog.md, or docs/features/FXX-<slug>/{feature-overview,engineering-design}.md."
        )

    def write_section(
        self,
        project_root: Path,
        *,
        doc_path: str,
        section_heading: str,
        content: str,
        mode: str = "replace",
    ) -> dict[str, Any]:
        root = project_root.expanduser().resolve()
        target_file = confine_path(root, doc_path)
        schema_key, fallback_title = self.infer_schema_for_doc_path(doc_path)

        existing_md = target_file.read_text(encoding="utf-8") if target_file.is_file() else ""
        updated_md = splice_markdown_section(
            existing_md,
            schema_key=schema_key,
            fallback_title=fallback_title,
            section_heading=section_heading,
            new_content=content,
            mode=mode,
        )
        target_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = target_file.with_suffix(target_file.suffix + ".tmp")
        tmp.write_text(updated_md, encoding="utf-8", newline="\n")
        tmp.replace(target_file)
        return {
            "doc_path": doc_path.replace("\\", "/"),
            "section_heading": section_heading,
            "mode": mode,
            "bytes_written": len(updated_md.encode("utf-8")),
        }

    def _read_reviews_payload(self, project_root: Path) -> dict[str, Any]:
        f_path = confine_path(project_root, REVIEWS_REL_PATH)
        if not f_path.is_file():
            return {"schema_version": SCHEMA_VERSION, "project": project_root.name, "reviews": []}
        try:
            data = json.loads(f_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("reviews"), list):
                return data
        except (OSError, json.JSONDecodeError):
            pass
        return {"schema_version": SCHEMA_VERSION, "project": project_root.name, "reviews": []}

    def _write_reviews_payload(self, project_root: Path, payload: dict[str, Any]) -> None:
        f_path = confine_path(project_root, REVIEWS_REL_PATH)
        f_path.parent.mkdir(parents=True, exist_ok=True)
        payload["schema_version"] = SCHEMA_VERSION
        payload.setdefault("project", project_root.name)
        payload["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        tmp = f_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        tmp.replace(f_path)

    def load_open_cards(self, project_root: Path) -> list[dict[str, Any]]:
        payload = self._read_reviews_payload(project_root)
        open_cards: list[dict[str, Any]] = []
        for raw in payload.get("reviews") or []:
            if not isinstance(raw, dict) or str(raw.get("status") or "open").lower() != "open":
                continue
            try:
                norm = validate_and_normalize_card(raw)
                if not norm["id"]:
                    norm["id"] = f"card-{uuid.uuid4().hex[:8]}"
                open_cards.append(norm)
            except ValueError:
                continue
        return open_cards

    def upsert_card(self, project_root: Path, card_input: dict[str, Any]) -> dict[str, Any]:
        # Validate doc_path is a governed path inside project_root
        norm = validate_and_normalize_card(card_input)
        self.infer_schema_for_doc_path(norm["doc_path"])
        if not norm["id"]:
            prefix = "draft" if norm["card_type"] == "draft" else ("spike" if norm["card_type"] == "spike_fact" else "rev")
            norm["id"] = f"{prefix}-{uuid.uuid4().hex[:6]}"

        payload = self._read_reviews_payload(project_root)
        reviews: list[dict[str, Any]] = [r for r in (payload.get("reviews") or []) if isinstance(r, dict)]

        # Deduplicate by exact ID, or replace an open `draft` card on the same (doc_path, section_heading)
        filtered: list[dict[str, Any]] = []
        for existing in reviews:
            if existing.get("id") == norm["id"]:
                continue
            if (
                norm["card_type"] == "draft"
                and existing.get("card_type") == "draft"
                and existing.get("status", "open") == "open"
                and existing.get("doc_path") == norm["doc_path"]
                and str(existing.get("section_heading") or "").lower() == norm["section_heading"].lower()
            ):
                continue
            filtered.append(existing)

        filtered.insert(0, norm)
        payload["reviews"] = filtered
        self._write_reviews_payload(project_root, payload)
        return norm

    def resolve_card(self, project_root: Path, card_id: str) -> bool:
        payload = self._read_reviews_payload(project_root)
        changed = False
        remaining: list[dict[str, Any]] = []
        for r in payload.get("reviews") or []:
            if not isinstance(r, dict):
                continue
            if str(r.get("id") or "") == card_id:
                changed = True
                continue
            remaining.append(r)
        if changed:
            payload["reviews"] = remaining
            self._write_reviews_payload(project_root, payload)
        return changed
