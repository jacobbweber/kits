"""Governed templates, `tag-authority.md` taxonomy, metadata hydration, and `02_knowledge/` validation."""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from wiki_frontmatter import (
    FENCED_CODE_RE,
    HEADING_RE,
    INLINE_CODE_RE,
    REFERENCES_DIR,
    as_slug_list,
    compute_body_metrics,
    default_review_days,
    extract_wikilinks,
    make_note_uid,
    normalize_related_links,
    parse_frontmatter,
    render_frontmatter,
    slugify_wiki,
)

_BRACKET_PLACEHOLDER_RE = re.compile(
    r"(\$\{[A-Z0-9_:-]+\}|\{\{[A-Za-z0-9_.-]+\}\}|\[(?:TODO|TBD|FIXME|FILL[\s_-]?IN|INSERT|DESCRIBE|PLACEHOLDER)[^\]]*\]|<!--[^>]*(?:TODO|TBD|FIXME)[^>]*-->)",
    re.IGNORECASE,
)
_BARE_TODO_RE = re.compile(r"\b(TODO|TBD|FIXME)\b")


@dataclass(frozen=True)
class TemplateSpec:
    """Declarative specification for a governed Knowledge Wiki note template."""

    slug: str
    title: str
    document_type: str
    when_to_use: str
    required_sections: tuple[str, ...]
    default_ontology: tuple[str, ...]
    body_skeleton: str


BUILTIN_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("zettelkasten-atomic", "Zettelkasten Atomic Concept", "concept", "Single self-contained concept, principle, mechanism, or durable fact (1 core idea per note).", ("Core Idea", "Mechanism & Context", "Connections"), ("knowledge-synthesis",), "# <Title>\n\n## Core Idea\nState the single atomic claim, principle, or fact in plain prose.\n\n## Mechanism & Context\nExplain why it works, boundary conditions, evidence, and examples.\n\n## Connections\n- Related notes: [[related-note]]\n"),
    TemplateSpec("adr-decision", "Architecture & Design Decision (ADR)", "decision", "Hardware, infrastructure, software architecture, or workflow decision with explicit options and tradeoffs.", ("Context & Problem", "Options Considered", "Decision", "Consequences"), ("architecture-governance", "decision-rationale"), "# <Title>\n\n## Context & Problem\nWhat constraint or problem forced this decision?\n\n## Options Considered\n1. **Option A** — Pros / Cons.\n2. **Option B** — Pros / Cons.\n\n## Decision\nChosen option and decisive rationale.\n\n## Consequences\n- **Outcomes & Follow-ups**: [[related-note]]\n"),
    TemplateSpec("sop-runbook", "Standard Operating Procedure & Runbook", "procedure", "Repeatable step-by-step maintenance manual, homelab runbook, equipment service guide, or development workflow.", ("Prerequisites", "Procedure", "Verification", "Rollback & Troubleshooting"), ("operational-runbook", "preventive-maintenance"), "# <Title>\n\n## Prerequisites\n- Required tools, parts, permissions, or pre-checks.\n\n## Procedure\n1. Step one.\n2. Step two.\n\n## Verification\nHow to confirm the procedure succeeded.\n\n## Rollback & Troubleshooting\nSafe recovery steps and common failure remedies. See [[related-note]].\n"),
    TemplateSpec("concept-map-system-hub", "Concept Map & Domain System Hub (MOC)", "hub", "Map of Content (MOC) or Domain Hub indexing 3+ notes in a domain/subsystem and bridging related domains.", ("Domain Overview", "Component & Note Map", "Cross-Domain Bridges"), ("system-topology", "knowledge-synthesis"), "# <Title>\n\n## Domain Overview\nScope, purpose, and organizing structure of this domain.\n\n## Component & Note Map\n- [[core-note-1]] — Role and summary.\n- [[core-note-2]] — Role and summary.\n\n## Cross-Domain Bridges\nHow this domain connects conceptually or operationally to other areas.\n"),
    TemplateSpec("concept-comparison", "Comparative Evaluation & Tradeoff Matrix", "comparison", "Side-by-side comparison of competing platforms, tools, hardware models, or methodologies.", ("Evaluation Criteria", "Comparison Matrix", "Tradeoffs & Recommendation"), ("comparative-analysis", "decision-rationale"), "# <Title>\n\n## Evaluation Criteria\nKey dimensions for this comparison.\n\n## Comparison Matrix\n| Criterion | Candidate A | Candidate B |\n| :--- | :--- | :--- |\n| Core Strength | ... | ... |\n\n## Tradeoffs & Recommendation\nWhen to pick each option and links to [[related-note]].\n"),
    TemplateSpec("dikw-pyramid-of-insight", "DIKW Pyramid of Insight Synthesis", "synthesis", "Deep synthesis distilling raw observations and metrics into structured information, knowledge, and wisdom.", ("Raw Data & Observations", "Structured Information", "Synthesized Knowledge", "Actionable Wisdom"), ("knowledge-synthesis", "telemetry-observability"), "# <Title>\n\n## Raw Data & Observations\nConcrete measurements, logs, or primary facts.\n\n## Structured Information\nPatterns and grouped relationships visible in the data.\n\n## Synthesized Knowledge\nUnderlying causal model explaining why those patterns occur.\n\n## Actionable Wisdom\nRules of thumb and next actions grounded in [[related-note]].\n"),
    TemplateSpec("weekly-worklog", "Chronological Engineering & Maintenance Worklog", "log", "Periodic lab journal, project milestone log, equipment service history, or sprint retro.", ("Highlights & Outcomes", "Completed Work", "Open Threads & Next Steps"), ("operational-history",), "# <Title>\n\n## Highlights & Outcomes\nExecutive summary of key changes and outcomes.\n\n## Completed Work\n- Item completed and verified.\n\n## Open Threads & Next Steps\n- Follow-up item linked to [[related-note]].\n"),
    TemplateSpec("standard-note", "Standard Reference Note", "reference", "General-purpose structured reference sheet, quick fact guide, or topic summary when specialized templates do not apply.", ("Overview", "Key Details"), ("reference-knowledge",), "# <Title>\n\n## Overview\nConcise context and purpose of this reference note.\n\n## Key Details\nStructured facts, specifications, or notes linked to [[related-note]].\n"),
    TemplateSpec("homelab-host-spec", "Homelab & Datacenter Host Specification", "host-spec", "Physical blade, server, hypervisor host (VMware ESXi, Cisco UCS, Proxmox), GPU node, NAS, or workstation profile.", ("Hardware & Compute Profile", "Network & Management", "Services & Workloads", "Operations & Notes"), ("datacenter-compute", "infrastructure-hardware"), "# <Title>\n\n## Hardware & Compute Profile\n- **Chassis / CPU / Memory / Storage**:\n\n## Network & Management\n- **Hostname / Primary IP / Out-of-Band (IPMI/CIMC/iDRAC)**:\n\n## Services & Workloads\nHosted VMs, containers, inference engines, or cluster roles.\n\n## Operations & Notes\nPower, thermal, firmware, and dependencies on [[related-note]].\n"),
    TemplateSpec("homelab-network-matrix", "Homelab Network, VLAN & IPAM Matrix", "network-matrix", "Unified VLAN segmentation table, subnet IPAM allocations, and inter-VLAN routing or firewall policy.", ("VLAN & Subnet Matrix", "IPAM & Static Allocations", "Routing & Firewall Policy"), ("network-fabric", "infrastructure-security"), "# <Title>\n\n## VLAN & Subnet Matrix\n| VLAN ID | Name | CIDR | Gateway | Purpose |\n| :--- | :--- | :--- | :--- | :--- |\n\n## IPAM & Static Allocations\n| IP Address | Hostname | Interface | Role |\n| :--- | :--- | :--- | :--- |\n\n## Routing & Firewall Policy\nSegmentation rules, DNS/DHCP notes, and links to [[related-note]].\n"),
    TemplateSpec("proxy-asset-note", "Binary & External Asset Proxy Note", "asset-proxy", "Searchable Markdown proxy companion representing a PDF manual, image diagram, spreadsheet, or external work document.", ("Asset Metadata & Location", "Executive Summary & Key Facts", "Extracted Highlights"), ("asset-provenance", "reference-knowledge"), "# <Title>\n\n## Asset Metadata & Location\n- **Source File / Format / Checksum**:\n\n## Executive Summary & Key Facts\nSearchable synthesis of what this document or asset contains.\n\n## Extracted Highlights\nKey specifications, tables, part numbers, or takeaways linked to [[related-note]].\n"),
    TemplateSpec("cooking-recipe", "Culinary Recipe & Technique Guide", "recipe", "Culinary dish recipes, ingredient proportions, cooking temperatures, prep timing, and serving variations.", ("Ingredients", "Instructions", "Notes & Pairing"), ("culinary-technique",), "# <Title>\n\n## Ingredients\n- List measured ingredients and prep cuts.\n\n## Instructions\n1. Step-by-step heat, timing, and technique instructions.\n\n## Notes & Pairing\nMake-ahead storage, substitutions, and links to [[related-note]].\n"),
)

BUILTIN_TEMPLATE_MAP: dict[str, TemplateSpec] = {t.slug: t for t in BUILTIN_TEMPLATES}


def _render_template_file(spec: TemplateSpec) -> str:
    return render_frontmatter(
        {
            "template_slug": spec.slug, "title": spec.title, "document_type": spec.document_type,
            "when_to_use": spec.when_to_use, "required_sections": list(spec.required_sections),
            "default_ontology": list(spec.default_ontology),
        },
        spec.body_skeleton,
    )


def seed_templates_and_authority(wiki_root: Path) -> dict[str, Any]:
    """Idempotently seed governed templates and `03_resources/tag-authority.md` from `references/`."""
    tpl_dir = wiki_root / "03_resources" / "templates"
    tpl_dir.mkdir(parents=True, exist_ok=True)
    seeded = 0
    ref_tpl_dir = REFERENCES_DIR / "templates"
    for spec in BUILTIN_TEMPLATES:
        dst = tpl_dir / f"{spec.slug}.md"
        if not dst.is_file():
            src = ref_tpl_dir / f"{spec.slug}.md"
            if src.is_file():
                shutil.copyfile(src, dst)
            else:
                dst.write_text(_render_template_file(spec), encoding="utf-8", newline="\n")
            seeded += 1
    auth_dst = wiki_root / "03_resources" / "tag-authority.md"
    if not auth_dst.is_file():
        auth_src = REFERENCES_DIR / "tag-authority.md"
        if auth_src.is_file():
            shutil.copyfile(auth_src, auth_dst)
        else:
            auth_dst.write_text(
                "# Governed Wiki Taxonomy & Canonical Ontology Authority\n\n"
                "## Approved Domains\n- `general` — General notes\n\n"
                "## Approved Tags\n- `reference`\n\n"
                "## Canonical Ontology Concepts (Indirect Cross-Domain Bridges)\n- `reference-knowledge`\n\n"
                "## Ontology Synonym Aliases (alias -> canonical)\n",
                encoding="utf-8",
                newline="\n",
            )
    return {"seeded_templates": seeded, "total_builtin": len(BUILTIN_TEMPLATES), "authority_path": "03_resources/tag-authority.md"}


def list_templates(wiki_root: Path) -> list[dict[str, Any]]:
    seed_templates_and_authority(wiki_root)
    items: list[dict[str, Any]] = []
    for p in sorted((wiki_root / "03_resources" / "templates").glob("*.md")):
        meta, skeleton = parse_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        slug = str(meta.get("template_slug") or p.stem)
        req, ont = meta.get("required_sections"), meta.get("default_ontology")
        items.append({
            "slug": slug, "title": str(meta.get("title") or slug),
            "document_type": str(meta.get("document_type") or "reference"),
            "when_to_use": str(meta.get("when_to_use") or ""),
            "required_sections": list(req) if isinstance(req, list) else [],
            "default_ontology": list(ont) if isinstance(ont, list) else [],
            "skeleton": skeleton.strip(), "path": f"03_resources/templates/{p.name}",
            "builtin": slug in BUILTIN_TEMPLATE_MAP,
        })
    return items


def get_template(wiki_root: Path, slug: str) -> dict[str, Any]:
    clean = slugify_wiki((slug or "").removesuffix(".md"), fallback="")
    all_tpls = list_templates(wiki_root)
    match = next((item for item in all_tpls if item["slug"] == clean), None)
    if match:
        return {"ok": True, "template": match}
    err = f"Template `{slug}` not found. Available templates: {', '.join(t['slug'] for t in all_tpls)}"
    return {"ok": False, "error": err, "violations": [err]}


def save_template(
    wiki_root: Path,
    slug: str,
    title: str,
    document_type: str,
    when_to_use: str,
    required_sections: list[str],
    body_skeleton: str,
    default_ontology: Iterable[str] = (),
) -> dict[str, Any]:
    merged_meta: dict[str, Any] = {}
    clean_body = (body_skeleton or "").replace("\r\n", "\n").lstrip()
    while clean_body.startswith("---\n"):
        probe = clean_body if clean_body.endswith("\n") else f"{clean_body}\n"
        parsed_meta, remainder = parse_frontmatter(probe)
        if not parsed_meta and remainder == probe:
            break
        merged_meta.update(parsed_meta)
        clean_body = remainder.lstrip()

    eff_slug_raw = slug or str(merged_meta.get("template_slug") or merged_meta.get("slug") or "")
    clean_slug = slugify_wiki(eff_slug_raw, fallback="")
    raw_secs = (
        required_sections
        if any(str(s).strip() for s in required_sections)
        else (merged_meta.get("required_sections") if isinstance(merged_meta.get("required_sections"), (list, tuple)) else [])
    )
    secs = [str(s).strip() for s in raw_secs if str(s).strip()]
    if not clean_slug or clean_slug == "inbox-raw":
        err = "Valid kebab-case template `slug` (not `inbox-raw`) is required."
        return {"ok": False, "error": err, "violations": [err]}
    if not secs:
        err = "At least one `required_sections` heading is required for a governed template."
        return {"ok": False, "error": err, "violations": [err]}
    seed_templates_and_authority(wiki_root)
    eff_title = (title or str(merged_meta.get("title") or "") or clean_slug).strip()
    eff_doc_type = slugify_wiki(document_type or str(merged_meta.get("document_type") or ""), "reference")
    eff_when = (when_to_use or str(merged_meta.get("when_to_use") or "") or "Custom domain template.").strip()
    explicit_ont = list(default_ontology or ())
    raw_ont = explicit_ont if explicit_ont else merged_meta.get("default_ontology")
    eff_ont = tuple(canonicalize_ontology(wiki_root, raw_ont) or ["reference-knowledge"])
    spec = TemplateSpec(
        clean_slug,
        eff_title,
        eff_doc_type,
        eff_when,
        tuple(secs),
        eff_ont,
        (clean_body.strip() or f"# <Title>\n\n## {secs[0]}\n").strip(),
    )
    (wiki_root / "03_resources" / "templates" / f"{clean_slug}.md").write_text(_render_template_file(spec), encoding="utf-8", newline="\n")
    return {"ok": True, "slug": clean_slug, "path": f"03_resources/templates/{clean_slug}.md", "summary": f"Saved governed template `{clean_slug}` with required sections {secs}."}


def load_tag_authority(wiki_root: Path) -> dict[str, Any]:
    seed_templates_and_authority(wiki_root)
    raw = (wiki_root / "03_resources" / "tag-authority.md").read_text(encoding="utf-8", errors="replace")
    section = ""
    domains: list[str] = []
    tags: list[str] = []
    ontology: list[str] = []
    aliases: dict[str, str] = {}
    for ln in raw.splitlines():
        if ln.startswith("## "):
            low = ln.lower()
            section = "aliases" if "alias" in low else ("ontology" if "ontology" in low else ("tags" if "tag" in low else ("domains" if "domain" in low else "")))
            continue
        tokens = re.findall(r"`([a-z0-9][a-z0-9_-]*)`", ln)
        if not tokens or not section:
            continue
        if section == "aliases" and len(tokens) >= 2 and "->" in ln:
            aliases[tokens[0]] = tokens[1]
        elif section in ("domains", "ontology"):
            tgt = domains if section == "domains" else ontology
            if tokens[0] not in tgt:
                tgt.append(tokens[0])
        elif section == "tags":
            for t in tokens:
                if t not in tags:
                    tags.append(t)
    return {"ok": True, "path": "03_resources/tag-authority.md", "domains": domains, "tags": tags, "ontology": ontology, "aliases": aliases, "raw": raw}


def canonicalize_ontology(wiki_root: Path, raw_ont: Any) -> list[str]:
    slugs = as_slug_list(raw_ont)
    if not slugs:
        return []
    auth = load_tag_authority(wiki_root)
    aliases, canon_set = auth["aliases"], set(auth["ontology"])
    out: list[str] = []
    for s in slugs:
        mapped = aliases.get(s, s[:-1] if s.endswith("s") and s[:-1] in canon_set else s)
        if mapped and mapped not in out:
            out.append(mapped)
    return out


def register_authority_terms(
    wiki_root: Path, domain: str = "", tags: Iterable[str] = (), ontology: Iterable[str] = (),
) -> dict[str, Any]:
    auth = load_tag_authority(wiki_root)
    raw = str(auth["raw"]).rstrip() + "\n"
    dom_s = slugify_wiki(domain, "") if domain else ""
    new_dom = [dom_s] if dom_s and dom_s not in auth["domains"] and dom_s not in ("inbox", "01-inbox", "01_inbox") else []
    new_tags = list(dict.fromkeys(st for t in tags if (st := slugify_wiki(t, "")) and st not in auth["tags"] and st not in ("inbox", "01-inbox", "01_inbox")))
    canon_ont = canonicalize_ontology(wiki_root, list(ontology))
    new_ont = [o for o in canon_ont if o not in auth["ontology"]]
    if new_dom:
        raw = raw.replace("## Approved Tags", "\n".join(f"- `{d}` — Curated domain" for d in new_dom) + "\n\n## Approved Tags", 1)
    if new_tags:
        raw = raw.replace("## Canonical Ontology Concepts", f"- {', '.join(f'`{t}`' for t in new_tags)}\n\n## Canonical Ontology Concepts", 1)
    if new_ont:
        ont_lines = "\n".join(f"- `{o}` — Curated cross-domain ontology bridge" for o in new_ont)
        raw = raw.replace("## Ontology Synonym Aliases", f"{ont_lines}\n\n## Ontology Synonym Aliases", 1) if "## Ontology Synonym Aliases" in raw else f"{raw}{ont_lines}\n"
    if new_dom or new_tags or new_ont:
        (wiki_root / "03_resources" / "tag-authority.md").write_text(raw, encoding="utf-8", newline="\n")
    return {"added_domains": new_dom, "added_tags": new_tags, "added_ontology": new_ont}


def recommend_templates(title: str, body: str, source: str = "", wiki_root: Path | None = None) -> list[dict[str, Any]]:
    hay = f"{title} {source} {body[:2500]}".lower()
    headings_norm = [re.sub(r"[^a-z0-9]+", " ", h.lower()).strip() for h in HEADING_RE.findall(body or "")]
    custom_candidates: list[tuple[int, dict[str, Any]]] = []
    if wiki_root is not None:
        for ct in list_templates(wiki_root):
            if ct.get("builtin"):
                continue
            req_s = [str(s).lower().strip() for s in (ct.get("required_sections") or []) if str(s).strip()]
            sec_hits = sum(2 for rs in req_s if any(rs in h or h in rs for h in headings_norm if h))
            tok_hits = sum(1 for tok in ct["slug"].split("-") if len(tok) >= 4 and tok in hay)
            if sec_hits + tok_hits >= 2:
                custom_candidates.append((sec_hits + tok_hits, ct))
    custom_candidates.sort(key=lambda x: x[0], reverse=True)
    rules = (
        (("pdf", "attachment", "datasheet", "scanned", "03_resources/"), "proxy-asset-note"),
        (("vlan", "cidr", "subnet", "ipam", "/24", "firewall"), "homelab-network-matrix"),
        (("cpu", "ram", "ipmi", "cimc", "idrac", "chassis", "blade server", "esxi", "ucs", "hypervisor", "proxmox"), "homelab-host-spec"),
        (("step 1", "prerequisites", "runbook", "playbook", "preventive maintenance", "oil change", "engine oil", "torque", "rollback", "sop"), "sop-runbook"),
        (("ingredients", "tbsp", "tsp", "preheat", "simmer", "stir-fry", "stir fry", "marinade", "recipe"), "cooking-recipe"),
        (("options considered", "decision", "adr", "consequences"), "adr-decision"),
        (("vs ", "versus", "comparison", "| :---", "tradeoff"), "concept-comparison"),
        (("worklog", "weekly", "completed work", "sprint"), "weekly-worklog"),
        (("map of content", "system hub", "domain overview", "moc"), "concept-map-system-hub"),
        (("raw data", "actionable wisdom", "dikw"), "dikw-pyramid-of-insight"),
    )
    scored = sorted([(sum(1 for k in keys if k in hay), slug) for keys, slug in rules], key=lambda x: x[0], reverse=True)
    seen: list[dict[str, Any]] = [
        {"slug": ct["slug"], "title": ct["title"], "document_type": ct["document_type"], "when_to_use": ct["when_to_use"], "required_sections": list(ct["required_sections"])}
        for _, ct in custom_candidates[:2]
    ]
    for slug in [s for hits, s in scored if hits > 0] + ["standard-note", "zettelkasten-atomic"]:
        if slug in BUILTIN_TEMPLATE_MAP and all(x["slug"] != slug for x in seen):
            sp = BUILTIN_TEMPLATE_MAP[slug]
            seen.append({"slug": sp.slug, "title": sp.title, "document_type": sp.document_type, "when_to_use": sp.when_to_use, "required_sections": list(sp.required_sections)})
        if len(seen) >= 4:
            break
    return seen


def hydrate_note_meta(
    base_meta: dict[str, Any], title: str, body: str, author: str, status: str,
    tpl_slug: str, domain: str, topic: str, tags: list[str], ontology: list[str],
    now_iso: str, summary: str = "", wiki_root: Path | None = None,
) -> dict[str, Any]:
    tpl_spec, metrics = BUILTIN_TEMPLATE_MAP.get(tpl_slug), compute_body_metrics(body)
    custom_tpl = get_template(wiki_root, tpl_slug).get("template") if (wiki_root is not None and tpl_spec is None and tpl_slug and tpl_slug != "inbox-raw") else None
    default_ont = list(tpl_spec.default_ontology) if tpl_spec else (list(custom_tpl.get("default_ontology") or []) if custom_tpl else [])
    eff_ont = ontology or (default_ont if tpl_slug != "inbox-raw" else [])
    raw_sum = summary.strip() or str(base_meta.get("summary") or "").strip()
    if not raw_sum or raw_sum.startswith(("- ", "* ")):
        prose = [re.sub(r"^[-*+]\s+|\*\*", "", ln.strip()).strip() for ln in (body or "").splitlines() if ln.strip() and not ln.lstrip().startswith(("#", "|", "```", "---"))]
        joined = re.sub(r"\s+", " ", " ".join(prose)).strip()
        raw_sum = summary.strip() or (joined[:220] if len(joined) >= 24 else f"Curated reference note covering {title}.")
    created_iso, raw_rev_str = str(base_meta.get("created_at") or now_iso), str(base_meta.get("review_after_days") or "")
    rev_days = int(raw_rev_str) if raw_rev_str.isdigit() and int(raw_rev_str) > 0 else default_review_days(tpl_slug)
    doc_type = tpl_spec.document_type if tpl_spec else (str(custom_tpl.get("document_type")) if custom_tpl and custom_tpl.get("document_type") else ("inbox-staging" if tpl_slug == "inbox-raw" else str(base_meta.get("document_type") or "reference")))
    return {
        **base_meta, "uid": str(base_meta.get("uid") or make_note_uid("wk")), "title": title[:140], "summary": raw_sum[:260],
        "author": author, "status": status, "template": tpl_slug, "domain": domain, "topic": topic, "tags": tags, "ontology": eff_ont,
        "document_type": doc_type, "related": normalize_related_links(base_meta.get("related"), body),
        "word_count": metrics["word_count"], "context_tokens": metrics["context_tokens"], "created_at": created_iso,
        "updated_at": now_iso, "last_verified_at": str(base_meta.get("last_verified_at") or created_iso), "review_after_days": rev_days,
    }


def _find_placeholder_tokens(summary: str, body: str) -> list[str]:
    no_fences = FENCED_CODE_RE.sub("", f"{summary}\n{body}")
    hits: list[str] = list(dict.fromkeys(_BRACKET_PLACEHOLDER_RE.findall(no_fences)))
    for m in _BARE_TODO_RE.finditer(INLINE_CODE_RE.sub("", no_fences)):
        if m.group(1) not in hits:
            hits.append(m.group(1))
    return hits[:4]


def validate_curated_note(
    wiki_root: Path,
    meta: dict[str, Any],
    body: str,
    existing_domain_notes: int = 0,
    split_sibling_count: int = 0,
    self_rel_path: str = "",
) -> list[str]:
    """Validate ironclad `02_knowledge/` frontmatter, required sections, zero placeholders, and anti-orphan links."""
    errors: list[str] = []
    tpl_slug = str(meta.get("template") or "").strip().lower()
    t_res: dict[str, Any] = get_template(wiki_root, tpl_slug) if tpl_slug and tpl_slug != "inbox-raw" else {"ok": False, "error": "Missing governed `template` (cannot use `inbox-raw` in `02_knowledge/`)."}
    raw_tpl_info = t_res.get("template") if t_res.get("ok") else None
    tpl_info: dict[str, Any] | None = raw_tpl_info if isinstance(raw_tpl_info, dict) else None
    if not t_res.get("ok"):
        errors.append(str(t_res.get("error")))
    for req_key in ("uid", "title", "summary", "author", "status", "document_type", "domain", "created_at", "updated_at"):
        if not str(meta.get(req_key) or "").strip():
            errors.append(f"Missing required YAML frontmatter field `{req_key}`.")
    dom_val = str(meta.get("domain") or "").strip().lower()
    if dom_val in ("inbox", "01-inbox", "01_inbox"):
        errors.append(f"Invalid curated `domain: {dom_val}` (cannot graduate into inbox taxonomy).")
    summary = str(meta.get("summary") or "").strip()
    if summary and len(summary) < 20:
        errors.append(f"Frontmatter `summary` is too brief ({len(summary)} chars; write >=20 chars).")
    raw_tags = meta.get("tags")
    tags_list: list[Any] = raw_tags if isinstance(raw_tags, list) else []
    if not [t for t in tags_list if str(t).strip()]:
        errors.append("Frontmatter `tags` must contain at least 1 descriptive tag.")
    raw_ont = meta.get("ontology")
    ont_list: list[Any] = raw_ont if isinstance(raw_ont, list) else []
    if not [o for o in ont_list if str(o).strip()]:
        errors.append("Frontmatter `ontology` must contain at least 1 canonical concept slug for cross-domain discovery.")
    clean_body = (body or "").strip()
    if len(clean_body) < 40:
        errors.append("Note Markdown body is too short (<40 chars) for curated `02_knowledge/`.")
    for ph in _find_placeholder_tokens(summary, clean_body):
        errors.append(f"Unfilled template placeholder `{ph}` must be replaced with real content.")
    if "<title>" in FENCED_CODE_RE.sub("", clean_body).lower():
        errors.append("Replace `<Title>` skeleton heading with the actual note title.")
    if tpl_info is not None:
        headings_norm = [re.sub(r"[^a-z0-9]+", " ", h.lower()).strip() for h in HEADING_RE.findall(clean_body)]
        for req_sec in tpl_info.get("required_sections", []):
            target_norm = re.sub(r"[^a-z0-9]+", " ", str(req_sec).lower()).strip()
            min_prefix = target_norm.split(" ")[0] if target_norm else ""
            if not any(target_norm in h or (len(h) >= max(4, len(min_prefix)) and target_norm.startswith(h)) for h in headings_norm if h):
                errors.append(f"Missing required section `## {req_sec}` mandated by template `{tpl_slug}`.")
    raw_rel = meta.get("related")
    rel_meta: list[Any] = raw_rel if isinstance(raw_rel, list) else []
    raw_links = extract_wikilinks(clean_body + "\n" + " ".join(str(x) for x in rel_meta))
    self_clean = self_rel_path.replace("\\", "/").lstrip("/").removesuffix(".md").lower()
    self_stem = Path(self_clean).name.lower() if self_clean else ""
    peer_links = [lk for lk in raw_links if lk.lower() != self_clean and Path(lk).name.lower() != self_stem] if self_stem else raw_links
    if (existing_domain_notes > 0 or split_sibling_count > 1) and not peer_links:
        errors.append("ANTI-ORPHAN GUARD: Domain already contains curated notes (or multi-note split), so at least 1 non-self `[[wikilink]]` is required.")
    return errors
