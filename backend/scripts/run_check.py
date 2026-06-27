#!/usr/bin/env python3
"""Step 6 CLI — run an ideology check against the populated corpus.

  python scripts/run_check.py "DMK will support Hindi as a national language"
  python scripts/run_check.py "Protect state autonomy" --topic state_autonomy --show-retrieved
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer0_ideology.ideology_check import (  # noqa: E402
    explain_verdict_for_humans,
    ideology_check,
)


def main():
    ap = argparse.ArgumentParser(description="Check a text against DMK ideology.")
    ap.add_argument("text", help="proposed communication to check")
    ap.add_argument("--topic", default=None, help="optional topic hint for retrieval")
    ap.add_argument("--show-retrieved", action="store_true",
                    help="(retrieved positions are always shown; kept for compatibility)")
    args = ap.parse_args()

    result = ideology_check(args.text, topic_hint=args.topic)
    print(explain_verdict_for_humans(result))


if __name__ == "__main__":
    main()
