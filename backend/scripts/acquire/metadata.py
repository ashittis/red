"""Shared helper: write a sibling `<doc>.metadata.json` next to each acquired
raw document, capturing provenance for the Step 2 schema fields.

Per the processing rules: every document gets a metadata.json; Tamil originals
are preserved; literary sources never get merged with the manifesto corpus
(enforced by separate folders + source_type/authority here).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Optional

# source_type -> default authority (mirrors config/settings.yaml source_authority).
DEFAULT_AUTHORITY = {
    "manifesto": 1.0, "resolution": 1.0, "policy_doc": 1.0,
    "press_release": 0.9, "assembly_record": 0.8, "speech": 0.8,
    "leadership_archive": 0.8, "party_publication": 0.7,
    "foundational_ideology": 0.6, "archive": 0.6, "academic_reference": 0.5,
    "literature": 0.3, "media": 0.3,
}


def content_hash(path: str | Path) -> str:
    data = Path(path).read_bytes()
    return hashlib.sha256(data).hexdigest()


def write_metadata(
    doc_path: str | Path,
    *,
    source_type: str,
    title: str,
    language: str,
    provenance: str,
    date: Optional[str] = None,
    author: Optional[str] = None,
    extra: Optional[dict] = None,
) -> Path:
    doc_path = Path(doc_path)
    meta = {
        "title": title,
        "source_type": source_type,
        "source_authority": DEFAULT_AUTHORITY.get(source_type, 0.5),
        "language": language,          # ta / en / mixed
        "provenance": provenance,      # URL / archive / publication
        "date": date,
        "author": author,
        "content_hash": content_hash(doc_path),
        "raw_file": doc_path.name,
    }
    if extra:
        meta.update(extra)
    out = doc_path.with_suffix(doc_path.suffix + ".metadata.json")
    out.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
