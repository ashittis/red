#!/usr/bin/env python3
"""Layer 2 CLI — generate DMK strategic briefs from Layer 1's ready articles.

Run from the repo root, unbuffered:

  python -u backend/scripts/run_narrative.py --limit 1
  python -u backend/scripts/run_narrative.py --topic education_policy
  python -u backend/scripts/run_narrative.py --since 2026-06-20 --min-relevance 0.7
  python -u backend/scripts/run_narrative.py --event evt_… --force   # regenerate one brief
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer2_narrative import pipeline  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("run_narrative")


def _print_summary(summary: dict) -> None:
    print("\n=== narrative summary ===")
    for k in ("ready_loaded", "events", "gated_out", "skipped_seen", "generated", "flagged", "failed"):
        print(f"  {k:<14} {summary.get(k, 0)}")


def main():
    ap = argparse.ArgumentParser(description="RED Layer 2 — generate DMK narrative briefs.")
    ap.add_argument("--since", default=None, help="ISO date; only events on/after")
    ap.add_argument("--topic", default=None, help="only events on this canonical topic id")
    ap.add_argument("--event", default=None, help="regenerate one existing brief by id")
    ap.add_argument("--limit", type=int, default=None, help="cap briefs generated this run")
    ap.add_argument("--min-relevance", dest="min_relevance", type=float, default=None,
                    help="override the significance gate's min_relevance for this run")
    ap.add_argument("--force", action="store_true", help="regenerate even if a brief exists")
    args = ap.parse_args()

    if args.min_relevance is not None:
        # Per-run override of the gate threshold (settings is cached in-process).
        from backend.common.config import settings
        settings()["layer2"]["significance"]["min_relevance"] = args.min_relevance

    if args.event:
        result = pipeline.regenerate_event(args.event)
        if result is None:
            print(f"no brief found with id {args.event!r}")
            sys.exit(1)
        print(f"regenerated: {result}")
        return

    summary = pipeline.run(since=args.since, limit=args.limit, topic=args.topic, force=args.force)
    _print_summary(summary)


if __name__ == "__main__":
    main()
