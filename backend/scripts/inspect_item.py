#!/usr/bin/env python3
"""Layer 1 debug CLI — pretty-print one ingested item's full trail.

  python backend/scripts/inspect_item.py art_1234abcd...
  python backend/scripts/inspect_item.py --list           # recent ids
  python backend/scripts/inspect_item.py --ready           # ready-for-Layer-2 ids

Shows raw text -> translation -> every enrichment field -> the full ideology_check
verdict. This is the hand integration test: read a few of these end to end.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer1_ingestion import store  # noqa: E402


def _print_item(item) -> None:
    d = item.to_dict()
    print("=" * 78)
    print(f"id            : {d['id']}")
    print(f"source        : {d['source_name']} ({d['source_id']}, {d['source_type']})")
    print(f"url           : {d['url']}")
    print(f"status        : {d['status']}   dedup_cluster_id: {d['dedup_cluster_id']}")
    print(f"language       : {d['raw_language']}   published: {d['published_at']}")
    print(f"title         : {d['title']}")
    print("-" * 78)
    print(f"RAW TEXT:\n{d['raw_text'][:1200]}")
    print("-" * 78)
    print(f"TRANSLATED ({d['translation_model']}):\n{(d['translated_text'] or '(none)')[:1200]}")
    print("-" * 78)
    print("ENRICHMENT:")
    print(f"  dmk_relevance_score : {d['dmk_relevance_score']}")
    print(f"  dmk_stance          : {d['dmk_stance']}")
    print(f"  salience            : {d['salience']}")
    print(f"  policy_areas        : {d['policy_areas']}")
    print(f"  topic_tags          : {d['topic_tags']}")
    print(f"  topics_unmatched    : {d['topics_unmatched']}")
    print(f"  opposition_benefit  : {d['opposition_beneficiary']}")
    print(f"  constituency_tags   : {d['constituency_tags']}")
    print(f"  relevant_leader     : {d['relevant_leader']}")
    print(f"  dmk_framing         : {d['dmk_framing']}")
    print("-" * 78)
    ideo = d["ideology"] or {}
    if ideo:
        print("IDEOLOGY CHECK (Layer 0):")
        print(f"  verdict             : {ideo.get('verdict')}  (confidence {ideo.get('confidence')})")
        print(f"  core_violated       : {ideo.get('core_position_violated')}")
        print(f"  conflicting_pos_id  : {ideo.get('conflicting_position_id')}")
        print(f"  explanation         : {ideo.get('explanation')}")
        print(f"  latency_seconds     : {ideo.get('latency_seconds')}")
        for h in (ideo.get("retrieved_positions") or [])[:3]:
            print(f"    - [{h.get('strength')}] {h.get('topic')}: {h.get('position')}")
    else:
        print("IDEOLOGY CHECK: (skipped — below relevance threshold or no topic resolved)")
    print("=" * 78)


def main():
    ap = argparse.ArgumentParser(description="Inspect an ingested Layer 1 item.")
    ap.add_argument("id", nargs="?", help="article id to inspect")
    ap.add_argument("--list", action="store_true", help="list recent stored ids")
    ap.add_argument("--ready", action="store_true", help="list ready-for-Layer-2 ids")
    args = ap.parse_args()

    conn = store.connect()
    try:
        store.init_db(conn)
        if args.list or args.ready:
            sql = ("SELECT id, status, dmk_relevance_score, source_id, title FROM articles "
                   + ("WHERE status='ready' " if args.ready else "")
                   + "ORDER BY enriched_at DESC, fetched_at DESC LIMIT 30")
            for r in conn.execute(sql).fetchall():
                print(f"{r['id']}  [{r['status']:<9}] {r['dmk_relevance_score']:<4} "
                      f"{r['source_id']:<14} {r['title'][:60]}")
            return
        if not args.id:
            ap.error("provide an article id, or use --list / --ready")
        item = store.get(conn, args.id)
        if item is None:
            print(f"no item with id {args.id!r}")
            sys.exit(1)
        _print_item(item)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
