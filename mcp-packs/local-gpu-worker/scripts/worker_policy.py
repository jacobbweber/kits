#!/usr/bin/env python3
"""Core / Policy layer for `local-gpu-worker`: 100% pure routing & output validation logic (zero I/O)."""

from __future__ import annotations

import json
import re
from typing import Any

from worker_models import FleetSnapshot, ModelCapability, NodeStatus, RouteDecision

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>\s*", flags=re.DOTALL | re.IGNORECASE)
_FENCED_CODE_RE = re.compile(r"```(?:[a-zA-Z0-9_+-]+)?\r?\n(.*?)```", flags=re.DOTALL)
_JSON_FENCE_RE = re.compile(r"```(?:json)?\r?\n(\{.*?\}|\[.*?\])\r?\n```", flags=re.DOTALL | re.IGNORECASE)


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
        elif provider == "vllm":
            inferred_ctx = 131072
        elif "qwen4" in mid or "nemotron" in mid:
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


def _score_candidate(
    cap: ModelCapability,
    *,
    profile: str,
    require_vision: bool,
    want_thinking: bool,
    estimated_tokens: int,
    prefer_node: str,
    allow_swap: bool,
) -> tuple[int, str] | None:
    """Return `(score, rationale)` or `None` if candidate violates hard constraints."""
    if require_vision and not cap.vision:
        return None
    if cap.provider == "vllm" and not cap.loaded and not allow_swap:
        # Hard anti-thrash guardrail: never trigger an 80GB vLLM weight swap unless explicitly requested.
        return None
    if estimated_tokens > cap.max_context:
        return None

    score = 100
    reasons: list[str] = []

    if cap.loaded:
        score += 45
        reasons.append("hot in VRAM")
    elif cap.provider == "ollama":
        score += 20
        reasons.append("on-demand Ollama ROCm")
    else:
        score -= 35
        reasons.append("requires vLLM hot-swap")

    if prefer_node in ("spark", "nimopc") and cap.node_id == prefer_node:
        score += 30
        reasons.append(f"matches preferred node '{prefer_node}'")

    if profile == "code":
        if cap.coder:
            score += 45
            reasons.append("dedicated coder model")
        elif "qwen4" in cap.model_id.lower() or "nemotron" in cap.model_id.lower():
            score += 25
            reasons.append("strong general/code MoE")
    elif profile == "reasoning":
        if "r1" in cap.model_id.lower() or "qwen4" in cap.model_id.lower():
            score += 45
            reasons.append("flagship reasoning family")
        elif cap.thinking:
            score += 25
            reasons.append("supports thinking mode")
    elif profile == "vision":
        if "qwen4" in cap.model_id.lower():
            score += 40
            reasons.append("Qwen4 multimodal")
        elif cap.vision:
            score += 25
            reasons.append("vision-capable")
    elif profile == "long_context":
        if cap.max_context >= 200000:
            score += 50
            reasons.append(f"{cap.max_context // 1024}k context")
        elif cap.max_context >= 120000:
            score += 25
    elif profile == "fast":
        if "lightning" in cap.model_id.lower() or cap.coder:
            score += 35
            reasons.append("low-latency MoE")

    if estimated_tokens >= 28000 and cap.max_context >= 200000:
        score += 40
        reasons.append("fits large prompt comfortably")

    if want_thinking and not cap.thinking:
        score -= 15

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
) -> RouteDecision:
    """Pure deterministic routing policy across `spark-0452` and `nimopc`."""
    healthy = snapshot.healthy_nodes()
    if not healthy:
        raise ValueError(
            "No healthy local GPU nodes reachable (checked spark-0452 :8099 and nimopc :11434). "
            "Verify LAN/Tailscale connectivity via worker_fleet_status."
        )

    eff_profile = profile
    if eff_profile == "auto":
        if require_vision:
            eff_profile = "vision"
        elif estimated_tokens >= 28000:
            eff_profile = "long_context"
        elif thinking == "on":
            eff_profile = "reasoning"
        else:
            eff_profile = "fast"

    want_thinking = thinking == "on" or (thinking == "auto" and eff_profile == "reasoning")

    # Explicit model override if requested
    if explicit_model.strip():
        target = explicit_model.strip().lower()
        for node in healthy:
            for cap in node.models:
                if cap.model_id.lower() == target:
                    if cap.provider == "vllm" and not cap.loaded and not allow_swap:
                        raise ValueError(
                            f"Model '{cap.model_id}' on spark-0452 is currently unloaded (loaded: {list(node.active_loaded_models)}). "
                            "Pass allow_swap=true (or use worker_swap_spark_model) if you want to swap 80GB VRAM weights."
                        )
                    return RouteDecision(
                        node_id=node.node_id,
                        provider=node.provider,
                        base_url=node.base_url,
                        model_id=cap.model_id,
                        enable_thinking=want_thinking and cap.thinking,
                        will_swap_weights=(cap.provider == "vllm" and not cap.loaded),
                        rationale=f"Explicit model '{cap.model_id}' selected on {node.node_id}.",
                    )
        raise ValueError(f"Requested model '{explicit_model}' was not found on any healthy node.")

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
            )
            if res is not None:
                scored.append((res[0], node, cap, res[1]))

    if not scored:
        hint = " (try allow_swap=true to load a vision/long-context model on spark-0452)" if require_vision else ""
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


def select_dual_pool_routes(snapshot: FleetSnapshot, *, profile: str = "fast") -> list[RouteDecision]:
    """Return one primary non-swapping route per healthy node so batch map-reduce utilizes BOTH 128GB GPUs."""
    routes: list[RouteDecision] = []
    for node in snapshot.healthy_nodes():
        sub = FleetSnapshot(nodes=(node,), timestamp_utc=snapshot.timestamp_utc)
        try:
            routes.append(select_route(sub, profile=profile, thinking="off", allow_swap=False))
        except ValueError:
            continue
    return routes


def clean_model_text(raw_text: str) -> str:
    """Strip stray `<think>...</think>` blocks from final content and trim whitespace."""
    if not raw_text:
        return ""
    cleaned = _THINK_BLOCK_RE.sub("", raw_text)
    return cleaned.strip()


def extract_code_payload(raw_text: str) -> str:
    """Extract clean source code from a model response (unwrapping markdown code fences if present)."""
    cleaned = clean_model_text(raw_text)
    matches = _FENCED_CODE_RE.findall(cleaned)
    if len(matches) == 1:
        return matches[0].rstrip() + "\n"
    if len(matches) > 1:
        # Pick the longest fenced code block when model included usage notes
        longest = max(matches, key=len)
        return longest.rstrip() + "\n"
    return cleaned.rstrip() + "\n"


def parse_and_validate_json(
    raw_text: str,
    required_keys: list[str] | tuple[str, ...] = (),
) -> tuple[bool, Any, str]:
    """Parse JSON from raw or fenced LLM output and verify required top-level object keys."""
    cleaned = clean_model_text(raw_text)
    candidates = [cleaned]
    fenced = _JSON_FENCE_RE.findall(cleaned)
    if fenced:
        candidates.insert(0, fenced[0])
    else:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if 0 <= first_brace < last_brace:
            candidates.append(cleaned[first_brace : last_brace + 1])

    last_err = "Empty response"
    for cand in candidates:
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


def clamp_for_frontier_context(text: str, max_chars: int = 6000) -> tuple[str, bool]:
    """Hard guardrail preventing noisy local worker output from flooding Antigravity's context window."""
    if len(text) <= max_chars:
        return text, False
    head = int(max_chars * 0.7)
    tail = max_chars - head - 80
    clipped = (
        f"{text[:head]}\n\n... [clamped {len(text) - max_chars} chars to protect frontier context] ...\n\n{text[-tail:]}"
    )
    return clipped, True
