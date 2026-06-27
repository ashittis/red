#!/usr/bin/env python3
"""Layer 5 CLI — import existing Layer 3 LeaderBriefs as seed Drafts (state=Generated),
so they enter the human-in-the-loop review state machine.

Read-only against leader_briefs.db; writes only copilot.db. Idempotent.

Run from the repo root, unbuffered:

  python -u backend/scripts/run_seed_drafts.py                       # import all leader briefs
  python -u backend/scripts/run_seed_drafts.py --leader mk_stalin    # only this leader
  python -u backend/scripts/run_seed_drafts.py --status validated    # only validated briefs
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer5_copilot import seed_from_l3  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def main():
    ap = argparse.ArgumentParser(description="RED Layer 5 — seed Drafts from Layer 3 leader briefs.")
    ap.add_argument("--leader", default=None, help="restrict to this leader_id")
    ap.add_argument("--status", default=None, help="restrict to leader briefs with this status")
    args = ap.parse_args()

    summary = seed_from_l3.import_all(leader_id=args.leader, status=args.status)
    print("\n=== seed-drafts summary ===")
    print(f"  imported  {summary['imported']}")
    print(f"  skipped   {summary['skipped']}  (already present)")


if __name__ == "__main__":
    main()
