# `local-gpu-worker` v2.0 — Golden Evaluation Benchmark Report

- **Timestamp (UTC):** `2026-12-07T06:30:23Z`
- **Mode:** `Live Dual-GPU Fleet (vLLM Host + Ollama Host)`
- **Overall Score:** **`8 / 8` (`100.0%`)**
- **Total Suite Wall Time:** `100.16s`

## Case-by-Case Scorecard

| Case ID | Result | Worker Model | Judge / Pool | Repairs | Latency (ms) | Verified Evidence |
| :--- | :---: | :--- | :--- | :---: | ---: | :--- |
| `case_01_planted_off_by_one` | **PASS** | `ollama/qwen4:latest` | `vllm/nemotron-3.5-lightning` | `1` | `18078` | findings=1, citations_verified=1, judge=PASS |
| `case_02_decoy_comment_trap` | **PASS** | `ollama/qwen4:latest` | `vllm/nemotron-3.5-lightning` | `0` | `11000` | caught_real=True, avoided_decoy=True, findings=1 |
| `case_03_hallucination_and_drift_verifier` | **PASS** | `policy-only` | `-` | `0` | `0` | auto_heal_line=6, fake_status=QUOTE_NOT_FOUND, report_kind=CITATION_UNGROUNDED |
| `case_04_ooda_truthy_zero_config` | **PASS** | `ollama/qwen4:latest` | `vllm/nemotron-3.5-lightning` | `0` | `42296` | act_mode=propose_and_gate, citations=6 |
| `case_05_git_diff_crlf_null_deref` | **PASS** | `ollama/qwen4:latest` | `vllm/nemotron-3.5-lightning` | `0` | `11641` | findings=3, crlf_line_ok=True |
| `case_06_large_log_error_triage` | **PASS** | `vllm/nemotron-3.5-lightning` | `-` | `0` | `2530` | citations_verified=1, kw_ok=True |
| `case_07_draft_file_verified_unittest` | **PASS** | `vllm/nemotron-3.5-lightning` | `ollama/qwen4:latest` | `0` | `12984` | verify_passed=True, lines=26, judge=PASS |
| `case_08_vision_and_dual_gpu_zero_eviction` | **PASS** | `ollama/qwen4:latest` | `ollama/qwen4:latest,vllm/nemotron-3.5-lightning` | `0` | `1515` | vision_red_blue=True, dual_nodes=True, zero_vllm_swap=True, ollama_resident=['qwen4:latest'] |

## Eval-Driven Tuning Finding (`rc1` -> `v2.0 Final`)

1. **Autoregressive `"verdict"`-First Trap Caught by `case_01` & `case_05`:**
   - In `rc1`, `CROSS_HOST_JUDGE` (`vllm/nemotron-3.5-lightning` with `enable_thinking=False`) requested JSON ordered as `{"verdict": ..., "false_positive_indices": ..., "critique": ...}`.
   - Because autoregressive decoding forced the Judge to commit to `"verdict"` at token 4 *before* tracing the code arithmetic, Nemotron emitted premature `"REJECT"` tokens, then realized mid-`"critique"` that the Worker's math (`alive=39 + batch=2 = 41 > 40`) was actually right—causing unnecessary Worker repair loops (`176.17s` suite runtime, `6` total repairs).
   - **Fix Applied:** Reordered the Judge JSON schema to `{"analysis": "1-2 sentence code trace", "false_positive_indices": [], "critique": "...", "verdict": "PASS"|"REJECT"}` so code tracing precedes the verdict token.
   - **Measured Gain:** Suite wall time dropped **`43.1%` (`176.17s` -> `100.16s`)**, total repairs across all 8 cases dropped from `6` to `1`, and Cross-Host Judge accuracy reached `100%`.
2. **Zero-Eviction Residency Verified (`case_08`):**
   - `vLLM Host (262k NVFP4)` kept `nemotron-3.5-lightning` loaded throughout (`zero_vllm_swap=True`), and `Ollama Host (35B MoE)` kept `['qwen4:latest']` warm in memory across reasoning, vision (`1.51s` combined vision + 4-file dual-GPU batch!), and judging without a single `MAX_LOADED_MODELS=1` eviction.
