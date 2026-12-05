#!/usr/bin/env python3
"""Deterministic CLI wrapper for `companion-memory` v2 (`execute_memory_action`)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from memory_engine import execute_memory_action  # noqa: E402
from memory_schema import (  # noqa: E402
    VALID_ENTRY_TYPES,
    VALID_EPISODE_OUTCOMES,
    VALID_FACT_CATEGORIES,
    VALID_FOCUS_STATUSES,
    VALID_LESSON_KINDS,
    VALID_LIFECYCLE_ACTIONS,
    VALID_TONES,
    VALID_VOLATILITIES,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="memory_manage.py", description="Manage Companion Soul, Bi-Temporal Memory, Priorities, Episodes, and Check-Ins.")
    parser.add_argument("--memory-dir", default=None)
    parser.add_argument("--state-dir", default=None)
    parser.add_argument("--read-only", action="store_true")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_gs = sub.add_parser("get-soul", aliases=["get_soul"])
    p_gs.add_argument("--soul-id", default="")

    sub.add_parser("list-souls", aliases=["list_souls"])

    p_us = sub.add_parser("upsert-soul", aliases=["upsert_soul"])
    p_us.add_argument("--soul-id", required=True)
    p_us.add_argument("--display-name", default="")
    p_us.add_argument("--tone", default="balanced", choices=VALID_TONES)
    p_us.add_argument("--ethos", required=True)
    p_us.add_argument("--trait", dest="traits", action="append", default=None)
    p_us.add_argument("--rule", dest="rules", action="append", default=None)
    p_us.add_argument("--no-activate", action="store_true")

    p_st = sub.add_parser("set-tone", aliases=["set_tone", "switch-soul", "switch_soul"])
    p_st.add_argument("--soul-id", default="")
    p_st.add_argument("--tone", default="")

    p_ds = sub.add_parser("delete-soul", aliases=["delete_soul"])
    p_ds.add_argument("--soul-id", required=True)

    p_ctx = sub.add_parser("get-context", aliases=["get_context"])
    p_ctx.add_argument("--include-done", action="store_true")
    p_ctx.add_argument("--include-cold", action="store_true")
    p_ctx.add_argument("--lesson-limit", type=int, default=8)
    p_ctx.add_argument("--episode-limit", type=int, default=5)
    p_ctx.add_argument("--as-of", default="")

    p_rem = sub.add_parser("remember", aliases=["remember-fact", "remember_fact"])
    p_rem.add_argument("--category", default="preference", choices=VALID_FACT_CATEGORIES)
    p_rem.add_argument("--key", required=True)
    p_rem.add_argument("--value", required=True)
    p_rem.add_argument("--volatility", default="durable", choices=VALID_VOLATILITIES)
    p_rem.add_argument("--pin", dest="pinned", action="store_true", default=None)
    p_rem.add_argument("--unpin", dest="pinned", action="store_false")
    p_rem.add_argument("--tag", dest="tags", action="append", default=None)
    p_rem.add_argument("--supersedes-id", default="")
    p_rem.add_argument("--allow-overlap", action="store_true")

    p_foc = sub.add_parser("upsert-focus", aliases=["upsert_focus"])
    p_foc.add_argument("--title", required=True)
    p_foc.add_argument("--status", default="active", choices=VALID_FOCUS_STATUSES)
    p_foc.add_argument("--next-step", default="")
    p_foc.add_argument("--blocker", default="")
    p_foc.add_argument("--focus-id", default="")
    p_foc.add_argument("--volatility", default="project", choices=VALID_VOLATILITIES)
    p_foc.add_argument("--pin", dest="pinned", action="store_true", default=None)
    p_foc.add_argument("--unpin", dest="pinned", action="store_false")
    p_foc.add_argument("--tag", dest="tags", action="append", default=None)

    p_les = sub.add_parser("record-lesson", aliases=["record_lesson"])
    p_les.add_argument("--kind", default="lesson", choices=VALID_LESSON_KINDS)
    p_les.add_argument("--summary", required=True)
    p_les.add_argument("--context", default="")
    p_les.add_argument("--volatility", default="durable", choices=VALID_VOLATILITIES)
    p_les.add_argument("--pin", dest="pinned", action="store_true", default=False)
    p_les.add_argument("--tag", dest="tags", action="append", default=None)
    p_les.add_argument("--supersedes-id", default="")
    p_les.add_argument("--allow-overlap", action="store_true")

    p_epi = sub.add_parser("log-episode", aliases=["log_episode"])
    p_epi.add_argument("--summary", required=True)
    p_epi.add_argument("--outcome", default="handoff", choices=VALID_EPISODE_OUTCOMES)
    p_epi.add_argument("--next-step", default="")
    p_epi.add_argument("--volatility", default="project", choices=VALID_VOLATILITIES)
    p_epi.add_argument("--pin", dest="pinned", action="store_true", default=False)
    p_epi.add_argument("--tag", dest="tags", action="append", default=None)
    p_epi.add_argument("--supersedes-id", default="")

    p_cur = sub.add_parser("curate", aliases=["curate-lifecycle", "curate_lifecycle"])
    p_cur.add_argument("--action", dest="lifecycle_action", required=True, choices=VALID_LIFECYCLE_ACTIONS)
    p_cur.add_argument("--entry-type", default="", choices=("", *VALID_ENTRY_TYPES))
    p_cur.add_argument("--entry-id", default="")
    p_cur.add_argument("--volatility", default="", choices=("", *VALID_VOLATILITIES))

    p_srch = sub.add_parser("search", aliases=["search-memory", "search_memory"])
    p_srch.add_argument("--query", required=True)
    p_srch.add_argument("--limit", type=int, default=10)
    p_srch.add_argument("--entry-type", dest="entry_types", action="append", default=None)
    p_srch.add_argument("--tag", dest="tags", action="append", default=None)
    p_srch.add_argument("--no-cold", action="store_true")
    p_srch.add_argument("--include-superseded", action="store_true")
    p_srch.add_argument("--as-of", default="")
    p_srch.add_argument("--reinforce", action="store_true")

    p_chk = sub.add_parser("checkin", aliases=["checkin-snapshot", "checkin_snapshot"])
    p_chk.add_argument("--note", default="")
    p_chk.add_argument("--episode-limit", type=int, default=3)

    p_fgt = sub.add_parser("forget-entry", aliases=["forget_entry"])
    p_fgt.add_argument("--entry-type", required=True, choices=VALID_ENTRY_TYPES)
    p_fgt.add_argument("--entry-id", required=True)

    sub.add_parser("reindex")

    ns = parser.parse_args(argv)
    cmd = str(ns.subcommand).replace("-", "_")
    kwargs = {k: v for k, v in vars(ns).items() if k not in ("subcommand", "memory_dir", "state_dir", "read_only")}
    if cmd == "upsert_soul":
        kwargs["set_active"] = not kwargs.pop("no_activate", False)
    elif cmd == "get_context":
        kwargs["include_done_focus"] = kwargs.pop("include_done", False)
    elif cmd in ("search", "search_memory"):
        kwargs["include_cold"] = not kwargs.pop("no_cold", False)

    res = execute_memory_action(cmd, memory_dir=ns.memory_dir, state_dir=ns.state_dir, read_only=ns.read_only, **kwargs)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
