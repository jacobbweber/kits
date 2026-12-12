#!/usr/bin/env python3
"""Adapter layer for `local-gpu-worker` v2.0: vLLM/Ollama HTTP, local disk/git-diff I/O, detached jobs & telemetry."""

from __future__ import annotations

import base64
import difflib
import glob
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from worker_models import (
    AsyncJobRecord,
    FileSlice,
    FleetConfig,
    FleetNodeConfig,
    FleetSnapshot,
    InferenceRequest,
    InferenceResult,
    ModelCapability,
    NodeStatus,
)
from worker_policy import classify_model_capability, normalize_pricing_config, validate_verify_command

DEFAULT_VLLM_URLS = ("http://127.0.0.1:8099",)
DEFAULT_OLLAMA_URLS = ("http://127.0.0.1:11434",)

_LOG_ERROR_RE = re.compile(
    r"\b(error|exception|traceback|fatal|failed|failure|panic|critical|accessed none|ensure condition)\b",
    flags=re.IGNORECASE,
)
_OLLAMA_SHOW_CACHE: dict[tuple[str, str], tuple[list[str], int]] = {}


def _parse_url_list(raw: Any) -> tuple[str, ...]:
    if isinstance(raw, str):
        parts = [p.strip().rstrip("/") for p in raw.split(",") if p.strip()]
    elif isinstance(raw, (list, tuple)):
        parts = [str(p).strip().rstrip("/") for p in raw if str(p).strip()]
    else:
        parts = []
    return tuple(dict.fromkeys(parts))


def load_fleet_config(state_dir: Path | None = None) -> FleetConfig:
    """Load fleet endpoint config from `GPU_WORKER_FLEET_CONFIG`, `<state_dir>/fleet.json`, and env overrides."""
    env_cfg_path = os.environ.get("GPU_WORKER_FLEET_CONFIG", "").strip()
    cfg_path: Path | None = None
    if env_cfg_path:
        cfg_path = Path(env_cfg_path).expanduser().resolve()
    elif state_dir is not None and (state_dir.expanduser().resolve() / "fleet.json").is_file():
        cfg_path = state_dir.expanduser().resolve() / "fleet.json"
    else:
        env_state = os.environ.get("GPU_WORKER_STATE_DIR", "").strip()
        if env_state and (Path(env_state).expanduser().resolve() / "fleet.json").is_file():
            cfg_path = Path(env_state).expanduser().resolve() / "fleet.json"
        else:
            pack_fallback = Path(__file__).resolve().parent.parent / ".state" / "fleet.json"
            if pack_fallback.is_file():
                cfg_path = pack_fallback

    raw_doc: dict[str, Any] = {}
    loaded_from_file = False
    if cfg_path is not None and cfg_path.is_file():
        try:
            parsed = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                raw_doc = parsed
                loaded_from_file = True
        except Exception:  # noqa: BLE001
            raw_doc = {}

    def _build_node(
        key: str,
        *,
        default_label: str,
        default_urls: tuple[str, ...],
        default_concurrency: int,
        default_swap: bool,
        env_prefix: str,
    ) -> tuple[FleetNodeConfig, bool]:
        sec = raw_doc.get(key) if isinstance(raw_doc.get(key), dict) else {}
        enabled = bool(sec.get("enabled", True))
        label = str(sec.get("label") or default_label).strip() or default_label
        urls = _parse_url_list(sec.get("urls")) or default_urls
        try:
            concurrency = max(1, min(int(sec.get("concurrency", default_concurrency)), 8))
        except (TypeError, ValueError):
            concurrency = default_concurrency
        anchor = str(sec.get("anchor_model") or "").strip()
        supports_swap = bool(sec.get("supports_swap", default_swap))

        env_url_raw = os.environ.get(f"{env_prefix}_URL", "").strip()
        env_set = False
        if env_url_raw:
            env_set = True
            if env_url_raw.lower() in ("off", "none", "disabled", "false", "0"):
                enabled = False
                urls = ()
            else:
                enabled = True
                urls = _parse_url_list(env_url_raw)
        if env_lbl := os.environ.get(f"{env_prefix}_LABEL", "").strip():
            label = env_lbl
        if env_conc := os.environ.get(f"{env_prefix}_CONCURRENCY", "").strip():
            try:
                concurrency = max(1, min(int(env_conc), 8))
            except ValueError:
                pass
        if env_anchor := os.environ.get(f"{env_prefix}_ANCHOR_MODEL", "").strip():
            anchor = env_anchor

        return (
            FleetNodeConfig(
                enabled=enabled,
                label=label,
                urls=urls,
                concurrency=concurrency,
                anchor_model=anchor,
                supports_swap=supports_swap,
            ),
            env_set,
        )

    vllm_cfg, vllm_env = _build_node(
        "vllm",
        default_label="vllm",
        default_urls=DEFAULT_VLLM_URLS,
        default_concurrency=2,
        default_swap=True,
        env_prefix="GPU_WORKER_VLLM",
    )
    ollama_cfg, ollama_env = _build_node(
        "ollama",
        default_label="ollama",
        default_urls=DEFAULT_OLLAMA_URLS,
        default_concurrency=1,
        default_swap=False,
        env_prefix="GPU_WORKER_OLLAMA",
    )
    return FleetConfig(
        vllm=vllm_cfg,
        ollama=ollama_cfg,
        config_path=str(cfg_path) if cfg_path is not None else "",
        configured=loaded_from_file or vllm_env or ollama_env,
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}


class VllmAdapter:
    """Adapter for an OpenAI-compatible vLLM / vLLM gateway endpoint (supports optional `/health` model swap)."""

    def __init__(
        self,
        candidate_urls: tuple[str, ...] = DEFAULT_VLLM_URLS,
        *,
        display_label: str = "vllm",
        concurrency_limit: int = 2,
        enabled: bool = True,
    ) -> None:
        self.candidate_urls = tuple(dict.fromkeys(u.rstrip("/") for u in candidate_urls if u))
        self.display_label = display_label.strip() or "vllm"
        self.concurrency_limit = max(1, int(concurrency_limit))
        self.enabled = enabled

    def probe(self, timeout: float = 2.5) -> NodeStatus:
        if not self.enabled:
            return NodeStatus(
                node_id="vllm",
                display_label=self.display_label,
                provider="vllm",
                base_url="",
                healthy=False,
                state="offline",
                concurrency_limit=self.concurrency_limit,
                error="vLLM endpoint disabled in fleet config",
            )
        last_err = "No candidate URLs configured"
        for base in self.candidate_urls:
            try:
                health: dict[str, Any] = {}
                try:
                    health = _http_json(f"{base}/health", timeout=timeout)
                except Exception:  # noqa: BLE001
                    health = {}
                cat = _http_json(f"{base}/v1/models", timeout=timeout)
                up_ok = bool(health.get("upstream_healthy", True))
                loaded_id = str(health.get("loaded_model") or "")
                caps: list[ModelCapability] = []
                items = cat.get("data") or []
                for idx, item in enumerate(items):
                    mid = str(item.get("id") or "")
                    if not mid:
                        continue
                    has_loaded_flag = "loaded" in item or bool(loaded_id)
                    is_loaded = bool(item.get("loaded")) or (mid == loaded_id and bool(loaded_id)) or (not has_loaded_flag and idx == 0)
                    caps.append(
                        classify_model_capability(
                            node_id="vllm",
                            provider="vllm",
                            model_id=mid,
                            loaded=is_loaded,
                            description=str(item.get("description") or ""),
                            max_context=int(item.get("max_model_len") or 0),
                        )
                    )
                active = tuple(m.model_id for m in caps if m.loaded)
                is_ready = up_ok and len(active) > 0
                node_state = "ready" if is_ready else ("swapping" if health.get("status") == "ok" else "offline")
                return NodeStatus(
                    node_id="vllm",
                    display_label=self.display_label,
                    provider="vllm",
                    base_url=base,
                    healthy=is_ready,
                    state=node_state,
                    concurrency_limit=self.concurrency_limit,
                    active_loaded_models=active,
                    models=tuple(caps),
                    error="" if is_ready else "vLLM upstream is mid-swap or warming up",
                )
            except Exception as exc:  # noqa: BLE001
                last_err = f"{base}: {exc}"
        return NodeStatus(
            node_id="vllm",
            display_label=self.display_label,
            provider="vllm",
            base_url=self.candidate_urls[0] if self.candidate_urls else "",
            healthy=False,
            state="offline",
            concurrency_limit=self.concurrency_limit,
            error=last_err,
        )

    def complete(self, base_url: str, model_id: str, req: InferenceRequest) -> InferenceResult:
        t0 = time.monotonic()
        messages: list[dict[str, Any]] = []
        if req.system_prompt.strip():
            messages.append({"role": "system", "content": req.system_prompt.strip()})

        if req.image_b64_list:
            parts: list[dict[str, Any]] = [{"type": "text", "text": req.user_prompt}]
            for mime, b64 in req.image_b64_list:
                parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
            messages.append({"role": "user", "content": parts})
        else:
            messages.append({"role": "user", "content": req.user_prompt})

        body: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "max_tokens": req.max_tokens,
            "temperature": req.temperature,
            "chat_template_kwargs": {"enable_thinking": bool(req.enable_thinking)},
        }
        try:
            resp = _http_json(
                f"{base_url.rstrip('/')}/v1/chat/completions",
                method="POST",
                payload=body,
                timeout=float(req.timeout_seconds),
            )
            elapsed = int((time.monotonic() - t0) * 1000)
            choices = resp.get("choices") or []
            msg = choices[0].get("message") if choices else {}
            content = str(msg.get("content") or "")
            reasoning = str(msg.get("reasoning") or msg.get("reasoning_content") or "")
            usage = resp.get("usage") or {}
            if not content.strip() and reasoning.strip() and not req.enable_thinking:
                content = reasoning
            return InferenceResult(
                ok=True,
                node_id="vllm",
                model_id=model_id,
                content=content,
                reasoning=reasoning,
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
                elapsed_ms=elapsed,
            )
        except urllib.error.HTTPError as exc:
            raw_err = exc.read().decode("utf-8", errors="replace")
            try:
                err_obj = json.loads(raw_err).get("error") or {}
                if err_obj.get("type") == "model_crash_loop":
                    tail = "\n".join(err_obj.get("last_logs") or [])
                    raw_err = f"{err_obj.get('message')} | logs: {tail}"
            except Exception:  # noqa: BLE001
                pass
            return InferenceResult(
                ok=False,
                node_id="vllm",
                model_id=model_id,
                elapsed_ms=int((time.monotonic() - t0) * 1000),
                error=f"HTTP {exc.code}: {raw_err[:700]}",
            )
        except Exception as exc:  # noqa: BLE001
            return InferenceResult(
                ok=False,
                node_id="vllm",
                model_id=model_id,
                elapsed_ms=int((time.monotonic() - t0) * 1000),
                error=str(exc),
            )

    def swap_and_poll(
        self,
        base_url: str,
        model_id: str,
        *,
        timeout_seconds: int = 900,
        poll_interval: float = 3.0,
        on_stage: Callable[[str], None] | None = None,
    ) -> InferenceResult:
        """Forgiving 6-15 minute swap handler for vLLM gateway hot-swap endpoints."""
        t0 = time.monotonic()
        deadline = t0 + max(60, timeout_seconds)
        if on_stage:
            on_stage(f"triggering_swap_to_{model_id}")

        res = self.complete(
            base_url,
            model_id,
            InferenceRequest(
                system_prompt="",
                user_prompt="Reply with READY.",
                max_tokens=16,
                temperature=0.0,
                enable_thinking=False,
                timeout_seconds=timeout_seconds,
            ),
        )
        if res.ok:
            return res
        if "model_crash_loop" in res.error or "HTTP 404" in res.error:
            return res

        # If client socket timed out mid-swap, keep polling /health up to deadline
        while time.monotonic() < deadline:
            if on_stage:
                elapsed_s = int(time.monotonic() - t0)
                on_stage(f"polling_health_{elapsed_s}s")
            try:
                h = _http_json(f"{base_url.rstrip('/')}/health", timeout=5.0)
                if h.get("upstream_healthy") and h.get("loaded_model") == model_id:
                    return InferenceResult(
                        ok=True,
                        node_id="spark",
                        model_id=model_id,
                        content="READY",
                        elapsed_ms=int((time.monotonic() - t0) * 1000),
                    )
            except Exception:  # noqa: BLE001
                pass
            time.sleep(poll_interval)

        return InferenceResult(
            ok=False,
            node_id="vllm",
            model_id=model_id,
            elapsed_ms=int((time.monotonic() - t0) * 1000),
            error=f"Swap to {model_id} did not become healthy within {timeout_seconds}s ({res.error})",
        )


class OllamaAdapter:
    """Adapter for an Ollama endpoint (`:11434`, `/api/tags`, `/api/ps`, `/api/chat`)."""

    def __init__(
        self,
        candidate_urls: tuple[str, ...] = DEFAULT_OLLAMA_URLS,
        *,
        display_label: str = "ollama",
        concurrency_limit: int = 1,
        enabled: bool = True,
    ) -> None:
        self.candidate_urls = tuple(dict.fromkeys(u.rstrip("/") for u in candidate_urls if u))
        self.display_label = display_label.strip() or "ollama"
        self.concurrency_limit = max(1, int(concurrency_limit))
        self.enabled = enabled

    def _get_model_caps(self, base: str, model_id: str, timeout: float = 2.5) -> tuple[list[str], int]:
        cache_key = (base, model_id)
        if cache_key in _OLLAMA_SHOW_CACHE:
            return _OLLAMA_SHOW_CACHE[cache_key]
        try:
            info = _http_json(f"{base}/api/show", method="POST", payload={"name": model_id}, timeout=timeout)
            raw_caps = [str(c) for c in (info.get("capabilities") or [])]
            minfo = info.get("model_info") or {}
            ctx = 0
            for k, v in minfo.items():
                if k.endswith(".context_length") and isinstance(v, int):
                    ctx = v
                    break
            _OLLAMA_SHOW_CACHE[cache_key] = (raw_caps, ctx)
            return raw_caps, ctx
        except Exception:  # noqa: BLE001
            return [], 0

    def probe(self, timeout: float = 2.5) -> NodeStatus:
        if not self.enabled:
            return NodeStatus(
                node_id="ollama",
                display_label=self.display_label,
                provider="ollama",
                base_url="",
                healthy=False,
                state="offline",
                concurrency_limit=self.concurrency_limit,
                error="Ollama endpoint disabled in fleet config",
            )
        last_err = "No candidate URLs configured"
        for base in self.candidate_urls:
            try:
                tags = _http_json(f"{base}/api/tags", timeout=timeout)
                ps = _http_json(f"{base}/api/ps", timeout=timeout)
                loaded_names = {str(m.get("name") or "") for m in (ps.get("models") or [])}
                caps: list[ModelCapability] = []
                for m in tags.get("models") or []:
                    mid = str(m.get("name") or "")
                    if not mid:
                        continue
                    raw_caps, ctx = self._get_model_caps(base, mid, timeout=timeout)
                    size_gb = round(float(m.get("size") or 0) / (1024**3), 1)
                    caps.append(
                        classify_model_capability(
                            node_id="ollama",
                            provider="ollama",
                            model_id=mid,
                            loaded=(mid in loaded_names),
                            raw_capabilities=raw_caps,
                            max_context=ctx,
                            size_gb=size_gb,
                        )
                    )
                is_ready = len(caps) > 0
                return NodeStatus(
                    node_id="ollama",
                    display_label=self.display_label,
                    provider="ollama",
                    base_url=base,
                    healthy=is_ready,
                    state="ready" if is_ready else "offline",
                    concurrency_limit=self.concurrency_limit,
                    active_loaded_models=tuple(sorted(loaded_names)),
                    models=tuple(caps),
                )
            except Exception as exc:  # noqa: BLE001
                last_err = f"{base}: {exc}"
        return NodeStatus(
            node_id="ollama",
            display_label=self.display_label,
            provider="ollama",
            base_url=self.candidate_urls[0] if self.candidate_urls else "",
            healthy=False,
            state="offline",
            concurrency_limit=self.concurrency_limit,
            error=last_err,
        )

    def complete(self, base_url: str, model_id: str, req: InferenceRequest) -> InferenceResult:
        t0 = time.monotonic()
        messages: list[dict[str, Any]] = []
        if req.system_prompt.strip():
            messages.append({"role": "system", "content": req.system_prompt.strip()})
        user_msg: dict[str, Any] = {"role": "user", "content": req.user_prompt}
        if req.image_b64_list:
            user_msg["images"] = [b64 for _, b64 in req.image_b64_list]
        messages.append(user_msg)

        body: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "stream": False,
            "think": bool(req.enable_thinking),
            "keep_alive": req.keep_alive or "24h",
            "options": {
                "temperature": req.temperature,
                "num_predict": req.max_tokens,
                "num_ctx": min(max(req.context_window_hint, 8192), 65536),
            },
        }
        try:
            resp = _http_json(
                f"{base_url.rstrip('/')}/api/chat",
                method="POST",
                payload=body,
                timeout=float(req.timeout_seconds),
            )
            elapsed = int((time.monotonic() - t0) * 1000)
            msg = resp.get("message") or {}
            return InferenceResult(
                ok=True,
                node_id="ollama",
                model_id=model_id,
                content=str(msg.get("content") or ""),
                reasoning=str(msg.get("thinking") or ""),
                prompt_tokens=int(resp.get("prompt_eval_count") or 0),
                completion_tokens=int(resp.get("eval_count") or 0),
                elapsed_ms=elapsed,
            )
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            return InferenceResult(
                ok=False,
                node_id="ollama",
                model_id=model_id,
                elapsed_ms=int((time.monotonic() - t0) * 1000),
                error=f"HTTP {exc.code}: {detail}",
            )
        except Exception as exc:  # noqa: BLE001
            return InferenceResult(
                ok=False,
                node_id="ollama",
                model_id=model_id,
                elapsed_ms=int((time.monotonic() - t0) * 1000),
                error=str(exc),
            )


class WorkspaceIoAdapter:
    """Deterministic local file, Probe context expansion, `git diff`, and allowlisted verifier I/O."""

    SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", ".state", "Binaries", "Intermediate", "DerivedDataCache"}
    BINARY_EXTS = {
        ".uasset", ".umap", ".blend", ".fbx", ".glb", ".png", ".jpg", ".jpeg", ".webp",
        ".exe", ".dll", ".pdb", ".so", ".dylib", ".zip", ".tar", ".gz", ".pyc", ".sav",
    }

    @classmethod
    def resolve_paths(cls, patterns: list[str], max_files: int = 40) -> list[Path]:
        found: list[Path] = []
        seen: set[Path] = set()
        for raw in patterns:
            p = Path(raw).expanduser()
            if any(ch in raw for ch in ("*", "?", "[")):
                matches = [Path(m) for m in sorted(glob.glob(str(p), recursive=True))]
            elif p.is_dir():
                matches = sorted(p.rglob("*"))
            elif p.exists():
                matches = [p]
            else:
                continue

            for cand in matches:
                if not cand.is_file():
                    continue
                if any(part in cls.SKIP_DIRS for part in cand.parts):
                    continue
                if cand.suffix.lower() in cls.BINARY_EXTS:
                    continue
                resolved = cand.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(resolved)
                    if len(found) >= max_files:
                        return sorted(found, key=lambda item: str(item).lower())
        return sorted(found, key=lambda item: str(item).lower())

    @staticmethod
    def read_file_slice(
        path: Path,
        *,
        max_lines: int = 450,
        log_mode: bool = False,
        tail_lines: int = 220,
        start_line: int = 1,
    ) -> FileSlice:
        raw_text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        lines = raw_text.splitlines()
        total = len(lines)

        is_log = log_mode or path.suffix.lower() in {".log", ".out", ".err"} or total > 2500
        if is_log and total > max_lines and start_line == 1:
            selected_map: dict[int, str] = {}
            err_blocks: list[str] = []
            for idx, line in enumerate(lines, start=1):
                if _LOG_ERROR_RE.search(line):
                    lo = max(1, idx - 2)
                    hi = min(total, idx + 2)
                    chunk = []
                    for ln in range(lo, hi + 1):
                        selected_map[ln] = lines[ln - 1]
                        chunk.append(f"L{ln}: {lines[ln - 1]}")
                    err_blocks.append("\n".join(chunk))
                    if len(err_blocks) >= 35:
                        break
            tail_start = max(1, total - tail_lines + 1)
            tail_chunk = []
            for ln in range(tail_start, total + 1):
                selected_map[ln] = lines[ln - 1]
                tail_chunk.append(f"L{ln}: {lines[ln - 1]}")

            combined = (
                "--- MATCHED ERROR WINDOWS ---\n"
                + ("\n---\n".join(err_blocks) if err_blocks else "(no regex error lines matched)")
                + f"\n\n--- LOG TAIL (L{tail_start}..L{total}) ---\n"
                + "\n".join(tail_chunk)
            )
            ordered_map = tuple(sorted(selected_map.items(), key=lambda kv: kv[0]))
            return FileSlice(
                path=str(path),
                total_lines=total,
                included_lines=len(ordered_map),
                truncated=True,
                mode="log_tail_and_errors",
                content=combined,
                start_line=1,
                end_line=total,
                line_map=ordered_map,
            )

        s_idx = max(1, min(start_line, max(1, total)))
        e_idx = min(total, s_idx + max_lines - 1)
        sub_lines = lines[s_idx - 1 : e_idx]
        lmap = tuple((ln_no, sub_lines[ln_no - s_idx]) for ln_no in range(s_idx, e_idx + 1))
        numbered = "\n".join(f"L{ln_no}: {txt}" for ln_no, txt in lmap)
        mode = "full" if (s_idx == 1 and e_idx == total) else ("head" if s_idx == 1 else "window")
        return FileSlice(
            path=str(path),
            total_lines=total,
            included_lines=len(lmap),
            truncated=(len(lmap) < total),
            mode=mode,
            content=numbered,
            start_line=s_idx,
            end_line=e_idx,
            line_map=lmap,
        )

    @classmethod
    def expand_slices_for_probe(
        cls,
        slices: list[FileSlice],
        failed_anchors: tuple[tuple[str, int], ...],
        radius: int = 100,
    ) -> tuple[list[FileSlice], bool]:
        """Immutable `EXPAND_PROBE` step: widens truncated file slices around unverified anchors."""
        anchor_map: dict[str, list[int]] = {}
        for p, ln in failed_anchors:
            anchor_map.setdefault(p, []).append(ln)

        updated: list[FileSlice] = []
        changed = False
        for sl in slices:
            if sl.mode == "git_diff" or not sl.truncated:
                updated.append(sl)
                continue
            p = Path(sl.path)
            if not p.is_file():
                updated.append(sl)
                continue
            anchors = anchor_map.get(sl.path)
            if anchors:
                lo = max(1, min(anchors) - radius)
                hi = min(sl.total_lines, max(anchors) + radius)
                span = max(hi - lo + 1, sl.included_lines + radius)
                new_sl = cls.read_file_slice(p, max_lines=min(span, 900), start_line=lo)
                changed = True
                updated.append(new_sl)
            else:
                new_max = min(sl.total_lines, sl.included_lines + 250)
                if new_max > sl.included_lines:
                    updated.append(cls.read_file_slice(p, max_lines=new_max, start_line=1))
                    changed = True
                else:
                    updated.append(sl)
        return updated, changed

    @staticmethod
    def capture_git_diff(
        repo_path: str,
        *,
        base_ref: str = "HEAD",
        staged_only: bool = False,
        paths: list[str] | None = None,
        timeout_sec: int = 30,
    ) -> tuple[bool, str]:
        repo = Path(repo_path).expanduser().resolve()
        if not repo.is_dir():
            return False, f"Repository directory not found: {repo}"
        cmd = ["git", "-C", str(repo), "diff", "--no-color", "--no-ext-diff", "--unified=5"]
        if staged_only:
            cmd.append("--staged")
        elif base_ref.strip():
            cmd.append(base_ref.strip())
        if paths:
            cmd.append("--")
            cmd.extend(paths)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            return False, (proc.stderr or proc.stdout or f"git diff exited {proc.returncode}").strip()
        return True, proc.stdout or ""

    @staticmethod
    def load_images_b64(image_paths: list[str], max_images: int = 4) -> list[tuple[str, str]]:
        loaded: list[tuple[str, str]] = []
        for raw in image_paths[:max_images]:
            p = Path(raw).expanduser().resolve()
            if not p.is_file():
                raise FileNotFoundError(f"Image file not found: {p}")
            mime, _ = mimetypes.guess_type(str(p))
            if not mime or not mime.startswith("image/"):
                mime = "image/png"
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            loaded.append((mime, b64))
        return loaded

    @staticmethod
    def write_text_and_diff(target_path: Path, new_content: str) -> tuple[str, int]:
        old_lines: list[str] = []
        if target_path.is_file():
            old_lines = target_path.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(new_content, encoding="utf-8", newline="\n")
        new_lines = new_content.splitlines(keepends=True)
        diff = list(
            difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile=f"a/{target_path.name}",
                tofile=f"b/{target_path.name}",
                n=2,
            )
        )
        preview = "".join(diff[:70])
        if len(diff) > 70:
            preview += f"\n... ({len(diff) - 70} additional diff lines omitted) ...\n"
        return preview, len(new_lines)

    @staticmethod
    def run_verify_command(command: list[str], cwd: Path | None = None, timeout_sec: int = 60) -> tuple[bool, str]:
        allowed, reason = validate_verify_command(command)
        if not allowed:
            return False, f"VERIFY_CMD_POLICY_REFUSAL: {reason}"
        proc = subprocess.run(
            command,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            check=False,
        )
        combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        return proc.returncode == 0, combined[-3000:]


class StateStoreAdapter:
    """Atomic disk-backed `.state/` manager for async background jobs and compact JSONL telemetry."""

    def __init__(self, state_dir: Path | None = None) -> None:
        env_dir = os.environ.get("GPU_WORKER_STATE_DIR", "").strip()
        if state_dir is not None:
            self.root = state_dir.expanduser().resolve()
        elif env_dir:
            self.root = Path(env_dir).expanduser().resolve()
        else:
            self.root = Path(__file__).resolve().parent.parent / ".state"
        self.jobs_dir = self.root / "jobs"
        self.telemetry_file = self.root / "telemetry.jsonl"
        self.pricing_file = self.root / "pricing.json"

    def _job_path(self, job_id: str) -> Path:
        safe = re.sub(r"[^a-zA-Z0-9_-]", "", job_id)
        return self.jobs_dir / f"{safe}.json"

    def _write_atomic(self, dest: Path, data: dict[str, Any]) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f".{dest.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
        os.replace(tmp, dest)

    def create_job(self, tool_name: str, arguments: dict[str, Any]) -> AsyncJobRecord:
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        now = _utc_now()
        jid = f"job_{int(time.time())}_{secrets.token_hex(4)}"
        clean_args = {k: v for k, v in arguments.items() if k != "async_job"}
        rec = AsyncJobRecord(
            job_id=jid,
            tool_name=tool_name,
            status="queued",
            stage="queued",
            created_at_utc=now,
            updated_at_utc=now,
            arguments=clean_args,
        )
        self._write_atomic(self._job_path(jid), rec.to_dict())
        self._prune_old_jobs()
        return rec

    def update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        stage: str | None = None,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> AsyncJobRecord | None:
        cur = self.get_job(job_id)
        if cur is None:
            return None
        updated = AsyncJobRecord(
            job_id=cur.job_id,
            tool_name=cur.tool_name,
            status=status or cur.status,
            stage=stage or cur.stage,
            created_at_utc=cur.created_at_utc,
            updated_at_utc=_utc_now(),
            arguments=cur.arguments,
            result=result if result is not None else cur.result,
            error=error if error is not None else cur.error,
        )
        self._write_atomic(self._job_path(job_id), updated.to_dict())
        return updated

    def get_job(self, job_id: str) -> AsyncJobRecord | None:
        p = self._job_path(job_id)
        if not p.is_file():
            return None
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            return AsyncJobRecord(**raw)
        except Exception:  # noqa: BLE001
            return None

    def list_jobs(self, limit: int = 15) -> list[dict[str, Any]]:
        if not self.jobs_dir.is_dir():
            return []
        files = sorted(self.jobs_dir.glob("job_*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
        out: list[dict[str, Any]] = []
        for f in files[: max(1, min(limit, 50))]:
            try:
                raw = json.loads(f.read_text(encoding="utf-8"))
                out.append(
                    {
                        "job_id": raw.get("job_id"),
                        "tool_name": raw.get("tool_name"),
                        "status": raw.get("status"),
                        "stage": raw.get("stage"),
                        "created_at_utc": raw.get("created_at_utc"),
                        "updated_at_utc": raw.get("updated_at_utc"),
                    }
                )
            except Exception:  # noqa: BLE001
                continue
        return out

    def spawn_detached_worker(self, server_script: Path, job_id: str) -> None:
        """Spawn pipe-isolated detached worker so stdio MCP stdout is NEVER inherited or blocked."""
        cmd = [sys.executable]
        if sys.dont_write_bytecode:
            cmd.append("-B")
        cmd.extend([str(server_script.resolve()), "--run-job", job_id])
        env = os.environ.copy()
        env["GPU_WORKER_STATE_DIR"] = str(self.root)
        if sys.dont_write_bytecode:
            env["PYTHONDONTWRITEBYTECODE"] = "1"
        kwargs: dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "close_fds": True,
            "env": env,
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
        else:
            kwargs["start_new_session"] = True
        proc = subprocess.Popen(cmd, **kwargs)  # noqa: S603
        threading.Thread(target=proc.wait, daemon=True).start()

    def _prune_old_jobs(self, keep: int = 80) -> None:
        files = sorted(self.jobs_dir.glob("job_*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
        for old in files[keep:]:
            try:
                old.unlink()
            except OSError:
                pass

    def log_telemetry(self, event: dict[str, Any]) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            if self.telemetry_file.is_file() and self.telemetry_file.stat().st_size > 2_000_000:
                bak = self.telemetry_file.with_suffix(".jsonl.1")
                os.replace(self.telemetry_file, bak)
            record = {"ts": _utc_now(), **event}
            with self.telemetry_file.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(record, separators=(",", ":")) + "\n")
        except OSError:
            pass

    def read_telemetry_events(self, limit: int = 5000) -> list[dict[str, Any]]:
        """Read compacted telemetry JSONL history (rotated `.jsonl.1` + current `.jsonl`), oldest to newest."""
        events: list[dict[str, Any]] = []
        candidates = (self.telemetry_file.with_suffix(".jsonl.1"), self.telemetry_file)
        for path in candidates:
            if not path.is_file():
                continue
            try:
                with path.open("r", encoding="utf-8", errors="replace") as fh:
                    for raw in fh:
                        line = raw.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                            if isinstance(obj, dict):
                                events.append(obj)
                        except json.JSONDecodeError:
                            continue
            except OSError:
                continue
        cap = max(1, min(int(limit), 20000))
        return events[-cap:]

    def load_pricing_config(self) -> dict[str, Any]:
        if not self.pricing_file.is_file():
            return normalize_pricing_config(None)
        try:
            raw = json.loads(self.pricing_file.read_text(encoding="utf-8"))
            return normalize_pricing_config(raw if isinstance(raw, dict) else None)
        except Exception:  # noqa: BLE001
            return normalize_pricing_config(None)

    def save_pricing_config(self, cfg: dict[str, Any]) -> dict[str, Any]:
        norm = normalize_pricing_config(cfg)
        self._write_atomic(self.pricing_file, norm)
        return norm

    def migrate_legacy_telemetry(self, legacy_state_dir: Path) -> bool:
        """One-time migration of legacy `<pack>/.state/telemetry.jsonl` into persistent `--state-dir`."""
        try:
            legacy = legacy_state_dir.expanduser().resolve()
        except OSError:
            return False
        if legacy == self.root:
            return False
        src_main = legacy / "telemetry.jsonl"
        if self.telemetry_file.is_file() or not src_main.is_file():
            return False
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_main, self.telemetry_file)
            src_bak = legacy / "telemetry.jsonl.1"
            dst_bak = self.telemetry_file.with_suffix(".jsonl.1")
            if src_bak.is_file() and not dst_bak.exists():
                shutil.copy2(src_bak, dst_bak)
            return True
        except OSError:
            return False


def probe_fleet(vllm: VllmAdapter | None, ollama: OllamaAdapter | None) -> FleetSnapshot:
    nodes: list[NodeStatus] = []
    if vllm is not None and vllm.enabled:
        nodes.append(vllm.probe())
    if ollama is not None and ollama.enabled:
        nodes.append(ollama.probe())
    return FleetSnapshot(nodes=tuple(nodes), timestamp_utc=_utc_now())
