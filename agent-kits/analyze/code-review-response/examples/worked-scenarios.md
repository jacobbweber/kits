# Code Review Response — Worked Scenarios

## Scenario 1: Mixed PR Feedback (Real Bug + Version Trap + YAGNI Creep)

### Reviewer Input
1. `src/importer.py:64` — *"File handle stays open if `json.load` raises `JSONDecodeError`."*
2. `src/importer.py:18` — *"Delete the fallback `tomli` import; Python has `tomllib` built in."*
3. `src/importer.py:140` — *"`preview_legacy_csv()` should support custom delimiters, encoding auto-detection, and streaming chunk callbacks."*

### Verification & Triage Output

| # | Location | Verification Against Codebase | Disposition | Action / Reply |
| :---: | :--- | :--- | :---: | :--- |
| 1 | `src/importer.py:64` | Confirmed: `open(path)` is not inside a `with` context block. | `Accept & Fix` | Wrap in `with path.open(encoding="utf-8") as fh:` + add malformed JSON test. |
| 2 | `src/importer.py:18` | Checked `pyproject.toml`: `requires-python = ">=3.10"`, and `tomllib` arrived in Python `3.11`. | `Push Back` | Cite `requires-python >= 3.10` in `pyproject.toml`; ask whether to keep `tomli` fallback or drop 3.10 support. |
| 3 | `src/importer.py:140` | Grepped repo for `preview_legacy_csv`: `0` callers across `src/` and `tests/` since v1 migration. | `Push Back (YAGNI)` | Propose removing unused `preview_legacy_csv()` instead of expanding dead code. |

---

## Scenario 2: Coupled Batch With Ambiguous Items (`Halt Before Partial Edits`)

### Input
User pastes review notes: *"Address items 1–4: (1) rename `AccountId` to `TenantId` in DTOs, (2) tighten rate limit on `/sync`, (3) reject empty batch arrays with 400, (4) align DB column naming if needed."*

### Disciplined Response
Instead of editing items 1 and 3 immediately while guessing at 2 and 4:
- Confirm items 1 and 3 are verified and ready (`4` DTO files + `/sync` handler).
- **Pause before editing** to clarify the two coupled ambiguities:
  1. **Item 2 (`/sync` rate limit):** Current limit in `ratelimit.ts:22` is `60 req/min/IP`—what target rate and key (`tenantId` vs `IP`) do you want?
  2. **Item 4 (DB column alignment):** Renaming column `account_id` in `events` requires a migration touching external analytics views, whereas mapping `TenantId` in the DTO layer keeps the DB wire-compatible. Keep DB column `account_id` unchanged or write a migration?

---

## Scenario 3: Clean Factual Retraction After Reviewer Counter-Proof

### Follow-Up Context
Agent initially pushed back on adding a mutex around `cache.Refresh()` because callers looked single-threaded, and reviewer replies: *"Check `cmd/server/main.go:88`—the background health ticker also calls `cache.Refresh()` every 30s."*

### Disciplined Response
> Verified `cmd/server/main.go:88`—you're right. The 30s health ticker and HTTP handler can invoke `cache.Refresh()` concurrently, creating a map write race under `-race`. Added `sync.RWMutex` around refresh/read paths in `internal/cache/store.go` and verified with `go test -race ./...`.
