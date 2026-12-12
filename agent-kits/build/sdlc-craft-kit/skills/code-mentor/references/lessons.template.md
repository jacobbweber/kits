# Engineering Lessons: [Slice / Feature / Diff Name]

> **Learning Artifact Only:** Written as a senior-to-junior mentoring walkthrough of implemented code. Production source files and specs remain unchanged.

## 1. File-to-Role Map (What Changed & Where It Lives)
| File Path | Role (`Data Model` / `Core / Policy` / `Adapter` / `Coordinator` / `Test`) | Why It Lives Here |
| :--- | :--- | :--- |
| `[src/...]` | `[Role]` | `[Plain-English responsibility and boundary]` |

## 2. Key Implementation Decisions (Failure-First Reasoning)

### Decision 1: [Concrete Choice Made in Code] (`[path/to/file:line]`)
- **Naive Version:** [What the simplest first attempt would have written.]
- **What Breaks:** [Exact bug, coupling trap, secret leak, or untestable dependency that occurs.]
- **What We Wrote & Why Here:** [Exact symbol at `file:line` and why this placement prevents that failure.]
- **Reusable Rule of Thumb:** Next time you see [trigger], use [pattern] because otherwise [failure].

*(Repeat for `3–5` load-bearing decisions.)*

## 3. Language & Pattern Spotlight
- **[Construct / Pattern 1]:** [Plain-English explanation of what this syntax or pattern does in this codebase and when to reach for it.]

## 4. What We Left Simple on Purpose
- **[Direct Choice 1]:** [What extra interface or layer we skipped intentionally, and what real signal would trigger adding it later.]
- **[Direct Choice 2]:** [Second intentional simplicity choice.]

## 5. Reflection Checks (Optional Intuition Builders)
1. [Short question: e.g., "What would break in unit tests if we moved X out of Core / Policy into Adapter?"]
2. [Short question: e.g., "What happens if this call fails halfway and runs again 60 seconds later?"]
