"""Pure Core / Policy rules for Markdown `##` section slicing/splicing, 3-Option card validation, and Stage-Gate auditing.

Zero filesystem I/O, zero network I/O, zero framework dependencies.
"""

from __future__ import annotations

import re
from typing import Any

from portal_models import (
    SECTION_SCHEMAS,
    VALID_CARD_TYPES,
    VALID_WRITE_MODES,
    find_section_index,
)

_H1_RE = re.compile(r"^#\s+(.+)$")
_H2_RE = re.compile(r"^##\s+(.+)$")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_HTML_COMMENT_ONLY_RE = re.compile(r"^\s*<!--[\s\S]*?-->\s*$")
_PLACEHOLDER_PATTERNS = (
    re.compile(r"^\*\(Empty\s+[—-].*\)\*$", re.IGNORECASE),
    re.compile(r"^-\s*`<PureRuleFunction>`:\s*$"),
)

_STAGE3_LEAK_RE = re.compile(
    r"(\.ps1\b|\.psm1\b|\.psd1\b|\.cs\b|\.csproj\b|\.py\b|\.ts\b|"
    r"Hyper-V\\|VMware\.VimAutomation|private/|public/|HttpClient\b|DbContext\b|SELECT\s+\*)",
    re.IGNORECASE,
)


def is_effectively_empty_section(body: str, starter: str = "") -> bool:
    """Return True if a section body is blank, only HTML comments, or an unmodified empty template stub."""
    stripped = (body or "").strip()
    if not stripped:
        return True
    # Strip top-level HTML guidance comments when checking whether the user actually filled content
    no_comments = re.sub(r"<!--[\s\S]*?-->", "", stripped).strip()
    if not no_comments:
        return True
    for pat in _PLACEHOLDER_PATTERNS:
        if pat.match(no_comments):
            return True
    if starter and no_comments == starter.strip():
        return True
    return False


def split_markdown_h2_blocks(raw_md: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Parse raw Markdown into `(h1_title, preamble_after_h1, [(h2_heading, raw_body), ...])` safely ignoring code fences."""
    lines = (raw_md or "").replace("\r\n", "\n").split("\n")
    h1_title = ""
    preamble_lines: list[str] = []
    blocks: list[tuple[str, list[str]]] = []

    in_fence = False
    fence_marker = ""
    seen_h1 = False
    current_h2: str | None = None
    current_lines: list[str] = []

    for line in lines:
        fence_m = _FENCE_RE.match(line)
        if fence_m:
            tok = fence_m.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = tok[0] * len(tok)
            elif line.lstrip().startswith(fence_marker):
                in_fence = False
                fence_marker = ""

        if not in_fence:
            if current_h2 is None and not seen_h1:
                h1_m = _H1_RE.match(line.strip())
                if h1_m:
                    h1_title = h1_m.group(1).strip()
                    seen_h1 = True
                    continue
            h2_m = _H2_RE.match(line.strip())
            if h2_m:
                if current_h2 is not None:
                    blocks.append((current_h2, current_lines))
                current_h2 = h2_m.group(1).strip()
                current_lines = []
                continue

        if current_h2 is None:
            preamble_lines.append(line)
        else:
            current_lines.append(line)

    if current_h2 is not None:
        blocks.append((current_h2, current_lines))

    cleaned_blocks = [(heading, "\n".join(b_lines).strip()) for heading, b_lines in blocks]
    preamble = "\n".join(preamble_lines).strip()
    return h1_title, preamble, cleaned_blocks


def parse_markdown_sections(raw_md: str, schema_key: str, fallback_title: str) -> dict[str, Any]:
    """Map a Markdown file onto its governed `SECTION_SCHEMAS[schema_key]` array."""
    schemas = SECTION_SCHEMAS[schema_key]
    h1_title, preamble, blocks = split_markdown_h2_blocks(raw_md)
    values = ["" for _ in schemas]
    extra_blocks: list[tuple[str, str]] = []

    for heading, body in blocks:
        matched_idx: int | None = None
        h_low = heading.lower()
        for idx, sec in enumerate(schemas):
            if sec.heading.lower() == h_low:
                matched_idx = idx
                break
        if matched_idx is None:
            for idx, sec in enumerate(schemas):
                if (h_low in sec.heading.lower() or sec.heading.lower() in h_low) and not values[idx]:
                    matched_idx = idx
                    break
        if matched_idx is not None:
            cleaned_body = re.sub(r"^\s*<!--[\s\S]*?-->\s*", "", body).strip()
            values[matched_idx] = cleaned_body
        else:
            extra_blocks.append((heading, body))

    return {
        "h1_title": h1_title or fallback_title,
        "preamble": preamble,
        "values": values,
        "extra_blocks": extra_blocks,
    }


def splice_markdown_section(
    raw_md: str,
    *,
    schema_key: str,
    fallback_title: str,
    section_heading: str,
    new_content: str,
    mode: str = "replace",
) -> str:
    """Update a single governed `##` section (`replace` or `append`) while keeping every other section intact."""
    if mode not in VALID_WRITE_MODES:
        raise ValueError(f"Unsupported write mode `{mode}`. Expected one of {sorted(VALID_WRITE_MODES)}.")
    schemas = SECTION_SCHEMAS[schema_key]
    target_idx = find_section_index(schema_key, section_heading)
    canonical_heading = schemas[target_idx].heading

    parsed = parse_markdown_sections(raw_md, schema_key, fallback_title)
    values: list[str] = list(parsed["values"])
    incoming = (new_content or "").replace("\r\n", "\n").strip()

    if mode == "append" and values[target_idx].strip():
        if incoming:
            values[target_idx] = values[target_idx].rstrip() + "\n" + incoming
    else:
        values[target_idx] = incoming

    out_lines: list[str] = [f"# {parsed['h1_title']}", ""]
    if parsed["preamble"]:
        out_lines.append(parsed["preamble"])
        out_lines.append("")

    for idx, sec in enumerate(schemas):
        out_lines.append(f"## {sec.heading}")
        out_lines.append("")
        body_val = values[idx].strip()
        if body_val:
            out_lines.append(body_val)
            out_lines.append("")

    for extra_heading, extra_body in parsed["extra_blocks"]:
        if extra_heading.lower() == canonical_heading.lower():
            continue
        out_lines.append(f"## {extra_heading}")
        out_lines.append("")
        if extra_body.strip():
            out_lines.append(extra_body.strip())
            out_lines.append("")

    return "\n".join(out_lines).rstrip() + "\n"


def validate_and_normalize_card(raw_card: dict[str, Any]) -> dict[str, Any]:
    """Enforce the Non-Negotiable 3-Option + 1 `(Recommended)` Sidecar Contract (`v1.2`)."""
    card_type = str(raw_card.get("card_type") or "review").strip().lower()
    if card_type not in VALID_CARD_TYPES:
        raise ValueError(f"Invalid `card_type` `{card_type}`. Expected one of {sorted(VALID_CARD_TYPES)}.")

    doc_path = str(raw_card.get("doc_path") or "").strip().replace("\\", "/")
    if not doc_path:
        raise ValueError("`doc_path` is required on every guidance card.")

    section_heading = str(raw_card.get("section_heading") or "").strip().lstrip("#").strip()
    if not section_heading:
        raise ValueError("`section_heading` is required on every guidance card.")

    title = str(raw_card.get("title") or "").strip()
    message = str(raw_card.get("message") or "").strip()
    if not title or not message:
        raise ValueError("Both `title` and `message` are required on every guidance card.")

    raw_options = raw_card.get("options")
    if not isinstance(raw_options, list) or len(raw_options) != 3:
        raise ValueError("Every guidance card MUST provide exactly 3 concrete options (`len(options) == 3`).")

    default_mode = "append" if card_type == "spike_fact" else "replace"
    normalized_options: list[dict[str, Any]] = []
    rec_count = 0

    for idx, opt in enumerate(raw_options):
        if not isinstance(opt, dict):
            raise ValueError(f"Option #{idx + 1} must be an object.")
        label = str(opt.get("label") or "").strip()
        rationale = str(opt.get("rationale") or "").strip()
        proposed = str(opt.get("proposed_markdown") or "").replace("\r\n", "\n").strip()
        opt_mode = str(opt.get("mode") or default_mode).strip().lower()
        if opt_mode not in VALID_WRITE_MODES:
            raise ValueError(f"Option #{idx + 1} has invalid `mode` `{opt_mode}`.")
        if not label or not rationale or not proposed:
            raise ValueError(f"Option #{idx + 1} requires non-empty `label`, `rationale`, and `proposed_markdown`.")
        is_rec = bool(opt.get("recommended", False))
        if is_rec:
            rec_count += 1
        normalized_options.append(
            {
                "label": label,
                "recommended": is_rec,
                "rationale": rationale,
                "mode": opt_mode,
                "proposed_markdown": proposed,
            }
        )

    if rec_count == 0:
        normalized_options[0]["recommended"] = True
    elif rec_count > 1:
        raise ValueError("Exactly one of the 3 options may be marked `recommended: true`.")

    default_kind = (
        "Starter Drafts" if card_type == "draft" else ("Spike Fact" if card_type == "spike_fact" else "Review Note")
    )
    return {
        "id": str(raw_card.get("id") or "").strip(),
        "card_type": card_type,
        "doc_path": doc_path,
        "section_heading": section_heading,
        "severity": "info" if card_type in ("draft", "spike_fact") else str(raw_card.get("severity") or "warning"),
        "kind": str(raw_card.get("kind") or default_kind).strip(),
        "title": title,
        "message": message,
        "options": normalized_options,
        "status": str(raw_card.get("status") or "open").strip().lower(),
    }


def compute_stage_gate_audit(docs: list[dict[str, Any]], open_cards: list[dict[str, Any]]) -> dict[str, Any]:
    """Run the deterministic 4-point Stage 5 Implementation Gate across all project documents."""
    empty_items: list[dict[str, Any]] = []
    open_questions: list[dict[str, Any]] = []
    stage3_leaks: list[dict[str, Any]] = []

    for d_idx, doc in enumerate(docs):
        schema_key = str(doc["schema"])
        schemas = SECTION_SCHEMAS[schema_key]
        values: list[str] = doc.get("values") or []
        for s_idx, sec in enumerate(schemas):
            val = values[s_idx] if s_idx < len(values) else ""
            if is_effectively_empty_section(val, starter=sec.starter):
                empty_items.append(
                    {
                        "doc_idx": d_idx,
                        "sec_idx": s_idx,
                        "doc_path": doc["path"],
                        "section_heading": sec.heading,
                        "label": f"{doc['title']} › {sec.heading}",
                    }
                )
                continue

            if re.search(r"\[OPEN\]", val, flags=re.IGNORECASE):
                open_questions.append(
                    {
                        "doc_idx": d_idx,
                        "sec_idx": s_idx,
                        "doc_path": doc["path"],
                        "section_heading": sec.heading,
                        "label": f"{doc['title']} › {sec.heading}",
                    }
                )

            if schema_key in ("product", "backlog", "overview"):
                leak_m = _STAGE3_LEAK_RE.search(val)
                if leak_m:
                    stage3_leaks.append(
                        {
                            "doc_idx": d_idx,
                            "sec_idx": s_idx,
                            "doc_path": doc["path"],
                            "section_heading": sec.heading,
                            "token": leak_m.group(0),
                            "label": f'{doc["title"]} › {sec.heading} ("{leak_m.group(0)}")',
                        }
                    )

    review_blockers: list[dict[str, Any]] = []
    for card in open_cards:
        if card.get("status", "open") != "open" or card.get("card_type") != "review":
            continue
        d_idx = next((i for i, d in enumerate(docs) if d["path"] == card.get("doc_path")), 0)
        schema_key = docs[d_idx]["schema"] if docs else "product"
        s_idx = find_section_index(schema_key, str(card.get("section_heading") or ""))
        doc_title = docs[d_idx]["title"] if docs else card.get("doc_path", "")
        review_blockers.append(
            {
                "card_id": card["id"],
                "doc_idx": d_idx,
                "sec_idx": s_idx,
                "doc_path": card.get("doc_path", ""),
                "section_heading": card.get("section_heading", ""),
                "label": f"{doc_title} › {card['title']}",
            }
        )

    checks = [
        {
            "id": "completeness",
            "name": "1. Section Completeness (0 empty sections)",
            "passed": len(empty_items) == 0,
            "items": empty_items,
        },
        {
            "id": "decisions",
            "name": "2. Decision Lock (0 unresolved [OPEN] questions)",
            "passed": len(open_questions) == 0,
            "items": open_questions,
        },
        {
            "id": "purity",
            "name": "3. Stage 1–3 Purity (0 code paths or vendor SDK leaks)",
            "passed": len(stage3_leaks) == 0,
            "items": stage3_leaks,
        },
        {
            "id": "reviews",
            "name": "4. Review Inbox Cleared (0 open review blockers)",
            "passed": len(review_blockers) == 0,
            "items": review_blockers,
        },
    ]

    all_passed = all(c["passed"] for c in checks)
    return {
        "all_passed": all_passed,
        "blocker_count": sum(len(c["items"]) for c in checks),
        "checks": checks,
    }


def build_starter_draft_options(schema_key: str, sec_idx: int, rough_idea: str = "") -> list[dict[str, Any]]:
    """Build 3 differently scoped starter options (`Minimal v1`, `Standard`, `Strict`) for interactive UI drafting."""
    schemas = SECTION_SCHEMAS[schema_key]
    sec = schemas[max(0, min(sec_idx, len(schemas) - 1))]
    idea = (rough_idea or "").strip()
    subject = idea or "primary read-only health & validation slice"

    if schema_key == "product" and sec_idx == 0:
        return [
            {
                "label": "(Recommended) Option A — Minimal v1 Focus",
                "recommended": True,
                "mode": "replace",
                "rationale": "Crisp 2-sentence outcome focused strictly on the primary operator and core job with zero scope creep.",
                "proposed_markdown": (
                    f"Provide platform engineers and automated services with a focused workflow for **{subject}** "
                    "so operators can verify behavior and operate safely without exposing raw credentials or manual guesswork."
                ),
            },
            {
                "label": "Option B — Multi-Persona Operational Scope",
                "recommended": False,
                "mode": "replace",
                "rationale": "Explicitly separates interactive operator diagnostics from automated runtime workflows.",
                "proposed_markdown": (
                    f"Provide administrators and backend runtime services with a deterministic tool for **{subject}**, "
                    "giving operators clear pre-flight verification while giving automated callers predictable outputs."
                ),
            },
            {
                "label": "Option C — High-Assurance & Audit Scope",
                "recommended": False,
                "mode": "replace",
                "rationale": "Bakes auditability and zero-secret-leakage guarantees directly into the top-level goal.",
                "proposed_markdown": (
                    f"Provide security-conscious operators with an auditable, zero-secret-leakage workflow for **{subject}** "
                    "so every invocation produces deterministic status codes and clean operational records."
                ),
            },
        ]

    if schema_key == "overview" and sec_idx == 0:
        return [
            {
                "label": "(Recommended) Option A — Minimal v1 Slice Story",
                "recommended": True,
                "mode": "replace",
                "rationale": "Thinnest verifiable user story with zero file paths or vendor SDK leakage.",
                "proposed_markdown": (
                    f"As an **operator**, I want **{subject}**, so that **I can verify external state and configuration "
                    "reliably before running higher-risk actions**."
                ),
            },
            {
                "label": "Option B — Diagnostic Clarity Story",
                "recommended": False,
                "mode": "replace",
                "rationale": "Emphasizes distinct failure categories (auth vs. network vs. missing target).",
                "proposed_markdown": (
                    f"As an **operator**, I want **{subject} with distinct outcomes for unreachable endpoint, rejected "
                    "credentials, and missing target**, so that **I can resolve misconfigurations immediately without digging through logs**."
                ),
            },
            {
                "label": "Option C — Strict Pre-Flight Safety Gate Story",
                "recommended": False,
                "mode": "replace",
                "rationale": "Frames the capability as a mandatory blocking safety check prior to activation.",
                "proposed_markdown": (
                    f"As a **platform administrator**, I want **{subject} enforced as a pre-flight gate**, "
                    "so that **invalid or unsafe settings can never proceed to execution**."
                ),
            },
        ]

    if schema_key == "overview" and sec_idx == 1:
        return [
            {
                "label": "(Recommended) Option A — Essential 3-Row Given/When/Then",
                "recommended": True,
                "mode": "replace",
                "rationale": "Covers happy path, credential/policy rejection, and missing target cleanly.",
                "proposed_markdown": (
                    "| # | Given | When | Then |\n"
                    "| :--- | :--- | :--- | :--- |\n"
                    f"| 1 | Valid inputs for {subject} | I run the command | Succeeds with deterministic status and summary |\n"
                    "| 2 | Invalid credentials or policy violation | I run the command | Rejected with explicit bracketed code and zero leaked secrets |\n"
                    "| 3 | Target resource does not exist | I run the command | Reports `[TargetNotFound]` distinctly from network timeout |"
                ),
            },
            {
                "label": "Option B — 4-Row Matrix With Timeout & Offline Input Guard",
                "recommended": False,
                "mode": "replace",
                "rationale": "Adds explicit timeout and blank-input offline rejection rows.",
                "proposed_markdown": (
                    "| # | Given | When | Then |\n"
                    "| :--- | :--- | :--- | :--- |\n"
                    f"| 1 | Valid inputs for {subject} | Invoked | Succeeds and returns plain domain summary |\n"
                    "| 2 | Blank or malformed input | Invoked | Rejected offline before any external I/O |\n"
                    "| 3 | Unreachable upstream host | Invoked | Fails within timeout as `[EndpointUnreachable]` |\n"
                    "| 4 | Unauthorized credentials | Invoked | Fails as `[AuthenticationFailed]` with scrubbed output |"
                ),
            },
            {
                "label": "Option C — Strict Idempotency & Secret-Scrubbing Criteria",
                "recommended": False,
                "mode": "replace",
                "rationale": "Optimizes for repeatable read-only safety and secret-redaction verification.",
                "proposed_markdown": (
                    "| # | Given | When | Then |\n"
                    "| :--- | :--- | :--- | :--- |\n"
                    f"| 1 | Valid state for {subject} | Invoked repeatedly | Returns consistent result with zero side effects |\n"
                    "| 2 | Verbose upstream error response | Operation fails | Emits safe category code only (zero raw tokens or payloads) |\n"
                    "| 3 | Policy rule fails | Invoked | Blocked deterministically in Core before Adapter executes |"
                ),
            },
        ]

    if schema_key == "design" and sec_idx == 0:
        short_subj = subject[:34]
        return [
            {
                "label": "(Recommended) Option A — Pure A-Frame Blueprint",
                "recommended": True,
                "mode": "replace",
                "rationale": "Clean 3-box A-Frame pyramid keeping Core 100% pure and Adapters thin.",
                "proposed_markdown": (
                    "```mermaid\n"
                    "flowchart TD\n"
                    '  subgraph APP["Coordinator"]\n'
                    '    coord["Coordinator\\nLoad -> Decide -> Act"]\n'
                    "  end\n"
                    '  subgraph CORE["Core / Policy & Data Models"]\n'
                    '    policy["Pure Policy Rules\\n0 I/O, 0 Vendor SDKs"]\n'
                    '    dm["Plain Request & Result Models"]\n'
                    "  end\n"
                    '  subgraph INFRA["Adapters"]\n'
                    f'    ext["External Adapter\\n({short_subj})"]\n'
                    "  end\n"
                    "  coord --> policy\n"
                    "  coord --> ext\n"
                    "  policy --> dm\n"
                    '  ext -. "maps vendor -> plain" .-> dm\n'
                    "```"
                ),
            },
            {
                "label": "Option B — Macro A-Frame + Selective External Port & Fake",
                "recommended": False,
                "mode": "replace",
                "rationale": "Shows the selective interface + in-memory Fake seam for C#/.NET external HTTP Adapters.",
                "proposed_markdown": (
                    "```mermaid\n"
                    "flowchart TD\n"
                    '  subgraph APP["Coordinator"]\n'
                    '    coord["Feature Service\\nOrchestrates Policy + Port"]\n'
                    "  end\n"
                    '  subgraph CORE["Core / Policy & Data Models"]\n'
                    '    policy["Pure Policy Rules (0 I/O)"]\n'
                    '    dm["Plain Data Models"]\n'
                    "  end\n"
                    '  subgraph INFRA["Adapters (+ Selective Port)"]\n'
                    '    port["IExternalClient (Port)"]\n'
                    '    live["HttpExternalAdapter (Live)"]\n'
                    '    fake["FakeExternalClient (Offline Tests)"]\n'
                    "  end\n"
                    "  coord --> policy\n"
                    "  coord --> port\n"
                    "  live --> port\n"
                    "  fake --> port\n"
                    "  policy --> dm\n"
                    "```"
                ),
            },
            {
                "label": "Option C — Dual Read/Act + Structured Audit Adapter",
                "recommended": False,
                "mode": "replace",
                "rationale": "Separates external target I/O from a dedicated structured audit log Adapter.",
                "proposed_markdown": (
                    "```mermaid\n"
                    "flowchart TD\n"
                    '  subgraph APP["Coordinator"]\n'
                    '    coord["Coordinator\\nLoad -> Policy -> Act -> Audit"]\n'
                    "  end\n"
                    '  subgraph CORE["Core / Policy & Data Models"]\n'
                    '    policy["Pure Validation & Decision Gate"]\n'
                    '    dm["Plain Domain Records"]\n'
                    "  end\n"
                    '  subgraph INFRA["Adapters"]\n'
                    '    api["Target System Adapter"]\n'
                    '    log["Structured Audit Adapter"]\n'
                    "  end\n"
                    "  coord --> policy\n"
                    "  coord --> api\n"
                    "  coord --> log\n"
                    "  policy --> dm\n"
                    '  api -. "maps vendor -> plain" .-> dm\n'
                    "```"
                ),
            },
        ]

    # Universal tailored fallback for all 26 governed sections
    return [
        {
            "label": "(Recommended) Option A — Concrete v1 Starter",
            "recommended": True,
            "mode": "replace",
            "rationale": f'High-signal starter for "{sec.heading}" tailored to {subject}.',
            "proposed_markdown": f"{sec.example}\n- **v1 Focus:** Scoped specifically to **{idea}**." if idea else sec.example,
        },
        {
            "label": "Option B — Guided Fill-in-the-Blank Skeleton",
            "recommended": False,
            "mode": "replace",
            "rationale": "Minimal clean skeleton ready for quick customization in Edit mode.",
            "proposed_markdown": f"{sec.starter}\n- **Context:** {idea}" if idea else sec.starter,
        },
        {
            "label": "Option C — Strict Boundary & Guardrail Starter",
            "recommended": False,
            "mode": "replace",
            "rationale": "Includes explicit boundary ownership and offline verification guardrails.",
            "proposed_markdown": (
                f"{sec.example}\n"
                "- **Boundary Guardrail:** Enforce pure deterministic checks in `Core / Policy` prior to invoking external `Adapters`."
            ),
        },
    ]


def build_spike_fact_options(raw_fact: str) -> list[dict[str, Any]]:
    """Build 3 non-destructive `mode: append` options for capturing an external API/SDK/cmdlet spike fact."""
    fact = (raw_fact or "").strip() or (
        "External auth token endpoint returns lease_duration in seconds; renew when remaining TTL <= min(30s, 10% of lease)."
    )
    return [
        {
            "label": "(Recommended) Option A — Append Fact + Adapter Boundary Rule",
            "recommended": True,
            "mode": "append",
            "rationale": "Records both the proven external quirk and how Adapters isolate it from Core Data Models.",
            "proposed_markdown": (
                f"- **Verified Spike:** {fact} "
                "*(Handled inside the external `Adapter` boundary; `Core / Policy` receives normalized plain values only.)*"
            ),
        },
        {
            "label": "Option B — Append Concise 1-Line Fact",
            "recommended": False,
            "mode": "append",
            "rationale": "Appends a compact factual bullet without extra commentary.",
            "proposed_markdown": f"- {fact}",
        },
        {
            "label": "Option C — Append Fact + Offline Fake Regression Note",
            "recommended": False,
            "mode": "append",
            "rationale": "Documents how offline Fake/Mock unit tests reproduce this vendor behavior.",
            "proposed_markdown": (
                f"- **Verified Spike:** {fact}\n"
                "  - *Offline Test Guard:* Reproduce this exact quirk in offline unit tests so Adapter regressions fail fast."
            ),
        },
    ]
