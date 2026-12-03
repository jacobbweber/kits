"""Path resolution, secret redaction, YAML frontmatter parser/serializer, and note metrics."""

from __future__ import annotations

import hashlib
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SKILL_NAME = "knowledge-wiki"
SKILL_DIR = Path(__file__).resolve().parent.parent
REFERENCES_DIR = SKILL_DIR / "references"
WIKI_FOLDERS: tuple[str, ...] = ("01_inbox", "02_knowledge", "03_resources", "04_archive")

WIKILINK_RE = re.compile(r"\[\[([^\]|#\n]+)(?:#[^\]|\n]*)?(?:\|([^\]]+))?\]\]")
HEADING_RE = re.compile(r"^#{1,4}\s+(?:\d+[\.\)]\s*)?(.+?)\s*$", re.MULTILINE)
FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_CHATTER_PREFIX_RE = re.compile(
    r"^\s*(?:(?:sure|certainly|of course|absolutely)[!.,]?(?:\s+here (?:is|are) [^\n:]+:)?|here (?:is|are) (?:the|your|a) [^\n:]+:)\s*\n+",
    re.IGNORECASE,
)
_NUMBERED_LINE_RE = re.compile(r"^\s{0,5}\d+\|(.*)$")
_SECRET_REGEXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-+/=]{8,}"), "Bearer [REDACTED]"),
    (
        re.compile(
            r"\b(?:sk-[A-Za-z0-9_\-]{12,}|nvapi-[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{16,}|"
            r"github_pat_[A-Za-z0-9_]{16,}|hf_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_\-]{20,}|AKIA[A-Z0-9]{12,})\b"
        ),
        "[REDACTED_KEY]",
    ),
    (
        re.compile(r"(?i)\b(api[_-]?key|secret|password|passwd|access[_-]?token|auth[_-]?token)\s*([:=])\s*(['\"]?)([^\s'\",;}{]{6,})\3"),
        r"\1\2\3[REDACTED]\3",
    ),
)

CANONICAL_FRONTMATTER_ORDER: tuple[str, ...] = (
    "uid", "title", "summary", "author", "status", "template", "document_type",
    "domain", "topic", "tags", "ontology", "related", "supersedes", "superseded_by",
    "source", "asset_path", "confidence", "sensitivity", "word_count", "context_tokens",
    "content_hash", "created_at", "updated_at", "last_verified_at", "review_after_days",
    "last_audit_summary", "archive_reason", "curation_tx_id", "original_path",
    "trashed_at", "trashed_by",
)


def discover_workspace_root(start: Path | None = None) -> Path:
    """Walk upward from `start` (or `Path.cwd()`) to the nearest `.agents/` or `.git/` root."""
    origin = (start or Path.cwd()).resolve()
    for candidate in (origin, *origin.parents):
        if (candidate / ".agents").is_dir() or (candidate / ".git").exists():
            return candidate
    return origin


def resolve_wiki_and_state_dirs(
    wiki_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    cwd: Path | None = None,
) -> tuple[Path, Path]:
    """Resolve `(wiki_root, state_root)` following CLI > env > PLUGIN_DATA > workspace discovery."""
    ws_root = discover_workspace_root(cwd)
    raw_wiki = wiki_dir or os.environ.get("COMPANION_WIKI_DIR") or os.environ.get("ANTIGRAVITYX_WIKI_DIR") or (ws_root / "wiki")
    raw_state = (
        state_dir
        or os.environ.get("COMPANION_WIKI_STATE_DIR")
        or os.environ.get("ANTIGRAVITYX_STATE_DIR")
        or os.environ.get("PLUGIN_DATA")
        or (ws_root / ".state" / SKILL_NAME)
    )
    wiki_resolved = Path(raw_wiki).expanduser().resolve()
    state_resolved = Path(raw_state).expanduser().resolve()
    if (
        state_resolved == wiki_resolved
        or state_resolved.is_relative_to(wiki_resolved)
        or wiki_resolved.is_relative_to(state_resolved)
    ):
        raise ValueError(
            f"Pure Content Rule violation: machine state `{state_resolved}` must not overlap with Markdown root `{wiki_resolved}`."
        )
    return wiki_resolved, state_resolved


def redact_secrets(text: str) -> str:
    """Scrub API keys, Bearer tokens, and secret assignments before persisting Markdown."""
    if not text:
        return ""
    scrubbed = str(text)
    for env_k, env_v in os.environ.items():
        if (
            len(env_v) >= 8
            and env_k.upper().endswith(("_KEY", "_TOKEN", "_SECRET", "_PASSWORD"))
            and not env_v.startswith(("http://", "https://", "/"))
        ):
            scrubbed = scrubbed.replace(env_v, "[REDACTED]")
    for rx, repl in _SECRET_REGEXES:
        scrubbed = rx.sub(repl, scrubbed)
    return scrubbed


def default_review_days(tpl_slug: str) -> int:
    if tpl_slug in ("homelab-host-spec", "homelab-network-matrix", "sop-runbook", "weekly-worklog"):
        return 90
    if tpl_slug in ("adr-decision", "concept-comparison", "proxy-asset-note"):
        return 180
    return 365


def slugify_wiki(raw: str, fallback: str = "note") -> str:
    return re.sub(r"[^a-z0-9]+", "-", (raw or "").strip().lower()).strip("-")[:72] or fallback


def as_slug_list(val: Any) -> list[str]:
    if isinstance(val, (list, tuple)):
        items = list(val)
    elif val:
        items = [x.strip() for x in str(val).split(",")]
    else:
        items = []
    return list(dict.fromkeys(s for x in items if (s := slugify_wiki(str(x), ""))))


def sha16_bytes(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()[:16]


def make_note_uid(prefix: str = "wk") -> str:
    return f"{slugify_wiki(prefix, 'wk')}-{datetime.now(UTC).strftime('%Y%m%d')}-{os.urandom(3).hex()}"


def extract_wikilinks(text: str) -> list[str]:
    return list(
        dict.fromkeys(
            tgt
            for m in WIKILINK_RE.finditer(text or "")
            if (tgt := m.group(1).strip().replace("\\", "/").removesuffix(".md"))
        )
    )


def normalize_related_links(raw_related: Any, body: str) -> list[str]:
    explicit: list[str] = []
    if isinstance(raw_related, (list, tuple)):
        items = list(raw_related)
    elif isinstance(raw_related, str) and raw_related.strip():
        items = [x.strip() for x in raw_related.split(",") if x.strip()]
    else:
        items = []
    for x in items:
        s = str(x).strip()
        if not s:
            continue
        links = extract_wikilinks(s)
        explicit.extend(f"[[{lk}]]" for lk in (links or [s.strip("[]").removesuffix(".md")]))
    inline = [f"[[{r}]]" for r in extract_wikilinks(body)]
    return list(dict.fromkeys([*explicit, *inline]))


def _parse_scalar(val: str) -> Any:
    clean = val.strip()
    if clean.startswith('"') and clean.endswith('"') and len(clean) >= 2:
        return re.sub(r'\\(["\\])', r"\1", clean[1:-1])
    if clean.startswith("'") and clean.endswith("'") and len(clean) >= 2:
        return clean[1:-1].replace("''", "'").replace(r"\'", "'")
    if clean.lower() in ("true", "false"):
        return clean.lower() == "true"
    if re.fullmatch(r"-?\d+", clean):
        return int(clean)
    if re.fullmatch(r"-?\d+\.\d+", clean):
        return round(float(clean), 4)
    return clean


def _split_inline_array(inner: str) -> list[str]:
    items: list[str] = []
    cur: list[str] = []
    depth_sq, in_q = 0, ""
    for ch in inner:
        if in_q:
            in_q = "" if ch == in_q else in_q
            if in_q:
                cur.append(ch)
        elif ch in ('"', "'"):
            in_q = ch
        elif ch == "[":
            depth_sq += 1
            cur.append(ch)
        elif ch == "]":
            depth_sq = max(0, depth_sq - 1)
            cur.append(ch)
        elif ch == "," and depth_sq == 0:
            if tok := "".join(cur).strip().strip("'\""):
                items.append(tok)
            cur = []
        else:
            cur.append(ch)
    if tail := "".join(cur).strip().strip("'\""):
        items.append(tail)
    return items


def _strip_read_file_numbering(text: str) -> str:
    lines = (text or "").replace("\r\n", "\n").splitlines()
    if lines and re.match(r"^#\s+.+\(lines\s+\d+-\d+\s+of\s+\d+\)\s*$", lines[0]):
        lines = lines[1:]
    if len(lines) >= 3 and all(_NUMBERED_LINE_RE.match(ln) for ln in lines[:3]):
        return "\n".join(m.group(1) if (m := _NUMBERED_LINE_RE.match(ln)) else ln for ln in lines)
    return (text or "").replace("\r\n", "\n")


def parse_frontmatter(markdown_text: str) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter (scalars, inline `[...]` arrays, and `- item` block lists)."""
    norm = _strip_read_file_numbering(markdown_text)
    if not norm.startswith("---\n") or (end := norm.find("\n---\n", 4)) == -1:
        return {}, norm
    fm_raw, body = norm[4:end], norm[end + 5 :]
    meta: dict[str, Any] = {}
    list_key = ""
    for raw_ln in fm_raw.splitlines():
        if not raw_ln.strip() or raw_ln.lstrip().startswith("#"):
            continue
        if list_key and re.match(r"^\s*-\s+", raw_ln):
            if item := re.sub(r"^\s*-\s+", "", raw_ln).strip().strip("'\""):
                meta.setdefault(list_key, []).append(item)
            continue
        list_key = ""
        if ":" not in raw_ln:
            continue
        k, _, v = raw_ln.partition(":")
        key, val = k.strip().lower(), v.strip()
        if not key:
            continue
        if not val:
            meta[key], list_key = [], key
        elif val.startswith("[") and val.endswith("]"):
            meta[key] = _split_inline_array(val[1:-1])
        else:
            meta[key] = _parse_scalar(val)
    return meta, body


def _format_yaml_value(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (list, tuple)):
        cleaned = [f'"{sx}"' if any(c in sx for c in (",", ":", "[", "]", "#")) else sx for x in v if (sx := str(x).strip())]
        return f"[{', '.join(cleaned)}]"
    s = str(v).replace("\n", " ").strip()
    if not s:
        return '""'
    needs_q = any(ch in s for ch in (":", "#", "[", "]", "{", "}", ",", '"', "'")) or s.lower() in ("true", "false", "null")
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"' if needs_q else s


def render_frontmatter(meta: dict[str, Any], body: str) -> str:
    """Render deterministic ordered YAML frontmatter and normalized Markdown body."""
    clean_body = (body or "").replace("\r\n", "\n").lstrip("\n")
    ordered = list(CANONICAL_FRONTMATTER_ORDER)
    extra = sorted(k for k in meta if k not in ordered)
    lines = ["---"] + [f"{k}: {_format_yaml_value(meta[k])}" for k in ordered + extra if k in meta and meta[k] not in (None, "")] + ["---"]
    return "\n".join(lines) + "\n\n" + clean_body + ("" if clean_body.endswith("\n") else "\n")


def scrub_conversational_chatter(markdown_text: str) -> str:
    txt = _CHATTER_PREFIX_RE.sub("", (markdown_text or "").replace("\r\n", "\n").strip()).strip()
    if txt.startswith("```") and txt.endswith("```"):
        first_nl = txt.find("\n")
        if first_nl != -1 and txt[:first_nl].strip().lower() in ("```markdown", "```md", "```yaml", "```"):
            txt = txt[first_nl + 1 : -3].strip()
    return txt


def compute_body_metrics(body: str) -> dict[str, int]:
    clean = (body or "").strip()
    return {
        "word_count": len(re.findall(r"\S+", clean)),
        "context_tokens": max(1, (len(clean) + 3) // 4) if clean else 0,
        "code_blocks": len(re.findall(r"^```", clean, re.MULTILINE)) // 2,
        "heading_count": len(HEADING_RE.findall(clean)),
    }


def compute_note_staleness(
    folder: str, tpl: str, verified_at: str, fallback_ts: str, review_days: Any, now_dt: datetime | None = None,
) -> tuple[int, int, bool]:
    ref_dt = now_dt or datetime.now(UTC)
    eff_days = int(review_days) if str(review_days or "").isdigit() and int(review_days) > 0 else default_review_days(tpl)
    raw_ts = (verified_at or fallback_ts or "").strip()
    try:
        ver_dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00")) if raw_ts else ref_dt
        if ver_dt.tzinfo is None:
            ver_dt = ver_dt.replace(tzinfo=UTC)
        age_days = max(0, (ref_dt - ver_dt).days)
    except (ValueError, TypeError, OverflowError):
        age_days = 0
    return age_days, eff_days, (folder == "02_knowledge" and age_days >= eff_days)
