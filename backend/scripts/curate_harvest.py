#!/usr/bin/env python3
"""Quality gate for the archive.org harvest before ingestion.

Query-based harvesting is low-precision: it pulls film certificates, unrelated
theses, novels, other ideologues, and garbled-font Tamil OCR. This classifies each
harvested founders/literature .txt with Gemini and ACTS:
  - not relevant to the founder's Dravidian political/social ideology -> QUARANTINE
  - relevant but GARBLED text (broken font/OCR) -> fetch the archive PDF for Gemini
    re-OCR (via the provenance identifier), quarantine the garbled .txt
  - relevant + readable -> keep

Writes data/corpus/curation_log.csv. Run before prepare_drops + run_corpus.

  python backend/scripts/curate_harvest.py
"""
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.common.config import ROOT, settings  # noqa: E402
from backend.common.llm_clients import gemini_client  # noqa: E402

RAW = ROOT / "data" / "raw"
QUAR = RAW / "_quarantine"
DIRS = ["founders/periyar", "founders/annadurai", "founders/kalaignar",
        "literature/kalaignar", "literature/nenjukku_needhi", "literature/kuraloviyam"]

_PROMPT = """You are screening a document for a Dravidian-movement ideology corpus.
The folder implies it should be a primary writing, speech, essay, or book BY or a
substantive work ABOUT the political/social ideology of: {who}.

Given the text excerpt, return ONLY JSON:
{{"relevant": true/false, "quality": "ok" or "garbled", "category": "<short>"}}

- relevant=false if it is: a film/CBFC certificate, an unrelated academic thesis
  (math/science/education-database like ERIC/EDRS), a novel by another author, a
  work about a DIFFERENT person/ideology (e.g. LTTE/Anton Balasingam, foreign
  national self-respect essays), or otherwise NOT about {who}'s Dravidian ideology.
- quality="garbled" if the Tamil/text is broken-font OCR gibberish (random Latin
  letters, symbols, no readable words); "ok" if readable Tamil or English.
Excerpt:
\"\"\"{excerpt}\"\"\""""

WHO = {
    "founders/periyar": "Periyar E.V. Ramasamy (self-respect, rationalism, anti-caste)",
    "founders/annadurai": "C.N. Annadurai (Arignar Anna; Dravidian politics, essays, plays)",
    "founders/kalaignar": "M. Karunanidhi (Kalaignar; DMK politics, speeches, writings)",
    "literature/kalaignar": "M. Karunanidhi (Kalaignar; literary works)",
    "literature/nenjukku_needhi": "M. Karunanidhi (Nenjukku Needhi)",
    "literature/kuraloviyam": "M. Karunanidhi (Kuraloviyam)",
}


def classify(excerpt: str, who: str) -> dict:
    from google.genai import types
    cfg = settings()["extraction"]
    try:
        r = gemini_client().models.generate_content(
            model=cfg["model"],
            contents=_PROMPT.format(who=who, excerpt=excerpt[:3000]),
            config=types.GenerateContentConfig(
                temperature=0, max_output_tokens=4096,
                response_mime_type="application/json",
                http_options=types.HttpOptions(timeout=90000)),
        )
        return json.loads(r.text)
    except Exception as e:
        return {"relevant": True, "quality": "ok", "category": f"classify_error:{type(e).__name__}"}


def fetch_pdf(identifier: str, dest: Path) -> bool:
    import requests
    for t in range(3):
        try:
            m = requests.get(f"https://archive.org/metadata/{identifier}", timeout=40).json()
            pdfs = [f for f in m.get("files", []) if f["name"].lower().endswith(".pdf")]
            if not pdfs:
                return False
            pdfs.sort(key=lambda f: int(f.get("size", "0") or 0))
            fn = pdfs[0]["name"]
            import urllib.parse
            url = f"https://archive.org/download/{identifier}/{urllib.parse.quote(fn)}"
            data = requests.get(url, timeout=300).content
            dest.write_bytes(data)
            return True
        except Exception:
            time.sleep(3 * (t + 1))
    return False


def main():
    QUAR.mkdir(parents=True, exist_ok=True)
    out_dir = ROOT / "data" / "corpus"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    kept = quarantined = reocr = 0

    for d in DIRS:
        folder = RAW / d
        if not folder.exists():
            continue
        who = WHO.get(d, "Dravidian movement")
        for txt in sorted(folder.glob("*.txt")):
            if txt.name.endswith(".metadata.json"):
                continue
            text = txt.read_text(encoding="utf-8", errors="ignore")
            verdict = classify(text, who)
            rel = bool(verdict.get("relevant", True))
            qual = verdict.get("quality", "ok")
            stem = txt.stem
            prov = folder / f"{stem}.provenance.json"
            identifier = None
            if prov.exists():
                identifier = json.loads(prov.read_text(encoding="utf-8")).get("identifier")

            if not rel:
                # quarantine the doc + sidecars
                for p in folder.glob(f"{stem}.*"):
                    p.rename(QUAR / p.name)
                quarantined += 1
                action = "quarantine_irrelevant"
            elif qual == "garbled":
                ok = False
                if identifier:
                    ok = fetch_pdf(identifier, folder / f"{stem}.pdf")
                # remove the garbled txt (PDF will be OCR'd by prepare_drops)
                txt.rename(QUAR / f"{stem}.garbled.txt")
                reocr += 1
                action = "reocr_pdf" if ok else "garbled_no_pdf"
            else:
                kept += 1
                action = "keep"
            rows.append({"dir": d, "file": stem, "relevant": rel, "quality": qual,
                         "category": verdict.get("category", ""), "action": action})
            print(f"  [{action:18}] {d}/{stem[:40]}")
            time.sleep(0.5)

    with open(out_dir / "curation_log.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["dir", "file", "relevant", "quality", "category", "action"])
        w.writeheader(); w.writerows(rows)
    print(f"\nKept {kept}, quarantined {quarantined}, re-OCR queued {reocr}. "
          f"Log: data/corpus/curation_log.csv")


if __name__ == "__main__":
    main()
