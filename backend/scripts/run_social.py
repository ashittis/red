#!/usr/bin/env python3
"""Layer 4 CLI — one social-intelligence pass (fetch -> store -> sentiment -> spike).

Fetches posts, runs two-pass sentiment (translate -> classify) into per-topic snapshots,
then rolling-baseline spike detection into emerging narratives. Sentiment/spike are skipped
automatically when there are no posts in the window (e.g. no source credentials set).
Run from the repo root, unbuffered:

  python -u backend/scripts/run_social.py --all --limit 20
  python -u backend/scripts/run_social.py --source ktv_youtube --limit 10
  python -u backend/scripts/run_social.py --source-type reddit
  python -u backend/scripts/run_social.py --list
"""
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer4_social import pipeline  # noqa: E402
from backend.layer4_social import sources  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("run_social")


def _print_summary(summary: dict) -> None:
    print("\n=== social summary ===")
    for k in ("fetched", "skipped_seen", "stored", "failed", "snapshots", "narratives"):
        print(f"  {k:<14} {summary.get(k, 0)}")
    if not summary.get("fetched"):
        print("  (no posts fetched — set source credentials in backend/.env to populate)")


def _list_sources() -> None:
    print("=== social sources (config/sources.yaml: social_sources) ===")
    for s in sources.load_sources(enabled_only=False):
        flag = "on " if s.get("enabled") else "off"
        print(f"  [{flag}] {s['id']:<20} {s['platform']:<8} {s['language']:<6} {s['name']}")


def main():
    ap = argparse.ArgumentParser(description="RED Layer 4 — fetch social posts + store.")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--source", help="fetch one registered social source by id (e.g. ktv_youtube)")
    g.add_argument("--source-type", dest="source_type",
                   choices=["youtube", "x", "reddit"],
                   help="fetch all enabled sources of this platform")
    g.add_argument("--all", action="store_true", help="fetch all enabled social sources")
    ap.add_argument("--limit", type=int, default=None, help="cap posts processed")
    ap.add_argument("--since", default=None, help="ISO date; only posts on/after")
    ap.add_argument("--force", action="store_true", help="bypass idempotency skip")
    ap.add_argument("--list", action="store_true", help="list registered social sources")
    args = ap.parse_args()

    if args.list:
        _list_sources()
        return
    if not (args.source or args.source_type or args.all):
        ap.error("provide --source, --source-type, --all, or --list")

    since = datetime.fromisoformat(args.since) if args.since else None
    source_ids = [args.source] if args.source else None
    source_types = [args.source_type] if args.source_type else None
    summary = pipeline.run(
        since=since, limit=args.limit, source_types=source_types,
        source_ids=source_ids, force=args.force,
    )
    _print_summary(summary)


if __name__ == "__main__":
    main()
