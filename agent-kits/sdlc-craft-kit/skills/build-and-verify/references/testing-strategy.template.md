# Verification & Testing Strategy: [Project / Feature Name]

## 1. Test Boundaries & Fake Adapter Seams
- **Pure `Core / Policy` Unit Scope:** [Modules exercised directly in memory with zero mocks.]
- **Faked `Adapter` Seams:** [Outer I/O boundaries swapped with deterministic local fakes.]
- **Checks Requiring Live Environment (Explicitly Separated):** [Auth, TLS, or external API behaviors offline tests cannot prove alone.]

## 2. Behavior Proof Matrix
| Slice / Rule | Condition Tested (Happy & Negative) | Expected Observable Outcome | Test File |
| :--- | :--- | :--- | :--- |
| `[slice-01]` | `[Valid input happy path]` | `[Expected result]` | `[tests/...]` |
| `[slice-01]` | `[Missing / invalid upstream state]` | `[Fail-closed rejection]` | `[tests/...]` |
| `[slice-01]` | `[Duplicate retry / mid-run fault]` | `[Idempotent converge + cleanup]` | `[tests/...]` |
| `[slice-01]` | `[Error / telemetry log output]` | `[Secrets replaced with [REDACTED]]` | `[tests/...]` |

## 3. Verification Proof Checklist
- [ ] Fresh post-edit test command and exact counts reported
- [ ] Zero skipped tests, silenced lints, or weakened assertions
- [ ] Every test fails if the underlying rule returns empty/null
- [ ] Live-only environment checks separated honestly from offline proof
