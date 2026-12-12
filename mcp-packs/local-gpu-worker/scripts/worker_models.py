#!/usr/bin/env python3
"""Data Model layer for `local-gpu-worker` v2.0: typed immutable & state structures with zero I/O."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class FleetNodeConfig:
    """User-configured endpoint settings for one inference host (`vllm` or `ollama`)."""

    enabled: bool = True
    label: str = ""
    urls: tuple[str, ...] = ()
    concurrency: int = 1
    anchor_model: str = ""
    supports_swap: bool = False


@dataclass(frozen=True)
class FleetConfig:
    """Normalized fleet configuration loaded from `fleet.json` and/or environment variables."""

    vllm: FleetNodeConfig
    ollama: FleetNodeConfig
    config_path: str = ""
    configured: bool = False


@dataclass(frozen=True)
class ModelCapability:
    """Normalized capability descriptor for a single model on a `vllm` or `ollama` node."""

    node_id: str  # "vllm" | "ollama"
    provider: str  # "vllm" | "ollama"
    model_id: str
    loaded: bool = False
    vision: bool = False
    thinking: bool = False
    coder: bool = False
    omni: bool = False
    max_context: int = 32768
    size_gb: float = 0.0
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class NodeStatus:
    """Health, mid-swap state, concurrency cap, and model inventory for one inference host."""

    node_id: str  # "vllm" | "ollama"
    provider: str  # "vllm" | "ollama"
    base_url: str
    healthy: bool
    state: str = "offline"  # "ready" | "swapping" | "offline"
    concurrency_limit: int = 1
    active_loaded_models: tuple[str, ...] = ()
    models: tuple[ModelCapability, ...] = ()
    error: str = ""
    display_label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "display_label": self.display_label or self.node_id,
            "provider": self.provider,
            "base_url": self.base_url,
            "healthy": self.healthy,
            "state": self.state,
            "concurrency_limit": self.concurrency_limit,
            "active_loaded_models": list(self.active_loaded_models),
            "model_count": len(self.models),
            "models": [m.to_dict() for m in self.models],
            "error": self.error,
        }


@dataclass(frozen=True)
class FleetSnapshot:
    """Combined multi-host GPU worker fleet snapshot."""

    nodes: tuple[NodeStatus, ...]
    timestamp_utc: str

    def healthy_nodes(self) -> list[NodeStatus]:
        return [n for n in self.nodes if n.healthy and n.state == "ready"]

    def get_node(self, node_id: str) -> NodeStatus | None:
        for n in self.nodes:
            if n.node_id == node_id:
                return n
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp_utc": self.timestamp_utc,
            "healthy_node_ids": [n.node_id for n in self.healthy_nodes()],
            "nodes": [n.to_dict() for n in self.nodes],
        }


@dataclass(frozen=True)
class RouteDecision:
    """Pure policy output selecting which node, model, and thinking setting to use."""

    node_id: str
    provider: str
    base_url: str
    model_id: str
    enable_thinking: bool
    will_swap_weights: bool
    rationale: str
    fallback_route: "RouteDecision | None" = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "node_id": self.node_id,
            "provider": self.provider,
            "base_url": self.base_url,
            "model_id": self.model_id,
            "enable_thinking": self.enable_thinking,
            "will_swap_weights": self.will_swap_weights,
            "rationale": self.rationale,
        }
        if self.fallback_route is not None:
            data["fallback"] = {
                "node_id": self.fallback_route.node_id,
                "model_id": self.fallback_route.model_id,
            }
        return data


@dataclass(frozen=True)
class FileSlice:
    """Bounded slice of a local file or unified diff read outside the frontier context window."""

    path: str
    total_lines: int
    included_lines: int
    truncated: bool
    mode: str  # "full" | "head" | "window" | "log_tail_and_errors" | "git_diff"
    content: str
    start_line: int = 1
    end_line: int = 1
    line_map: tuple[tuple[int, str], ...] = ()  # ((1-based line_no, raw_text), ...)
    removed_lines: tuple[str, ...] = ()  # Deleted lines in git_diff mode for fallback quote checks


@dataclass
class TransitionBudget:
    """Strictly monotonic state-machine budget guaranteeing termination (zero livelock)."""

    orient_remaining: int = 3
    probe_remaining: int = 1
    judge_remaining: int = 2
    transitions_remaining: int = 10
    deadline_monotonic: float = field(default_factory=lambda: time.monotonic() + 240.0)

    def is_expired(self) -> bool:
        return self.transitions_remaining <= 0 or time.monotonic() >= self.deadline_monotonic

    def spend_transition(self) -> bool:
        if self.is_expired():
            return False
        self.transitions_remaining -= 1
        return True

    def spend_orient(self) -> bool:
        if self.orient_remaining <= 0 or not self.spend_transition():
            return False
        self.orient_remaining -= 1
        return True

    def spend_probe(self) -> bool:
        if self.probe_remaining <= 0 or not self.spend_transition():
            return False
        self.probe_remaining -= 1
        return True

    def spend_judge(self) -> bool:
        if self.judge_remaining <= 0 or not self.spend_transition():
            return False
        self.judge_remaining -= 1
        return True


@dataclass(frozen=True)
class CitationCheck:
    """Result of deterministic `Core / Policy` verification for one `{file, line, quote}` claim."""

    file_query: str
    resolved_path: str
    claimed_line: int
    verified_line: int
    quote: str
    status: str  # "VERIFIED" | "FILE_NOT_IN_CONTEXT" | "QUOTE_TOO_SHORT" | "QUOTE_NOT_FOUND"
    hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VerificationReport:
    """Aggregate deterministic verification outcome from `Core / Policy`."""

    passed: bool
    failure_kind: str  # "NONE" | "INVALID_JSON" | "SCHEMA_INCOMPLETE" | "CITATION_UNGROUNDED"
    parsed_data: Any = None
    violations: tuple[str, ...] = ()
    citations: tuple[CitationCheck, ...] = ()
    failed_anchors: tuple[tuple[str, int], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "failure_kind": self.failure_kind,
            "violations": list(self.violations),
            "citations_verified": sum(1 for c in self.citations if c.status == "VERIFIED"),
            "citations_total": len(self.citations),
            "failed_anchors": [{"path": p, "line": ln} for p, ln in self.failed_anchors],
        }


@dataclass(frozen=True)
class JudgeOutcome:
    """Cross-model adversarial Judge decision."""

    status: str  # "PASS" | "REJECT" | "JUDGE_UNAVAILABLE"
    judge_model: str
    false_positive_indices: tuple[int, ...] = ()
    critique: str = ""
    elapsed_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "judge_model": self.judge_model,
            "false_positive_indices": list(self.false_positive_indices),
            "critique": self.critique,
            "elapsed_ms": self.elapsed_ms,
        }


@dataclass(frozen=True)
class WorkflowTrace:
    """Transparent execution trace returned with every v2.0 workflow call."""

    terminal_status: str  # "DONE" | "VERIFIED_UNJUDGED" | "HONEST_PARTIAL"
    rigor: str  # "fast" | "verified" | "judged"
    states_visited: tuple[str, ...]
    worker_model: str
    judge_model: str = ""
    repairs_used: int = 0
    probes_used: int = 0
    citations_verified: int = 0
    citations_total: int = 0
    judge_verdict: str = "SKIPPED"
    source_tokens_offloaded: int = 0
    local_prompt_tokens: int = 0
    local_completion_tokens: int = 0
    judge_prompt_tokens: int = 0
    judge_completion_tokens: int = 0
    false_positives_caught: int = 0
    images_inspected: int = 0
    elapsed_ms: int = 0
    failure_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class InferenceRequest:
    """Provider-neutral chat/vision inference request."""

    system_prompt: str
    user_prompt: str
    image_b64_list: tuple[tuple[str, str], ...] = ()
    max_tokens: int = 2048
    temperature: float = 0.0
    enable_thinking: bool = False
    context_window_hint: int = 32768
    timeout_seconds: int = 120
    keep_alive: str = "24h"


@dataclass(frozen=True)
class InferenceResult:
    """Provider-neutral inference response."""

    ok: bool
    node_id: str
    model_id: str
    content: str = ""
    reasoning: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    elapsed_ms: int = 0
    error: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AsyncJobRecord:
    """Disk-backed background job state surviving across stdio and HTTP MCP calls."""

    job_id: str
    tool_name: str
    status: str  # "queued" | "running" | "succeeded" | "failed"
    stage: str
    created_at_utc: str
    updated_at_utc: str
    arguments: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
