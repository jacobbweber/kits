---
name: local-gpu-worker
description: >-
  Delegates high-volume file recon, compiler/engine log triage, multimodal vision inspection,
  second-opinion reasoning, verified code/test drafting, and dual-GPU parallel batch tasks to
  spark-0452 (vLLM :8099) and nimopc (Ollama :11434) via Pass-by-Path MCP tools. Activate
  whenever reading many files, analyzing large logs, checking rendered images, auditing repos,
  or generating well-specified code/tests to preserve frontier context and quota.
---

# Local GPU Worker Fleet (`local-gpu-worker`)

Routes heavy reading, vision QA, reasoning, and boilerplate drafting to two always-on 128 GB local GPU nodes (`spark-0452` NVIDIA GB10 `vLLM` `:8099` and `nimopc` AMD Strix Halo `Ollama` `:11434`) while running file I/O and verification locally on the current workstation (`jarvis`, `spark-0452`, or `nimopc`).

---

## 1. Choosing the Right Tool

| Task Pattern | Tool to Call | Key Parameters | Frontier Savings |
| :--- | :--- | :--- | :--- |
| **Understand `5–40` files or trace a flow** | `worker_inspect_files` | `paths=["src/**/*.py"]`, `question="..."`, `output_format="brief"` (or `"json"`) | Saves `5k–80k` input tokens |
| **Triage huge build / Unreal / test logs** | `worker_inspect_files` | `paths=["Saved/Logs/App.log"]`, `log_mode=true`, `question="Extract root errors"` | Compresses `10k` lines -> `<30` lines |
| **Check screenshots / 3D contact sheets** | `worker_inspect_visual` | `image_paths=["iso.png", "front.png"]`, `prompt="Check pivot, clipping, readability"` | Saves multimodal vision tokens |
| **Adversarial critique / test matrix / root-cause** | `worker_reason` | `problem="..."`, `context_paths=[...]`, `mode="critique" \| "test_matrix" \| "root_cause"` | Free `Qwen4` / `Nemotron` thinking pass |
| **Generate tests, adapters, or Blender builders** | `worker_draft_file` | `target_path`, `spec`, `reference_paths`, `verify_cmd=["python","-m","py_compile","{target}"]` | Saves `80%` of expensive output tokens |
| **Audit or extract across `10–50` files** | `worker_batch_map` | `paths=[...]`, `task_prompt="..."`, `concurrency=3` | Runs **both** 128 GB GPUs in parallel |

---

## 2. Routing & VRAM Guardrails

1. **Zero-Thrash Default (`allow_swap=false`):**
   - `spark-0452` keeps one 262k-context FP8/NVFP4 model hot in VRAM (e.g., `nemotron-3.5-lightning` or `qwen4-35b-a3b`). Swapping weights takes `~45–90s`.
   - Automatic routing uses `spark-0452`'s **currently loaded** model for instant 262k text/code work, and automatically routes `vision` or dedicated `code` (`qwen3-coder:latest` / `qwen4:latest`) to `nimopc` (`:11434`) without disturbing `spark-0452` VRAM.
2. **Draft Safety (`overwrite=false` default):**
   - If `target_path` already exists and `overwrite=false`, `worker_draft_file` writes `<target_path>.draft` so existing code is never clobbered silently. Inspect `diff_preview` and `verify_passed` before promoting or setting `overwrite=true`.
3. **Check Fleet Health Anytime:**
   - Call `worker_fleet_status(refresh=true)` to inspect which models are currently hot on `spark-0452` and `nimopc`.
