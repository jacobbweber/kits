#!/usr/bin/env python3
"""Low-level path resolution, secret scrubbing, pack registry, audit log, and MCP transports."""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import threading
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

_TOKEN_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE),
    re.compile(r"\b(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}|hf_[A-Za-z0-9]{12,})\b"),
)


def discover_workspace_root(start: Path | None = None) -> Path:
    origin = (start or Path.cwd()).resolve()
    for cand in (origin, *origin.parents):
        if (cand / ".agents").is_dir() or (cand / ".git").exists():
            return cand
    return origin


def resolve_broker_paths(
    *,
    packs_file: str | Path | None = None,
    state_dir: str | Path | None = None,
    cwd: Path | None = None,
) -> tuple[Path, Path, Path]:
    """Return `(workspace_root, state_dir, packs_file)` honoring deterministic precedence."""
    ws_root = discover_workspace_root(cwd)
    if state_dir:
        eff_state = Path(state_dir).expanduser().resolve()
    elif env_state := (os.environ.get("COMPANION_BROKER_STATE_DIR") or os.environ.get("ANTIGRAVITYX_BROKER_STATE_DIR")):
        eff_state = Path(env_state).expanduser().resolve()
    elif plugin_data := os.environ.get("PLUGIN_DATA"):
        eff_state = (Path(plugin_data).expanduser().resolve() / "mcp-meta-broker").resolve()
    else:
        eff_state = (ws_root / ".state" / "mcp-meta-broker").resolve()

    if packs_file:
        eff_packs = Path(packs_file).expanduser().resolve()
    elif env_packs := (os.environ.get("COMPANION_PACKS_FILE") or os.environ.get("ANTIGRAVITYX_PACKS_FILE")):
        eff_packs = Path(env_packs).expanduser().resolve()
    else:
        eff_packs = (eff_state / "packs.json").resolve()

    for protected in (ws_root / "wiki", ws_root / "memory"):
        if protected.exists() and (
            eff_state == protected
            or eff_state.is_relative_to(protected)
            or eff_packs.is_relative_to(protected)
        ):
            raise ValueError(f"Broker state/registry path `{eff_state}` must not overlap `{protected}`.")
    return ws_root, eff_state, eff_packs


class SecretResolver:
    """Resolves `token_env` from `os.environ` or gitignored `<state_dir>/secrets.env` and scrubs outputs."""

    def __init__(self, state_dir: Path) -> None:
        self.secrets_file = (Path(state_dir).resolve() / "secrets.env")
        self._lock = threading.Lock()
        self._mtime_ns: int = -1
        self._file_env: dict[str, str] = {}

    def _reload_if_needed(self) -> dict[str, str]:
        with self._lock:
            if not self.secrets_file.is_file():
                self._file_env = {}
                self._mtime_ns = -1
                return {}
            st = self.secrets_file.stat()
            if st.st_mtime_ns != self._mtime_ns:
                parsed: dict[str, str] = {}
                for raw_ln in self.secrets_file.read_text(encoding="utf-8").splitlines():
                    ln = raw_ln.strip()
                    if not ln or ln.startswith("#") or "=" not in ln:
                        continue
                    if ln.startswith("export "):
                        ln = ln[7:].strip()
                    k, _, v = ln.partition("=")
                    key = k.strip()
                    val = v.strip()
                    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                        val = val[1:-1]
                    if key:
                        parsed[key] = val
                self._file_env = parsed
                self._mtime_ns = st.st_mtime_ns
            return dict(self._file_env)

    def resolve(self, env_name: str) -> str:
        name = (env_name or "").strip()
        if not name:
            return ""
        if from_env := os.environ.get(name):
            return from_env.strip()
        return self._reload_if_needed().get(name, "").strip()

    def known_secret_values(self, extra_env_names: Sequence[str] = ()) -> list[str]:
        vals = set(self._reload_if_needed().values())
        for name in extra_env_names:
            if name and (v := os.environ.get(name)):
                vals.add(v.strip())
        return sorted((v for v in vals if len(v) >= 6), key=len, reverse=True)

    def scrub_text(self, text: str, extra_env_names: Sequence[str] = ()) -> str:
        out = text
        for secret in self.known_secret_values(extra_env_names):
            out = out.replace(secret, "[REDACTED]")
        out = _TOKEN_PATTERNS[0].sub(r"\1[REDACTED]", out)
        out = _TOKEN_PATTERNS[1].sub("[REDACTED]", out)
        return out

    def scrub_obj(self, obj: Any, extra_env_names: Sequence[str] = ()) -> Any:
        if isinstance(obj, str):
            return self.scrub_text(obj, extra_env_names)
        if isinstance(obj, list):
            return [self.scrub_obj(x, extra_env_names) for x in obj]
        if isinstance(obj, dict):
            return {str(k): self.scrub_obj(v, extra_env_names) for k, v in obj.items()}
        return obj


class PackRegistry:
    """Hot-reloading reader for `.state/mcp-meta-broker/packs.json`."""

    def __init__(self, packs_file: Path) -> None:
        self.packs_file = Path(packs_file).resolve()
        self._lock = threading.Lock()
        self._mtime_ns: int = -1
        self._packs: dict[str, dict[str, Any]] = {}

    def get_all(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            if not self.packs_file.is_file():
                self._packs = {}
                self._mtime_ns = -1
                return {}
            st = self.packs_file.stat()
            if st.st_mtime_ns != self._mtime_ns:
                raw = json.loads(self.packs_file.read_text(encoding="utf-8"))
                packs_raw = raw.get("packs") if isinstance(raw, dict) else {}
                cleaned: dict[str, dict[str, Any]] = {}
                if isinstance(packs_raw, dict):
                    for pid, entry in packs_raw.items():
                        if isinstance(entry, dict):
                            norm = dict(entry)
                            norm.setdefault("id", str(pid))
                            norm.setdefault("enabled", True)
                            cleaned[str(pid)] = norm
                self._packs = cleaned
                self._mtime_ns = st.st_mtime_ns
            return {k: dict(v) for k, v in self._packs.items()}

    def get(self, pack_id: str) -> dict[str, Any] | None:
        return self.get_all().get((pack_id or "").strip())


class BrokerAuditLog:
    """Append-only secret-scrubbed JSONL audit log in `.state/mcp-meta-broker/broker-audit.jsonl`."""

    def __init__(self, log_path: Path, secrets: SecretResolver) -> None:
        self.log_path = Path(log_path).resolve()
        self._secrets = secrets
        self._lock = threading.Lock()

    def record(self, action: str, pack: str, tool: str, args: Mapping[str, Any], ok: bool, env_names: Sequence[str] = ()) -> None:
        safe_args = {
            str(k): ("[REDACTED]" if "password" in str(k).lower() or "secret" in str(k).lower() else self._secrets.scrub_text(str(v), env_names)[:200])
            for k, v in args.items()
        }
        row = {
            "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "action": action,
            "pack": pack,
            "tool": tool,
            "ok": ok,
            "args": safe_args,
        }
        with self._lock:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


_NO_REDIRECT_OPENER = urllib.request.build_opener(_NoRedirect)


class StdioPackSession:
    """Persistent thread-safe JSON-RPC 2.0 session for a child `stdio` MCP server."""

    def __init__(self, pack_id: str, command: str, args: Sequence[str], cwd: Path, env_overrides: Mapping[str, str]) -> None:
        self.pack_id = pack_id
        self.cmd_list = [command, *(str(a) for a in args)]
        self.cwd = cwd
        self.env_overrides = dict(env_overrides)
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[str] | None = None
        self._next_id = 1
        self.init_result: dict[str, Any] = {}

    def signature(self) -> tuple[str, ...]:
        return (*self.cmd_list, *(f"{k}={v}" for k, v in sorted(self.env_overrides.items())))

    def _ensure_started(self) -> subprocess.Popen[str]:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        self.close()
        child_env = dict(os.environ)
        child_env.update(self.env_overrides)
        self._proc = subprocess.Popen(
            self.cmd_list,
            cwd=str(self.cwd),
            env=child_env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        resp = self._raw_request("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "antigravityx-meta-broker", "version": "1.0.0"},
        })
        raw_res = resp.get("result")
        self.init_result = raw_res if isinstance(raw_res, dict) else {}
        self._raw_notify("notifications/initialized")
        return self._proc

    def _raw_request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
        req_id = self._next_id
        self._next_id += 1
        self._proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}) + "\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            err_txt = self._proc.stderr.read() if self._proc.stderr else ""
            raise RuntimeError(f"Pack `{self.pack_id}` stdio server exited on `{method}`: {err_txt[:300]}")
        parsed: dict[str, Any] = json.loads(line)
        if "error" in parsed:
            err_obj = parsed["error"]
            msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
            raise RuntimeError(f"Pack `{self.pack_id}` JSON-RPC error on `{method}`: {msg}")
        return parsed

    def _raw_notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        assert self._proc is not None and self._proc.stdin is not None
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            self._ensure_started()
            if method == "initialize":
                return {"jsonrpc": "2.0", "id": 0, "result": self.init_result}
            return self._raw_request(method, params)

    def close(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
            if proc is None:
                return
            if proc.stdin:
                with contextlib.suppress(OSError):
                    proc.stdin.close()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
            for pipe in (proc.stdout, proc.stderr):
                if pipe:
                    with contextlib.suppress(OSError):
                        pipe.close()


class HttpPackClient:
    """Streamable HTTP JSON-RPC 2.0 client supporting Bearer auth, SSE responses, and 307/308 redirects."""

    def __init__(self, pack_id: str, url: str, bearer_token: str = "", timeout: float = 12.0) -> None:
        self.pack_id = pack_id
        self.url = url
        self.token = (bearer_token or "").strip()
        self.timeout = timeout
        self._next_id = 1
        self.session_id = ""
        self.init_result: dict[str, Any] = {}

    def _post(self, payload: dict[str, Any], expect_reply: bool = True) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        hdrs = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            hdrs["Authorization"] = f"Bearer {self.token}"
        if self.session_id:
            hdrs["Mcp-Session-Id"] = self.session_id

        cur_url = self.url
        orig_netloc = urlparse(cur_url).netloc.lower()
        for _hop in range(4):
            req = urllib.request.Request(cur_url, data=body, headers=hdrs, method="POST")
            try:
                with _NO_REDIRECT_OPENER.open(req, timeout=self.timeout) as resp:
                    if sid := resp.headers.get("Mcp-Session-Id"):
                        self.session_id = sid.strip()
                    raw = resp.read().decode("utf-8", errors="replace").strip()
                    if not expect_reply or not raw:
                        return {}
                    if raw.startswith("event:") or "\ndata:" in raw or raw.startswith("data:"):
                        data_lines = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
                        raw = data_lines[-1] if data_lines else raw
                    parsed: dict[str, Any] = json.loads(raw)
                    if "error" in parsed:
                        err_obj = parsed["error"]
                        msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
                        raise RuntimeError(f"Pack `{self.pack_id}` JSON-RPC error: {msg}")
                    return parsed
            except urllib.error.HTTPError as exc:
                code = exc.code
                loc = exc.headers.get("Location") if exc.headers else None
                err_body = ""
                with contextlib.suppress(OSError):
                    err_body = exc.read().decode("utf-8", errors="replace")[:240]
                    exc.close()
                if code in (307, 308) and loc:
                    next_url = urljoin(cur_url, loc)
                    if urlparse(next_url).netloc.lower() == orig_netloc:
                        cur_url = next_url
                        continue
                if code == 401:
                    raise RuntimeError(
                        f"Pack `{self.pack_id}` returned HTTP 401 Unauthorized at `{cur_url}`. "
                        "Configure its `token_env` variable in environment or `.state/mcp-meta-broker/secrets.env`."
                    ) from None
                if code == 403:
                    raise RuntimeError(
                        f"Pack `{self.pack_id}` returned HTTP 403 Forbidden at `{cur_url}` (Host/Origin guard): {err_body}"
                    ) from None
                raise RuntimeError(f"Pack `{self.pack_id}` returned HTTP {code} at `{cur_url}`: {err_body}") from None
        raise RuntimeError(f"Pack `{self.pack_id}` exceeded redirect limit at `{self.url}`.")

    def initialize(self) -> dict[str, Any]:
        req_id = self._next_id
        self._next_id += 1
        resp = self._post({
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "antigravityx-meta-broker", "version": "1.0.0"},
            },
        })
        raw_res = resp.get("result")
        self.init_result = raw_res if isinstance(raw_res, dict) else {}
        with contextlib.suppress(OSError, RuntimeError, ValueError, urllib.error.URLError):
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, expect_reply=False)
        return self.init_result

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.init_result:
            self.initialize()
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": 0, "result": self.init_result}
        req_id = self._next_id
        self._next_id += 1
        return self._post({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
