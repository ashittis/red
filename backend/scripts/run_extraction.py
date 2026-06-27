#!/usr/bin/env python3
"""Step 4 CLI — extract positions from one file or a directory of files.

Single file:
  python scripts/run_extraction.py --file data/raw/manifestos/dmk_2024.txt \
      --title "DMK Manifesto 2024" --type manifesto --language en

Batch a directory (title derived from filename):
  python scripts/run_extraction.py --dir data/raw/manifestos --type manifesto --language en

On directory mode, errors are caught per-file so one bad file can't kill the batch.
"""
import argparse
import logging
import sys
from pathlib import Path

# Allow running as a script: add repo root to sys.path so `backend` imports.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.common.config import ROOT, settings  # noqa: E402
from backend.layer0_ideology.extract import (  # noqa: E402
    extract_document,
    save_extracted,
    update_manifest,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("run_extraction")

TEXT_SUFFIXES = {".txt", ".md"}


def _title_from(path: Path) -> str:
    return path.stem.replace("_", " ").replace("-", " ").strip()


def _extracted_path_for(source_file: Path) -> Path:
    out_dir = ROOT / settings()["paths"]["extracted"]
    return out_dir / (source_file.stem + ".json")


def process_one(file_path: Path, title: str, stype: str, lang: str, provenance: str | None):
    statements, chash = extract_document(file_path, title, stype, lang, provenance)
    out_path = _extracted_path_for(file_path)
    save_extracted(statements, out_path)
    update_manifest(file_path, out_path, title, chash, len(statements))
    print(f"  {file_path.name}: {len(statements)} positions -> {out_path.name}")
    return len(statements)


def main():
    ap = argparse.ArgumentParser(description="Extract DMK positions from raw text.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--file", help="single raw .txt/.md file")
    g.add_argument("--dir", help="directory of raw .txt/.md files")
    ap.add_argument("--title", help="document title (single-file mode)")
    ap.add_argument("--type", required=True, help="source_type (manifesto/speech/...)")
    ap.add_argument("--language", required=True, choices=["ta", "en", "mixed"])
    ap.add_argument("--provenance", default=None, help="archive name / URL")
    args = ap.parse_args()

    total = 0
    if args.file:
        fp = Path(args.file)
        title = args.title or _title_from(fp)
        total += process_one(fp, title, args.type, args.language, args.provenance)
    else:
        d = Path(args.dir)
        files = sorted(p for p in d.iterdir() if p.suffix.lower() in TEXT_SUFFIXES)
        if not files:
            log.warning("no .txt/.md files found in %s", d)
        for fp in files:
            try:
                total += process_one(fp, _title_from(fp), args.type, args.language, args.provenance)
            except Exception as e:  # per-file isolation
                log.error("FAILED %s: %s", fp.name, e)
    print(f"Done. {total} positions extracted.")


if __name__ == "__main__":
    main()
