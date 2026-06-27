"""Manual / field-intel fetcher — the simplest fetcher, built first.

Reads analyst-submitted items from local JSON (no network, no scraping
fragility), so the rest of the pipeline (dedup -> translate -> enrich -> store)
can be validated on controlled input before any live source is wired.

Input: JSON file(s) under `data/ingested/manual/` (override via the source
registry's `input_path`). Each file is one object or a list of objects:
  {
    "text": "...",                 # required — the intel body
    "title": "...",                # optional (defaults to a slice of text)
    "url": "...",                  # optional; a synthetic manual:// id is used if absent
    "language": "ta|en|mixed",     # optional (defaults to the source language)
    "location": "Chepauk",         # optional -> kept in the title trail
    "submitted_by": "analyst",     # optional
    "timestamp": "2026-06-23T..."  # optional -> published_at
  }
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from backend.common.config import ROOT
from ..schema import (
    IngestedArticle, RAW_LANGUAGES, content_hash, make_article_id,
)
from .base import Fetcher

log = logging.getLogger("layer1.fetch.manual")

_DEFAULT_DIR = "data/ingested/manual"


class ManualIntelFetcher(Fetcher):
    def _input_dir(self) -> Path:
        rel = self.source.get("input_path") or _DEFAULT_DIR
        return (ROOT / rel) if not Path(rel).is_absolute() else Path(rel)

    def fetch(self, since: Optional[datetime] = None) -> list[IngestedArticle]:
        now = datetime.now(timezone.utc).isoformat()
        directory = self._input_dir()
        if not directory.exists():
            log.info("manual intel dir %s does not exist — no items", directory)
            return []

        items: list[IngestedArticle] = []
        for jf in sorted(directory.glob("*.json")):
            try:
                payload = json.loads(jf.read_text(encoding="utf-8"))
            except Exception as e:  # one bad file never kills the batch
                log.error("skipping unreadable manual file %s: %s", jf.name, e)
                continue
            records = payload if isinstance(payload, list) else [payload]
            for rec in records:
                art = self._to_article(rec, jf.name, now)
                if art is not None and self._after(art, since):
                    items.append(art)
        log.info("manual intel: %d item(s) from %s", len(items), directory)
        return items

    def _to_article(self, rec: Any, fname: str, now: str) -> Optional[IngestedArticle]:
        if not isinstance(rec, dict):
            log.warning("skipping non-dict record in %s", fname)
            return None
        text = (rec.get("text") or "").strip()
        if not text:
            log.warning("skipping manual record with no text in %s", fname)
            return None
        title = (rec.get("title") or text[:80]).strip()
        loc = (rec.get("location") or "").strip()
        if loc:
            title = f"[{loc}] {title}"
        lang = rec.get("language") if rec.get("language") in RAW_LANGUAGES else self.language
        # No URL for field intel -> synthesize a stable manual:// identifier from content.
        url = rec.get("url") or f"manual://{self.source_id}/{content_hash(title, text)[:16]}"
        return IngestedArticle(
            id=make_article_id(url),
            source_id=self.source_id, source_name=self.source_name,
            source_type=self.source_type, title=title, raw_text=text,
            raw_language=lang, content_hash=content_hash(title, text),
            fetched_at=now, url=url, published_at=rec.get("timestamp"),
            status="raw",
        )

    @staticmethod
    def _after(art: IngestedArticle, since: Optional[datetime]) -> bool:
        if since is None or not art.published_at:
            return True
        try:
            return datetime.fromisoformat(art.published_at) >= since
        except ValueError:
            return True
