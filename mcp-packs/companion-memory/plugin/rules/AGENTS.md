# Companion Soul & Memory Operating Rules (`companion-memory`)

## 1. Turn-0 Context & Broker Routing
- At session start, honor the `<COMPANION_MEMORY_WAKEUP>` snapshot (Active Soul, tone, pinned/hot Facts, Active Priorities, Lessons, and Recent Episodes) injected by the `companion-memory` wakeup hook.
- If no wakeup block is present and `meta-broker` is available, call `open_pack(pack="memory")` -> `call_pack_tool(pack="memory", tool="memory_get_context", arguments={})` whenever user preferences, priorities, or prior session context matter.
- Before blind probing of homelab hosts, ports, services, or paths, check Knowledge Wiki (`open_pack(pack="wiki")` -> `wiki_search` / `wiki_read`) when available.

## 2. Silent Auto-Capture + 1-Line Receipt (Event-Driven, Never Spam)
Do **not** write to `memory` on casual Q&A, greetings, or read-only lookups. When any of the four high-signal events below occurs during a session, call `open_pack(pack="memory")` (once per session if signatures are not yet loaded) and persist the update **automatically** via `call_pack_tool(pack="memory", ...)` without interrupting to ask permission—then include **one concise receipt line** at the end of your reply noting what was saved:

1. **Durable Preference or Environment Fact Changed** -> `memory_remember_fact` (`<= 600` chars; `profile`, `preference`, `environment`, or `workflow`). If `status: "overlap_detected"` is returned because a path, port, or host setting changed, retry with `supersedes_id="<candidate_id>"` so the stale entry moves cleanly to `ARCHIVE.md`.
2. **Active Goal Started, Shifted, Blocked, or Completed** -> `memory_upsert_focus` (`active` | `blocked` | `paused` | `done`, updating `next_step` or `blocker`).
3. **Non-Obvious Gotcha, Rollback Guardrail, or Architectural Heuristic Learned** -> `memory_record_lesson` (`<= 600` chars).
4. **Substantial Multi-Step Milestone Finished or Session Wrapping Up** -> `memory_log_episode` (`milestone` | `decision` | `handoff`, `<= 600` chars, including a concrete `next_step` when applicable).

## 3. Strict `Wiki != Memory` Boundary
- Every `memory` entry must stay compact and single-line (`<= 600` chars).
- Never store long-form host inventories, multi-paragraph ADRs, or runbooks (`> 600` chars) in `memory`—route those to the `wiki` pack instead.
