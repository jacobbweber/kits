# `local-gpu-worker` v2.1 — Deterministic Workflow, Verifier, Cross-Host Judge, Eval & Dashboard MCP Pack

Portable, 100%-Python-stdlib MCP capability pack and Antigravity plugin orchestrating your own local or LAN **vLLM / OpenAI-compatible** and/or **Ollama** inference endpoints (`$0` marginal token cost) with deterministic quote verification, Cross-Host Judging, and an embedded usage/cost-savings dashboard.

See [references/architecture-v2.md](references/architecture-v2.md) for the complete 4-block specification, state-transition diagram, and pre-mortem mitigations, and [references/eval-benchmark-report.md](references/eval-benchmark-report.md) for Golden Eval benchmarks.

---

## First-Time Setup (Humans & AI Assistants)

Every user has a different local LLM setup—one laptop running Ollama, one workstation running vLLM, or two machines on a LAN/VPN. `local-gpu-worker` does **not** hardcode your models or private IPs: you point it at **1 or 2 endpoints**, and it **auto-discovers models and capabilities** at runtime via `/v1/models` (vLLM/OpenAI-compatible) and `/api/tags` + `/api/show` (Ollama).

### Option 1: Interactive Setup Wizard *(Recommended)*

Run the installer with `--setup` to enter your vLLM and/or Ollama URL(s), probe them live to verify discovered models, and write your local `fleet.json`:

```bash
python mcp-packs/local-gpu-worker/plugin/scripts/install_plugin.py --setup
```

Or configure non-interactively with flags (for example, Ollama-only on localhost):

```bash
python mcp-packs/local-gpu-worker/plugin/scripts/install_plugin.py \
  --disable-vllm \
  --ollama-url http://127.0.0.1:11434 \
  --ollama-anchor-model qwen3:32b
```

*(Running plain `install_plugin.py` without `--setup` or URL flags preserves any existing `fleet.json` during upgrades.)*

### Option 2: Manual `fleet.json` Presets

Copy [`fleet.example.json`](fleet.example.json) to `<state_dir>/fleet.json` (or anywhere pointed to by `GPU_WORKER_FLEET_CONFIG`):

<details>
<summary>Preset A: Single Ollama Workstation / Laptop (vLLM disabled)</summary>

```json
{
  "vllm": { "enabled": false, "label": "vllm", "urls": [], "concurrency": 2, "anchor_model": "", "supports_swap": true },
  "ollama": {
    "enabled": true,
    "label": "local-ollama",
    "urls": ["http://127.0.0.1:11434"],
    "concurrency": 1,
    "anchor_model": ""
  }
}
```

</details>

<details>
<summary>Preset B: Single vLLM / OpenAI-Compatible Server (Ollama disabled)</summary>

```json
{
  "vllm": {
    "enabled": true,
    "label": "vllm-server",
    "urls": ["http://127.0.0.1:8099"],
    "concurrency": 2,
    "anchor_model": "",
    "supports_swap": true
  },
  "ollama": { "enabled": false, "label": "ollama", "urls": [], "concurrency": 1, "anchor_model": "" }
}
```

</details>

<details>
<summary>Preset C: Dual-Host Fleet (vLLM + Ollama with LAN/VPN fallback URLs)</summary>

```json
{
  "vllm": {
    "enabled": true,
    "label": "vllm-primary",
    "urls": ["http://vllm-host.local:8099", "http://127.0.0.1:8099"],
    "concurrency": 2,
    "anchor_model": "",
    "supports_swap": true
  },
  "ollama": {
    "enabled": true,
    "label": "ollama-secondary",
    "urls": ["http://ollama-host.local:11434", "http://127.0.0.1:11434"],
    "concurrency": 1,
    "anchor_model": "your-preferred-multimodal-or-reasoning-model"
  }
}
```

</details>

### Option 3: Environment Variable Overrides

| Variable | Purpose | Example |
| :--- | :--- | :--- |
| `GPU_WORKER_FLEET_CONFIG` | Explicit path to `fleet.json` | `/path/to/fleet.json` |
| `GPU_WORKER_VLLM_URL` | Comma-separated vLLM URL(s), or `off` to disable | `http://127.0.0.1:8099` |
| `GPU_WORKER_VLLM_LABEL` | Dashboard display label for vLLM host | `gpu-box-1` |
| `GPU_WORKER_VLLM_CONCURRENCY` | Max parallel slots (`1..8`) | `2` |
| `GPU_WORKER_OLLAMA_URL` | Comma-separated Ollama URL(s), or `off` to disable | `http://127.0.0.1:11434` |
| `GPU_WORKER_OLLAMA_LABEL` | Dashboard display label for Ollama host | `workstation-ollama` |
| `GPU_WORKER_OLLAMA_CONCURRENCY` | Max parallel slots (`1..8`) | `1` |
| `GPU_WORKER_OLLAMA_ANCHOR_MODEL` | Optional Ollama model ID preferred to avoid VRAM eviction | `qwen3:32b` |

### AI-Guided Setup Prompt

If you want your AI assistant to walk you through wiring this up:

> *"Help me set up `local-gpu-worker`: call `worker_fleet_status`, ask me for my local Ollama and/or vLLM endpoint URL(s), probe them, and guide me to write `fleet.json` or run `install_plugin.py --setup`."*

### How Model Discovery & `anchor_model` Work
- **Automatic Discovery:** `vllm` probes `/v1/models` (and optional gateway `/health`), reading `max_model_len` and model IDs. `ollama` probes `/api/tags`, `/api/ps`, and `/api/show`, detecting `vision`, `thinking`, context length, and currently resident weights.
- **When to Set `anchor_model`:** If your Ollama host runs `OLLAMA_MAX_LOADED_MODELS=1` with multiple downloaded models, setting `anchor_model` to one versatile model (for example, a multimodal + reasoning model) prevents alternating calls from constantly unloading and reloading weights. Leave `anchor_model` blank if you only keep one model or let Ollama keep whichever model is currently loaded.

---

## Key v2.1 Capabilities (MCP App UI, 5-Rule Compliant)

- **Antigravity GPU Fleet Dashboard (`open_gpu_dashboard` / `ui://gpu-worker/dashboard.html`):** Built-in `SEP-1865` MCP App mounting in the **Left Sidebar** (`global`) and **Side Pane** (`aux_pane`). Tracks tokens offloaded, local output tokens, vision token equivalents, quality guardrails caught, host share (`vllm` vs `ollama`), live fleet residency, recent runs, and editable reference frontier pricing presets persisted in `${PLUGIN_DATA}`.
- **Rigor Gears (`fast` | `verified` | `judged`):** Fast `~2s` lookups vs. deterministic `NFKC` quote-verified + 2-strike `EXPAND_PROBE` + Cross-Host Adversarial Judged state machines (`worker_inspect_files`, `worker_reason`, `worker_review_diff`).
- **Pre-Commit Git Diff Auditor (`worker_review_diff`):** Runs `git diff` locally, maps CRLF-safe post-change `+L<line>` hunks, verifies quotes, and filters false alarms via Cross-Host Judge.
- **Multimodal Vision & Verified Drafting:** `worker_inspect_visual` (auto-routes to a vision-capable model) and `worker_draft_file` (`.draft` protection + allowlisted `verify_cmd` self-repair loop).
- **Semaphore-Paced Dual-GPU Batch & Detached Async Jobs:** `worker_batch_map` and `async_job=true` + `worker_job_status` backed by atomic `.state/jobs/<id>.json` files.
- **Golden Evaluation Suite (`worker_run_evals` / `scripts/worker_evals.py`):** 8-case benchmark suite testing planted bugs, decoy comments, hallucination catches, CRLF diffs, log triage, unittest-verified code drafting, vision QA, and zero-eviction residency.

---

## Rebuilding the Dashboard UI (Optional — Prebuilt `ui/dist/dashboard.html` Included)

Target hosts do **not** need Node.js to install or run the server because `ui/dist/dashboard.html` is committed prebuilt. To rebuild after editing `ui/src/*`:

```bash
cd mcp-packs/local-gpu-worker/ui
npm install
npm run build
```

---

## Install & Verify on Any Host

```bash
# Install plugin + interactive endpoint setup
python mcp-packs/local-gpu-worker/plugin/scripts/install_plugin.py --setup

# Gate A: Unit & Adversarial Mock Suite
python -m unittest discover -s mcp-packs/local-gpu-worker/tests -v

# Gate B: 5-Rule MCP Pack Compliance Gate
python mcp-packs/mcp-pack-authoring/scripts/mcp_pack_manage.py verify \
  --pack-id gpu-worker \
  --stdio-cmd "python mcp-packs/local-gpu-worker/scripts/gpu_worker_mcp_server.py --mode full" \
  --readonly-cmd "python mcp-packs/local-gpu-worker/scripts/gpu_worker_mcp_server.py --mode read_only"

# Gate C: Live Dual-GPU Golden Evaluation Suite (requires configured live endpoints)
python mcp-packs/local-gpu-worker/scripts/worker_evals.py
```
