#!/usr/bin/env python3
"""Data Model layer for `local-gpu-worker`: plain typed structures with zero I/O."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ModelCapability:
    """Normalized capability descriptor for a single model on `spark-0452` or `nimopc`."""

    node_id: str  # "spark" | "nimopc"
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
    """Health and model inventory snapshot for one local inference host."""

    node_id: str  # "spark" | "nimopc"
    provider: str  # "vllm" | "ollama"
    base_url: str
    healthy: bool
    active_loaded_models: tuple[str, ...] = ()
    models: tuple[ModelCapability, ...] = ()
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "provider": self.provider,
            "base_url": self.base_url,
            "healthy": self.healthy,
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
        return [n for n in self.nodes if n.healthy]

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
        data = {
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
    """Bounded slice of a local file read from disk outside the frontier context window."""

    path: str
    total_lines: int
    included_lines: int
    truncated: bool
    mode: str  # "full" | "head" | "log_tail_and_errors"
    content: str


@dataclass(frozen=True)
class InferenceRequest:
    """Provider-neutral chat/vision inference request."""

    system_prompt: str
    user_prompt: str
    image_b64_list: tuple[ tuple[str, str], ... ] = ()  # ((mime_type, base64_data), ...)
    max_tokens: int = 2048
    temperature: float = 0.1
    enable_thinking: bool = False
    context_window_hint: int = 32768
    timeout_seconds: int = 120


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
