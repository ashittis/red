#!/usr/bin/env python3
"""Step 0.5 — download a public document (PDF/HTML) into the right tier folder,
extract its text to UTF-8, and write a metadata.json.

Used for the AUTO-RETRIEVED easy items (manifestos, ECI constitution, DIPR
press releases). For scanned/image PDFs use ocr_gemini.py instead; for
video/audio use transcribe.py.

  python scripts/acquire/download.py \
      --url https://example.org/dmk_manifesto_2024.pdf \
      --dest data/raw/manifestos --type manifesto --language en \
      --title "DMK Manifesto 2024" --provenance "dmk.in"
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.scripts.acquire.metadata import write_metadata  # noqa: E402


def _download(url: str, dest_path: Path) -> None:
    import requests

    headers = {"User-Agent": "RED-Layer0/0.1"}
    try:
        r = requests.get(url, timeout=60, headers=headers)
    except requests.exceptions.SSLError:
        # Many Indian govt sites ship an incomplete cert chain. These are PUBLIC
        # documents, so fall back to unverified TLS with a loud warning.
        print(f"  WARNING: SSL verification failed for {url} — retrying unverified "
              f"(public govt doc). Verify provenance manually.")
        import urllib3
        urllib3.disable_warnings()
        r = requests.get(url, timeout=60, headers=headers, verify=False)
    r.raise_for_status()
    dest_path.write_bytes(r.content)


def _pdf_to_text(pdf_path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    parts = [(page.extract_text() or "") for page in reader.pages]
    return "\n\n".join(parts).strip()


def _html_to_text(html_path: Path) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    return soup.get_text("\n", strip=True)


def main():
    ap = argparse.ArgumentParser(description="Download + extract text + write metadata.")
    ap.add_argument("--url", required=True)
    ap.add_argument("--dest", required=True, help="destination tier folder")
    ap.add_argument("--type", required=True, help="source_type")
    ap.add_argument("--language", required=True, choices=["ta", "en", "mixed"])
    ap.add_argument("--title", required=True)
    ap.add_argument("--provenance", required=True)
    ap.add_argument("--date", default=None)
    ap.add_argument("--author", default=None)
    args = ap.parse_args()

    dest_dir = Path(args.dest)
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = args.url.split("/")[-1].split("?")[0] or "download"
    raw_path = dest_dir / name
    print(f"Downloading {args.url} -> {raw_path}")
    _download(args.url, raw_path)

    # Detect type by MAGIC BYTES, not URL suffix — blob URLs often have no
    # extension, and guessing from the URL silently writes raw PDF bytes as text.
    head = raw_path.read_bytes()[:1024]
    is_pdf = head.startswith(b"%PDF")
    looks_html = b"<html" in head[:512].lower() or b"<!doctype html" in head[:512].lower()

    if is_pdf:
        # ensure a .pdf path so the OCR fallback can be pointed at it
        if raw_path.suffix.lower() != ".pdf":
            pdf_path = raw_path.with_suffix(raw_path.suffix + ".pdf")
            raw_path.rename(pdf_path)
            raw_path = pdf_path
        text = _pdf_to_text(raw_path)
        if len(text) < 50:
            print("WARNING: little/no text extracted — likely a SCANNED PDF. "
                  f"Use: scripts/acquire/ocr_gemini.py --pdf {raw_path}")
    elif raw_path.suffix.lower() in (".html", ".htm") or looks_html:
        text = _html_to_text(raw_path)
    else:
        text = raw_path.read_text(encoding="utf-8", errors="ignore")

    txt_path = raw_path.with_suffix(".txt")
    txt_path.write_text(text, encoding="utf-8")
    write_metadata(
        txt_path, source_type=args.type, title=args.title, language=args.language,
        provenance=args.provenance, date=args.date, author=args.author,
        extra={"original_file": raw_path.name},
    )
    print(f"  wrote {txt_path.name} ({len(text)} chars) + metadata.json")


if __name__ == "__main__":
    main()
