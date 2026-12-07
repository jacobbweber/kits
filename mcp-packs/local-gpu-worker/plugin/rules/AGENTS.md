# Local GPU Worker Fleet v2.1 Rules (`local-gpu-worker`)

You have ~240+ GiB of $0 local GPU inference across `spark-0452` (`nemotron-3.5-lightning`, 262k NVFP4) and `nimopc` (`qwen4:latest` multimodal/reasoning/code, `keep_alive=24h`) via the `gpu-worker` MCP server (and an interactive **GPU Fleet** usage/savings dashboard via `open_gpu_dashboard`).

## Frontier Token Preservation & Rigor Routing
1. **Pass Paths, Never Raw Bulk Text:** Do not read `>4` files, `>250`-line logs, or large `git diff`s into your context window just to summarize or audit them:
   - Quick lookup (`~2s`): `worker_inspect_files(paths=[...], rigor="fast")`
   - Cited evidence check: `worker_inspect_files(paths=[...], rigor="verified", output_format="json")` (or `log_mode=true` for logs)
   - Pre-commit / branch audit: `worker_review_diff(repo_path=".", rigor="judged")`
2. **Use Forced State-Machine Reasoning (`worker_reason`):** For complex bug triage (`mode="ooda"` | `"root_cause"`), adversarial reviews (`mode="critique"`), or test design (`mode="test_matrix"`), use `rigor="judged"` so `nimopc/qwen4` + deterministic `Core / Policy` quote verification + `spark/nemotron` Cross-Host Judge filter hallucinations before returning.
3. **Offload Visual & Drafting Work:** Use `worker_inspect_visual` (`Qwen4` vision) on screenshots/3D renders, `worker_draft_file` (with allowlisted `verify_cmd` like `["python","-m","unittest","{target}"]`) for `>80`-line modules/tests, and `worker_batch_map` for parallel dual-GPU file audits. Pass `async_job=true` + `worker_job_status` for long runs.
4. **Keep Final Authority:** Review returned `workflow_trace`, verified citations, and diff previews before committing.
