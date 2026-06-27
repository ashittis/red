#!/usr/bin/env python3
"""Layer 3 inspector — pretty-print a stored LeaderBrief for quality review.

Shows the Tamil speech and its English gloss side by side so a reviewer can judge
whether the Tamil reads naturally (the product's make-or-break).

  python -u backend/scripts/inspect_leader_brief.py lbr_…        # one brief by id
  python -u backend/scripts/inspect_leader_brief.py --leader mk_stalin   # latest for a leader
  python -u backend/scripts/inspect_leader_brief.py --list        # list all stored
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer3_leader import store as l3_store  # noqa: E402


def _print_brief(lb) -> None:
    print("=" * 78)
    print(f"{lb.id}   [{lb.status}]")
    print(f"leader:   {lb.leader_name}  ({lb.leader_id})")
    print(f"topic:    {lb.primary_topic}   salience={lb.salience}")
    print(f"source:   brief {lb.brief_id} (was {lb.source_brief_status})   model={lb.generation_model}")
    verdict = (lb.ideology or {}).get("verdict", "-")
    conf = (lb.ideology or {}).get("confidence", "-")
    print(f"ideology: verdict={verdict} confidence={conf} "
          f"core_violated={(lb.ideology or {}).get('core_position_violated')}")
    print(f"policy:   {', '.join(lb.policy_areas) or '(none)'}")
    print("-" * 78)
    print("POSITIONING:\n  " + (lb.positioning or "(none)"))
    print("-" * 78)
    print("SPEECH (Tamil):\n" + (lb.speech_ta or "(none)"))
    print("\nSPEECH (English gloss):\n" + (lb.speech_en_gloss or "(none)"))
    print("-" * 78)
    print("TALKING POINTS:")
    for i, tp in enumerate(lb.talking_points or [], 1):
        print(f"  {i}. [ta] {tp.get('ta','')}")
        print(f"     [en] {tp.get('en','')}")
    print("-" * 78)
    print("WHAT NOT TO SAY:")
    for i, w in enumerate(lb.what_not_to_say or [], 1):
        print(f"  {i}. {w}")
    print("=" * 78)


def main():
    ap = argparse.ArgumentParser(description="Inspect a stored RED leader brief.")
    ap.add_argument("brief_id", nargs="?", default=None, help="leader-brief id (lbr_…)")
    ap.add_argument("--leader", default=None, help="show the latest brief for this leader_id")
    ap.add_argument("--list", action="store_true", help="list all stored leader briefs")
    args = ap.parse_args()

    conn = l3_store.connect()
    try:
        l3_store.init_db(conn)
        if args.list:
            for lb in l3_store.load_leader_briefs(conn):
                print(f"  {lb.id}  [{lb.status}]  {lb.leader_id:<20} {lb.primary_topic}")
            return
        if args.leader:
            briefs = l3_store.load_leader_briefs(conn, leader_id=args.leader)
            if not briefs:
                print(f"no briefs for leader {args.leader!r}")
                sys.exit(1)
            _print_brief(briefs[0])
            return
        if not args.brief_id:
            ap.error("provide a brief_id, or use --leader / --list")
        lb = l3_store.get(conn, args.brief_id)
        if lb is None:
            print(f"no leader brief with id {args.brief_id!r}")
            sys.exit(1)
        _print_brief(lb)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
