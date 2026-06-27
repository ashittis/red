#!/usr/bin/env python3
"""Drop-and-go converter — turn raw files you drop into data/raw/<folder>/ into
clean .txt + metadata.json that run_corpus.py can ingest.

You just drop PDFs or .txt files into the right tier folder (see DROP GUIDE below)
and run this; it figures out the rest:
  - source_type inferred from the folder
  - language auto-detected (Tamil vs English vs mixed)
  - PDFs: text-extracted; scanned/garbled PDFs fall back to Gemini vision OCR
  - writes <file>.txt + <file>.txt.metadata.json (idempotent — skips done files)

Then run:  python backend/scripts/run_corpus.py   (extracts + embeds)

  python backend/scripts/prepare_drops.py                 # all of data/raw
  python backend/scripts/prepare_drops.py --dir founders  # one subdir
  python backend/scripts/prepare_drops.py --force-ocr     # OCR even if text exists

------------------------------------------------------------------ DROP GUIDE
data/raw/manifestos/      -> manifesto         (Tier A)
data/raw/resolutions/     -> resolution        (Tier A)
data/raw/policy_docs/     -> policy_doc        (Tier A)
data/raw/speeches/        -> speech            (Tier B)
data/raw/press_releases/  -> press_release     (Tier B)
data/raw/assembly/        -> assembly_record   (Tier B)
data/raw/founders/...     -> foundational_ideology (Tier C)  [Periyar/Anna/etc.]
data/raw/archives/...     -> archive           (Tier C)      [RMRL etc.]
data/raw/research/        -> academic_reference (Tier C)     [JSTOR etc.]
data/raw/literature/...   -> literature        (Tier D)      [Kalaignar books]
data/raw/murasoli/        -> literature        (Tier D)
data/raw/media/           -> media             (Tier D)
----------------------------------------------------------------------------
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.common.config import ROOT, settings  # noqa: E402
from backend.scripts.acquire.metadata import write_metadata  # noqa: E402

# top-level data/raw subdir -> source_type
FOLDER_TYPE = {
    "manifestos": "manifesto", "resolutions": "resolution", "policy_docs": "policy_doc",
    "speeches": "speech", "press_releases": "press_release", "assembly": "assembly_record",
    "founders": "foundational_ideology", "archives": "archive", "research": "academic_reference",
    "literature": "literature", "murasoli": "literature", "campaign": "literature",
    "media": "media",
}


def infer_source_type(txt_or_pdf: Path, raw_root: Path) -> str:
    rel = txt_or_pdf.resolve().relative_to(raw_root.resolve())
    return FOLDER_TYPE.get(rel.parts[0], "literature")


def detect_language(text: str) -> str:
    sample = text[:5000]
    tamil = sum(1 for c in sample if "஀" <= c <= "௿")
    latin = sum(1 for c in sample if c.isascii() and c.isalpha())
    total = tamil + latin
    if total == 0:
        return "en"
    frac = tamil / total
    return "ta" if frac > 0.5 else ("mixed" if frac > 0.05 else "en")


def _pdf_text(pdf: Path) -> str:
    from pypdf import PdfReader
    reader = PdfReader(str(pdf))
    npages = max(1, len(reader.pages))
    text = "\n\n".join((p.extract_text() or "") for p in reader.pages)
    return text, npages


def _title_from(p: Path) -> str:
    return p.stem.replace("_", " ").replace("-", " ").strip()


def process_pdf(pdf: Path, force_ocr: bool) -> Path | None:
    txt_path = pdf.with_suffix(".txt")
    if txt_path.exists() and not force_ocr:
        return None  # already converted
    text, npages = ("", 1)
    if not force_ocr:
        text, npages = _pdf_text(pdf)
    # scanned / garbled text layer -> OCR (avg < 100 chars/page is the tell)
    if force_ocr or len(text.strip()) < 100 * npages:
        print(f"  {pdf.name}: text layer thin ({len(text)} chars/{npages}pg) -> Gemini OCR")
        from backend.scripts.acquire.ocr_gemini import ocr_pdf
        text = ocr_pdf(pdf)
    txt_path.write_text(text, encoding="utf-8")
    return txt_path


def main():
    ap = argparse.ArgumentParser(description="Convert dropped files -> txt + metadata.")
    ap.add_argument("--dir", default=None, help="only this subdir of data/raw")
    ap.add_argument("--force-ocr", action="store_true", help="OCR PDFs even if text extracts")
    args = ap.parse_args()

    raw_root = ROOT / settings()["paths"]["raw"]
    base = raw_root / args.dir if args.dir else raw_root

    prepared = 0
    # 1) convert PDFs that lack a .txt
    for pdf in sorted(base.rglob("*.pdf")):
        try:
            txt = process_pdf(pdf, args.force_ocr)
            if txt is None:
                continue
        except Exception as e:
            print(f"  FAILED {pdf.name}: {type(e).__name__}: {e}")
            continue
        meta_done(txt, raw_root)
        prepared += 1

    # 2) ensure every .txt has metadata.json (covers hand-dropped .txt files too)
    for txt in sorted(base.rglob("*.txt")):
        mp = txt.with_suffix(txt.suffix + ".metadata.json")
        if mp.exists():
            continue
        meta_done(txt, raw_root)
        prepared += 1

    print(f"\nPrepared {prepared} file(s). Next: python backend/scripts/run_corpus.py")


def meta_done(txt: Path, raw_root: Path):
    stype = infer_source_type(txt, raw_root)
    text = txt.read_text(encoding="utf-8", errors="ignore")
    lang = detect_language(text)
    # rich provenance from a harvester sidecar (<stem>.provenance.json), if present
    title, provenance = _title_from(txt), f"dropped:{txt.parent.name}"
    extra = {}
    prov_file = txt.parent / f"{txt.stem}.provenance.json"
    if prov_file.exists():
        import json
        p = json.loads(prov_file.read_text(encoding="utf-8"))
        title = p.get("title") or title
        provenance = p.get("source_url") or provenance
        extra = {"identifier": p.get("identifier"), "license": p.get("license")}
    write_metadata(txt, source_type=stype, title=title, language=lang,
                   provenance=provenance, extra=extra or None)
    print(f"  metadata: {txt.name}  [{stype} / {lang}]")


if __name__ == "__main__":
    main()
