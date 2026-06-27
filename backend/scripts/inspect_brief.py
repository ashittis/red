#!/usr/bin/env python3
"""Layer 2 debug CLI — pretty-print a narrative brief's full trail.

  python backend/scripts/inspect_brief.py evt_1234…
  python backend/scripts/inspect_brief.py --list        # recent briefs
  python backend/scripts/inspect_brief.py --flagged       # briefs needing review

Shows the source articles, the 3-part brief (significance / Tamil frame + gloss /
opposition risk), and the Layer 0 ideology verdict on the recommended frame.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer0_ideology.ideology_check import explain_verdict_for_humans  # noqa: E402
from backend.layer2_narrative import store  # noqa: E402


def _print_brief(b) -> None:
    d = b.to_dict()
    print("=" * 80)
    print(f"id            : {d['id']}   status: {d['status'].upper()}")
    print(f"primary_topic : {d['primary_topic']}   topics: {d['topics']}")
    print(f"salience      : {d['salience']}   agg_relevance: {d['agg_relevance']}")
    print(f"window        : {d['window_start']} .. {d['window_end']}")
    print(f"sources       : {d['source_names']}  ({d['n_articles']} article(s))")
    print(f"article_ids   : {d['article_ids']}")
    print(f"policy_areas  : {d['policy_areas']}   opposition: {d['opposition_beneficiary']}")
    print(f"constituencies: {d['constituency_tags']}")
    print("-" * 80)
    print("1) POLITICAL SIGNIFICANCE FOR DMK:\n")
    print(d["significance"])
    print("\n" + "-" * 80)
    frame = d["recommended_frame"] or {}
    print("2) RECOMMENDED FRAME:")
    print(f"   [TA] {frame.get('ta', '')}")
    print(f"   [EN] {frame.get('en', '')}")
    print("\n" + "-" * 80)
    print("3) OPPOSITION / RIVAL RISK (TVK governing + AIADMK/BJP):\n")
    print(d["opposition_risk"])
    print("\n" + "-" * 80)
    print(f"FRAME VALIDATED THROUGH LAYER 0 (model: {d['generation_model']}):")
    ideo = d["ideology"] or {}
    if ideo and "verdict" in ideo:
        print(explain_verdict_for_humans(ideo))
    elif ideo.get("error"):
        print(f"  ideology_check error: {ideo['error']}")
    else:
        print("  (no frame produced / validation skipped)")
    print("=" * 80)


def main():
    ap = argparse.ArgumentParser(description="Inspect a Layer 2 narrative brief.")
    ap.add_argument("id", nargs="?", help="brief id (evt_…)")
    ap.add_argument("--list", action="store_true", help="list recent briefs")
    ap.add_argument("--flagged", action="store_true", help="list flagged briefs only")
    args = ap.parse_args()

    conn = store.connect()
    try:
        store.init_db(conn)
        if args.list or args.flagged:
            briefs = store.load_briefs(conn, status="flagged" if args.flagged else None)
            if not briefs:
                print("(no briefs)")
            for b in briefs[:30]:
                frame_en = (b.recommended_frame or {}).get("en", "")[:50]
                print(f"{b.id}  [{b.status:<9}] {b.primary_topic:<20} "
                      f"{(b.ideology or {}).get('verdict','-'):<18} {frame_en}")
            return
        if not args.id:
            ap.error("provide a brief id, or use --list / --flagged")
        brief = store.get(conn, args.id)
        if brief is None:
            print(f"no brief with id {args.id!r}")
            sys.exit(1)
        _print_brief(brief)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
