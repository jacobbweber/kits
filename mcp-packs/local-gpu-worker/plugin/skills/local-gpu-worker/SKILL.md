---
name: local-gpu-worker
description: >-
  Executes deterministic Pass-by-Path state machines, multi-file/log recon, git-diff bug reviews,
  OODA/critique reasoning with NFKC quote verification and Cross-Host Judging, multimodal vision QA,
  verified file drafting, async jobs, and Golden Evals across configured vLLM and Ollama endpoints.
  Activate whenever reading more than 4 files, triaging logs, reviewing diffs, checking renders, or drafting
  well-specified code/tests to preserve frontier context and quota.
---

# Local GPU Worker Fleet v2.1 (`local-gpu-worker`)

Portable, 100%-stdlib MCP pack orchestrating user-configured **vLLM** (OpenAI-compatible) and/or **Ollama** endpoints behind deterministic state-machine guardrails.

---

## 0. First-Time Setup (Endpoints & Model Discovery)

1. Run `worker_fleet_status()` first when onboarding on a new workstation. Models and capabilities (vision, thinking, context length) are auto-discovered from `/v1/models` and `/api/tags` + `/api/show`.
2. If `setup_required: true` is returned, **do not guess hostnames or IPs**. Ask the user which local or LAN endpoint URL(s) they run (Ollama, vLLM, or both) and guide them to either:
   - Run `python plugin/scripts/install_plugin.py --setup` (interactive endpoint probe + `fleet.json` generator),
   - Copy `fleet.example.json` to `<state_dir>/fleet.json` (or `GPU_WORKER_FLEET_CONFIG`), or
   - Set `GPU_WORKER_VLLM_URL` / `GPU_WORKER_OLLAMA_URL` (use `off` to disable either node).

---

## 1. Selecting Tool & `rigor` Gear

| Workflow | Tool | Recommended `rigor` | What Python Enforces |
| :--- | :--- | :---: | :--- |
| **Quick multi-file Q&A** | `worker_inspect_files` | `"fast"` | Numbered disk slices, `<= 35`-line cited brief (`~2s`). |
| **Log triage / grounded JSON recon** | `worker_inspect_files` (`log_mode=true`) | `"verified"` | Error-window extraction + `NFKC` verbatim quote verification + 2-strike `EXPAND_PROBE`. |
| **OODA / Bug Root-Cause / Critique** | `worker_reason` (`mode="ooda"\|"critique"\|"root_cause"\|"test_matrix"`) | `"judged"` | `OBSERVE -> ORIENT_JSON -> CODE_VERIFIER -> [EXPAND_PROBE] -> CROSS_HOST_JUDGE`. |
| **Pre-commit / Branch Audit** | `worker_review_diff` | `"judged"` | Local `git diff`, CRLF-safe `+L<line>` hunk mapping, quote verifier + Cross-Host Judge. |
| **Screenshot / 3D Contact-Sheet QA** | `worker_inspect_visual` | *(vision)* | Auto-routes to a vision-capable model without evicting resident weights unnecessarily. |
| **Draft Module / Test Suite / Builder** | `worker_draft_file` | `"verified"` or `"judged"` | Safe `.draft` default (`overwrite=false`), allowlisted `verify_cmd` self-repair (`<= 2x`), optional Judge. |
| **Multi-File Audit (`10–50` files)** | `worker_batch_map` | *(dual-GPU)* | Hardware-semaphore paced across configured ready nodes simultaneously. |
| **Long Jobs / Model Swaps** | Any tool with `async_job=true` -> `worker_job_status` | *(detached)* | Atomic `.state/jobs/<id>.json` survives strict client timeouts & server restarts. |
| **Usage, Cost Savings & Live Fleet UI** | `open_gpu_dashboard` | *(MCP App)* | Opens the native Antigravity **GPU Fleet** sidebar/side-pane dashboard (`ui://gpu-worker/dashboard.html`). |

---

## 2. Inspecting `workflow_trace` & Running Evals

- Every v2.0+ state-machine call returns `workflow_trace` (`terminal_status`: `DONE` | `VERIFIED_UNJUDGED` | `HONEST_PARTIAL`, `states_visited`, `worker_model`, `judge_model`, `repairs_used`, `probes_used`, `citations_verified`, `source_tokens_offloaded`).
- If `terminal_status == "HONEST_PARTIAL"`, inspect `verification_report` or `judge_report` rather than trusting unverified claims.
- Run `worker_run_evals()` anytime models or prompts change to verify the 8-case Golden Benchmark Suite.
