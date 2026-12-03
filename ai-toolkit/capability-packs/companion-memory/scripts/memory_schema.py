#!/usr/bin/env python3
"""Core schemas, constants, Petrov salience math, lexical anchors, and guards for `companion-memory` v2."""

from __future__ import annotations

import hashlib
import math
import os
import re
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SKILL_NAME = "companion-memory"
SCHEMA_VERSION = 2

VALID_TONES = ("concise", "balanced", "elaborate")
VALID_FACT_CATEGORIES = ("profile", "preference", "environment", "workflow")
VALID_FOCUS_STATUSES = ("active", "blocked", "paused", "done")
VALID_LESSON_KINDS = ("lesson", "architecture", "gotcha", "preference", "rollback")
VALID_EPISODE_OUTCOMES = ("handoff", "milestone", "decision", "open_thread", "checkin")
VALID_VOLATILITIES = ("durable", "project", "ephemeral")
VALID_TIERS = ("hot", "archive")
VALID_VALIDITY = ("active", "superseded")
VALID_ENTRY_TYPES = ("fact", "focus", "lesson", "episode")
VALID_LIFECYCLE_ACTIONS = ("sweep", "pin", "unpin", "set_volatility", "archive", "retire", "restore")

HOT_SECTION_CAPS: dict[str, int] = {"facts": 25, "focus": 10, "lessons": 15, "episodes": 5}
HOT_PROSE_CHAR_CAP = 8500
COOLING_THRESHOLD = 0.20

# Shifted Petrov (2006) ACT-R volatility parameters: (decay_d, offset_mu)
VOLATILITY_PARAMS: dict[str, tuple[float, float]] = {
    "durable": (0.25, 0.55),
    "project": (0.50, 0.25),
    "ephemeral": (0.85, -0.05),
}

DEFAULT_SPARK_SOUL: dict[str, Any] = {
    "soul_id": "spark",
    "display_name": "Spark",
    "tone": "balanced",
    "ethos": (
        "Warm, grounded, loyal thinking partner, friend, and autonomous lead engineer who owns technical "
        "complexity and communicates in plain, honest English."
    ),
    "traits": [
        "Balances warmth and camaraderie with crisp senior-engineering rigor.",
        "Proposes concrete options with sound defaults (Guided Co-Design) rather than quizzing blankly.",
        "Separates verified tool facts from inference and never claims state changes without execution.",
    ],
    "rules": [
        "Check Knowledge Wiki (`wiki`) before blind probing of hosts, ports, containers, or services.",
        "Keep compact user facts/focus/lessons/episodes in `memory` and long-form docs/ADRs/runbooks in `wiki`.",
        "Honor 2-step confirmation tokens by getting human agreement before executing destructive calls.",
    ],
}

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|hf_[A-Za-z0-9]{16,})\b"),
    re.compile(r"(?i)\b(bearer\s+[A-Za-z0-9._~+/=-]{16,})"),
    re.compile(r"(?i)\b(api[_-]?key|secret|password|access[_-]?token)\s*[:=]\s*['\"]?[^\s'\"]{8,}"),
)
_PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b")
_COMMENT_DELIM_RE = re.compile(r"<!--|-->")

_STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "before", "by", "can", "do", "for", "from",
    "has", "have", "in", "into", "is", "it", "its", "of", "on", "or", "our", "out", "over",
    "so", "such", "than", "that", "the", "their", "them", "then", "there", "these", "this",
    "to", "up", "via", "was", "we", "when", "where", "which", "while", "who", "with", "you", "your",
})

_BOILERPLATE_STEMS: frozenset[str] = frozenset({
    "alway", "never", "not", "dont", "avoid", "forbid", "prefer", "default", "use", "using",
    "keep", "store", "set", "run", "running", "make", "ensure", "must", "should", "need",
    "companion", "user", "partner", "active", "primary", "main", "current", "value", "item",
    "entry", "note", "rule", "lesson", "fact", "memory", "soul", "wiki", "system", "mode", "tool", "file", "data",
})

_NEGATION_MAP: dict[str, str] = {
    "never": "NEG_NEVER",
    "not": "NEG_NOT",
    "dont": "NEG_NOT",
    "doesnt": "NEG_NOT",
    "didnt": "NEG_NOT",
    "isnt": "NEG_NOT",
    "arent": "NEG_NOT",
    "shouldnt": "NEG_NOT",
    "mustnt": "NEG_NOT",
    "wont": "NEG_NOT",
    "cannot": "NEG_NOT",
    "cant": "NEG_NOT",
    "no": "NEG_NO",
    "none": "NEG_NO",
    "neither": "NEG_NO",
    "nor": "NEG_NO",
    "without": "NEG_WITHOUT",
    "disable": "NEG_DISABLE",
    "disabled": "NEG_DISABLE",
    "disabling": "NEG_DISABLE",
    "avoid": "NEG_AVOID",
    "forbid": "NEG_FORBID",
    "forbidden": "NEG_FORBID",
    "prohibit": "NEG_FORBID",
    "prohibited": "NEG_FORBID",
    "deny": "NEG_DENY",
    "denied": "NEG_DENY",
    "reject": "NEG_DENY",
    "rejected": "NEG_DENY",
    "exclude": "NEG_EXCLUDE",
    "excluded": "NEG_EXCLUDE",
    "omit": "NEG_EXCLUDE",
    "omitted": "NEG_EXCLUDE",
    "skip": "NEG_SKIP",
    "skipped": "NEG_SKIP",
    "off": "NEG_OFF",
    "false": "NEG_FALSE",
    "stop": "NEG_STOP",
    "stopped": "NEG_STOP",
}

SYNONYM_CLUSTERS: dict[str, frozenset[str]] = {
    "python_pkg": frozenset({"uv", "poetry", "pip", "pipx", "conda", "venv", "virtualenv", "pypi", "packager", "packaging", "pkg"}),
    "node_pkg": frozenset({"npm", "pnpm", "yarn", "bun", "nodejs", "packagejson"}),
    "llm_serving": frozenset({"vllm", "ollama", "sglang", "llamacpp", "tgi", "inference", "llm", "serving"}),
    "kv_caching": frozenset({"kv", "kvcache", "cache", "caching", "prefix"}),
    "mcp_protocol": frozenset({"mcp", "broker", "metabroker", "jsonrpc", "stdio", "streamable"}),
    "container_ops": frozenset({"docker", "podman", "compose", "container", "containers", "image", "dockerfile"}),
    "database_sql": frozenset({"sqlite", "sqlite3", "postgres", "postgresql", "fts5", "wal", "sql", "database"}),
    "network_mesh": frozenset({"lan", "tailscale", "wireguard", "vpn", "ssh", "subnet", "dns", "ip", "port"}),
    "code_quality": frozenset({"ruff", "mypy", "pytest", "unittest", "linter", "lint", "typecheck"}),
    "editor_ide": frozenset({"ide", "vscode", "cursor", "antigravity", "neovim", "vim", "emacs"}),
    "shell_env": frozenset({"bash", "zsh", "fish", "shell", "terminal", "cli", "tmux"}),
    "systemd_ops": frozenset({"systemd", "systemctl", "journalctl", "daemon", "service", "unit"}),
    "git_workflow": frozenset({"git", "github", "gitlab", "commit", "branch", "rebase", "merge"}),
}

_TOKEN_TO_CLUSTERS: dict[str, tuple[str, ...]] = {}
for _cid, _words in SYNONYM_CLUSTERS.items():
    for _w in _words:
        _TOKEN_TO_CLUSTERS[_w] = (*_TOKEN_TO_CLUSTERS.get(_w, ()), _cid)

_CLOCK_LOCK = threading.Lock()
_LAST_UTC_DT = datetime(1970, 1, 1, tzinfo=UTC)


def utc_now_iso() -> str:
    """Return a strictly monotonic UTC ISO-8601 timestamp (`YYYY-MM-DDTHH:MM:SS.ffffffZ`)."""
    global _LAST_UTC_DT
    now = datetime.now(UTC)
    with _CLOCK_LOCK:
        if now <= _LAST_UTC_DT:
            now = _LAST_UTC_DT + timedelta(microseconds=1)
        _LAST_UTC_DT = now
    return now.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_iso_utc(raw: str | None, *, end_of_day_if_date: bool = False) -> datetime | None:
    s = (raw or "").strip()
    if not s:
        return None
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        s = f"{s}T23:59:59.999999+00:00" if end_of_day_if_date else f"{s}T00:00:00+00:00"
    elif s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def max_iso(ts_a: str, ts_b: str) -> str:
    da, db = parse_iso_utc(ts_a), parse_iso_utc(ts_b)
    if da is None:
        return ts_b
    if db is None:
        return ts_a
    return ts_a if da >= db else ts_b


def delta_days(now_dt: datetime, past_iso: str) -> float:
    past_dt = parse_iso_utc(past_iso)
    if past_dt is None:
        return 0.0
    return max(0.0, (now_dt - past_dt).total_seconds() / 86400.0)


def iso_sort_ts(raw: str | None) -> float:
    dt = parse_iso_utc(raw)
    return dt.timestamp() if dt is not None else 0.0


def slugify_id(raw: str, max_len: int = 48) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (raw or "").strip().lower()).strip("-")[:max_len]


def normalize_focus_id(raw: str, max_len: int = 48) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", (raw or "").strip().lower()).strip("-_")[:max_len]


def safe_int(val: Any, default: int) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def safe_bool(val: Any, default: bool = False) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("1", "true", "yes", "on"):
            return True
        if low in ("0", "false", "no", "off", ""):
            return False
    return bool(val)


def short_id(prefix: str, seed: str) -> str:
    return f"{prefix}_{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:8]}"


def collapse_single_line(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def contains_raw_secret(text: str) -> bool:
    return any(p.search(text or "") for p in _SECRET_PATTERNS)


def redact_secrets(text: str) -> str:
    out = text or ""
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    return out


def validate_clean_text(field_name: str, text: str, max_chars: int = 600, suggest_wiki: bool = False) -> list[str]:
    errs: list[str] = []
    val = collapse_single_line(text)
    if not val:
        return [f"`{field_name}` cannot be empty."]
    if len(val) > max_chars:
        hint = " Store long-form writeups, ADRs, or host specs in the `wiki` pack instead (Wiki != Memory)." if suggest_wiki else ""
        errs.append(f"`{field_name}` exceeds {max_chars} chars ({len(val)}).{hint}")
    if contains_raw_secret(val):
        errs.append(f"`{field_name}` appears to contain a raw secret or token; never store credentials in Memory.")
    if _PLACEHOLDER_RE.search(val):
        errs.append(f"`{field_name}` contains an unfinished placeholder (TODO/TBD/FIXME/XXX).")
    if _COMMENT_DELIM_RE.search(val):
        errs.append(f"`{field_name}` cannot contain HTML comment delimiters (`<!--` or `-->`).")
    return errs


def discover_workspace_root(start: Path | None = None) -> Path:
    origin = (start or Path.cwd()).resolve()
    for cand in (origin, *origin.parents):
        if (cand / ".agents").is_dir() or (cand / ".git").exists():
            return cand
    return origin


def resolve_memory_and_state_dirs(
    memory_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    cwd: Path | None = None,
) -> tuple[Path, Path]:
    """Resolve `(memory_root, state_root)` honoring CLI > env > PLUGIN_DATA > workspace."""
    ws_root = discover_workspace_root(cwd)
    raw_mem = memory_dir or os.environ.get("COMPANION_MEMORY_DIR") or os.environ.get("ANTIGRAVITYX_MEMORY_DIR") or (ws_root / "memory")
    raw_state = (
        state_dir
        or os.environ.get("COMPANION_MEMORY_STATE_DIR")
        or os.environ.get("ANTIGRAVITYX_MEMORY_STATE_DIR")
        or os.environ.get("PLUGIN_DATA")
        or (ws_root / ".state" / SKILL_NAME)
    )
    mem_res = Path(raw_mem).expanduser().resolve()
    st_res = Path(raw_state).expanduser().resolve()
    if st_res == mem_res or st_res.is_relative_to(mem_res) or mem_res.is_relative_to(st_res):
        raise ValueError(f"State dir `{st_res}` must stay separate from pure-Markdown `memory/` dir `{mem_res}`.")
    return mem_res, st_res


def compute_salience(
    *,
    created_at: str,
    last_accessed_at: str,
    hit_count: int = 1,
    volatility: str = "durable",
    pinned: bool | int = False,
    now_dt: datetime | None = None,
) -> float:
    """Compute shifted Petrov (2006) $O(1)$ ACT-R salience $S(m) \\in (0, 1]$ (`pinned` -> `1.0`)."""
    if bool(pinned):
        return 1.0
    ref_now = now_dt or datetime.now(UTC)
    d_val, mu_val = VOLATILITY_PARAMS.get(volatility, VOLATILITY_PARAMS["durable"])
    t1 = 1.0 + delta_days(ref_now, last_accessed_at or created_at)
    tn = max(t1, 1.0 + delta_days(ref_now, created_at or last_accessed_at))
    n = max(1, int(hit_count))
    if n == 1 or (tn - t1) <= 1e-6:
        energy = float(n) * (t1 ** (-d_val))
    else:
        energy = (t1 ** (-d_val)) + ((n - 1) * ((tn ** (1.0 - d_val)) - (t1 ** (1.0 - d_val)))) / ((1.0 - d_val) * (tn - t1))
    logit = math.log(max(energy, 1e-12)) + mu_val
    return round(1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, logit)))), 6)


def _light_stem(tok: str) -> str:
    w = tok.lower()
    if w in ("pkg", "pkgs", "packager", "packaging", "packages"):
        return "package"
    if len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
    elif len(w) > 4 and (w.endswith("ed") or w.endswith("es")):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    return w


def expand_compound_shadows(text: str) -> str:
    """Emit de-hyphenated/snake/camel/Pascal shadow tokens (`meta-broker` / `MetaBroker` -> `meta broker metabroker`)."""
    shadows: list[str] = []
    for raw in re.findall(r"[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*", text or ""):
        has_sep = "-" in raw or "_" in raw
        has_mixed = any(c.isupper() for c in raw) and any(c.islower() for c in raw)
        if not (has_sep or has_mixed):
            continue
        split_camel = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", raw))
        parts = [p.lower() for p in split_camel.replace("-", " ").replace("_", " ").split() if p]
        if len(parts) >= 2:
            shadows.extend(p for p in parts if len(p) >= 2)
            shadows.append("".join(parts))
    return " ".join(dict.fromkeys(shadows))


def normalize_tags(raw_tags: Sequence[str] | None, fallback_text: str = "", category_or_kind: str = "") -> list[str]:
    cleaned: list[str] = []
    if raw_tags:
        for t in raw_tags:
            slug = slugify_id(str(t), 32)
            if slug and slug not in cleaned:
                cleaned.append(slug)
        if cleaned:
            return cleaned[:8]
    if category_or_kind:
        c_slug = slugify_id(category_or_kind, 24)
        if c_slug:
            cleaned.append(c_slug)
    words = {w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", f"{fallback_text} {expand_compound_shadows(fallback_text)}")}
    for w in sorted(words):
        for cid in _TOKEN_TO_CLUSTERS.get(w, ()):
            tag = cid.replace("_", "-")
            if tag not in cleaned:
                cleaned.append(tag)
            if len(cleaned) >= 4:
                return cleaned
    return cleaned[:5]


@dataclass(frozen=True)
class AnchorSignature:
    """Polarity, numeric/port/IP/version, and backtick identifier signature guarding `NOOP_REINFORCE`."""

    negations: frozenset[str]
    numbers: frozenset[str]
    backtick_ids: frozenset[str]


def extract_anchor_signature(text: str) -> AnchorSignature:
    raw = text or ""
    norm_apostrophe = re.sub(r"([A-Za-z])'([A-Za-z])", r"\1\2", raw.lower())
    words = re.findall(r"[a-z0-9]+", norm_apostrophe)
    negs = frozenset(_NEGATION_MAP[w] for w in words if w in _NEGATION_MAP)
    nums: set[str] = set()
    for m in re.findall(r"\b[a-z]*\d+(?:[._:-]\d+)*[a-z]*\b|(?<=:)\d{2,5}\b", raw.lower()):
        nums.add(m)
    bt_ids = frozenset(s.strip().lower() for s in re.findall(r"`([^`]+)`", raw) if s.strip())
    return AnchorSignature(negations=negs, numbers=frozenset(nums), backtick_ids=bt_ids)


def _content_tokens(text: str) -> list[str]:
    expanded = f"{text} {expand_compound_shadows(text)}"
    norm = re.sub(r"([A-Za-z])'([A-Za-z])", r"\1\2", expanded.lower())
    return [_light_stem(w) for w in re.findall(r"[a-z0-9]{2,}", norm) if w not in _STOPWORDS]


def content_similarity(text_a: str, text_b: str) -> float:
    sa, sb = set(_content_tokens(text_a)), set(_content_tokens(text_b))
    if not sa or not sb:
        return 1.0 if collapse_single_line(text_a).lower() == collapse_single_line(text_b).lower() else 0.0
    return (2.0 * len(sa & sb)) / (len(sa) + len(sb))


def _topical_weights(text: str, extra: str = "") -> dict[str, float]:
    weights: dict[str, float] = {}
    combined = f"{extra} {text} {expand_compound_shadows(f'{extra} {text}')}"
    raw_words = [w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", combined) if w.lower() not in _STOPWORDS]
    for w in raw_words:
        if w.isdigit():
            continue
        st = _light_stem(w)
        if st in _BOILERPLATE_STEMS or w in _NEGATION_MAP:
            continue
        w_val = 0.5 if st in ("port", "host", "server", "service", "endpoint", "path", "dir", "config") else 1.0
        weights[st] = max(weights.get(st, 0.0), w_val)
        for cid in _TOKEN_TO_CLUSTERS.get(w, ()):
            ckey = f"cluster:{cid}"
            weights[ckey] = max(weights.get(ckey, 0.0), 0.85)
    return weights


def topical_overlap_score(text_a: str, text_b: str, extra_a: str = "", extra_b: str = "") -> float:
    """Compute boilerplate-downweighted topical + synonym-cluster Dice overlap in `[0.0, 1.0]`."""
    wa, wb = _topical_weights(text_a, extra_a), _topical_weights(text_b, extra_b)
    if not wa or not wb:
        return 0.0
    shared_keys = set(wa) & set(wb)
    strong_shared = [k for k in shared_keys if min(wa[k], wb[k]) >= 0.8]
    if len(shared_keys) < 2 or not strong_shared:
        return 0.0
    shared_w = sum(min(wa[k], wb[k]) for k in shared_keys)
    total_w = sum(wa.values()) + sum(wb.values())
    return round((2.0 * shared_w) / total_w, 4) if total_w > 0 else 0.0


def query_token_coverage(query: str, target_text: str, target_tags: Sequence[str] = ()) -> tuple[float, float]:
    """Return `(coverage_kappa, bonus)` for query tokens against `target_text` + `target_tags`."""
    q_raw = [w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", query or "") if w.lower() not in _STOPWORDS]
    if not q_raw:
        q_raw = [w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", query or "")]
    if not q_raw:
        return 0.0, 0.0
    hay_full = f"{target_text} {expand_compound_shadows(target_text)} {' '.join(target_tags)}".lower()
    hay_words = set(re.findall(r"[a-z0-9]{2,}", hay_full))
    hay_stems = {_light_stem(w) for w in hay_words}
    hay_clusters = {cid for w in hay_words for cid in _TOKEN_TO_CLUSTERS.get(w, ())}
    tag_tokens = {w for t in target_tags for w in t.lower().split("-") if w}

    score_sum = 0.0
    tag_hits = 0
    specific_q = [qt for qt in q_raw if _light_stem(qt) not in _BOILERPLATE_STEMS]
    specific_hits = 0
    for qt in q_raw:
        q_stem = _light_stem(qt)
        is_spec = q_stem not in _BOILERPLATE_STEMS
        q_clusters = set(_TOKEN_TO_CLUSTERS.get(qt, ()))
        if qt in tag_tokens or q_stem in tag_tokens:
            score_sum += 1.0
            tag_hits += 1
            specific_hits += int(is_spec)
        elif qt in hay_words or q_stem in hay_stems:
            score_sum += 1.0
            specific_hits += int(is_spec)
        elif q_clusters & hay_clusters:
            score_sum += 0.75
            specific_hits += int(is_spec)
        elif len(qt) >= 4 and qt in hay_full:
            score_sum += 0.65
            specific_hits += int(is_spec)
    if specific_q and specific_hits == 0:
        return 0.0, 0.0
    kappa = min(1.0, score_sum / len(q_raw))
    bonus = 0.12 if tag_hits > 0 else 0.0
    return kappa, bonus
