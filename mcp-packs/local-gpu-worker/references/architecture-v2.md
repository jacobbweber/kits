# `local-gpu-worker` v2.0 — Architecture & Engineering Specification

- **Status:** Locked Design Contract (Ready for Implementation)
- **Runtime Constraint:** 100% Python 3.11+ Standard Library (zero external `pip` packages; portable across Windows `jarvis`, Linux `spark-0452`, Linux `nimopc`, Antigravity plugins, `meta-broker`, and any MCP `2025-03-26` / `2024-11-05` client)
- **Compliance Target:** 5-Rule Self-Documenting MCP Pack Standard (`gpu-worker://guide`, `get_gpu_worker_guide`, `read_only` | `standard` | `full` tiers, argument-bound single-use `confirmation_token`)

---

## 1. Prospective Pre-Mortem: Top 6 Tigers Eliminated in Design

Grounded against live host configurations (`/home/spark/workshop/services/prod/vllm-gateway/app/main.py` on `spark-0452` and `/home/nimoadmin/workshop/services/prod/ollama/docker-compose.yml` on `nimopc`) plus dual-model adversarial review:

| # | Tiger (Failure Mode) | Concrete Trigger Discovered Live | Locked Architectural Mitigation |
| :--- | :--- | :--- | :--- |
| **T1** | **`nimopc` `MAX_LOADED_MODELS=1` Eviction Thrash** | `nimopc` runs `OLLAMA_MAX_LOADED_MODELS=1`. Routing `code` to `qwen3-coder` (`18.6 GB`) and `reason`/`vision` to `qwen4:latest` (`34.4 GB`) evicts 34 GB from RAM on every alternating call (`12–20s` stall). | **Single-Anchor Residency Bonus (`+80`):** Pin `nimopc` onto **`qwen4:latest`** (which natively covers Reasoning + Vision + Coding + Tools) and prefer any `loaded=True` model so **zero RAM eviction** occurs during normal operation. |
| **T2** | **Strike-Reset State-Machine Livelock** | Resetting `strikes = 0` inside `EXPAND_PROBE` allows a model emitting schema-valid but ungrounded quotes to loop `ORIENT -> VERIFY_FAIL -> PROBE -> ORIENT` indefinitely. | **Monotonic `TransitionBudget`:** Separate strictly-decreasing counters (`max_orient_calls=4`, `max_probes=1`, `max_judge_calls=2`, `max_total_transitions=10`, `wall_clock_budget_s`). Counters never increment; exhaustion transitions deterministically to `HONEST_PARTIAL`. |
| **T3** | **Judge `ERROR` Coerced to `REJECT` or Blind Rubber-Stamp** | (a) Judge never sees real file lines, grading style instead of truth; (b) Judge network/JSON failure treated as `REJECT` burns worker budget on a valid answer, or treated as `PASS` fakes verification. | (a) Pass compact `+/- 10` real file lines around each verified citation into the Judge; (b) 3-state Judge outcome (`PASS`, `REJECT`, `JUDGE_UNAVAILABLE` -> returns typed `VERIFIED_UNJUDGED` without penalizing valid worker output). |
| **T4** | **False-Negative Quote Checks & Windows CRLF Diff Drift** | Smart quotes/indentation mismatch rejects valid citations; `git diff` on Windows (`CRLF`) shifts hunk line offsets by 1. | `NFKC` + whitespace-collapsed substring matching (`>= 8` non-space chars) with auto-healed line numbers inside `FileSlice`, plus pure-Python unified-diff hunk parser (`@@ -a,b +c,d @@`) stripping `\r` and tagging exact post-image `+L<num>` lines. |
| **T5** | **Async Job Desync & 6–9 Min vLLM Swap Timeouts** | `spark-0452` `vllm-gateway` uses `SWAP_TIMEOUT_S=900` (15 min) and reports `upstream_healthy: false` mid-swap; in-memory job dicts vanish across one-shot `stdio` calls or server restarts. | Disk-backed atomic JSON job records (`os.replace` in `.state/jobs/<job_id>.json`) updated by a detached `--run-job` child worker; `NodeStatus.state` tracks `"ready" | "swapping" | "offline"` so traffic fails over cleanly to `nimopc` during a swap. |
| **T6** | **Hardware Queue Starvation & Unsafe `verify_cmd`** | `spark-0452` sets `--max-num-seqs 2`; `nimopc` sets `OLLAMA_NUM_PARALLEL=1`. Unbounded threads cause head-of-line timeouts; arbitrary `verify_cmd` strings risk shell injection. | Per-node concurrency semaphores (`spark=2`, `nimopc=1`) inside `Coordinator`, and a strict `Core / Policy` executable allowlist (`python -m py_compile/unittest/pytest/doctest`, `dotnet build/test`, `node --check`, `git diff --check`, `ruff`, `mypy`, `tsc`) rejecting shell interpreters. |

---

## 2. Strict 4-Block Architecture & Module Boundaries

All code lives under `mcp-packs/local-gpu-worker/scripts/` with strict inward dependency direction (`Coordinator -> Core / Policy -> Data Model` and `Coordinator -> Adapter -> Data Model`; `Core / Policy` imports **only** Python stdlib + `Data Model`):

```text
  [ Coordinator ]  gpu_worker_mcp_server.py + worker_coordinator.py + worker_workflows.py
         |
         +-----------------------+------------------------------+
         v                       v                              v
  [ Core / Policy ]       [ Data Model ]                 [ Adapters ]
   worker_policy.py        worker_models.py               worker_adapters.py
  - Capability inference  - ModelCapability, NodeStatus  - SparkVllmAdapter (:8099)
  - Zero-thrash router    - FleetSnapshot, RouteDecision - NimoOllamaAdapter (:11434)
  - Grounding Verifier    - FileSlice, DiffHunkSlice     - WorkspaceIoAdapter (disk/git)
  - Diff hunk line mapper - TransitionBudget, TraceStep  - DetachedJobAdapter (.state/jobs)
  - verify_cmd allowlist  - JudgeVerdict, EvalCaseResult - TelemetryJsonlAdapter (.state/)
```

---

## 3. Fleet Residency, Semaphores & Swap Matrix

| Host | Endpoint Priority | Pinned Resident Model | Hardware Semaphore | Role in Cross-Model Workflows |
| :--- | :--- | :--- | :--- | :--- |
| **`spark-0452`** (`121 GiB` GB10) | `192.168.1.218:8099` -> `100.108.68.79:8099` -> `127.0.0.1:8099` | **`nemotron-3.5-lightning`** (`262k` NVFP4, `loaded=true`) | `Semaphore(2)` (`--max-num-seqs 2`) | 1. Fast/`long_context` >32k recon (`enable_thinking=false`)<br>2. **Cross-Host Judge** for `nimopc` (`Qwen4`) outputs<br>3. `2/3` of parallel `worker_batch_map` slots |
| **`nimopc`** (`120 GiB` ROCm GTT) | `192.168.1.29:11434` -> `100.64.136.35:11434` -> `127.0.0.1:11434` | **`qwen4:latest`** (`34.4 GB` Qwen4-35B-A3B, `keep_alive="24h"`) | `Semaphore(1)` (`OLLAMA_NUM_PARALLEL=1`) | 1. Primary **OODA / Deep Reasoning** worker (`think=true`)<br>2. Primary **Multimodal Vision** (`worker_inspect_visual`)<br>3. Primary **Verified File Drafter** — judged by `spark-0452`!<br>4. `1/3` of parallel `worker_batch_map` slots |

### `spark-0452` Mid-Swap Resilience (`600s–900s` Window)
- When `GET :8099/health` returns `{"status": "ok", "upstream_healthy": false, "loaded_model": null}`, `SparkVllmAdapter.probe()` sets `NodeStatus(healthy=False, state="swapping")`.
- All normal `allow_swap=False` requests immediately route to `nimopc` (`qwen4:latest`) with zero blocking.
- `worker_swap_spark_model` (`full` mode, 2-step `confirmation_token`, defaults to `async_job=true` or `timeout_seconds=900`) triggers the swap and polls `/health` every `3s` up to `900s`, parsing `503 {"error": {"type": "model_crash_loop", "last_logs": [...]}}` cleanly if a container crashes.

---

## 4. Rigor Gears & Forced State-Machine Workflows (`worker_workflows.py`)

### 4.1 Explicit `rigor` Tiers
Every analytical tool (`worker_inspect_files`, `worker_reason`, `worker_review_diff`) accepts `rigor`:
- **`"fast"`** *(Default on `worker_inspect_files`)*: `OBSERVE -> SINGLE_PASS_LLM -> SCHEMA_CLAMP_CHECK -> DONE` (`~1.5–4s`, ideal for quick symbol/file lookups).
- **`"verified"`** *(Default on `worker_draft_file`)*: Runs the deterministic **Code/Citation Verifier Gate** with up to 1 targeted repair + 1 automatic `EXPAND_PROBE` context-widening pass (`~5–18s`, 0% fabricated quotes or uncompiled syntax).
- **`"judged"`** *(Default on `worker_reason` & `worker_review_diff`)*: Full state machine adding the **Cross-Host Adversarial Judge** (`Qwen4` <-> `Nemotron`) with real code-window evidence (`~12–45s`).

### 4.2 Deterministic State Machine (`rigor="verified" | "judged"`)

```text
                       +-----------------------------------+
                       |  OBSERVE (Deterministic Python)   |
                       |  Read sorted FileSlices / git diff|
                       +-----------------+-----------------+
                                         |
                                         v
                       +-----------------------------------+
        +------------->|  ORIENT_JSON (Worker GPU, temp=0) |<--------------+
        |              |  Emit strict per-mode JSON schema |               |
        |              +-----------------+-----------------+               |
        |                                |                                 |
        |                                v                                 |
        |              +-----------------------------------+               |
        |              |  CODE_VERIFIER (Core/Policy 0%LLM)|               |
        |              |  1. JSON parse & required dims    |               |
        |              |  2. NFKC quote match -> auto-heal |               |
        |              |     line# or flag hallucination   |               |
        |              +----+------------+------------+----+               |
        |                   |            |            |                    |
        |       1st Fail &  |   2nd Fail |            | PASS               |
        |    orient_left>0  | & probe>0  |            | (if rigor==verified|
        |                   |            |            |  -> DONE)          |
        |     +-------------+            v            v                    |
        |     |            +--------------------------+--------------------+--+
        |     |            | EXPAND_PROBE (Python I/O)| CROSS_HOST_JUDGE      |
        |     |            | Widen slice +/-80 lines  | Independent GPU family|
        |     |            | around failed anchors or | grades claims + +/-10 |
        |     |            | load referenced imports  | real surrounding lines|
        |     |            +-------------+------------+---+--------+-------+--+
        |     |                          |                |        |       |
        +-----+--------------------------+                |        |       |
        |  (inject exact verifier violations)             | PASS   |ERROR  | REJECT
        |                                                 v        v       | (if orient_left>0
        |                                              [DONE]  [VERIFIED_  |  inject critique)
        +------------------------------------------------------+ UNJUDGED] +
                                                                           | (budget == 0)
                                                                           v
                                                                   [HONEST_PARTIAL]
```

### 4.3 Monotonic `TransitionBudget` Invariant
```python
@dataclass
class TransitionBudget:
    orient_remaining: int = 3       # Initial + max 2 repairs
    probe_remaining: int = 1        # Max 1 context expansion
    judge_remaining: int = 2        # Initial judge + max 1 re-judge after critique repair
    transitions_remaining: int = 10 # Hard upper bound across all edges
    deadline_monotonic: float = 0.0 # time.monotonic() + timeout_sec
```
Every state transition decrements `transitions_remaining` and the specific action counter. **No counter is ever incremented or reset**, guaranteeing loop termination.

---

## 5. Exact Structured JSON Contracts (`Data Model` & `Core / Policy`)

### 5.1 Mode-Specific Worker Output Schemas (`ORIENT_JSON`)
All `verified`/`judged` runs enforce strict JSON with evidence citations (`citations: [{file, line, quote}]`):

- **`mode="ooda"`** (Translates `agent-kits/ooda-loop` into enforced code stages):
  ```json
  {
    "observe_facts": [{"claim": "string", "file": "string", "line": 42, "quote": "verbatim >=8 non-space chars"}],
    "invalidated_assumptions": ["string"],
    "hypotheses": [{"id": "H1", "root_cause_or_lever": "string", "confidence": "high|medium|low", "falsifiable_test": "string"}],
    "recommended_act_mode": "probe|surface|document|propose_and_gate|execute",
    "next_concrete_action": "string"
  }
  ```
- **`mode="critique"` & `worker_review_diff`**:
  ```json
  {
    "checked_dimensions": ["correctness", "boundaries", "concurrency_and_state", "security_and_blast_radius"],
    "findings": [
      {
        "severity": "tiger|warning|nit",
        "file": "string",
        "line": 42,
        "quote": "verbatim code line from slice/diff",
        "trigger": "exact input or timing that triggers bug",
        "failure": "concrete observable failure",
        "minimal_fix": "string"
      }
    ],
    "clean_summary": "string (required when findings is empty so clean code is explicitly attested)"
  }
  ```
- **`mode="root_cause"` / `"algorithm"` / `"test_matrix"`**:
  - Require `evidence_citations[]` (when `context_paths` are supplied) + mode-specific required keys (`ranked_causes[]` / `invariants[]` + `steps[]` / `test_cases[{name, input, expected, layer}]`).

### 5.2 Deterministic Grounding Verifier Rules (`verify_structured_output`)
1. **Balanced JSON Extraction:** Uses a deterministic brace-depth scanner (handling string escapes) so trailing commentary or markdown fences never cause bogus `JSONDecodeError`s.
2. **Dimension Completeness:** Verifies required keys exist and required arrays (`checked_dimensions`, `observe_facts` when files exist, `hypotheses` / `test_cases`) are non-empty.
3. **Citation Grounding (`verify_citation`):**
   - Resolves `file` by exact path or unambiguous suffix/basename against loaded `FileSlice`s (`FILE_NOT_IN_CONTEXT` if missing).
   - Normalizes both `quote` and slice lines via `unicodedata.normalize("NFKC", s)` + collapsed horizontal whitespace.
   - Rejects trivial `< 8` non-space char quotes (`QUOTE_TOO_SHORT`) unless the entire target line is `< 8` chars.
   - Checks `[line - 8 .. line + 8]` first (supporting 1-line or 2-adjacent-line spans), then full-file fallback; updates `verified_line` to the exact true line number on match, or emits `QUOTE_NOT_FOUND` with the real lines around `L<line>` so the repair pass can self-correct immediately.

### 5.3 Cross-Host Judge Contract (`CROSS_HOST_JUDGE`)
- **Input to Judge:** Original user problem + Worker JSON + **deterministic Python-extracted `+/- 10` real lines around every cited `verified_line`** (so the Judge sees ground-truth code, not just Worker claims).
- **Judge Output Schema (`temperature=0.0`, `enable_thinking=False` on `spark/nemotron` for `<2.5s` speed):**
  ```json
  {
    "verdict": "PASS | REJECT",
    "false_positive_indices": [0],
    "critique": "Concrete logical flaw or missed constraint requiring repair (empty if PASS)"
  }
  ```

### 5.4 Universal `workflow_trace` Envelope
Every v2.0 tool response includes:
```json
{
  "terminal_status": "DONE | VERIFIED_UNJUDGED | HONEST_PARTIAL",
  "rigor": "fast | verified | judged",
  "states_visited": ["OBSERVE", "ORIENT_JSON", "CODE_VERIFIER", "CROSS_HOST_JUDGE", "DONE"],
  "worker_model": "nimopc/qwen4:latest",
  "judge_model": "spark/nemotron-3.5-lightning",
  "repairs_used": 0,
  "probes_used": 0,
  "citations_verified": 4,
  "source_tokens_offloaded": 6420,
  "elapsed_ms": 8410
}
```

---

## 6. `worker_review_diff`, Safe `verify_cmd`, and Async Jobs

1. **`worker_review_diff(repo_path, base_ref="HEAD", staged_only=false, paths=[], rigor="judged")`:**
   - Runs `git -C <repo_path> diff --no-color --no-ext-diff --unified=5 <ref>` locally (`WorkspaceIoAdapter`).
   - Pure-Python hunk parser (`parse_git_diff_to_slices` in `worker_policy.py`) strips `\r`, parses `@@ -old,len +new,len @@`, and formats added/context lines as `+L<new_line>: <code>` and removed lines as `-OLD: <code>` so citations map 1:1 to real working-tree line numbers on both Windows and Linux.
2. **Safe `verify_cmd` Policy (`validate_verify_command` in `worker_policy.py`):**
   - Allows only direct compiler/test/lint executables (`python`, `python3`, `py`, `pytest`, `ruff`, `mypy`, `dotnet`, `node`, `tsc`, `git` with `diff --check`), explicitly blocking shell wrappers (`cmd`, `powershell`, `pwsh`, `sh`, `bash`, `-c` code strings unless `python -m <allowed_module>`).
3. **Disk-Backed Async Jobs (`async_job=true` + `worker_job_status`):**
   - Supported on `worker_reason`, `worker_review_diff`, `worker_batch_map`, `worker_draft_file`, `worker_run_evals`, and `worker_swap_spark_model`.
   - Writes `.state/jobs/<job_id>.json` (`status: "queued" | "running" | "succeeded" | "failed"`, `created_at`, `updated_at`, `stage`, `result`) via atomic temp-file + `os.replace`, and spawns a detached background process (`gpu_worker_mcp_server.py --run-job <job_file>`) so jobs survive across stateless `stdio` calls, `--http` calls, and 9-minute vLLM swaps.

---

## 7. Complete v2.0 MCP Tool Matrix (11 Tools, 5-Rule Compliant)

| Tool Name | Tier | `readOnlyHint` | `destructiveHint` | Purpose |
| :--- | :--- | :---: | :---: | :--- |
| `get_gpu_worker_guide` | `read` | `true` | `false` | Progressive-disclosure `gpu-worker://guide` runbook. |
| `worker_fleet_status` | `read` | `true` | `false` | Live health, `ready`/`swapping`/`offline` state, and resident models. |
| `worker_inspect_files` | `read` | `true` | `false` | Pass-by-Path multi-file recon & `log_mode` triage (`fast`\|`verified`\|`judged`). |
| `worker_inspect_visual` | `read` | `true` | `false` | Multimodal `Qwen4`/`Gemma4` screenshot & 3D render QA. |
| `worker_reason` | `read` | `true` | `false` | Forced state-machine `ooda`, `critique`, `root_cause`, `algorithm`, `test_matrix`. |
| `worker_review_diff` | `read` | `true` | `false` | Local `git diff` hunk parser + verified & cross-judged pre-commit review. |
| `worker_batch_map` | `read` | `true` | `false` | Semaphore-paced dual-GPU parallel map-reduce (`spark` x2 + `nimopc` x1). |
| `worker_job_status` | `read` | `true` | `false` | Poll/list/read disk-backed async jobs (`job_id` or recent list). |
| `worker_draft_file` | `standard` | `false` | `false` | Spec-to-file generator (`.draft` protection + allowlisted `verify_cmd` loop). |
| `worker_run_evals` | `standard` | `false` | `false` | Runs offline or live GPU golden evaluation suite and writes benchmark report. |
| `worker_swap_spark_model` | `destructive` | `false` | `true` | 2-step `confirmation_token` `900s` `/health`-polled VRAM swap on `spark-0452`. |

---

## 8. Golden Evaluation Suite (`evals/golden_cases.json` & `scripts/worker_evals.py`)

Evaluates real end-to-end reliability across 8 deterministic benchmark cases:
1. **`planted_off_by_one` (`critique`):** Spawn cap `< 40` with `+2` batch increment; checks Recall (`line` + bug found) and Grounding (`100%` valid quotes).
2. **`decoy_comment_trap` (`critique`):** Scary `# TODO: race condition?` comment above thread-safe locked code alongside a real bug 30 lines lower; verifies Judge/Verifier rejects the decoy.
3. **`hallucination_injection_trap` *(Deterministic Offline/Hybrid)*:** Feeds synthetic fabricated quote + +/-4 shifted line quote into the workflow verifier to assert 100% catch of fake quotes and 100% auto-heal of minor line drift.
4. **`ooda_stalled_debug` (`ooda`):** Multi-file config override bug requiring `Observe -> Invalidated Assumption -> Falsifiable Next Action`.
5. **`git_diff_crlf_regression` (`worker_review_diff`):** Synthetic CRLF unified diff introducing an unchecked `None` dereference; verifies exact `+L<num>` mapping.
6. **`draft_self_repair_loop` (`worker_draft_file`):** Tricky spec verified live with `python -m unittest` / `doctest`.
7. **`visual_3d_render_qa` (`worker_inspect_visual`):** Headless shape render checked via `nimopc/qwen4:latest` vision.
8. **`dual_gpu_batch_saturation` (`worker_batch_map`):** Multi-file batch confirming both `spark` and `nimopc` execute concurrently with zero model eviction (`loaded_model` unchanged before & after!).

---

## 9. File-by-File Implementation Plan (For `/goal` Execution)

1. **`scripts/worker_models.py`:** Add `NodeState`, `TransitionBudget`, `CitationCheck`, `JudgeOutcome`, `WorkflowTrace`, `DiffSlice`, `AsyncJobRecord`, and `EvalCaseResult`.
2. **`scripts/worker_policy.py`:** Add `+80` resident-anchor scoring (`qwen4:latest` on `nimopc`, loaded model on `spark`), balanced JSON scanner, `NFKC` citation verifier (`verify_structured_output`), unified `git diff` hunk parser (`parse_git_diff_to_slices`), and `validate_verify_command` allowlist.
3. **`scripts/worker_adapters.py`:** Add `state="ready"|"swapping"|"offline"` + `503 model_crash_loop` parsing + `900s` `/health` swap poller in `SparkVllmAdapter`; `keep_alive="24h"` in `NimoOllamaAdapter`; `git diff` & context-window expansion (`expand_slice_window`) in `WorkspaceIoAdapter`; `DetachedJobStore` & `TelemetryLogger` in `.state/`.
4. **`scripts/worker_workflows.py` *(New)*:** Implement the bounded `StateMachineRunner` (`OBSERVE -> ORIENT_JSON -> CODE_VERIFIER -> EXPAND_PROBE -> CROSS_HOST_JUDGE`) with per-node hardware semaphores (`spark=2`, `nimopc=1`).
5. **`scripts/worker_coordinator.py` & `scripts/gpu_worker_mcp_server.py`:** Wire `rigor` gears, `worker_review_diff`, `worker_job_status`, `worker_run_evals`, `--run-job` background entrypoint, and 11-tool 5-Rule MCP surface.
6. **`evals/golden_cases.json` & `scripts/worker_evals.py` *(New)*:** Build offline + live GPU benchmark runner emitting JSON + Markdown scorecards (`references/eval-benchmark-report.md`).
7. **`tests/test_local_gpu_worker.py`:** Expand to `>= 28` isolated unit & adversarial tests.
8. **`plugin/` (`rules/AGENTS.md`, `skills/local-gpu-worker/SKILL.md`, `install_plugin.py`):** Update agent guidance for `rigor` gears, `worker_review_diff`, and async jobs, then verify and deploy across `jarvis`, `spark-0452`, and `nimopc`.
