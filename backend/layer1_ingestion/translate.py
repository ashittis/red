"""Translation pass — Tamil/mixed -> English, so every downstream engine works
off one consistent English representation.

English items short-circuit (no model call). For Tamil/mixed, Gemini does a
faithful, complete translation that PRESERVES named entities (politician /
constituency / party names) exactly — downstream enrichment keys off these, and
a "smoothed" name silently corrupts tagging.

Same reliability discipline as Layer 0 extraction: hard per-call timeout, a
retry, and skip-on-fail. On failure `translated_text` is left None; enrichment
falls back to the original text (Gemini is multilingual) rather than blocking.
"""
from __future__ import annotations

import logging
from typing import Optional

from backend.common.config import settings
from backend.common.llm_clients import gemini_client
from .schema import IngestedArticle

log = logging.getLogger("layer1.translate")

_TRANSLATE_SYSTEM = """You are a professional Tamil-to-English translator specializing \
in Tamil Nadu political news. Translate the given text into clear, faithful English.

Rules:
- Translate the FULL meaning completely and accurately — do not summarize or omit.
- PRESERVE every named entity exactly: politician names, party names (DMK, AIADMK,
  BJP, TVK, Congress), constituency/place names, scheme names, organisations.
- Preserve negations, attributions, and quoted statements precisely — do not soften
  or editorialize.
- Output ONLY the English translation as plain text. No notes, no preamble.
"""


def _cfg() -> dict:
    return settings()["layer1"]["translation"]


def translate_to_english(item: IngestedArticle, model: Optional[str] = None) -> IngestedArticle:
    """Set item.translated_text (mutates + returns item). status -> 'translated'."""
    cfg = _cfg()
    text = item.raw_text or ""

    # English passthrough — never spend a call translating English to English.
    if item.raw_language == "en":
        item.translated_text = text
        item.translation_model = "passthrough"
        item.status = "translated"
        return item

    body = text[: cfg.get("chunk_chars", 12000)] if cfg.get("chunk_chars") else text
    if len(text) > len(body):
        log.info("translation input for %s truncated to %d chars", item.id, len(body))

    item.translation_model = model or cfg["model"]
    item.translated_text = _gemini_translate(body, item.translation_model, cfg) or None
    if item.translated_text is None:
        log.warning("translation failed for %s — enrichment will use original text", item.id)
    item.status = "translated"
    return item


def _gemini_translate(text: str, model_name: str, cfg: dict) -> Optional[str]:
    from google.genai import types

    retries = cfg.get("retries", 1)
    for attempt in range(retries + 1):
        try:
            resp = gemini_client().models.generate_content(
                model=model_name,
                contents=text,
                config=types.GenerateContentConfig(
                    system_instruction=_TRANSLATE_SYSTEM,
                    temperature=cfg.get("temperature", 0.0),
                    max_output_tokens=cfg.get("max_output_tokens", 8192),
                    http_options=types.HttpOptions(
                        timeout=cfg.get("request_timeout_ms", 90000)),
                ),
            )
            out = (resp.text or "").strip()
            if out:
                return out
            log.warning("empty translation (attempt %d)", attempt + 1)
        except Exception as e:
            if attempt < retries:
                log.warning("translate attempt %d failed (%s) — retrying", attempt + 1, type(e).__name__)
            else:
                log.error("translation failed after %d attempts: %s", retries + 1, e)
    return None
