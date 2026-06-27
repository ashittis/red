#!/usr/bin/env python3
"""Layer 4 debug CLI — pretty-print a stored social post (or list recent ones).

  python backend/scripts/inspect_social.py sop_1234…
  python backend/scripts/inspect_social.py --list           # recent posts
  python backend/scripts/inspect_social.py --list --type youtube
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer4_social import store  # noqa: E402


def _print_post(p) -> None:
    d = p.to_dict()
    print("=" * 80)
    print(f"id            : {d['id']}")
    print(f"source        : {d['source_type']}  ({d['source_name']})")
    print(f"source_id     : {d['source_id']}")
    print(f"posted_at     : {d['posted_at']}   fetched_at: {d['fetched_at']}")
    print(f"author        : {d['author_handle']}   engagement: {d['engagement_count']}")
    print(f"language      : {d['raw_language']}")
    print(f"topics        : {d['related_topic_tags']}   leader: {d['related_leader']}")
    print("-" * 80)
    print(d["raw_text"])
    print("=" * 80)


def main():
    ap = argparse.ArgumentParser(description="Inspect a Layer 4 social post.")
    ap.add_argument("id", nargs="?", help="post id (sop_…)")
    ap.add_argument("--list", action="store_true", help="list recent posts")
    ap.add_argument("--type", dest="source_type",
                    choices=["youtube", "x", "reddit"], help="filter --list by platform")
    args = ap.parse_args()

    conn = store.connect()
    try:
        store.init_db(conn)
        if args.list:
            posts = store.load_posts(conn, source_type=args.source_type)
            if not posts:
                print("(no posts)")
            for p in posts[:30]:
                snippet = (p.raw_text or "").replace("\n", " ")[:60]
                print(f"{p.id}  [{p.source_type:<7}] {snippet}")
            return
        if not args.id:
            ap.error("provide a post id, or use --list")
        post = store.get_post(conn, args.id)
        if post is None:
            print(f"no post with id {args.id!r}")
            sys.exit(1)
        _print_post(post)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
