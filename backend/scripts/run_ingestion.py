#!/usr/bin/env python3
"""Layer 1 CLI — one ingestion pass (fetch -> dedup -> translate -> enrich -> store).

Run from the repo root, unbuffered, for long jobs:

  python -u backend/scripts/run_ingestion.py --feed the_hindu_tn --limit 10
  python -u backend/scripts/run_ingestion.py --url "https://www.thehindu.com/news/..." --lang en
  python -u backend/scripts/run_ingestion.py --all --limit 5
  python -u backend/scripts/run_ingestion.py --source-type tamil_media --limit 5
  python -u backend/scripts/run_ingestion.py --feed dinamani --force
"""
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer1_ingestion import pipeline  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("run_ingestion")


def _print_summary(summary: dict) -> None:
    print("\n=== ingestion summary ===")
    for k in ("fetched", "skipped_seen", "deduped_out", "translated",
              "enriched_ready", "filtered_out", "failed", "stored"):
        print(f"  {k:<14} {summary.get(k, 0)}")


def main():
    ap = argparse.ArgumentParser(description="RED Layer 1 — ingest + DMK-enrich + store.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--feed", help="ingest one registered source by id (e.g. the_hindu_tn)")
    g.add_argument("--url", help="ingest a single article URL")
    g.add_argument("--source-type", dest="source_type",
                   choices=["tamil_media", "english_media", "social", "manual_field"],
                   help="ingest all enabled sources of this category")
    g.add_argument("--all", action="store_true", help="ingest all enabled sources")
    ap.add_argument("--limit", type=int, default=None, help="cap items processed")
    ap.add_argument("--since", default=None, help="ISO date; only items published on/after")
    ap.add_argument("--lang", default="en", help="language for --url (ta/en/mixed)")
    ap.add_argument("--force", action="store_true", help="bypass idempotency skip")
    args = ap.parse_args()

    since = datetime.fromisoformat(args.since) if args.since else None

    if args.url:
        summary = pipeline.ingest_url(args.url, language=args.lang, force=args.force)
    elif args.feed:
        summary = pipeline.ingest_feed(args.feed, limit=args.limit, since=since, force=args.force)
    else:  # --all or --source-type
        types = [args.source_type] if args.source_type else None
        summary = pipeline.ingest_all(source_types=types, limit=args.limit, since=since, force=args.force)

    _print_summary(summary)


if __name__ == "__main__":
    main()
