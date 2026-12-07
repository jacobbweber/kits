# `local-gpu-worker` — Multi-Host GPU Delegation Pack & Antigravity Plugin

Offloads bulk file reading, compiler/engine log triage, multimodal vision checks (`Qwen4` / `Gemma4`), second-opinion reasoning, verified code/test drafting, and dual-GPU parallel batch map-reduce across **`spark-0452`** (`vLLM` `:8099`, 262k context) and **`nimopc`** (`Ollama` ROCm `:11434`) at **$0 marginal token cost**.

---

## Architecture (4 Core Building Blocks)

```text
  Antigravity (jarvis / spark-0452 / nimopc)
       |  Pass-by-Path MCP call (0 raw file tokens in frontier context)
       v
  [Coordinator: worker_coordinator.py + gpu_worker_mcp_server.py]
    ├── [Core / Policy: worker_policy.py]
    │     Zero-thrash routing, dynamic model capability classification,
    │     <think> stripping, code extraction, JSON validation, context clamping
    ├── [Data Model: worker_models.py]
    │     FleetSnapshot, ModelCapability, RouteDecision, InferenceRequest/Result
    └── [Adapters: worker_adapters.py]
          ├── SparkVllmAdapter   -> 192.168.1.218:8099 (Tailscale 100.108.68.79 fallback)
          ├── NimoOllamaAdapter  -> 192.168.1.29:11434  (Tailscale 100.64.136.35 fallback)
          └── WorkspaceIoAdapter -> Local host disk slices, error-window log parser, verify_cmd
```

---

## One-Command Install on Any Host (`jarvis`, `spark-0452`, `nimopc`)

```bash
# Windows (jarvis) or Linux (spark-0452 / nimopc)
python mcp-packs/local-gpu-worker/plugin/scripts/install_plugin.py
```

The installer copies the self-contained plugin + pure-stdlib MCP server into `~/.gemini/config/plugins/local-gpu-worker/` and binds `mcp_config.json` to the host's active Python 3.11+ interpreter so local disk paths (`D:\...` on Windows or `/home/...` on Linux) work natively on every machine.

---

## Verification

```bash
# 1. Isolated unit tests
python -m unittest discover -s mcp-packs/local-gpu-worker/tests -v

# 2. 5-Rule Self-Documenting MCP Pack compliance check
python mcp-packs/mcp-pack-authoring/scripts/mcp_pack_manage.py verify \
  --pack-id gpu-worker \
  --stdio-cmd "python mcp-packs/local-gpu-worker/scripts/gpu_worker_mcp_server.py --mode full" \
  --readonly-cmd "python mcp-packs/local-gpu-worker/scripts/gpu_worker_mcp_server.py --mode read_only"
```
