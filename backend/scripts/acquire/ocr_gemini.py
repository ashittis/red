#!/usr/bin/env python3
"""Step 0.5 — OCR a scanned Tamil/English PDF to UTF-8 text using Gemini vision.

Chosen over Tesseract for higher accuracy on Tamil typography. Renders each PDF
page to an image (pdf2image -> poppler) and asks Gemini to transcribe verbatim,
preserving Tamil script. ALWAYS manually spot-check a few pages — bad OCR
silently poisons downstream extraction.

  python scripts/acquire/ocr_gemini.py \
      --pdf data/raw/literature/nenjukku_needhi/vol1.pdf \
      --type literature --language ta \
      --title "Nenjukku Needhi Vol 1" --provenance "archive.org"
"""
import argparse
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.scripts.acquire.metadata import write_metadata  # noqa: E402

_OCR_PROMPT = (
    "Transcribe ALL text in this page image verbatim. Preserve the original "
    "language and script exactly (Tamil stays Tamil, do NOT translate). Keep "
    "paragraph breaks. Output only the transcribed text, no commentary."
)


def ocr_pdf(pdf_path: Path, dpi: int = 200, max_pages: int | None = None,
            start_page: int = 1) -> str:
    from google.genai import types
    from pdf2image import convert_from_path

    from backend.common.config import settings
    from backend.common.llm_clients import gemini_client  # Vertex-aware shared client

    client = gemini_client()
    # OCR is per-page transcription — use the fast primary extraction model (flash).
    model_name = settings()["extraction"]["model"]
    # Render ONLY the requested page range — rendering a whole 200+ page book into
    # memory (then slicing) blows up on large PDFs. first_page/last_page are 1-indexed.
    last = (start_page + max_pages - 1) if max_pages else None
    images = convert_from_path(str(pdf_path), dpi=dpi, first_page=start_page, last_page=last)

    cfg = types.GenerateContentConfig(
        # hard per-page timeout so a hung call can't freeze the whole OCR run
        http_options=types.HttpOptions(timeout=90000)
    )
    pages_text = []
    failed = []
    for i, img in enumerate(images, start_page):
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        page_text = None
        for attempt in range(3):  # per-page retry — a timed-out/hung page can't kill the run
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=[
                        _OCR_PROMPT,
                        types.Part.from_bytes(data=buf.getvalue(), mime_type="image/png"),
                    ],
                    config=cfg,
                )
                page_text = resp.text or ""
                break
            except Exception as e:
                print(f"  page {i} attempt {attempt + 1} failed ({type(e).__name__}); "
                      f"{'retrying' if attempt < 2 else 'SKIPPING'}")
        if page_text is None:
            failed.append(i)
            pages_text.append(f"[[OCR_FAILED page {i}]]")
            continue
        pages_text.append(page_text)
        print(f"  OCR page {i}/{start_page + len(images) - 1} ({len(page_text)} chars)")
    if failed:
        print(f"  WARNING: {len(failed)} page(s) failed OCR after retries: {failed}")
    return "\n\n".join(pages_text).strip()


def main():
    ap = argparse.ArgumentParser(description="Gemini vision OCR for scanned PDFs.")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--type", required=True, help="source_type")
    ap.add_argument("--language", required=True, choices=["ta", "en", "mixed"])
    ap.add_argument("--title", required=True)
    ap.add_argument("--provenance", required=True)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--start-page", type=int, default=1,
                    help="1-indexed page to start OCR from (skip cover/TOC)")
    ap.add_argument("--max-pages", type=int, default=None,
                    help="OCR only N pages from --start-page (start small to spot-check)")
    args = ap.parse_args()

    pdf_path = Path(args.pdf)
    text = ocr_pdf(pdf_path, dpi=args.dpi, max_pages=args.max_pages, start_page=args.start_page)
    txt_path = pdf_path.with_suffix(".txt")
    txt_path.write_text(text, encoding="utf-8")
    write_metadata(
        txt_path, source_type=args.type, title=args.title, language=args.language,
        provenance=args.provenance,
        extra={"ocr": "gemini-vision", "original_file": pdf_path.name},
    )
    print(f"  wrote {txt_path.name} ({len(text)} chars). SPOT-CHECK before extracting.")


if __name__ == "__main__":
    main()
