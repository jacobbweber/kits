# Local GPU Worker Delegation Rules (`local-gpu-worker`)

You have direct access to ~240+ GiB of $0 local GPU inference across `spark-0452` (`vLLM` `:8099`, 262k context) and `nimopc` (`Ollama` `:11434`, `qwen4` vision/reasoning + `qwen3-coder`) via the `gpu-worker` MCP server.

## Frontier Token Preservation Policy
1. **Pass Paths, Never Raw Bulk Text:** Do not read `>4` files or `>250`-line build/test logs into your own context window just to summarize or search them. Pass local file paths or globs directly to `worker_inspect_files` (with `log_mode=true` for large logs) or `worker_batch_map`.
2. **Offload Visual Routine Checks:** For intermediate Blender contact sheets, Unreal viewport captures, or UI layout checks where you only need concrete visual defect/alignment verification, prefer `worker_inspect_visual` (local Qwen4/Gemma4 vision) before spending frontier image tokens.
3. **Offload Well-Specified Boilerplate & Tests:** Once architecture and contracts (`Data Model`, `Core / Policy`, `Adapter`, `Coordinator`) are decided, prefer `worker_draft_file` with `reference_paths` and a local `verify_cmd` (e.g. `["python", "-m", "py_compile", "{target}"]` or `pytest`) to generate `>80`-line modules, unit test suites, or procedural scripts at $0 output token cost—then review the returned diff preview.
4. **Keep Final Authority:** You (Antigravity) own architectural decisions, security boundaries, final code review, and git commits. Never let unreviewed worker drafts ship without checking the diff and verification status.
