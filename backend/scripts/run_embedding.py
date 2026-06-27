#!/usr/bin/env python3
"""Step 5 CLI — embed extracted positions into ChromaDB.

All extracted files:
  python scripts/run_embedding.py
One file:
  python scripts/run_embedding.py --file data/extracted/dmk_2024.json

Flips each embedded file's `embedded` flag to true in the manifest.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.common.config import ROOT, settings  # noqa: E402
from backend.layer0_ideology.embed_store import collection_counts, embed_file  # noqa: E402


def _mark_embedded(output_file: str):
    p = ROOT / settings()["paths"]["manifest"]
    if not p.exists():
        return
    manifest = json.loads(p.read_text(encoding="utf-8"))
    changed = False
    for key, rec in manifest.items():
        if rec.get("output_file") and Path(rec["output_file"]).name == Path(output_file).name:
            rec["embedded"] = True
            changed = True
    if changed:
        p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Embed extracted positions into ChromaDB.")
    ap.add_argument("--file", help="single extracted JSON file")
    args = ap.parse_args()

    extracted_dir = ROOT / settings()["paths"]["extracted"]
    if args.file:
        files = [Path(args.file)]
    else:
        files = sorted(extracted_dir.glob("*.json"))

    if not files:
        print("No extracted JSON files found. Run extraction first.")
        return

    total = 0
    for fp in files:
        try:
            n = embed_file(fp)
            _mark_embedded(str(fp))
            total += n
            print(f"  {fp.name}: embedded {n} positions")
        except Exception as e:
            print(f"  FAILED {fp.name}: {e}")

    counts = collection_counts()
    print(f"Done. {total} embedded this run. Collection counts: {counts}")


if __name__ == "__main__":
    main()
