# Local GPU Worker Fleet v2.1 Rules (`local-gpu-worker`)

You have local `$0` GPU inference across your configured **vLLM** and/or **Ollama** endpoints via the `gpu-worker` MCP server (and an interactive **GPU Fleet** usage/savings dashboard via `open_gpu_dashboard`).

## First-Time Setup Check
- If `worker_fleet_status` returns `setup_required: true` (no local endpoints responded), ask the user for their Ollama and/or vLLM URL(s) and guide them to run `python plugin/scripts/install_plugin.py --setup`, configure `<state_dir>/fleet.json` (see `fleet.example.json`), or set `GPU_WORKER_VLLM_URL` / `GPU_WORKER_OLLAMA_URL`. Models and capabilities are auto-discovered once an endpoint responds.

## Frontier Token Preservation & Rigor Routing
1. **Pass Paths, Never Raw Bulk Text:** Do not read `>4` files, `>250`-line logs, or large `git diff`s into your context window just to summarize or audit them:
   - Quick lookup (`~2s`): `worker_inspect_files(paths=[...], rigor="fast")`
   - Cited evidence check: `worker_inspect_files(paths=[...], rigor="verified", output_format="json")` (or `log_mode=true` for logs)
   - Pre-commit / branch audit: `worker_review_diff(repo_path=".", rigor="judged")`
2. **Use Forced State-Machine Reasoning (`worker_reason`):** For complex bug triage (`mode="ooda"` | `"root_cause"`), adversarial reviews (`mode="critique"`), or test design (`mode="test_matrix"`), use `rigor="judged"` so worker claims + deterministic `Core / Policy` quote verification + `CROSS_HOST_JUDGE` filter hallucinations before returning.
3. **Offload Visual & Drafting Work:** Use `worker_inspect_visual` on screenshots/3D renders, `worker_draft_file` (with allowlisted `verify_cmd` like `["python","-m","unittest","{target}"]`) for `>80`-line modules/tests, and `worker_batch_map` for parallel dual-GPU file audits. Pass `async_job=true` + `worker_job_status` for long runs.
4. **Keep Final Authority:** Review returned `workflow_trace`, verified citations, and diff previews before committing.
