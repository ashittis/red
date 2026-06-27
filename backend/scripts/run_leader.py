#!/usr/bin/env python3
"""Layer 3 CLI — generate per-leader communication bundles from Layer 2's
validated narrative briefs.

Run from the repo root, unbuffered:

  python -u backend/scripts/run_leader.py                       # batch: route all validated briefs
  python -u backend/scripts/run_leader.py --since 2026-06-20 --limit 3
  python -u backend/scripts/run_leader.py --leader udhayanidhi_stalin   # only this leader (still routed)
  python -u backend/scripts/run_leader.py --brief evt_… --leader mk_stalin   # on-demand single pairing
  python -u backend/scripts/run_leader.py --list-leaders        # show seeded profiles
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer3_leader import pipeline, profiles  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("run_leader")


def _print_summary(summary: dict) -> None:
    print("\n=== leader-engine summary ===")
    for k in ("briefs_loaded", "routed", "unrouted", "pairings",
              "skipped_seen", "generated", "flagged", "failed"):
        print(f"  {k:<14} {summary.get(k, 0)}")


def main():
    ap = argparse.ArgumentParser(description="RED Layer 3 — generate DMK leader briefs.")
    ap.add_argument("--since", default=None, help="ISO date; only briefs on/after")
    ap.add_argument("--topic", default=None, help="only briefs on this canonical topic id")
    ap.add_argument("--leader", default=None, help="restrict to / target this leader_id")
    ap.add_argument("--brief", default=None, help="on-demand: source narrative brief id (needs --leader)")
    ap.add_argument("--limit", type=int, default=None, help="cap pairings generated this run")
    ap.add_argument("--force", action="store_true", help="regenerate even if a leader brief exists")
    ap.add_argument("--list-leaders", action="store_true", help="print seeded leader profiles and exit")
    args = ap.parse_args()

    if args.list_leaders:
        for p in profiles.list_profiles():
            print(f"  {p.leader_id:<22} {p.name}  —  {p.role}")
        return

    if args.brief:
        if not args.leader:
            print("--brief requires --leader (on-demand pairing)")
            sys.exit(2)
        result = pipeline.generate_one(args.brief, args.leader, force=args.force)
        if result is None:
            print(f"could not generate: check brief id {args.brief!r} and leader {args.leader!r}")
            sys.exit(1)
        print(f"on-demand: {result}")
        return

    summary = pipeline.run(
        since=args.since, topic=args.topic, leader_id=args.leader,
        limit=args.limit, force=args.force,
    )
    _print_summary(summary)


if __name__ == "__main__":
    main()
