#!/usr/bin/env python3
"""Pure-Markdown renderers, lossless `<!-- mem:{...} -->` parsers, comment stripper, and atomic writer."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from memory_schema import (  # noqa: E402
    DEFAULT_SPARK_SOUL,
    VALID_EPISODE_OUTCOMES,
    VALID_FACT_CATEGORIES,
    VALID_FOCUS_STATUSES,
    VALID_LESSON_KINDS,
    VALID_TONES,
    VALID_VOLATILITIES,
    collapse_single_line,
    normalize_tags,
    safe_int,
    short_id,
    slugify_id,
    utc_now_iso,
)

_MEM_COMMENT_RE = re.compile(r"[ \t]*<!--\s*mem:(.*?)-->")
_MEM_UNCLOSED_RE = re.compile(r"[ \t]*<!--\s*mem:[^\n]*$", re.MULTILINE)
_FACT_LINE_RE = re.compile(r"^-\s+\*\*\[([a-z0-9_-]+)\]\s+`([^`]+)`\*\*(?:\s+\*\([^)]*\)\*)?:\s+(.+)$")
_FOCUS_LINE_RE = re.compile(r"^-\s+\*\*`\[([a-z]+)\]`\s+(.+)\*\*(?:\s+\(`([a-z0-9_-]+)`\))?(?=\s+—\s+\*Next\*:|\s+\*\(Blocker:|\s*$)(.*)$")
_LESSON_LINE_RE = re.compile(r"^-\s+\*\*\[([a-z0-9_-]+)\]\*\*(?:\s+\(([^,)]+),\s*`([^`]+)`(?:,\s*\*[^*]+\*)?\))?:\s+(.+)$")
_EPISODE_LINE_RE = re.compile(r"^-\s+\*\*\[([a-z0-9_-]+)\]\*\*(?:\s+\(([^,)]+),\s*`([^`]+)`(?:,\s*\*[^*]+\*)?\))?:\s+(.+)$")


def strip_mem_comments(markdown_text: str) -> str:
    """Strip inline `<!-- mem:{...} -->` metadata comments for clean MCP resource/prompt reads."""
    return _MEM_UNCLOSED_RE.sub("", _MEM_COMMENT_RE.sub("", markdown_text or ""))


def _encode_mem_comment(meta: dict[str, Any]) -> str:
    compact = {k: v for k, v in meta.items() if v not in (None, "", [], False, 0) or k in ("pin", "hits")}
    raw = json.dumps(compact, ensure_ascii=False, separators=(",", ":")).replace("-->", "--\\u003e")
    return f" <!-- mem:{raw} -->"


def _extract_mem_comment(line: str) -> tuple[str, dict[str, Any]]:
    m = _MEM_COMMENT_RE.search(line)
    clean = strip_mem_comments(line).strip()
    if not m:
        return clean, {}
    try:
        parsed = json.loads(m.group(1).strip())
        return clean, parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return clean, {}


def compute_file_fingerprint(path: Path) -> tuple[int, int, str]:
    """Return `(mtime_ns, size_bytes, sha256_16)` for manifest tracking."""
    st = path.stat()
    raw = path.read_bytes()
    return st.st_mtime_ns, st.st_size, hashlib.sha256(raw).hexdigest()[:16]


def atomic_write_markdown(path: Path, content: str) -> None:
    """Atomically replace a `.md` file using a temporary `.md` sibling and `os.replace()`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.stem}.{os.getpid()}.{threading.get_ident()}.md")
    try:
        tmp_path.write_text(content, encoding="utf-8", newline="\n")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def render_soul_markdown(soul: dict[str, Any], is_active_identity: bool = False) -> str:
    header = (
        f"# Companion Soul & Identity (`IDENTITY.md` — Active Profile: `{soul['soul_id']}`)"
        if is_active_identity
        else f"# Soul Profile: {soul['display_name']} (`{soul['soul_id']}`)"
    )
    traits = "\n".join(f"- {collapse_single_line(t)}" for t in soul.get("traits", [])) or "- Grounded, clear, and reliable."
    rules = "\n".join(f"- {collapse_single_line(r)}" for r in soul.get("rules", [])) or "- Verify facts with tools before claiming completion."
    return (
        f"---\n"
        f"soul_id: {soul['soul_id']}\n"
        f"display_name: {json.dumps(soul['display_name'], ensure_ascii=False)}\n"
        f"tone: {soul['tone']}\n"
        f"updated_at: {json.dumps(soul['updated_at'])}\n"
        f"---\n\n"
        f"{header}\n\n"
        f"## Ethos\n{collapse_single_line(soul['ethos'])}\n\n"
        f"## Communication Tone\n- **Active Tone**: `{soul['tone']}`\n\n"
        f"## Core Traits\n{traits}\n\n"
        f"## Operating Commitments\n{rules}\n"
    )


def parse_soul_markdown(path: Path, prev_tone: str = "") -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    body = raw
    if raw.startswith("---\n"):
        end = raw.find("\n---\n", 4)
        if end != -1:
            for ln in raw[4:end].splitlines():
                if ":" in ln:
                    k, _, v = ln.partition(":")
                    vs = v.strip()
                    if len(vs) >= 2 and vs.startswith('"') and vs.endswith('"'):
                        try:
                            unq = json.loads(vs)
                            meta[k.strip()] = str(unq)
                            continue
                        except json.JSONDecodeError:
                            pass
                    meta[k.strip()] = vs.strip('"')
            body = raw[end + 5 :]
    ethos = ""
    body_tone = ""
    traits: list[str] = []
    rules: list[str] = []
    section = ""
    for ln in body.splitlines():
        s = ln.strip()
        if s.startswith("## "):
            section = s[3:].strip().lower()
            continue
        if not s:
            continue
        if section == "ethos" and not s.startswith("#"):
            ethos = (f"{ethos} {s}").strip()
        elif section == "communication tone":
            if "`" in s:
                parts = s.split("`")
                if len(parts) >= 2 and parts[1].strip().lower() in VALID_TONES:
                    body_tone = parts[1].strip().lower()
            elif ":" in s:
                cand = s.partition(":")[2].strip().strip("*` ").lower()
                if cand in VALID_TONES:
                    body_tone = cand
        elif section == "core traits" and s.startswith("- "):
            traits.append(s[2:].strip())
        elif section == "operating commitments" and s.startswith("- "):
            rules.append(s[2:].strip())
    sid = slugify_id(meta.get("soul_id") or ("" if path.stem.upper() == "IDENTITY" else path.stem)) or "spark"
    fm_tone = meta.get("tone", "").strip().lower()
    if fm_tone in VALID_TONES and body_tone in VALID_TONES and fm_tone != body_tone:
        chosen_tone = body_tone if fm_tone == prev_tone else fm_tone
    else:
        chosen_tone = fm_tone if fm_tone in VALID_TONES else (body_tone if body_tone in VALID_TONES else "balanced")
    return {
        "soul_id": sid,
        "display_name": meta.get("display_name") or sid.title(),
        "tone": chosen_tone,
        "ethos": ethos or DEFAULT_SPARK_SOUL["ethos"],
        "traits": traits or list(DEFAULT_SPARK_SOUL["traits"]),
        "rules": rules or list(DEFAULT_SPARK_SOUL["rules"]),
        "updated_at": meta.get("updated_at") or utc_now_iso(),
    }


def _format_fact_bullet(f: dict[str, Any], is_archive: bool = False) -> str:
    status = str(f.get("status") or "active")
    badge = ""
    if is_archive:
        vu = str(f.get("valid_until") or "")[:10]
        badge = f" *(superseded {vu})*" if status == "superseded" and vu else (" *(superseded)*" if status == "superseded" else " *(cooled)*")
    comment = _encode_mem_comment({
        "id": f["fact_id"],
        "st": status,
        "vol": f.get("volatility", "durable"),
        "pin": int(bool(f.get("pinned", 0))),
        "hits": int(f.get("hit_count", 1)),
        "ca": f.get("created_at"),
        "ua": f.get("updated_at"),
        "la": f.get("last_accessed_at"),
        "vf": f.get("valid_from"),
        "vu": f.get("valid_until"),
        "sup": f.get("supersedes_id"),
        "by": f.get("superseded_by"),
        "tags": json.loads(f["tags_json"]) if isinstance(f.get("tags_json"), str) else list(f.get("tags") or []),
    })
    return f"- **[{f['category']}] `{f['key']}`**{badge}: {collapse_single_line(f['value'])}{comment}"


def _format_focus_bullet(it: dict[str, Any]) -> str:
    extra = f" — *Next*: {collapse_single_line(it['next_step'])}" if it.get("next_step") else ""
    blk = f" *(Blocker: {collapse_single_line(it['blocker'])})*" if it.get("blocker") else ""
    comment = _encode_mem_comment({
        "id": it["focus_id"],
        "st": it.get("status", "active"),
        "vol": it.get("volatility", "project"),
        "pin": int(bool(it.get("pinned", 0))),
        "hits": int(it.get("hit_count", 1)),
        "ca": it.get("created_at"),
        "ua": it.get("updated_at"),
        "la": it.get("last_accessed_at"),
        "done_at": it.get("completed_at"),
        "tags": json.loads(it["tags_json"]) if isinstance(it.get("tags_json"), str) else list(it.get("tags") or []),
    })
    return f"- **`[{it['status']}]` {collapse_single_line(it['title'])}** (`{it['focus_id']}`){extra}{blk}{comment}"


def _format_lesson_bullet(ls: dict[str, Any], is_archive: bool = False) -> str:
    status = str(ls.get("status") or "active")
    state_tag = f", *{'superseded' if status == 'superseded' else 'cooled'}*" if is_archive else ""
    ctx = f" *(Context: {collapse_single_line(ls['context'])})*" if ls.get("context") else ""
    comment = _encode_mem_comment({
        "id": ls["lesson_id"],
        "st": status,
        "vol": ls.get("volatility", "durable"),
        "pin": int(bool(ls.get("pinned", 0))),
        "hits": int(ls.get("hit_count", 1)),
        "ca": ls.get("created_at"),
        "ua": ls.get("updated_at"),
        "la": ls.get("last_accessed_at"),
        "vf": ls.get("valid_from"),
        "vu": ls.get("valid_until"),
        "sup": ls.get("supersedes_id"),
        "by": ls.get("superseded_by"),
        "tags": json.loads(ls["tags_json"]) if isinstance(ls.get("tags_json"), str) else list(ls.get("tags") or []),
    })
    dt_str = str(ls.get("created_at") or "")[:10] or "1970-01-01"
    return f"- **[{ls['kind']}]** ({dt_str}, `{ls['lesson_id']}`{state_tag}): {collapse_single_line(ls['summary'])}{ctx}{comment}"


def _format_episode_bullet(ep: dict[str, Any], is_archive: bool = False) -> str:
    status = str(ep.get("status") or "active")
    state_tag = f", *{'superseded' if status == 'superseded' else 'archived'}*" if is_archive else ""
    nxt = f" — *Next*: {collapse_single_line(ep['next_step'])}" if ep.get("next_step") else ""
    comment = _encode_mem_comment({
        "id": ep["episode_id"],
        "st": status,
        "soul": ep.get("active_soul", "spark"),
        "vol": ep.get("volatility", "project"),
        "pin": int(bool(ep.get("pinned", 0))),
        "hits": int(ep.get("hit_count", 1)),
        "ca": ep.get("created_at"),
        "ua": ep.get("updated_at"),
        "la": ep.get("last_accessed_at"),
        "vf": ep.get("valid_from"),
        "vu": ep.get("valid_until"),
        "sup": ep.get("supersedes_id"),
        "by": ep.get("superseded_by"),
        "tags": json.loads(ep["tags_json"]) if isinstance(ep.get("tags_json"), str) else list(ep.get("tags") or []),
    })
    dt_str = str(ep.get("created_at") or "")[:10] or "1970-01-01"
    return f"- **[{ep['outcome']}]** ({dt_str}, `{ep['episode_id']}`{state_tag}): {collapse_single_line(ep['summary'])}{nxt}{comment}"


def render_memory_markdown(
    active_soul: dict[str, Any],
    facts: Sequence[dict[str, Any]],
    focus_items: Sequence[dict[str, Any]],
    lessons: Sequence[dict[str, Any]],
    episodes: Sequence[dict[str, Any]] = (),
    updated_at: str | None = None,
) -> str:
    stamp = updated_at or utc_now_iso()
    lines: list[str] = [
        "# Companion Persistent Memory (`MEMORY.md`)",
        "",
        f"- **Active Soul**: `{active_soul['soul_id']}` ({active_soul['display_name']}, tone=`{active_soul['tone']}`)",
        f"- **Last Updated**: `{stamp}`",
        "",
        "## 1. User Profile & Durable Facts",
    ]
    lines.extend([_format_fact_bullet(f, False) for f in facts] or ["- *(No durable facts recorded yet.)*"])
    lines.extend(["", "## 2. Active Focus & Priorities"])
    lines.extend([_format_focus_bullet(it) for it in focus_items] or ["- *(No active focus items recorded yet.)*"])
    lines.extend(["", "## 3. Operational Lessons Learned"])
    lines.extend([_format_lesson_bullet(ls, False) for ls in lessons] or ["- *(No lessons recorded yet.)*"])
    lines.extend(["", "## 4. Recent Session Episodes"])
    lines.extend([_format_episode_bullet(ep, False) for ep in episodes] or ["- *(No session episodes logged yet.)*"])
    lines.append("")
    return "\n".join(lines)


def render_archive_markdown(
    facts: Sequence[dict[str, Any]],
    focus_items: Sequence[dict[str, Any]],
    lessons: Sequence[dict[str, Any]],
    episodes: Sequence[dict[str, Any]],
    updated_at: str | None = None,
) -> str:
    stamp = updated_at or utc_now_iso()
    lines: list[str] = [
        "# Companion Historical & Cold Memory Ledger (`ARCHIVE.md`)",
        "",
        f"- **Last Updated**: `{stamp}`",
        "- **Policy**: Cooled (`salience < 0.20`) and superseded items live here permanently and auto-warm when reinforced.",
        "",
        "## 1. Cooled & Superseded Facts",
    ]
    lines.extend([_format_fact_bullet(f, True) for f in facts] or ["- *(No archived facts.)*"])
    lines.extend(["", "## 2. Completed & Archived Focus Items"])
    lines.extend([_format_focus_bullet(it) for it in focus_items] or ["- *(No archived focus items.)*"])
    lines.extend(["", "## 3. Cooled & Superseded Lessons"])
    lines.extend([_format_lesson_bullet(ls, True) for ls in lessons] or ["- *(No archived lessons.)*"])
    lines.extend(["", "## 4. Historical Session Episodes"])
    lines.extend([_format_episode_bullet(ep, True) for ep in episodes] or ["- *(No archived episodes.)*"])
    lines.append("")
    return "\n".join(lines)


def parse_tier_markdown(path: Path, default_tier: str = "hot") -> dict[str, list[dict[str, Any]]]:
    """Parse `MEMORY.md` or `ARCHIVE.md` (v1 or v2, with or without `<!-- mem:{...} -->` comments)."""
    out: dict[str, list[dict[str, Any]]] = {"facts": [], "focus_items": [], "lessons": [], "episodes": []}
    if not path.is_file():
        return out
    section = ""
    now = utc_now_iso()

    for raw_ln in path.read_text(encoding="utf-8").splitlines():
        clean_ln, meta = _extract_mem_comment(raw_ln)
        if clean_ln.startswith("## "):
            low = clean_ln.lower()
            if "fact" in low or "profile" in low:
                section = "facts"
            elif "focus" in low or "priorit" in low:
                section = "focus"
            elif "lesson" in low:
                section = "lessons"
            elif "episode" in low or "checkin" in low:
                section = "episodes"
            else:
                section = ""
            continue
        if not clean_ln.startswith("- ") or clean_ln.startswith("- *("):
            continue

        if section == "facts" and (m := _FACT_LINE_RE.match(clean_ln)):
            cat_raw, key_raw, val_raw = m.group(1), m.group(2).strip(), m.group(3).strip()
            cat = cat_raw if cat_raw in VALID_FACT_CATEGORIES else "preference"
            is_sup = str(meta.get("st") or ("superseded" if "*(superseded" in clean_ln else "active")) == "superseded"
            st = "superseded" if is_sup else "active"
            fid = str(meta.get("id") or (short_id("fac", f"{cat}:{key_raw}:{val_raw}") if is_sup else f"{cat}:{key_raw}"))
            vol = str(meta.get("vol") or "durable")
            pin_default = 1 if (cat == "profile" and st == "active") else 0
            ca = str(meta.get("ca") or meta.get("vf") or now)
            ua = str(meta.get("ua") or ca)
            vf = str(meta.get("vf") or ca)
            vu = str(meta["vu"]) if meta.get("vu") else (ua if st == "superseded" else None)
            tags = normalize_tags(meta.get("tags") if isinstance(meta.get("tags"), list) else None, val_raw, cat)
            out["facts"].append({
                "fact_id": fid,
                "category": cat,
                "key": key_raw,
                "value": val_raw,
                "status": st,
                "tier": "archive" if st == "superseded" else default_tier,
                "volatility": vol if vol in VALID_VOLATILITIES else "durable",
                "pinned": safe_int(meta.get("pin"), pin_default),
                "tags_json": json.dumps(tags, ensure_ascii=False),
                "created_at": ca,
                "updated_at": ua,
                "last_accessed_at": str(meta.get("la") or ua),
                "hit_count": max(1, safe_int(meta.get("hits"), 1)),
                "valid_from": vf,
                "valid_until": vu,
                "supersedes_id": meta.get("sup"),
                "superseded_by": meta.get("by"),
            })
        elif section == "focus" and (m := _FOCUS_LINE_RE.match(clean_ln)):
            st_raw, title_raw, fid_raw, tail = m.group(1), m.group(2).strip(), m.group(3), m.group(4)
            st = st_raw if st_raw in VALID_FOCUS_STATUSES else "active"
            fid = str(meta.get("id") or fid_raw or short_id("foc", title_raw.lower()))
            nxt, blk = "", ""
            if "*(Blocker:" in tail:
                tail, _, bpart = tail.rpartition("*(Blocker:")
                bs = bpart.strip()
                blk = (bs[:-2] if bs.endswith(")*") else bs).strip()
            if "— *Next*:" in tail:
                _, _, nxt = tail.rpartition("— *Next*:")
                nxt = nxt.strip()
            ca = str(meta.get("ca") or now)
            ua = str(meta.get("ua") or ca)
            vol = str(meta.get("vol") or "project")
            tags = normalize_tags(meta.get("tags") if isinstance(meta.get("tags"), list) else None, title_raw, st)
            out["focus_items"].append({
                "focus_id": fid,
                "title": title_raw,
                "status": st,
                "tier": default_tier,
                "volatility": vol if vol in VALID_VOLATILITIES else "project",
                "pinned": safe_int(meta.get("pin"), 0),
                "next_step": nxt,
                "blocker": blk,
                "tags_json": json.dumps(tags, ensure_ascii=False),
                "created_at": ca,
                "updated_at": ua,
                "last_accessed_at": str(meta.get("la") or ua),
                "hit_count": max(1, safe_int(meta.get("hits"), 1)),
                "completed_at": str(meta["done_at"]) if meta.get("done_at") else (ua if st == "done" else None),
            })
        elif section == "lessons" and (m := _LESSON_LINE_RE.match(clean_ln)):
            kind_raw, dt_raw, lid_raw, rest = m.group(1), (m.group(2) or "").strip(), m.group(3), m.group(4).strip()
            kind = kind_raw if kind_raw in VALID_LESSON_KINDS else "lesson"
            ctx = ""
            if rest.endswith(")*") and " *(Context: " in rest:
                rest, _, cpart = rest.rpartition(" *(Context: ")
                ctx = cpart[:-2].strip()
            lid = str(meta.get("id") or lid_raw or short_id("les", f"{kind}:{rest}"))
            is_sup = str(meta.get("st") or ("superseded" if "*superseded*" in clean_ln else "active")) == "superseded"
            st = "superseded" if is_sup else "active"
            fallback_ca = f"{dt_raw}T00:00:00Z" if len(dt_raw) == 10 else now
            ca = str(meta.get("ca") or meta.get("vf") or fallback_ca)
            ua = str(meta.get("ua") or ca)
            vf = str(meta.get("vf") or ca)
            vu = str(meta["vu"]) if meta.get("vu") else (ua if st == "superseded" else None)
            vol = str(meta.get("vol") or "durable")
            tags = normalize_tags(meta.get("tags") if isinstance(meta.get("tags"), list) else None, rest, kind)
            out["lessons"].append({
                "lesson_id": lid,
                "kind": kind,
                "summary": rest,
                "context": ctx,
                "status": st,
                "tier": "archive" if st == "superseded" else default_tier,
                "volatility": vol if vol in VALID_VOLATILITIES else "durable",
                "pinned": safe_int(meta.get("pin"), 0),
                "tags_json": json.dumps(tags, ensure_ascii=False),
                "created_at": ca,
                "updated_at": ua,
                "last_accessed_at": str(meta.get("la") or ua),
                "hit_count": max(1, safe_int(meta.get("hits"), 1)),
                "valid_from": vf,
                "valid_until": vu,
                "supersedes_id": meta.get("sup"),
                "superseded_by": meta.get("by"),
            })
        elif section == "episodes" and (m := _EPISODE_LINE_RE.match(clean_ln)):
            out_raw, dt_raw, eid_raw, rest = m.group(1), (m.group(2) or "").strip(), m.group(3), m.group(4).strip()
            outcome = out_raw if out_raw in VALID_EPISODE_OUTCOMES else "handoff"
            nxt = ""
            if " — *Next*:" in rest:
                rest, _, npart = rest.rpartition(" — *Next*:")
                nxt = npart.strip()
            eid = str(meta.get("id") or eid_raw or short_id("epi", f"{outcome}:{rest}"))
            is_sup = str(meta.get("st") or ("superseded" if "*superseded*" in clean_ln else "active")) == "superseded"
            st = "superseded" if is_sup else "active"
            fallback_ca = f"{dt_raw}T00:00:00Z" if len(dt_raw) == 10 else now
            ca = str(meta.get("ca") or meta.get("vf") or fallback_ca)
            ua = str(meta.get("ua") or ca)
            vf = str(meta.get("vf") or ca)
            vu = str(meta["vu"]) if meta.get("vu") else (ua if st == "superseded" else None)
            vol = str(meta.get("vol") or "project")
            tags = normalize_tags(meta.get("tags") if isinstance(meta.get("tags"), list) else None, rest, outcome)
            out["episodes"].append({
                "episode_id": eid,
                "outcome": outcome,
                "summary": rest.strip(),
                "next_step": nxt,
                "active_soul": str(meta.get("soul") or "spark"),
                "status": st,
                "tier": "archive" if st == "superseded" else default_tier,
                "volatility": vol if vol in VALID_VOLATILITIES else "project",
                "pinned": safe_int(meta.get("pin"), 0),
                "tags_json": json.dumps(tags, ensure_ascii=False),
                "created_at": ca,
                "updated_at": ua,
                "last_accessed_at": str(meta.get("la") or ua),
                "hit_count": max(1, safe_int(meta.get("hits"), 1)),
                "valid_from": vf,
                "valid_until": vu,
                "supersedes_id": meta.get("sup"),
                "superseded_by": meta.get("by"),
            })
    return out
