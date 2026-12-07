---
name: local-gpu-worker
description: >-
  Executes deterministic Pass-by-Path state machines, multi-file/log recon, git-diff bug reviews,
  OODA/critique reasoning with NFKC quote verification and Cross-Host Judging, Qwen4 vision QA,
  verified file drafting, async jobs, and Golden Evals across spark-0452 (:8099) and nimopc (:11434).
  Activate whenever reading >4 files, triaging logs, reviewing diffs, checking renders, or drafting
  well-specified code/tests to preserve frontier context and quota.
---

# Local GPU Worker Fleet v2.1 (`local-gpu-worker`)

Portable, 100%-stdlib MCP pack orchestrating **`spark-0452`** (`vLLM` `:8099`, `nemotron-3.5-lightning` 262k NVFP4, 2 slots) and **`nimopc`** (`Ollama` `:11434`, `qwen4:latest` 35B-A3B Reasoning+Vision+Code, 24h resident) behind deterministic state-machine guardrails.

---

## 1. Selecting Tool & `rigor` Gear

| Workflow | Tool | Recommended `rigor` | What Python Enforces |
| :--- | :--- | :---: | :--- |
| **Quick multi-file Q&A** | `worker_inspect_files` | `"fast"` | Numbered disk slices, `<= 35`-line cited brief (`~2s`). |
| **Log triage / grounded JSON recon** | `worker_inspect_files` (`log_mode=true`) | `"verified"` | Error-window extraction + `NFKC` verbatim quote verification + 2-strike `EXPAND_PROBE`. |
| **OODA / Bug Root-Cause / Critique** | `worker_reason` (`mode="ooda"\|"critique"\|"root_cause"\|"test_matrix"`) | `"judged"` | `OBSERVE -> ORIENT_JSON -> CODE_VERIFIER -> [EXPAND_PROBE] -> CROSS_HOST_JUDGE (Qwen4 <-> Nemotron)`. |
| **Pre-commit / Branch Audit** | `worker_review_diff` | `"judged"` | Local `git diff`, CRLF-safe `+L<line>` hunk mapping, quote verifier + Cross-Host Judge. |
| **Screenshot / 3D Contact-Sheet QA** | `worker_inspect_visual` | *(vision)* | Routes to `nimopc/qwen4:latest` without touching `spark-0452` VRAM. |
| **Draft Module / Test Suite / Builder** | `worker_draft_file` | `"verified"` or `"judged"` | Safe `.draft` default (`overwrite=false`), allowlisted `verify_cmd` self-repair (`<= 2x`), optional Judge. |
| **Multi-File Audit (`10–50` files)** | `worker_batch_map` | *(dual-GPU)* | Hardware-semaphore paced (`spark` x2 + `nimopc` x1 simultaneously). |
| **Long Jobs / 6–15m Swaps** | Any tool with `async_job=true` -> `worker_job_status` | *(detached)* | Atomic `.state/jobs/<id>.json` survives strict client timeouts & server restarts. |
| **Usage, Cost Savings & Live Fleet UI** | `open_gpu_dashboard` | *(MCP App)* | Opens the native Antigravity **GPU Fleet** sidebar/side-pane dashboard (`ui://gpu-worker/dashboard.html`). |

---

## 2. Inspecting `workflow_trace` & Running Evals

- Every v2.0 state-machine call returns `workflow_trace` (`terminal_status`: `DONE` | `VERIFIED_UNJUDGED` | `HONEST_PARTIAL`, `states_visited`, `worker_model`, `judge_model`, `repairs_used`, `probes_used`, `citations_verified`, `source_tokens_offloaded`).
- If `terminal_status == "HONEST_PARTIAL"`, inspect `verification_report` or `judge_report` rather than trusting unverified claims.
- Run `worker_run_evals()` anytime models or prompts change to verify the 8-case Golden Benchmark Suite.
