"""SQLite WAL + FTS5 machine-state store and hybrid lexical/RRF search helpers."""

from __future__ import annotations

import contextlib
import math
import re
import sqlite3
import threading
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

WIKI_DDL: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS wiki_notes_index (
        rel_path TEXT PRIMARY KEY,
        stem TEXT NOT NULL,
        folder TEXT NOT NULL,
        domain TEXT DEFAULT '',
        topic TEXT DEFAULT '',
        title TEXT NOT NULL,
        summary TEXT DEFAULT '',
        author TEXT NOT NULL DEFAULT 'companion',
        status TEXT DEFAULT 'active',
        template TEXT DEFAULT '',
        document_type TEXT DEFAULT '',
        tags_json TEXT DEFAULT '[]',
        ontology_json TEXT DEFAULT '[]',
        frontmatter_json TEXT DEFAULT '{}',
        supersedes_json TEXT DEFAULT '[]',
        superseded_by TEXT DEFAULT '',
        uid TEXT DEFAULT '',
        word_count INTEGER DEFAULT 0,
        context_tokens INTEGER DEFAULT 0,
        content_hash TEXT NOT NULL,
        mtime_ns INTEGER DEFAULT 0,
        updated_at TEXT DEFAULT '',
        last_verified_at TEXT DEFAULT '',
        review_after_days INTEGER DEFAULT 365,
        excerpt TEXT DEFAULT '',
        body_text TEXT DEFAULT ''
    )""",
    "CREATE VIRTUAL TABLE IF NOT EXISTS wiki_fts USING fts5(rel_path UNINDEXED, title, tags, body_text)",
    """CREATE TABLE IF NOT EXISTS wiki_links_index (
        source_path TEXT NOT NULL,
        target_ref TEXT NOT NULL,
        resolved_path TEXT DEFAULT '',
        PRIMARY KEY (source_path, target_ref)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_wiki_links_resolved ON wiki_links_index(resolved_path)",
    "CREATE INDEX IF NOT EXISTS idx_wiki_notes_stem ON wiki_notes_index(stem)",
    """CREATE TABLE IF NOT EXISTS wiki_read_telemetry (
        rel_path TEXT PRIMARY KEY,
        read_count INTEGER DEFAULT 0,
        last_read_at TEXT DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS wiki_curation_sessions (
        curation_id TEXT PRIMARY KEY,
        inbox_paths_json TEXT NOT NULL,
        candidate_paths_json TEXT NOT NULL,
        required_reads_json TEXT NOT NULL,
        read_paths_json TEXT NOT NULL DEFAULT '[]',
        status TEXT NOT NULL DEFAULT 'open',
        validated_plan_json TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS wiki_curation_history (
        tx_id TEXT PRIMARY KEY,
        curation_id TEXT DEFAULT '',
        strategy TEXT NOT NULL,
        actor TEXT NOT NULL,
        summary TEXT NOT NULL,
        inbox_archives_json TEXT NOT NULL,
        knowledge_archives_json TEXT NOT NULL,
        output_paths_json TEXT NOT NULL,
        repointed_links_json TEXT NOT NULL DEFAULT '[]',
        reverted INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    )""",
)

SUMMARY_COLS: list[str] = [
    "rel_path", "stem", "folder", "domain", "topic", "title", "summary", "author",
    "status", "template", "document_type", "tags_json", "ontology_json", "frontmatter_json",
    "superseded_by", "content_hash", "updated_at", "last_verified_at", "review_after_days", "excerpt",
]

_WORD_RE = re.compile(r"[a-zA-Z0-9_]{2,}")
_STOP_WORDS_SEM = frozenset({
    "a", "about", "all", "also", "an", "and", "any", "are", "as", "at", "be", "been", "but", "by",
    "can", "did", "do", "does", "for", "from", "get", "had", "has", "have", "how", "i", "if", "in",
    "into", "is", "it", "its", "just", "me", "my", "no", "not", "of", "on", "or", "our", "out", "so",
    "some", "than", "that", "the", "their", "them", "then", "there", "these", "they", "this", "to",
    "up", "us", "was", "we", "were", "what", "when", "where", "which", "who", "why", "will", "with",
    "would", "you", "your",
})
_GENERAL_SYNONYMS: tuple[tuple[str, ...], ...] = (
    ("gpu", "vram", "graphics", "cuda", "accelerator"),
    ("pause", "delay", "latency", "slow", "swap", "transition", "unload", "reload"),
    ("recipe", "cook", "meal", "dish", "ingredient", "kitchen"),
    ("budget", "expense", "receipt", "spend", "cost", "finance", "invoice"),
    ("appointment", "calendar", "schedule", "meeting", "event", "reminder"),
    ("study", "course", "flashcard", "quiz", "review", "learn"),
)
_FM_KEY_ALIASES: dict[str, str] = {
    "tag": "tags", "ont": "ontology", "dom": "domain", "tpl": "template",
    "type": "document_type", "doc": "document_type", "dir": "folder", "path": "folder",
}
_FM_TOKEN_RE = re.compile(r'(?:^|\s)(?:#([a-zA-Z0-9_-]+)|([a-zA-Z_][a-zA-Z0-9_-]*):(?:"([^"]+)"|\'([^\']+)\'|([^\s]+)))')


class WikiStateStore:
    """Thread-safe SQLite WAL + FTS5 state store isolated inside `.state/knowledge-wiki/`."""

    def __init__(self, state_dir: Path, db_filename: str = "wiki.sqlite3") -> None:
        self.state_dir = Path(state_dir).resolve()
        self.db_path = self.state_dir / db_filename
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    @property
    def conn(self) -> sqlite3.Connection:
        with self._lock:
            if self._conn is not None and not self.db_path.exists():
                with contextlib.suppress(Exception):
                    self._conn.close()
                self._conn = None
            if self._conn is None:
                self.state_dir.mkdir(parents=True, exist_ok=True)
                c = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=10.0)
                c.execute("PRAGMA journal_mode=WAL;")
                c.execute("PRAGMA synchronous=NORMAL;")
                c.execute("PRAGMA foreign_keys=ON;")
                c.execute("PRAGMA busy_timeout=5000;")
                for ddl in WIKI_DDL:
                    c.execute(ddl)
                c.commit()
                self._conn = c
            return self._conn

    @contextlib.contextmanager
    def write_tx(self) -> Iterator[sqlite3.Cursor]:
        with self._lock:
            c = self.conn
            cur = c.cursor()
            try:
                yield cur
                c.commit()
            except BaseException:
                if c.in_transaction:
                    with contextlib.suppress(Exception):
                        c.rollback()
                raise

    def fetch_rows(self, sql: str, params: Sequence[Any] = ()) -> list[tuple[Any, ...]]:
        with self._lock:
            return list(self.conn.execute(sql, tuple(params)).fetchall())

    def fetch_dicts(self, cols: Sequence[str], sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        rows = self.fetch_rows(sql, params)
        return [dict(zip(cols, r, strict=False)) for r in rows]

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                with contextlib.suppress(Exception):
                    self._conn.close()
                self._conn = None


def _stem_word(word: str) -> str:
    w = word.lower().strip("_")
    if len(w) <= 3:
        return w
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    for suf in ("ization", "ational", "fulness", "ousness", "iveness", "ication"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    for suf in ("ing", "tion", "sion", "ment", "ness", "able", "ible", "ally", "edly"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            base = w[: -len(suf)]
            return base[:-1] if len(base) >= 4 and base[-1] == base[-2] else base
    for suf in ("ed", "es", "er", "or", "ly", "al", "ic", "ou", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3 and not w.endswith(("ss", "us", "is")):
            return w[: -len(suf)]
    return w


def tokenize_stems(text: str) -> list[str]:
    out: list[str] = []
    for tok in _WORD_RE.findall((text or "").lower()):
        for part in tok.split("_"):
            if len(part) >= 2 and part not in _STOP_WORDS_SEM:
                out.append(_stem_word(part))
    return out


def _sparse_embed(text: str) -> dict[str, float]:
    stems = tokenize_stems(text)
    if not stems:
        return {}
    weights: dict[str, float] = {}
    stem_set = set(stems)
    for c_idx, grp in enumerate(_GENERAL_SYNONYMS):
        if stem_set & {_stem_word(w) for w in grp}:
            weights[f"c:{c_idx}"] = 1.6
    for idx, st in enumerate(stems):
        weights[f"w:{st}"] = weights.get(f"w:{st}", 0.0) + 2.0
        if idx + 1 < len(stems):
            bg = f"b:{st}_{stems[idx + 1]}"
            weights[bg] = weights.get(bg, 0.0) + 1.4
        if len(st) >= 4:
            for g_i in range(min(len(st) - 3, 6)):
                gm = f"g:{st[g_i : g_i + 4]}"
                weights[gm] = weights.get(gm, 0.0) + 0.45
    dampened = {k: (1.0 + math.log(v)) if v > 1.0 else v for k, v in weights.items()}
    d_norm = math.sqrt(sum(v * v for v in dampened.values())) or 1.0
    return {k: v / d_norm for k, v in dampened.items()}


def semantic_similarity(text_a: str, text_b: str) -> float:
    va, vb = _sparse_embed(text_a), _sparse_embed(text_b)
    if not va or not vb:
        return 0.0
    if len(va) > len(vb):
        va, vb = vb, va
    return max(0.0, min(1.0, sum(val * vb.get(k, 0.0) for k, val in va.items())))


def hybrid_rrf_rank(
    query: str,
    candidates: Sequence[tuple[Any, str]],
    lexical_ids: Iterable[Any] = (),
    limit: int = 20,
    min_semantic_score: float = 0.13,
    rrf_k: int = 60,
) -> list[Any]:
    """Fuse BM25/FTS5 lexical ranks with stem/n-gram cosine similarity via Reciprocal Rank Fusion."""
    q_stems = tokenize_stems(query)
    q_vec = _sparse_embed(query)
    lex_list = list(lexical_ids)
    lex_rank = {doc_id: rank for rank, doc_id in enumerate(lex_list, 1)}

    sem_scored: list[tuple[float, Any]] = []
    if q_vec:
        for doc_id, text in candidates:
            d_vec = _sparse_embed(text)
            if not d_vec:
                continue
            sim = sum(val * d_vec.get(k, 0.0) for k, val in q_vec.items())
            if doc_id in lex_rank or not lex_rank and sim >= min_semantic_score or lex_rank and sim >= 0.25 and bool(q_stems) and all(f"w:{st}" in d_vec for st in q_stems):
                sem_scored.append((sim, doc_id))
    sem_scored.sort(key=lambda item: item[0], reverse=True)
    sem_rank = {doc_id: (rank, sim) for rank, (sim, doc_id) in enumerate(sem_scored, 1)}

    all_ids: list[Any] = []
    seen: set[Any] = set()
    for did in (*lex_list, *(did for _, did in sem_scored)):
        if did not in seen:
            seen.add(did)
            all_ids.append(did)

    fused: list[tuple[float, Any]] = []
    for did in all_ids:
        score = 0.0
        if did in lex_rank:
            score += 1.0 / (rrf_k + lex_rank[did])
        if did in sem_rank:
            s_rk, sim = sem_rank[did]
            score += (1.15 * (0.5 + sim)) / (rrf_k + s_rk)
        fused.append((score, did))
    fused.sort(key=lambda item: item[0], reverse=True)
    return [did for _, did in fused[: max(1, limit)]]


def flatten_frontmatter_fts(meta: dict[str, Any], tags: list[str], ont: list[str], summary: str) -> str:
    parts: list[str] = [*tags, *ont, summary]
    for k, v in meta.items():
        ks = str(k).strip().lower()
        if not ks or v in (None, "", []):
            continue
        vals = [str(x).strip() for x in v if str(x).strip()] if isinstance(v, (list, tuple)) else [str(v).strip()]
        for sv in vals:
            parts.extend([ks, sv, f"{ks}:{sv}"])
    return " ".join(parts)


def parse_frontmatter_query(query: str) -> tuple[list[tuple[str, str]], str]:
    filters: list[tuple[str, str]] = []
    spans: list[tuple[int, int]] = []
    for m in _FM_TOKEN_RE.finditer(query or ""):
        if m.group(1):
            filters.append(("tags", m.group(1).lower()))
            spans.append(m.span())
            continue
        raw_k = (m.group(2) or "").lower()
        raw_v = (m.group(3) or m.group(4) or m.group(5) or "").strip()
        if raw_k in ("http", "https") or raw_v.startswith("//") or not raw_v:
            continue
        filters.append((_FM_KEY_ALIASES.get(raw_k, raw_k), raw_v))
        spans.append(m.span())
    if not spans:
        return [], (query or "").strip()
    rem: list[str] = []
    last = 0
    for s, e in spans:
        rem.append(query[last:s])
        last = e
    rem.append(query[last:])
    return filters, re.sub(r"\s+", " ", "".join(rem)).strip()


def match_frontmatter_row(row: dict[str, Any], filters: list[tuple[str, str]]) -> tuple[bool, list[str]]:
    raw_meta = row.get("frontmatter")
    meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
    matched_labels: list[str] = []
    for key, raw_val in filters:
        choices = [c.strip().lower() for c in raw_val.split(",") if c.strip()]
        if not choices:
            continue
        if key == "has":
            ok = any((c in meta and meta[c] not in (None, "", [])) or bool(row.get(c)) for c in choices)
        elif key == "stale":
            want = choices[0] in ("true", "1", "yes")
            ok = bool(row.get("stale")) is want
        elif key == "folder":
            rp = str(row.get("rel_path") or "").lower()
            fl = str(row.get("folder") or "").lower()
            ok = any(fl == c or rp.startswith(c.rstrip("/") + "/") or c in rp for c in choices)
        else:
            cand_vals: list[str] = []
            for src in (row.get(key), meta.get(key)):
                if isinstance(src, (list, tuple)):
                    cand_vals.extend(str(x).lower() for x in src if str(x).strip())
                elif src not in (None, ""):
                    cand_vals.append(str(src).lower())
            ok = any(any(c == cv or c in cv for cv in cand_vals) for c in choices)
        if not ok:
            return False, []
        matched_labels.append(f"{key}:{raw_val}")
    return True, matched_labels
