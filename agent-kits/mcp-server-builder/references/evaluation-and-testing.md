# MCP Verification, Smoke Inspection & Multi-Hop Evaluation

## 1. Safe Non-Hanging Protocol Smoke Test

Never execute a `stdio` MCP server directly (`python server.py`) in an interactive agent shell—it blocks forever waiting for JSON-RPC frames on `stdin`. Always run the zero-dependency inspector (`scripts/mcp_smoke_inspector.py`):

```bash
# 1. Verify handshake, stdout purity, tool naming, schemas, and safety annotations (stdio)
python scripts/mcp_smoke_inspector.py --stdio "python server.py"

# 2. Pass environment variables safely and invoke a read-only tool
python scripts/mcp_smoke_inspector.py \
  --stdio "node dist/index.js" \
  --env "SERVICE_API_URL=http://127.0.0.1:4000" \
  --call 'service_ping={}'

# 3. Inspect a remote or local Streamable HTTP MCP server
python scripts/mcp_smoke_inspector.py \
  --url "http://127.0.0.1:8000/mcp" \
  --header "Authorization=Bearer test-token"
```

### Pre-Ship Mechanical Checklist
- [ ] `initialize` → `notifications/initialized` → `tools/list` completes in `< 5s` with `0` non-JSON lines leaked to `stdout`.
- [ ] Every tool uses `{service}_{verb}_{resource}` naming (`snake_case`).
- [ ] Every tool has a specific description (`>= 20` chars) and input schema property descriptions.
- [ ] Every tool declares `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`).
- [ ] Invalid inputs and simulated `404`/`429` responses return clean actionable error messages with zero secret leaks.

---

## 2. Authoring a 10-Question Multi-Hop Evaluation Suite

Unit tests verify your code; **MCP evaluations** verify whether an LLM with zero insider hints can actually chain your tools together without getting lost or blowing out its context window.

### Six Rules for High-Signal Eval Questions
1. **Strictly Read-Only & Independent:** Every question must be answerable using non-destructive `readOnlyHint: true` tools, independent of prior questions.
2. **Multi-Hop Discovery (`2–6` Tool Calls):** Require searching, paging, cross-referencing IDs, and inspecting details—not a trivial 1-call keyword lookup.
3. **Paraphrased Prompts:** Use natural human phrasing rather than copying exact field names or literal strings from the target record.
4. **Stationary Ground Truth:** Anchor questions to closed/historical records or fixed time windows so the ground-truth answer never drifts over time.
5. **Single Verifiable Answer Format:** Specify exact output format in the question (*"Reply with `YYYY-MM-DD` only"*, *"Reply with the exact repository slug"*) so grading is deterministic.
6. **Stress Pagination & Truncation:** Include at least 2 questions where the target item sits beyond page 1 or inside a large collection.

### Portable Evaluation Specification (`eval-suite.json`)

```json
{
  "server": "github_mcp",
  "cases": [
    {
      "id": "eval-01",
      "question": "In the 'core-api' repository, which pull request merged during Q1 2026 fixed the retry jitter overflow bug? Reply with the PR number only (e.g. #123).",
      "expected_answer": "#418",
      "skills_tested": ["issue/PR search filtering", "pagination", "commit/PR detail inspection"]
    }
  ]
}
```

### Running Evaluations With Subagents (Vendor-Neutral)
1. Spawn a clean subagent given **only** the MCP server tools and the `question` text (never share server source code or `expected_answer`).
2. Record:
   - Whether the final answer matches `expected_answer`
   - Total tool calls and any wasted/failed calls caused by ambiguous descriptions or truncated payloads
3. Tighten tool descriptions, parameter constraints, or default `concise` formatting whenever an agent misuses a tool twice.
