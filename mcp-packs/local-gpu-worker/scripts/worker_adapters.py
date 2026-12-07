#!/usr/bin/env python3
"""Adapter layer for `local-gpu-worker`: HTTP adapters for `spark-0452` vLLM & `nimopc` Ollama + local file/verify I/O."""

from __future__ import annotations

import base64
import difflib
import glob
import json
import mimetypes
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from worker_models import (
    FileSlice,
    FleetSnapshot,
    InferenceRequest,
    InferenceResult,
    ModelCapability,
    NodeStatus,
)
from worker_policy import classify_model_capability

DEFAULT_SPARK_URLS = (
    os.environ.get("SPARK_VLLM_URL", "").strip(),
    "http://192.168.1.218:8099",
    "http://100.108.68.79:8099",
    "http://127.0.0.1:8099",
)
DEFAULT_NIMO_URLS = (
    os.environ.get("NIMO_OLLAMA_URL", "").strip(),
    "http://192.168.1.29:11434",
    "http://100.64.136.35:11434",
    "http://127.0.0.1:11434",
)

_LOG_ERROR_RE = re.compile(
    r"\b(error|exception|traceback|fatal|failed|failure|panic|critical|accessed none|ensure condition)\b",
    flags=re.IGNORECASE,
)
_OLLAMA_SHOW_CACHE: dict[tuple[str, str], tuple[list[str], int]] = {}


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


class SparkVllmAdapter:
    """Adapter for `spark-0452` OpenAI-compatible `vllm-gateway` (`:8099`)."""

    def __init__(self, candidate_urls: tuple[str, ...] = DEFAULT_SPARK_URLS) -> None:
        self.candidate_urls = tuple(dict.fromkeys(u.rstrip("/") for u in candidate_urls if u))

    def probe(self, timeout: float = 2.5) -> NodeStatus:
        last_err = "No candidate URLs configured"
        for base in self.candidate_urls:
            try:
                health = _http_json(f"{base}/health", timeout=timeout)
                cat = _http_json(f"{base}/v1/models", timeout=timeout)
                loaded_id = str(health.get("loaded_model") or "")
                caps: list[ModelCapability] = []
                for item in cat.get("data") or []:
                    mid = str(item.get("id") or "")
                    if not mid:
                        continue
                    is_loaded = bool(item.get("loaded")) or (mid == loaded_id)
                    caps.append(
                        classify_model_capability(
                            node_id="spark",
                            provider="vllm",
                            model_id=mid,
                            loaded=is_loaded,
                            description=str(item.get("description") or ""),
                            max_context=int(item.get("max_model_len") or 262144),
                        )
                    )
                active = tuple(m.model_id for m in caps if m.loaded)
                return NodeStatus(
                    node_id="spark",
                    provider="vllm",
                    base_url=base,
                    healthy=bool(health.get("upstream_healthy", True)) and len(caps) > 0,
                    active_loaded_models=active,
                    models=tuple(caps),
                )
            except Exception as exc:  # noqa: BLE001
                last_err = f"{base}: {exc}"
        return NodeStatus(
            node_id="spark",
            provider="vllm",
            base_url=self.candidate_urls[0] if self.candidate_urls else "",
            healthy=False,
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
                node_id="spark",
                model_id=model_id,
                content=content,
                reasoning=reasoning,
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
                elapsed_ms=elapsed,
            )
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            return InferenceResult(
                ok=False,
                node_id="spark",
                model_id=model_id,
                elapsed_ms=int((time.monotonic() - t0) * 1000),
                error=f"HTTP {exc.code}: {detail}",
            )
        except Exception as exc:  # noqa: BLE001
            return InferenceResult(
                ok=False,
                node_id="spark",
                model_id=model_id,
                elapsed_ms=int((time.monotonic() - t0) * 1000),
                error=str(exc),
            )


class NimoOllamaAdapter:
    """Adapter for `nimopc` Ollama ROCm server (`:11434`)."""

    def __init__(self, candidate_urls: tuple[str, ...] = DEFAULT_NIMO_URLS) -> None:
        self.candidate_urls = tuple(dict.fromkeys(u.rstrip("/") for u in candidate_urls if u))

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
                            node_id="nimopc",
                            provider="ollama",
                            model_id=mid,
                            loaded=(mid in loaded_names),
                            raw_capabilities=raw_caps,
                            max_context=ctx,
                            size_gb=size_gb,
                        )
                    )
                return NodeStatus(
                    node_id="nimopc",
                    provider="ollama",
                    base_url=base,
                    healthy=len(caps) > 0,
                    active_loaded_models=tuple(sorted(loaded_names)),
                    models=tuple(caps),
                )
            except Exception as exc:  # noqa: BLE001
                last_err = f"{base}: {exc}"
        return NodeStatus(
            node_id="nimopc",
            provider="ollama",
            base_url=self.candidate_urls[0] if self.candidate_urls else "",
            healthy=False,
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
            "options": {
                "temperature": req.temperature,
                "num_predict": req.max_tokens,
                "num_ctx": min(max(req.context_window_hint, 8192), 131072),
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
                node_id="nimopc",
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
                node_id="nimopc",
                model_id=model_id,
                elapsed_ms=int((time.monotonic() - t0) * 1000),
                error=f"HTTP {exc.code}: {detail}",
            )
        except Exception as exc:  # noqa: BLE001
            return InferenceResult(
                ok=False,
                node_id="nimopc",
                model_id=model_id,
                elapsed_ms=int((time.monotonic() - t0) * 1000),
                error=str(exc),
            )


class WorkspaceIoAdapter:
    """Local filesystem & bounded subprocess adapter executing on the active Antigravity host."""

    SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "Binaries", "Intermediate", "DerivedDataCache"}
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
            matches: list[Path]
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
                        return found
        return found

    @staticmethod
    def read_file_slice(
        path: Path,
        *,
        max_lines: int = 500,
        log_mode: bool = False,
        tail_lines: int = 220,
    ) -> FileSlice:
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        lines = raw_text.splitlines()
        total = len(lines)

        is_log = log_mode or path.suffix.lower() in {".log", ".out", ".err"} or total > 2500
        if is_log and total > max_lines:
            err_hits: list[str] = []
            for idx, line in enumerate(lines, start=1):
                if _LOG_ERROR_RE.search(line):
                    start = max(0, idx - 3)
                    end = min(total, idx + 2)
                    snippet = "\n".join(f"L{ln}: {lines[ln - 1]}" for ln in range(start + 1, end + 1))
                    err_hits.append(snippet)
                    if len(err_hits) >= 35:
                        break
            tail_start = max(1, total - tail_lines + 1)
            tail_block = "\n".join(f"L{ln}: {lines[ln - 1]}" for ln in range(tail_start, total + 1))
            combined = (
                "--- MATCHED ERROR WINDOWS ---\n"
                + ("\n---\n".join(err_hits) if err_hits else "(no regex error lines matched)")
                + f"\n\n--- LOG TAIL (L{tail_start}..L{total}) ---\n"
                + tail_block
            )
            return FileSlice(
                path=str(path),
                total_lines=total,
                included_lines=min(total, tail_lines + len(err_hits) * 4),
                truncated=True,
                mode="log_tail_and_errors",
                content=combined,
            )

        sliced = lines[:max_lines]
        numbered = "\n".join(f"L{i}: {line}" for i, line in enumerate(sliced, start=1))
        return FileSlice(
            path=str(path),
            total_lines=total,
            included_lines=len(sliced),
            truncated=(total > max_lines),
            mode="head" if total > max_lines else "full",
            content=numbered,
        )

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
        proc = subprocess.run(
            command,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        return proc.returncode == 0, combined[-3000:]


def probe_fleet(spark: SparkVllmAdapter, nimo: NimoOllamaAdapter) -> FleetSnapshot:
    s_status = spark.probe()
    n_status = nimo.probe()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return FleetSnapshot(nodes=(s_status, n_status), timestamp_utc=now_iso)
