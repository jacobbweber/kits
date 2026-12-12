#!/usr/bin/env python3
"""Core / Policy layer for `local-gpu-worker` v2.0: 100% pure routing, diff parsing, grounding verifier & safety rules."""

from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import PurePath
from typing import Any

from worker_models import (
    CitationCheck,
    FileSlice,
    FleetSnapshot,
    ModelCapability,
    NodeStatus,
    RouteDecision,
    VerificationReport,
)

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>\s*", flags=re.DOTALL | re.IGNORECASE)
_FENCED_CODE_RE = re.compile(r"```(?:[a-zA-Z0-9_+-]+)?\r?\n(.*?)```", flags=re.DOTALL)
_HUNK_HEADER_RE = re.compile(r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@")

ALLOWED_PYTHON_VERIFY_MODULES = frozenset(
    {"py_compile", "unittest", "pytest", "doctest", "json.tool", "ruff", "mypy"}
)
ALLOWED_DIRECT_VERIFIERS = frozenset({"pytest", "ruff", "mypy", "tsc"})
FORBIDDEN_SHELL_BINARIES = frozenset({"sh", "bash", "zsh", "cmd", "powershell", "pwsh", "rm", "del", "rmdir"})


def classify_model_capability(
    *,
    node_id: str,
    provider: str,
    model_id: str,
    loaded: bool = False,
    description: str = "",
    raw_capabilities: list[str] | tuple[str, ...] = (),
    max_context: int = 0,
    size_gb: float = 0.0,
) -> ModelCapability:
    """Infer normalized capabilities dynamically from model ID, server metadata, and Ollama capability tags."""
    mid = model_id.lower()
    desc = description.lower()
    caps = {c.lower() for c in raw_capabilities}

    is_coder = "coder" in mid or "coder" in desc or "codestral" in mid
    is_omni = "omni" in mid or "video" in desc or "audio" in desc
    is_vision = (
        "vision" in caps
        or is_omni
        or "multimodal" in desc
        or "vl" in mid.split("-")
        or any(tok in mid for tok in ("qwen4", "gemma4", "gemma-4", "pixtral", "llava"))
    )
    is_thinking = (
        "thinking" in caps
        or "reasoning" in desc
        or any(tok in mid for tok in ("r1", "qwen4", "qwen3.6", "qwen3.8", "nemotron", "gemma4", "gemma-4", "qwq"))
    ) and not is_coder

    inferred_ctx = max_context
    if inferred_ctx <= 0:
        if "256k" in mid or "262k" in desc:
            inferred_ctx = 262144
        elif "128k" in mid or "128k" in desc:
            inferred_ctx = 131072
        elif "64k" in mid or "64k" in desc:
            inferred_ctx = 65536
        elif provider == "vllm" or "qwen4" in mid or "nemotron" in mid:
            inferred_ctx = 131072
        else:
            inferred_ctx = 32768

    return ModelCapability(
        node_id=node_id,
        provider=provider,
        model_id=model_id,
        loaded=loaded,
        vision=is_vision,
        thinking=is_thinking,
        coder=is_coder,
        omni=is_omni,
        max_context=inferred_ctx,
        size_gb=size_gb,
        description=description,
    )


def _model_family(model_id: str) -> str:
    m = model_id.lower()
    for fam in ("nemotron", "qwen", "deepseek", "gemma", "llama", "mistral"):
        if fam in m:
            return fam
    return m.split(":")[0].split("-")[0]


def _score_candidate(
    cap: ModelCapability,
    *,
    profile: str,
    require_vision: bool,
    want_thinking: bool,
    estimated_tokens: int,
    prefer_node: str,
    allow_swap: bool,
    ollama_anchor_model: str = "",
) -> tuple[int, str] | None:
    if require_vision and not cap.vision:
        return None
    if cap.provider == "vllm" and not cap.loaded and not allow_swap:
        return None
    if estimated_tokens > cap.max_context:
        return None

    score = 100
    reasons: list[str] = []
    mid = cap.model_id.lower()
    anchor = ollama_anchor_model.strip().lower()

    # Zero-Thrash Residency Policy:
    # - vLLM node keeps its resident model hot (+80)
    # - Ollama node strongly prefers already-loaded model (+75) or configured anchor model (+45)
    if cap.loaded:
        score += 80 if cap.provider == "vllm" else 75
        reasons.append("hot resident in memory")
    elif cap.provider == "ollama":
        if anchor and mid == anchor:
            score += 45
            reasons.append("configured Ollama anchor model")
        else:
            score -= 10
            reasons.append("cold Ollama model (would evict resident)")
    else:
        score -= 60
        reasons.append("requires vLLM weight swap")

    if prefer_node in ("vllm", "ollama") and cap.node_id == prefer_node:
        score += 35
        reasons.append(f"matches preferred node '{prefer_node}'")

    if profile == "reasoning":
        if cap.thinking and ("qwen4" in mid or "r1" in mid or "qwq" in mid):
            score += 55
            reasons.append("flagship deep reasoning model")
        elif cap.thinking:
            score += 25
            reasons.append("supports thinking")
    elif profile == "vision":
        if cap.vision and (anchor and mid == anchor):
            score += 50
            reasons.append("anchor vision model")
        elif cap.vision:
            score += 30
            reasons.append("vision-capable")
    elif profile == "code":
        if anchor and mid == anchor:
            score += 40
            reasons.append("anchor code+reasoning model")
        elif cap.coder:
            score += 38
            reasons.append("dedicated coder")
        elif "nemotron" in mid:
            score += 35
            reasons.append("fast code/text model")
    elif profile == "long_context":
        if cap.max_context >= 200000:
            score += 55
            reasons.append(f"{cap.max_context // 1024}k context")
    elif profile == "fast":
        if "lightning" in mid:
            score += 45
            reasons.append("ultra-fast MoE")
        elif anchor and mid == anchor:
            score += 25
            reasons.append("resident anchor model")

    if estimated_tokens >= 32000 and cap.max_context >= 200000:
        score += 45
        reasons.append("200k+ window fits large corpus")

    if want_thinking and not cap.thinking:
        score -= 20

    return score, ", ".join(reasons) or "healthy worker"


def select_route(
    snapshot: FleetSnapshot,
    *,
    profile: str = "auto",
    require_vision: bool = False,
    thinking: str = "auto",
    estimated_tokens: int = 2000,
    prefer_node: str = "auto",
    explicit_model: str = "",
    allow_swap: bool = False,
    ollama_anchor_model: str = "",
) -> RouteDecision:
    """Pure deterministic zero-thrash routing policy across configured `vllm` and `ollama` nodes."""
    healthy = snapshot.healthy_nodes()
    if not healthy:
        states = [f"{n.node_id}={n.state}" for n in snapshot.nodes]
        raise ValueError(
            f"No ready local GPU nodes available ({', '.join(states) or 'none enabled'}). "
            "Configure fleet.json / GPU_WORKER_VLLM_URL / GPU_WORKER_OLLAMA_URL or check if vLLM is mid-swap."
        )

    eff_profile = profile
    if eff_profile == "auto":
        if require_vision:
            eff_profile = "vision"
        elif estimated_tokens >= 32000:
            eff_profile = "long_context"
        elif thinking == "on":
            eff_profile = "reasoning"
        else:
            eff_profile = "fast"

    want_thinking = thinking == "on" or (thinking == "auto" and eff_profile == "reasoning")

    if explicit_model.strip():
        target = explicit_model.strip().lower()
        for node in healthy:
            for cap in node.models:
                if cap.model_id.lower() == target:
                    if cap.provider == "vllm" and not cap.loaded and not allow_swap:
                        raise ValueError(
                            f"Model '{cap.model_id}' on {node.display_label or node.node_id} is unloaded (loaded: {list(node.active_loaded_models)}). "
                            "Pass allow_swap=true or use worker_swap_vllm_model."
                        )
                    return RouteDecision(
                        node_id=node.node_id,
                        provider=node.provider,
                        base_url=node.base_url,
                        model_id=cap.model_id,
                        enable_thinking=want_thinking and cap.thinking,
                        will_swap_weights=(cap.provider == "vllm" and not cap.loaded),
                        rationale=f"Explicit model '{cap.model_id}' on {node.node_id}.",
                    )
        raise ValueError(f"Requested model '{explicit_model}' not found on any ready node.")

    scored: list[tuple[int, NodeStatus, ModelCapability, str]] = []
    for node in healthy:
        for cap in node.models:
            res = _score_candidate(
                cap,
                profile=eff_profile,
                require_vision=require_vision,
                want_thinking=want_thinking,
                estimated_tokens=estimated_tokens,
                prefer_node=prefer_node,
                allow_swap=allow_swap,
                ollama_anchor_model=ollama_anchor_model,
            )
            if res is not None:
                scored.append((res[0], node, cap, res[1]))

    if not scored:
        hint = " (pass allow_swap=true if a standby vLLM model is needed)" if require_vision else ""
        raise ValueError(
            f"No model satisfied constraints (profile={eff_profile}, vision={require_vision}, est_tokens={estimated_tokens}){hint}."
        )

    scored.sort(key=lambda item: item[0], reverse=True)
    best_score, best_node, best_cap, best_why = scored[0]

    fallback: RouteDecision | None = None
    for _, fb_node, fb_cap, fb_why in scored[1:]:
        if fb_node.node_id != best_node.node_id:
            fallback = RouteDecision(
                node_id=fb_node.node_id,
                provider=fb_node.provider,
                base_url=fb_node.base_url,
                model_id=fb_cap.model_id,
                enable_thinking=want_thinking and fb_cap.thinking,
                will_swap_weights=(fb_cap.provider == "vllm" and not fb_cap.loaded),
                rationale=f"Cross-host fallback ({fb_why})",
            )
            break

    return RouteDecision(
        node_id=best_node.node_id,
        provider=best_node.provider,
        base_url=best_node.base_url,
        model_id=best_cap.model_id,
        enable_thinking=want_thinking and best_cap.thinking,
        will_swap_weights=(best_cap.provider == "vllm" and not best_cap.loaded),
        rationale=f"Selected {best_node.node_id}/{best_cap.model_id} (score={best_score}: {best_why})",
        fallback_route=fallback,
    )


def select_cross_family_judge_route(
    snapshot: FleetSnapshot,
    worker_route: RouteDecision,
    *,
    estimated_tokens: int = 3000,
    ollama_anchor_model: str = "",
) -> RouteDecision | None:
    """Select an independent Cross-Host / Cross-Family Judge without triggering weight eviction."""
    worker_fam = _model_family(worker_route.model_id)
    anchor = ollama_anchor_model.strip().lower()
    candidates: list[tuple[int, NodeStatus, ModelCapability]] = []

    for node in snapshot.healthy_nodes():
        for cap in node.models:
            if cap.provider == "vllm" and not cap.loaded:
                continue
            if cap.provider == "ollama" and not cap.loaded and not (anchor and cap.model_id.lower() == anchor):
                # Never evict an Ollama resident model just to run a judge pass
                if node.active_loaded_models:
                    continue
            if cap.max_context < estimated_tokens:
                continue
            if node.node_id == worker_route.node_id and cap.model_id == worker_route.model_id:
                continue

            score = 100
            if node.node_id != worker_route.node_id:
                score += 60
            if _model_family(cap.model_id) != worker_fam:
                score += 50
            if cap.loaded:
                score += 40
            elif anchor and cap.model_id.lower() == anchor:
                score += 25
            candidates.append((score, node, cap))

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    _, j_node, j_cap = candidates[0]
    return RouteDecision(
        node_id=j_node.node_id,
        provider=j_node.provider,
        base_url=j_node.base_url,
        model_id=j_cap.model_id,
        enable_thinking=False,  # Fast deterministic JSON judge pass
        will_swap_weights=False,
        rationale=f"Independent cross-model judge ({j_node.node_id}/{j_cap.model_id} vs {worker_route.node_id}/{worker_route.model_id})",
    )


def select_dual_pool_routes(
    snapshot: FleetSnapshot,
    *,
    ollama_anchor_model: str = "",
) -> list[RouteDecision]:
    """Return one resident non-evicting route per ready node."""
    routes: list[RouteDecision] = []
    for node in snapshot.healthy_nodes():
        sub = FleetSnapshot(nodes=(node,), timestamp_utc=snapshot.timestamp_utc)
        try:
            prof = "fast" if node.node_id == "vllm" else "code"
            routes.append(
                select_route(
                    sub,
                    profile=prof,
                    thinking="off",
                    allow_swap=False,
                    ollama_anchor_model=ollama_anchor_model,
                )
            )
        except ValueError:
            continue
    return routes


def clean_model_text(raw_text: str) -> str:
    if not raw_text:
        return ""
    return _THINK_BLOCK_RE.sub("", raw_text).strip()


def extract_code_payload(raw_text: str) -> str:
    cleaned = clean_model_text(raw_text)
    matches = _FENCED_CODE_RE.findall(cleaned)
    if len(matches) == 1:
        return matches[0].rstrip() + "\n"
    if len(matches) > 1:
        return max(matches, key=len).rstrip() + "\n"
    return cleaned.rstrip() + "\n"


def extract_balanced_json(text: str) -> list[str]:
    """Deterministically scan balanced `{...}` or `[...]` candidates, respecting string escapes."""
    cleaned = clean_model_text(text)
    results: list[str] = []
    n = len(cleaned)
    i = 0
    while i < n:
        ch = cleaned[i]
        if ch in ("{", "["):
            close_ch = "}" if ch == "{" else "]"
            depth = 0
            in_str = False
            esc = False
            for j in range(i, n):
                c = cleaned[j]
                if in_str:
                    if esc:
                        esc = False
                    elif c == "\\":
                        esc = True
                    elif c == '"':
                        in_str = False
                else:
                    if c == '"':
                        in_str = True
                    elif c == ch:
                        depth += 1
                    elif c == close_ch:
                        depth -= 1
                        if depth == 0:
                            results.append(cleaned[i : j + 1])
                            i = j
                            break
        i += 1
    return results


def parse_and_validate_json(
    raw_text: str,
    required_keys: list[str] | tuple[str, ...] = (),
) -> tuple[bool, Any, str]:
    """Parse JSON from raw, fenced, or prose-wrapped LLM output and check required keys."""
    cleaned = clean_model_text(raw_text)
    candidates = [cleaned] + extract_balanced_json(cleaned)
    last_err = "Empty or non-JSON response"
    for cand in candidates:
        if not cand:
            continue
        try:
            parsed = json.loads(cand)
            if required_keys:
                if not isinstance(parsed, dict):
                    return False, None, f"Expected JSON object with keys {list(required_keys)}, got {type(parsed).__name__}."
                missing = [k for k in required_keys if k not in parsed]
                if missing:
                    return False, parsed, f"JSON missing required keys: {missing}"
            return True, parsed, ""
        except json.JSONDecodeError as exc:
            last_err = f"Invalid JSON: {exc}"
    return False, None, last_err


def _norm_ws(text: str) -> str:
    s = unicodedata.normalize("NFKC", text or "").replace("\r", "").replace("\u00a0", " ")
    return " ".join(s.split())


def _resolve_slice(file_query: str, slices: list[FileSlice]) -> FileSlice | None:
    if not file_query or not slices:
        return None
    fq = file_query.replace("\\", "/").strip().lstrip("./")
    if fq.startswith("b/") or fq.startswith("a/"):
        fq = fq[2:]
    fq_lower = fq.lower()

    exact = [sl for sl in slices if sl.path.replace("\\", "/").lower() == fq_lower]
    if len(exact) == 1:
        return exact[0]

    suffix = [sl for sl in slices if sl.path.replace("\\", "/").lower().endswith("/" + fq_lower) or PurePath(sl.path).name.lower() == fq_lower]
    if len(suffix) == 1:
        return suffix[0]
    if len(slices) == 1 and not fq_lower:
        return slices[0]
    return suffix[0] if suffix else None


def verify_citation(
    file_query: str,
    claimed_line: int,
    quote: str,
    slices: list[FileSlice],
) -> CitationCheck:
    """Mechanically verify `{file, line, quote}` against real `FileSlice` lines (`NFKC` + auto-heal line drift)."""
    sl = _resolve_slice(file_query, slices)
    if sl is None:
        avail = [PurePath(s.path).name for s in slices]
        return CitationCheck(
            file_query=file_query,
            resolved_path="",
            claimed_line=claimed_line,
            verified_line=0,
            quote=quote,
            status="FILE_NOT_IN_CONTEXT",
            hint=f"File '{file_query}' is not in loaded slices {avail}. Use one of those exact filenames.",
        )

    nq = _norm_ws(quote)
    # Strip accidental leading L42: or +L42: prefix if the model copied our line marker
    nq = re.sub(r"^[+-]?L\d+:\s*", "", nq)
    non_space_len = len(nq.replace(" ", ""))
    if non_space_len < 6:
        return CitationCheck(
            file_query=file_query,
            resolved_path=sl.path,
            claimed_line=claimed_line,
            verified_line=0,
            quote=quote,
            status="QUOTE_TOO_SHORT",
            hint=f"Quote '{quote}' is too short (<6 non-space chars) to prove grounding. Quote a full verbatim statement/line.",
        )

    lmap = sl.line_map
    if not lmap:
        # Fallback if a custom slice omitted line_map
        lmap = tuple((idx, ln) for idx, ln in enumerate(sl.content.splitlines(), start=1))

    norm_entries = [(ln_no, _norm_ws(raw_txt)) for ln_no, raw_txt in lmap]

    # 1. Check +/- 10 line window around claimed_line first (1-line or 2-line span)
    near_indices = [idx for idx, (ln_no, _) in enumerate(norm_entries) if abs(ln_no - claimed_line) <= 10]
    full_indices = list(range(len(norm_entries)))

    # Pass A: Single-line exact substring match (near claimed_line first, then full file)
    for idx_pool in (near_indices, full_indices):
        for idx in idx_pool:
            ln_no, norm_line = norm_entries[idx]
            if nq and nq in norm_line:
                return CitationCheck(
                    file_query=file_query,
                    resolved_path=sl.path,
                    claimed_line=claimed_line,
                    verified_line=ln_no,
                    quote=quote,
                    status="VERIFIED",
                )

    # Pass B: Multi-line quote spanning 2 adjacent lines
    for idx_pool in (near_indices, full_indices):
        for idx in idx_pool:
            if idx + 1 < len(norm_entries):
                ln_no, norm_line = norm_entries[idx]
                joined = f"{norm_line} {norm_entries[idx + 1][1]}"
                if nq and nq in joined:
                    return CitationCheck(
                        file_query=file_query,
                        resolved_path=sl.path,
                        claimed_line=claimed_line,
                        verified_line=ln_no,
                        quote=quote,
                        status="VERIFIED",
                    )

    # 2. In git_diff mode, also allow quoting removed `-OLD:` lines
    for rem in sl.removed_lines:
        if nq in _norm_ws(rem):
            return CitationCheck(
                file_query=file_query,
                resolved_path=sl.path,
                claimed_line=claimed_line,
                verified_line=max(1, claimed_line),
                quote=quote,
                status="VERIFIED",
            )

    # Build a small ground-truth window around claimed_line so repair pass fixes the quote immediately
    nearby_real = [f"L{ln}: {txt.strip()}" for ln, txt in lmap if abs(ln - claimed_line) <= 4][:7]
    if not nearby_real and lmap:
        nearby_real = [f"L{ln}: {txt.strip()}" for ln, txt in lmap[:5]]
    snippet_hint = " | ".join(nearby_real)
    return CitationCheck(
        file_query=file_query,
        resolved_path=sl.path,
        claimed_line=claimed_line,
        verified_line=0,
        quote=quote,
        status="QUOTE_NOT_FOUND",
        hint=f"Quote '{quote[:80]}' was NOT found in '{PurePath(sl.path).name}'. Nearby real lines: [{snippet_hint}]",
    )


MODE_REQUIRED_KEYS: dict[str, tuple[str, ...]] = {
    "ooda": ("observe_facts", "invalidated_assumptions", "hypotheses", "recommended_act_mode", "next_concrete_action"),
    "critique": ("checked_dimensions", "findings"),
    "diff_review": ("checked_dimensions", "findings"),
    "root_cause": ("ranked_causes", "recommended_check"),
    "algorithm": ("invariants", "steps", "complexity"),
    "test_matrix": ("test_cases",),
    "inspect_files": ("summary", "citations"),
}


def verify_structured_output(
    raw_text: str,
    *,
    mode: str,
    slices: list[FileSlice],
    extra_required_keys: list[str] | tuple[str, ...] = (),
) -> VerificationReport:
    """Deterministic `Core / Policy` Verifier checking JSON schema, non-empty sections, and code citations."""
    req_keys = list(dict.fromkeys(list(MODE_REQUIRED_KEYS.get(mode, ())) + list(extra_required_keys)))
    valid_json, data, err = parse_and_validate_json(raw_text, req_keys)
    if not valid_json or not isinstance(data, dict):
        return VerificationReport(
            passed=False,
            failure_kind="INVALID_JSON",
            parsed_data=data,
            violations=(err,),
        )

    violations: list[str] = []
    citations: list[CitationCheck] = []
    failed_anchors: list[tuple[str, int]] = []

    def _check_citation_obj(obj: dict[str, Any], label: str, mandatory: bool) -> None:
        f_val = str(obj.get("file") or "").strip()
        q_val = str(obj.get("quote") or obj.get("exact_quote") or "").strip()
        try:
            ln_val = int(obj.get("line") or 1)
        except (TypeError, ValueError):
            ln_val = 1
        if not slices:
            return
        if not f_val or not q_val:
            if mandatory:
                violations.append(f"{label} must include non-empty `file`, `line`, and verbatim `quote`.")
            return
        chk = verify_citation(f_val, ln_val, q_val, slices)
        citations.append(chk)
        if chk.status == "VERIFIED":
            obj["line"] = chk.verified_line  # Auto-heal minor line-number drift in-place
            if chk.resolved_path:
                obj["verified_file"] = chk.resolved_path
        else:
            violations.append(f"{label} [{chk.status}]: {chk.hint}")
            if chk.resolved_path:
                failed_anchors.append((chk.resolved_path, max(1, ln_val)))

    if mode == "ooda":
        facts = data.get("observe_facts")
        if not isinstance(facts, list) or not facts:
            violations.append("`observe_facts` must be a non-empty list.")
        else:
            for i, item in enumerate(facts):
                if isinstance(item, dict):
                    _check_citation_obj(item, f"observe_facts[{i}]", mandatory=bool(slices))
        if not isinstance(data.get("invalidated_assumptions"), list) or not data.get("invalidated_assumptions"):
            violations.append("`invalidated_assumptions` must contain at least 1 assumption check.")
        hyps = data.get("hypotheses")
        if not isinstance(hyps, list) or not hyps:
            violations.append("`hypotheses` must contain at least 1 falsifiable hypothesis.")
        allowed_modes = {"probe", "surface", "document", "propose_and_gate", "execute"}
        if str(data.get("recommended_act_mode") or "").lower() not in allowed_modes:
            violations.append(f"`recommended_act_mode` must be one of {sorted(allowed_modes)}.")
        if not str(data.get("next_concrete_action") or "").strip():
            violations.append("`next_concrete_action` must be non-empty.")

    elif mode in ("critique", "diff_review"):
        dims = data.get("checked_dimensions")
        if not isinstance(dims, list) or len(dims) < 2:
            violations.append("`checked_dimensions` must list >= 2 audited risk dimensions.")
        findings = data.get("findings")
        if not isinstance(findings, list):
            violations.append("`findings` must be a JSON array.")
        elif len(findings) == 0:
            if not str(data.get("clean_summary") or "").strip():
                violations.append("When `findings` is empty, `clean_summary` must attest what was verified clean.")
        else:
            for i, fnd in enumerate(findings):
                if not isinstance(fnd, dict):
                    violations.append(f"findings[{i}] must be an object.")
                    continue
                for rk in ("trigger", "failure"):
                    if not str(fnd.get(rk) or "").strip():
                        violations.append(f"findings[{i}] missing non-empty `{rk}`.")
                _check_citation_obj(fnd, f"findings[{i}]", mandatory=bool(slices))

    elif mode == "root_cause":
        causes = data.get("ranked_causes")
        if not isinstance(causes, list) or not causes:
            violations.append("`ranked_causes` must be a non-empty list.")
        else:
            for i, c in enumerate(causes):
                if isinstance(c, dict):
                    if not str(c.get("cause") or "").strip() or not str(c.get("falsifiable_check") or "").strip():
                        violations.append(f"ranked_causes[{i}] requires `cause` and `falsifiable_check`.")
                    _check_citation_obj(c, f"ranked_causes[{i}]", mandatory=bool(slices) and i == 0)

    elif mode == "algorithm":
        if not isinstance(data.get("invariants"), list) or not data.get("invariants"):
            violations.append("`invariants` must be a non-empty list.")
        if not isinstance(data.get("steps"), list) or not data.get("steps"):
            violations.append("`steps` must be a non-empty list.")

    elif mode == "test_matrix":
        tcs = data.get("test_cases")
        if not isinstance(tcs, list) or not tcs:
            violations.append("`test_cases` must be a non-empty list.")

    elif mode == "inspect_files":
        if not str(data.get("summary") or "").strip():
            violations.append("`summary` must be non-empty.")
        cits = data.get("citations")
        if slices and (not isinstance(cits, list) or not cits):
            violations.append("`citations` must contain >= 1 `{claim, file, line, quote}` entry.")
        elif isinstance(cits, list):
            for i, c in enumerate(cits):
                if isinstance(c, dict):
                    _check_citation_obj(c, f"citations[{i}]", mandatory=bool(slices))

    if violations:
        has_ungrounded = any(c.status != "VERIFIED" for c in citations)
        kind = "CITATION_UNGROUNDED" if has_ungrounded else "SCHEMA_INCOMPLETE"
        return VerificationReport(
            passed=False,
            failure_kind=kind,
            parsed_data=data,
            violations=tuple(violations),
            citations=tuple(citations),
            failed_anchors=tuple(dict.fromkeys(failed_anchors)),
        )

    return VerificationReport(
        passed=True,
        failure_kind="NONE",
        parsed_data=data,
        citations=tuple(citations),
    )


def extract_judge_evidence_windows(
    slices: list[FileSlice],
    citations: tuple[CitationCheck, ...],
    radius: int = 10,
) -> str:
    """Build compact ground-truth surrounding code windows (`+/- radius` lines) so the Judge inspects real code."""
    if not slices:
        return "(no local file slices attached)"
    by_path = {s.path: s for s in slices}
    blocks: list[str] = []
    seen_windows: set[tuple[str, int]] = set()

    for chk in citations:
        if chk.status != "VERIFIED" or chk.resolved_path not in by_path:
            continue
        bucket = (chk.resolved_path, chk.verified_line // max(1, radius))
        if bucket in seen_windows:
            continue
        seen_windows.add(bucket)
        sl = by_path[chk.resolved_path]
        win = [
            f"L{ln}: {txt}"
            for ln, txt in sl.line_map
            if abs(ln - chk.verified_line) <= radius
        ]
        if win:
            blocks.append(f"--- VERIFIED WINDOW {PurePath(sl.path).name} around L{chk.verified_line} ---\n" + "\n".join(win))

    if not blocks:
        # Include compact head of first 2 slices when findings=[] so Judge can verify "clean" attestation
        for sl in slices[:2]:
            head = [f"L{ln}: {txt}" for ln, txt in sl.line_map[:35]]
            blocks.append(f"--- SLICE {PurePath(sl.path).name} ---\n" + "\n".join(head))
    return "\n\n".join(blocks)


def parse_git_diff_to_slices(raw_diff: str, max_files: int = 25) -> list[FileSlice]:
    """Pure CRLF-safe unified diff parser mapping added/context lines to exact post-change `L<new_line>` numbers."""
    clean = (raw_diff or "").replace("\r\n", "\n").replace("\r", "\n")
    if not clean.strip():
        return []

    slices: list[FileSlice] = []
    file_chunks = re.split(r"(?m)^diff --git ", clean)
    for chunk in file_chunks:
        if not chunk.strip():
            continue
        lines = chunk.splitlines()
        b_path = ""
        for ln in lines[:8]:
            if ln.startswith("+++ b/"):
                b_path = ln[6:].strip()
                break
        if not b_path or b_path == "/dev/null":
            continue

        line_map: list[tuple[int, str]] = []
        removed: list[str] = []
        formatted: list[str] = []
        new_ln = 0
        in_hunk = False

        for ln in lines:
            m = _HUNK_HEADER_RE.match(ln)
            if m:
                new_ln = int(m.group(3))
                in_hunk = True
                formatted.append(ln)
                continue
            if not in_hunk:
                continue
            if ln.startswith("+") and not ln.startswith("+++"):
                code = ln[1:]
                line_map.append((new_ln, code))
                formatted.append(f"+L{new_ln}: {code}")
                new_ln += 1
            elif ln.startswith("-") and not ln.startswith("---"):
                code = ln[1:]
                removed.append(code)
                formatted.append(f"-OLD: {code}")
            elif ln.startswith(" "):
                code = ln[1:]
                line_map.append((new_ln, code))
                formatted.append(f" L{new_ln}: {code}")
                new_ln += 1

        if formatted:
            slices.append(
                FileSlice(
                    path=b_path,
                    total_lines=len(formatted),
                    included_lines=len(formatted),
                    truncated=False,
                    mode="git_diff",
                    content="\n".join(formatted),
                    start_line=line_map[0][0] if line_map else 1,
                    end_line=line_map[-1][0] if line_map else 1,
                    line_map=tuple(line_map),
                    removed_lines=tuple(removed),
                )
            )
            if len(slices) >= max_files:
                break
    return slices


def validate_verify_command(command: list[str]) -> tuple[bool, str]:
    """Allowlist safe deterministic compilers/test-runners; block shell injection (`cmd /c`, `pwsh -c`, `sh -c`, `rm`)."""
    if not command:
        return True, ""
    exe_base = os.path.basename(command[0]).lower()
    if exe_base.endswith(".exe"):
        exe_base = exe_base[:-4]

    if exe_base in FORBIDDEN_SHELL_BINARIES:
        return False, f"Executable '{command[0]}' is blocked by verify_cmd safety policy (no shell wrappers or file deleters)."

    for tok in command[1:]:
        if tok.lower() in ("-c", "/c", "-command", "-encodedcommand"):
            return False, f"Inline code execution flag '{tok}' is disallowed in verify_cmd; run a module or test file instead."

    if exe_base in ("python", "python3", "py") or exe_base.startswith("python3."):
        args = [a for a in command[1:] if a != "-3"]
        if len(args) >= 2 and args[0] == "-m" and args[1] in ALLOWED_PYTHON_VERIFY_MODULES:
            return True, ""
        return (
            False,
            f"Python verify_cmd must invoke `-m <allowed_module>` where allowed={sorted(ALLOWED_PYTHON_VERIFY_MODULES)}.",
        )

    if exe_base in ALLOWED_DIRECT_VERIFIERS:
        return True, ""

    if exe_base == "dotnet" and len(command) >= 2 and command[1] in ("build", "test"):
        return True, ""

    if exe_base == "node" and "--check" in command[1:]:
        return True, ""

    if exe_base == "git" and len(command) >= 3 and command[1] == "diff" and "--check" in command[2:]:
        return True, ""

    return (
        False,
        f"Unsupported verify_cmd executable '{command[0]}'. Allowed: python -m {sorted(ALLOWED_PYTHON_VERIFY_MODULES)}, "
        "pytest, ruff, mypy, dotnet build/test, node --check, git diff --check.",
    )


def clamp_for_frontier_context(text: str, max_chars: int = 6000) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    head = int(max_chars * 0.7)
    tail = max_chars - head - 80
    clipped = (
        f"{text[:head]}\n\n... [clamped {len(text) - max_chars} chars to protect frontier context] ...\n\n{text[-tail:]}"
    )
    return clipped, True


DEFAULT_PRICING_PRESETS: dict[str, dict[str, Any]] = {
    "frontier_pro": {
        "label": "Frontier Pro ($3 / $15 per 1M)",
        "input_per_1m_usd": 3.0,
        "output_per_1m_usd": 15.0,
    },
    "frontier_flagship": {
        "label": "Frontier Flagship ($5 / $25 per 1M)",
        "input_per_1m_usd": 5.0,
        "output_per_1m_usd": 25.0,
    },
    "frontier_flash": {
        "label": "Frontier Flash ($0.50 / $3 per 1M)",
        "input_per_1m_usd": 0.5,
        "output_per_1m_usd": 3.0,
    },
    "custom": {
        "label": "Custom Rates",
        "input_per_1m_usd": 3.0,
        "output_per_1m_usd": 15.0,
    },
}


def normalize_pricing_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize reference pricing presets and rates for transparent cost-savings math."""
    src = raw if isinstance(raw, dict) else {}
    preset = str(src.get("preset") or "frontier_pro").strip()
    if preset not in DEFAULT_PRICING_PRESETS:
        preset = "frontier_pro"
    base = DEFAULT_PRICING_PRESETS[preset]

    def _nonneg_float(val: Any, fallback: float) -> float:
        try:
            num = float(val)
        except (TypeError, ValueError):
            return fallback
        return max(0.0, round(num, 4))

    def _nonneg_int(val: Any, fallback: int) -> int:
        try:
            num = int(val)
        except (TypeError, ValueError):
            return fallback
        return max(0, num)

    if preset != "custom" and "input_per_1m_usd" not in src and "output_per_1m_usd" not in src:
        in_rate = float(base["input_per_1m_usd"])
        out_rate = float(base["output_per_1m_usd"])
    else:
        in_rate = _nonneg_float(src.get("input_per_1m_usd"), float(base["input_per_1m_usd"]))
        out_rate = _nonneg_float(src.get("output_per_1m_usd"), float(base["output_per_1m_usd"]))
        if preset != "custom" and (
            abs(in_rate - float(base["input_per_1m_usd"])) > 1e-6
            or abs(out_rate - float(base["output_per_1m_usd"])) > 1e-6
        ):
            preset = "custom"
            base = DEFAULT_PRICING_PRESETS["custom"]

    vision_toks = _nonneg_int(src.get("vision_tokens_per_image"), 1200)
    return {
        "preset": preset,
        "label": str(base["label"]),
        "input_per_1m_usd": in_rate,
        "output_per_1m_usd": out_rate,
        "vision_tokens_per_image": vision_toks if vision_toks > 0 else 1200,
    }


def _parse_utc_ts(ts_str: str) -> datetime | None:
    s = str(ts_str or "").strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None


def _host_from_model(raw_host: Any, model_label: Any) -> str:
    h = str(raw_host or "").strip().lower()
    if h in ("vllm", "ollama"):
        return h
    m = str(model_label or "").strip().lower()
    if m.startswith("vllm/"):
        return "vllm"
    if m.startswith("ollama/"):
        return "ollama"
    if "+" in m and ("vllm" in m or "ollama" in m):
        return "multi"
    return "other" if m else ""


def aggregate_telemetry_dashboard(
    events: list[dict[str, Any]],
    pricing: dict[str, Any] | None = None,
    *,
    window: str = "all",
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Pure aggregator converting raw JSONL telemetry events into KPI, timeseries, host/tool breakdowns & run rows."""
    clean_window = window if window in ("24h", "7d", "30d", "all") else "all"
    cfg = normalize_pricing_config(pricing)
    in_rate = float(cfg["input_per_1m_usd"])
    out_rate = float(cfg["output_per_1m_usd"])
    vis_per_img = int(cfg["vision_tokens_per_image"])

    ref_now = now_utc or datetime.now(timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=timezone.utc)
    cutoff: datetime | None = None
    if clean_window == "24h":
        cutoff = ref_now - timedelta(hours=24)
    elif clean_window == "7d":
        cutoff = ref_now - timedelta(days=7)
    elif clean_window == "30d":
        cutoff = ref_now - timedelta(days=30)

    filtered: list[tuple[datetime | None, dict[str, Any]]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        dt = _parse_utc_ts(str(ev.get("ts") or ""))
        if cutoff is not None:
            if dt is None or dt < cutoff:
                continue
        filtered.append((dt, ev))

    total_runs = 0
    ok_runs = 0
    error_runs = 0
    tokens_offloaded = 0
    local_prompt_tokens = 0
    local_completion_tokens = 0
    judge_tokens = 0
    images_inspected = 0
    repairs_used = 0
    probes_used = 0
    citations_verified = 0
    false_positives_caught = 0
    elapsed_sum = 0
    input_savings_total = 0.0
    output_savings_total = 0.0

    ts_buckets: dict[str, dict[str, Any]] = {}
    by_host: dict[str, dict[str, Any]] = {
        "vllm": {"host": "vllm", "runs": 0, "judge_runs": 0, "tokens_offloaded": 0, "local_prompt_tokens": 0, "local_completion_tokens": 0, "elapsed_sum": 0},
        "ollama": {"host": "ollama", "runs": 0, "judge_runs": 0, "tokens_offloaded": 0, "local_prompt_tokens": 0, "local_completion_tokens": 0, "elapsed_sum": 0},
        "other": {"host": "other", "runs": 0, "judge_runs": 0, "tokens_offloaded": 0, "local_prompt_tokens": 0, "local_completion_tokens": 0, "elapsed_sum": 0},
    }
    by_tool: dict[str, dict[str, Any]] = {}
    by_rigor: dict[str, dict[str, Any]] = {}
    enriched_runs: list[dict[str, Any]] = []

    for dt, ev in filtered:
        tool = str(ev.get("tool") or "unknown")
        ok = bool(ev.get("ok"))
        rigor = str(ev.get("rigor") or "none").strip() or "none"
        worker_model = str(ev.get("worker_model") or "")
        judge_model = str(ev.get("judge_model") or "")
        imgs = max(0, int(ev.get("images_inspected") or (1 if tool == "worker_inspect_visual" else 0)))
        offloaded = max(0, int(ev.get("tokens_offloaded") or 0))
        if tool == "worker_inspect_visual" and offloaded == 0:
            offloaded = max(1, imgs) * vis_per_img

        loc_in = max(0, int(ev.get("local_prompt_tokens") or 0))
        loc_out = max(0, int(ev.get("local_completion_tokens") or 0))
        j_in = max(0, int(ev.get("judge_prompt_tokens") or 0))
        j_out = max(0, int(ev.get("judge_completion_tokens") or 0))
        repairs = max(0, int(ev.get("repairs_used") or 0))
        probes = max(0, int(ev.get("probes_used") or 0))
        cits = max(0, int(ev.get("citations_verified") or 0))
        fps = max(0, int(ev.get("false_positives_caught") or 0))
        elapsed = max(0, int(ev.get("elapsed_ms") or 0))

        ev_in_usd = (offloaded / 1_000_000.0) * in_rate
        ev_out_usd = (loc_out / 1_000_000.0) * out_rate
        ev_saved_usd = ev_in_usd + ev_out_usd

        total_runs += 1
        if ok:
            ok_runs += 1
        else:
            error_runs += 1
        tokens_offloaded += offloaded
        local_prompt_tokens += loc_in
        local_completion_tokens += loc_out
        judge_tokens += j_in + j_out
        images_inspected += imgs
        repairs_used += repairs
        probes_used += probes
        citations_verified += cits
        false_positives_caught += fps
        elapsed_sum += elapsed
        input_savings_total += ev_in_usd
        output_savings_total += ev_out_usd

        bucket_key = (
            dt.strftime("%Y-%m-%d %H:00")
            if (dt is not None and clean_window == "24h")
            else (dt.strftime("%Y-%m-%d") if dt is not None else "unknown")
        )
        b = ts_buckets.setdefault(
            bucket_key,
            {"bucket": bucket_key, "runs": 0, "tokens_offloaded": 0, "local_completion_tokens": 0, "saved_usd": 0.0},
        )
        b["runs"] += 1
        b["tokens_offloaded"] += offloaded
        b["local_completion_tokens"] += loc_out
        b["saved_usd"] = round(b["saved_usd"] + ev_saved_usd, 6)

        whost = _host_from_model(ev.get("worker_host"), worker_model)
        if whost == "multi":
            # Split multi-host batch_map credit visibly across vllm and ollama (approx 2:1 when details omitted)
            by_host["vllm"]["runs"] += 1
            by_host["ollama"]["runs"] += 1
            by_host["vllm"]["tokens_offloaded"] += int(offloaded * 0.67)
            by_host["ollama"]["tokens_offloaded"] += offloaded - int(offloaded * 0.67)
            by_host["vllm"]["local_completion_tokens"] += int(loc_out * 0.67)
            by_host["ollama"]["local_completion_tokens"] += loc_out - int(loc_out * 0.67)
            by_host["vllm"]["elapsed_sum"] += elapsed
            by_host["ollama"]["elapsed_sum"] += elapsed
        elif whost in by_host:
            by_host[whost]["runs"] += 1
            by_host[whost]["tokens_offloaded"] += offloaded
            by_host[whost]["local_prompt_tokens"] += loc_in
            by_host[whost]["local_completion_tokens"] += loc_out
            by_host[whost]["elapsed_sum"] += elapsed
        else:
            by_host["other"]["runs"] += 1
            by_host["other"]["tokens_offloaded"] += offloaded
            by_host["other"]["local_prompt_tokens"] += loc_in
            by_host["other"]["local_completion_tokens"] += loc_out
            by_host["other"]["elapsed_sum"] += elapsed

        jhost = _host_from_model(ev.get("judge_host"), judge_model)
        if jhost in by_host:
            by_host[jhost]["judge_runs"] += 1
            by_host[jhost]["local_prompt_tokens"] += j_in
            by_host[jhost]["local_completion_tokens"] += j_out

        bt = by_tool.setdefault(
            tool,
            {"tool": tool, "runs": 0, "ok_runs": 0, "tokens_offloaded": 0, "local_completion_tokens": 0, "saved_usd": 0.0, "elapsed_sum": 0},
        )
        bt["runs"] += 1
        if ok:
            bt["ok_runs"] += 1
        bt["tokens_offloaded"] += offloaded
        bt["local_completion_tokens"] += loc_out
        bt["saved_usd"] = round(bt["saved_usd"] + ev_saved_usd, 6)
        bt["elapsed_sum"] += elapsed

        br = by_rigor.setdefault(
            rigor,
            {"rigor": rigor, "runs": 0, "tokens_offloaded": 0, "repairs_used": 0, "false_positives_caught": 0},
        )
        br["runs"] += 1
        br["tokens_offloaded"] += offloaded
        br["repairs_used"] += repairs
        br["false_positives_caught"] += fps

        enriched_runs.append(
            {
                "ts": str(ev.get("ts") or ""),
                "tool": tool,
                "ok": ok,
                "rigor": rigor,
                "terminal_status": str(ev.get("terminal_status") or ("DONE" if ok else "ERROR")),
                "worker_model": worker_model,
                "judge_model": judge_model,
                "judge_verdict": str(ev.get("judge_verdict") or ""),
                "tokens_offloaded": offloaded,
                "local_prompt_tokens": loc_in,
                "local_completion_tokens": loc_out,
                "judge_tokens": j_in + j_out,
                "repairs_used": repairs,
                "false_positives_caught": fps,
                "citations_verified": cits,
                "estimated_saved_usd": round(ev_saved_usd, 4),
                "elapsed_ms": elapsed,
            }
        )

    host_rows = []
    for key in ("vllm", "ollama", "other"):
        row = by_host[key]
        runs_cnt = row["runs"]
        if runs_cnt > 0 or row["judge_runs"] > 0 or key in ("vllm", "ollama"):
            host_rows.append(
                {
                    "host": key,
                    "runs": runs_cnt,
                    "judge_runs": row["judge_runs"],
                    "tokens_offloaded": row["tokens_offloaded"],
                    "local_prompt_tokens": row["local_prompt_tokens"],
                    "local_completion_tokens": row["local_completion_tokens"],
                    "avg_elapsed_ms": int(row["elapsed_sum"] / runs_cnt) if runs_cnt else 0,
                }
            )

    tool_rows = sorted(
        (
            {
                "tool": t["tool"],
                "runs": t["runs"],
                "ok_runs": t["ok_runs"],
                "tokens_offloaded": t["tokens_offloaded"],
                "local_completion_tokens": t["local_completion_tokens"],
                "saved_usd": round(t["saved_usd"], 4),
                "avg_elapsed_ms": int(t["elapsed_sum"] / t["runs"]) if t["runs"] else 0,
            }
            for t in by_tool.values()
        ),
        key=lambda r: (r["tokens_offloaded"], r["runs"]),
        reverse=True,
    )

    rigor_rows = sorted(by_rigor.values(), key=lambda r: r["runs"], reverse=True)
    series = sorted(ts_buckets.values(), key=lambda r: r["bucket"])
    recent = list(reversed(enriched_runs[-50:]))

    total_saved = round(input_savings_total + output_savings_total, 4)
    return {
        "window": clean_window,
        "pricing": cfg,
        "presets": DEFAULT_PRICING_PRESETS,
        "summary": {
            "total_runs": total_runs,
            "ok_runs": ok_runs,
            "error_runs": error_runs,
            "success_rate_pct": round((ok_runs / total_runs) * 100.0, 1) if total_runs else 100.0,
            "tokens_offloaded": tokens_offloaded,
            "local_prompt_tokens": local_prompt_tokens,
            "local_completion_tokens": local_completion_tokens,
            "judge_tokens": judge_tokens,
            "total_local_tokens": local_prompt_tokens + local_completion_tokens + judge_tokens,
            "images_inspected": images_inspected,
            "repairs_used": repairs_used,
            "probes_used": probes_used,
            "citations_verified": citations_verified,
            "false_positives_caught": false_positives_caught,
            "estimated_cost_saved_usd": total_saved,
            "input_savings_usd": round(input_savings_total, 4),
            "output_savings_usd": round(output_savings_total, 4),
            "avg_elapsed_ms": int(elapsed_sum / total_runs) if total_runs else 0,
        },
        "timeseries": series,
        "by_host": host_rows,
        "by_tool": tool_rows,
        "by_rigor": rigor_rows,
        "recent_runs": recent,
    }
