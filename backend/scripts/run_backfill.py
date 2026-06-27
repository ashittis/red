#!/usr/bin/env python3
"""Layer 1 CLI — backfill a date range from enabled sources (testing without
waiting on live feeds). RSS feeds only expose recent items, so backfill is
bounded by what each feed still serves; --since filters those to the window.

  python -u backend/scripts/run_backfill.py --since 2026-06-20 --limit 50
  python -u backend/scripts/run_backfill.py --since 2026-06-20 --source-type english_media
"""
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer1_ingestion import pipeline  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def main():
    ap = argparse.ArgumentParser(description="RED Layer 1 — backfill a date range.")
    ap.add_argument("--since", required=True, help="ISO date; only items on/after this")
    ap.add_argument("--source-type", dest="source_type",
                    choices=["tamil_media", "english_media", "social", "manual_field"],
                    default=None, help="restrict to one category")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    since = datetime.fromisoformat(args.since)
    types = [args.source_type] if args.source_type else None
    summary = pipeline.ingest_all(source_types=types, limit=args.limit, since=since, force=args.force)
    print("\n=== backfill summary ===")
    for k, v in summary.items():
        print(f"  {k:<14} {v}")


if __name__ == "__main__":
    main()
