#!/usr/bin/env python3
"""Layer 5 CLI — build Issues + Developments from the L1/L2 stores for the News workflow.

Read-only against ingested.db / narratives.db; writes only copilot.db. Idempotent.

  python -u backend/scripts/run_seed_news.py
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer5_copilot import seed_news  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def main():
    summary = seed_news.import_news()
    print("\n=== seed-news summary ===")
    print(f"  issues        {summary['issues']}")
    print(f"  developments  {summary['developments']}")


if __name__ == "__main__":
    main()
