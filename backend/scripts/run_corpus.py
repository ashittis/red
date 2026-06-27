#!/usr/bin/env python3
"""Batch ingestion — walk data/raw/, extract + embed every document with the
right per-type treatment, skipping anything already ingested (by content hash).

Each raw .txt must have a sibling `<file>.metadata.json` (written by the acquire
scripts) providing source_type / language / title / provenance. Books and
founders' writings automatically get the sparse thematic prompt (see extract.py).

  python backend/scripts/run_corpus.py                 # process everything new
  python backend/scripts/run_corpus.py --dir founders  # one raw subdir
  python backend/scripts/run_corpus.py --force         # re-process even if unchanged
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.common.config import ROOT, settings  # noqa: E402
from backend.layer0_ideology.embed_store import collection_counts, embed_file  # noqa: E402
from backend.layer0_ideology.extract import (  # noqa: E402
    extract_document, load_manifest, save_extracted, update_manifest,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("run_corpus")


def _meta_for(txt: Path) -> dict | None:
    mp = txt.with_suffix(txt.suffix + ".metadata.json")
    if not mp.exists():
        return None
    return json.loads(mp.read_text(encoding="utf-8"))


def _already_done(manifest: dict, txt: Path) -> bool:
    rec = manifest.get(str(txt.resolve()))
    if not rec or not rec.get("embedded"):
        return False
    # re-process if the source text changed
    import hashlib
    cur = hashlib.sha256(txt.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
    return rec.get("content_hash") == cur


def main():
    ap = argparse.ArgumentParser(description="Batch-ingest data/raw into Layer 0.")
    ap.add_argument("--dir", default=None, help="only this subdir of data/raw")
    ap.add_argument("--force", action="store_true", help="re-process even if unchanged")
    args = ap.parse_args()

    raw_root = ROOT / settings()["paths"]["raw"]
    base = raw_root / args.dir if args.dir else raw_root
    extracted_dir = ROOT / settings()["paths"]["extracted"]

    txts = sorted(p for p in base.rglob("*.txt"))
    if not txts:
        print(f"No .txt files under {base}")
        return

    manifest = load_manifest()
    total_new = 0
    skipped = 0
    for txt in txts:
        meta = _meta_for(txt)
        if meta is None:
            log.warning("no metadata.json for %s — skipping", txt.name)
            continue
        if not args.force and _already_done(manifest, txt):
            skipped += 1
            continue

        stype = meta.get("source_type", "manifesto")
        lang = meta.get("language", "en")
        title = meta.get("title", txt.stem)
        prov = meta.get("provenance")
        out = extracted_dir / (txt.stem + ".json")

        # Fast path: already EXTRACTED (json current) but not yet EMBEDDED (e.g. a
        # prior run crashed at the embed step). Skip the expensive re-extraction and
        # go straight to embedding the existing JSON.
        import hashlib
        rec = manifest.get(str(txt.resolve()))
        cur_hash = hashlib.sha256(txt.read_text(encoding="utf-8", errors="ignore").encode()).hexdigest()
        if out.exists() and rec and rec.get("content_hash") == cur_hash and not rec.get("embedded"):
            log.info("re-embedding already-extracted %s", txt.name)
        else:
            try:
                statements, chash = extract_document(txt, title, stype, lang, prov)
            except Exception as e:
                log.error("extract failed for %s: %s", txt.name, e)
                continue
            save_extracted(statements, out)
            update_manifest(txt, out, title, chash, len(statements))
        # Embed with per-doc isolation + retry — a transient network/quota blip must
        # not kill the whole batch. On failure leave embedded=false so an idempotent
        # re-run finishes it.
        n = None
        for attempt in range(3):
            try:
                n = embed_file(out)
                break
            except Exception as e:
                log.warning("embed attempt %d failed for %s (%s)%s", attempt + 1, txt.name,
                            type(e).__name__, " — retrying" if attempt < 2 else " — SKIP")
                time.sleep(5 * (attempt + 1))
        if n is None:
            log.error("embed failed for %s after retries; left for re-run", txt.name)
            continue
        # flip embedded flag
        m = load_manifest()
        m[str(txt.resolve())]["embedded"] = True
        (ROOT / settings()["paths"]["manifest"]).write_text(
            json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        total_new += n
        print(f"  [{stype}] {title}: {n} positions extracted + embedded")

    print(f"\nDone. {total_new} new positions ingested, {skipped} docs skipped (unchanged).")
    print(f"Collection counts: {collection_counts()}")


if __name__ == "__main__":
    main()
