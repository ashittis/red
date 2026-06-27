#!/usr/bin/env python3
"""Tier C/D harvester — collect founders' writings + literature from archive.org
(the one programmatically-crawlable source), license-filtered, into data/raw/
tier folders. Then prepare_drops.py + run_corpus.py convert + ingest into Layer 0.

  python backend/scripts/acquire/archive_harvester.py --list-only   # dry run
  python backend/scripts/acquire/archive_harvester.py               # harvest
  python backend/scripts/acquire/archive_harvester.py --author periyar

Uses archive.org JSON APIs: advancedsearch.php (discover), metadata/<id> (files +
license), download/<id>/<file> (fetch). Per-item isolation, request timeout,
idempotent (skips already-harvested ids via logs/harvest_log.json), polite delay.
Writes a <stem>.provenance.json sidecar (identifier/url/license) that prepare_drops
reads for rich provenance. In-copyright items are logged to missing_sources.csv,
never downloaded. Mandatory seeds are always attempted and flagged if they fail.
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import yaml  # noqa: E402

from backend.common.config import ROOT  # noqa: E402

AY = "https://archive.org"
TIMEOUT = 60
DELAY = 1.0          # polite delay between archive.org requests
PDF_CAP_BYTES = 80 * 1024 * 1024   # skip image PDFs bigger than this (fall back to djvu.txt)
HARD_CAP_BYTES = 200 * 1024 * 1024  # never download anything bigger

CORPUS_DIR = ROOT / "data" / "corpus"
LOGS_DIR = ROOT / "data" / "corpus" / "logs"


def _requests():
    import requests
    return requests


def _get_json(url: str):
    r = _requests().get(url, timeout=TIMEOUT, headers={"User-Agent": "RED-Layer0-Harvester/0.1"})
    r.raise_for_status()
    return r.json()


def search(query: str, rows: int = 80) -> list[dict]:
    import urllib.parse
    q = urllib.parse.quote(query)
    url = (f"{AY}/advancedsearch.php?q={q}"
           f"&fl[]=identifier&fl[]=title&fl[]=language&fl[]=licenseurl&fl[]=year"
           f"&rows={rows}&output=json&sort[]=downloads+desc")
    try:
        data = _get_json(url)
        return data.get("response", {}).get("docs", [])
    except Exception as e:
        print(f"  search failed ({type(e).__name__}) for: {query[:60]}")
        return []


def get_metadata(identifier: str) -> dict | None:
    try:
        return _get_json(f"{AY}/metadata/{identifier}")
    except Exception as e:
        print(f"  metadata failed for {identifier}: {type(e).__name__}")
        return None


def _as_list(v):
    return v if isinstance(v, list) else ([v] if v else [])


def license_status(meta_md: dict) -> tuple[bool, str]:
    """Return (allowed, license_label). Keep PD/CC/govt/institutional or no-copyright;
    reject explicit in-copyright."""
    lic = (meta_md.get("licenseurl") or "").lower()
    status = (meta_md.get("possible-copyright-status") or "").lower()
    rights = (meta_md.get("rights") or "").lower()
    collections = " ".join(_as_list(meta_md.get("collection"))).lower()

    if "creativecommons" in lic or "publicdomain" in lic:
        return True, meta_md.get("licenseurl", "cc/pd")
    if "not_in_copyright" in status or "public domain" in (status + rights):
        return True, "public_domain"
    # govt / official / institutional collections we trust as publicly-released
    for tok in ("tnla-db", "tnlc-db", "tamil", "digitallibraryindia", "tva_bok",
                "selfrespect", "periyar", "government", "eparlib"):
        if tok in collections:
            return True, f"institutional:{tok}"
    if "in_copyright" in status or "copyright" in rights:
        return False, "in_copyright"
    return True, "unknown"   # archive item is public-access; default keep, label unknown


def choose_file(meta: dict):
    """Pick the best downloadable text-bearing file. PREFER archive's _djvu.txt
    (already-extracted text — avoids thousands of per-page Gemini OCR calls across
    scanned books). Fall back to a reasonably-sized PDF (our pipeline OCRs it)."""
    files = meta.get("files", [])
    def size(f):
        try:
            return int(f.get("size", 0))
        except (TypeError, ValueError):
            return 0
    # 1) archive's extracted text (instant, free)
    djvu = [f for f in files if f.get("name", "").lower().endswith("_djvu.txt")]
    if djvu:
        return djvu[0]["name"], ".txt"
    # 2) otherwise a PDF (prepare_drops text-extracts or Gemini-OCRs it)
    pdfs = [f for f in files if f.get("name", "").lower().endswith(".pdf")
            and 0 < size(f) <= HARD_CAP_BYTES]
    text_pdfs = sorted([f for f in pdfs if size(f) <= PDF_CAP_BYTES],
                       key=lambda f: (("text pdf" not in f.get("format", "").lower()), size(f)))
    if text_pdfs:
        return text_pdfs[0]["name"], ".pdf"
    if pdfs:
        return sorted(pdfs, key=size)[0]["name"], ".pdf"
    return None, None


def download_file(identifier: str, filename: str, dest: Path) -> bool:
    url = f"{AY}/download/{identifier}/{filename}"
    try:
        r = _requests().get(url, timeout=TIMEOUT * 3, stream=True,
                            headers={"User-Agent": "RED-Layer0-Harvester/0.1"})
        r.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 16):
                f.write(chunk)
        return True
    except Exception as e:
        print(f"  download failed {identifier}/{filename}: {type(e).__name__}: {e}")
        return False


def _safe_id(identifier: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in identifier)[:80]


def main():
    ap = argparse.ArgumentParser(description="Harvest Tier C/D from archive.org.")
    ap.add_argument("--author", default=None, help="only this author key from the config")
    ap.add_argument("--list-only", action="store_true", help="dry run: discover, don't download")
    ap.add_argument("--max-per-author", type=int, default=60)
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config" / "harvest_sources.yaml").read_text(encoding="utf-8"))
    exclude = [s.lower() for s in cfg.get("exclude_title_substrings", [])]
    exclude_ids = [s.lower() for s in cfg.get("exclude_identifier_substrings", [])]
    authors = cfg["authors"]
    if args.author:
        authors = {args.author: authors[args.author]}

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOGS_DIR / "harvest_log.json"
    harvested = json.loads(log_path.read_text()) if log_path.exists() else {}

    inventory_rows = []
    missing_rows = []
    mandatory_status = []

    for akey, a in authors.items():
        dest_dir = ROOT / a["dest"]
        seeds = a.get("mandatory_seeds", [])
        print(f"\n=== {akey} -> {a['dest']} ===")

        # discover candidates
        candidates: dict[str, dict] = {}
        for q in a.get("queries", []):
            for doc in search(q):
                ident = doc["identifier"].lower()
                title = (doc.get("title") or "").lower()
                if any(x in title for x in exclude) or any(x in ident for x in exclude_ids):
                    continue
                candidates[doc["identifier"]] = doc
            time.sleep(DELAY)
        # seeds always included, flagged mandatory
        for sid in seeds:
            candidates.setdefault(sid, {"identifier": sid, "title": sid, "_mandatory": True})

        print(f"  {len(candidates)} candidates ({len(seeds)} mandatory seeds)")
        if args.list_only:
            for cid, doc in list(candidates.items())[: args.max_per_author]:
                tag = " [MANDATORY]" if doc.get("_mandatory") or cid in seeds else ""
                print(f"    - {cid}{tag}  ::  {str(doc.get('title'))[:70]}")
            # still verify seeds resolve
            for sid in seeds:
                ok = get_metadata(sid) is not None
                mandatory_status.append((akey, sid, "resolves" if ok else "MISSING"))
                time.sleep(DELAY)
            continue

        count = 0
        for cid, doc in candidates.items():
            if count >= args.max_per_author:
                break
            is_mandatory = doc.get("_mandatory") or cid in seeds
            if cid in harvested and not is_mandatory:
                continue
            meta = get_metadata(cid)
            time.sleep(DELAY)
            if not meta:
                if is_mandatory:
                    mandatory_status.append((akey, cid, "MISSING(metadata)"))
                continue
            md = meta.get("metadata", {})
            allowed, lic = license_status(md)
            title = md.get("title", doc.get("title", cid))
            src_url = f"{AY}/details/{cid}"
            if not allowed and not is_mandatory:
                missing_rows.append([akey, cid, title, lic, src_url, "in_copyright_skipped"])
                continue
            fname, ext = choose_file(meta)
            if not fname:
                missing_rows.append([akey, cid, title, lic, src_url, "no_text_file"])
                if is_mandatory:
                    mandatory_status.append((akey, cid, "MISSING(no_text_file)"))
                continue
            stem = _safe_id(cid)
            dest = dest_dir / f"{stem}{ext}"
            ok = download_file(cid, fname, dest)
            time.sleep(DELAY)
            if not ok:
                missing_rows.append([akey, cid, title, lic, src_url, "download_failed"])
                if is_mandatory:
                    mandatory_status.append((akey, cid, "MISSING(download_failed)"))
                continue
            # provenance sidecar for prepare_drops
            (dest_dir / f"{stem}.provenance.json").write_text(json.dumps({
                "title": title, "identifier": cid, "source_url": src_url,
                "license": lic, "archive_file": fname,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            harvested[cid] = {"file": str(dest), "license": lic, "title": title}
            inventory_rows.append([akey, cid, title, md.get("language", ""), lic, src_url, str(dest)])
            if is_mandatory:
                mandatory_status.append((akey, cid, "DOWNLOADED"))
            count += 1
            print(f"  + {stem}{ext}  [{lic}]  {str(title)[:55]}")

        log_path.write_text(json.dumps(harvested, ensure_ascii=False, indent=2), encoding="utf-8")

    # write logs/inventory
    _write_csv(LOGS_DIR / "source_inventory.csv",
               ["author", "identifier", "title", "language", "license", "source_url", "file_path"],
               inventory_rows)
    _write_csv(LOGS_DIR / "missing_sources.csv",
               ["author", "identifier", "title", "license", "source_url", "reason"],
               missing_rows)
    if mandatory_status:
        print("\n=== MANDATORY SEED STATUS ===")
        for akey, sid, st in mandatory_status:
            flag = "OK " if st in ("resolves", "DOWNLOADED") else "!! "
            print(f"  {flag}{akey}: {sid} -> {st}")
    print(f"\nHarvested {len(inventory_rows)} new file(s); {len(missing_rows)} logged as missing/skipped.")
    if not args.list_only:
        print("Next: python backend/scripts/prepare_drops.py  &&  python backend/scripts/run_corpus.py")


def _write_csv(path: Path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


if __name__ == "__main__":
    main()
