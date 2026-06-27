"""DMK-aware enrichment — the step that makes Layer 1 more than generic ingestion.

For each (canonical, translated) article, one Gemini call produces structured
DMK metadata using the SAME closed vocabularies as Layer 0, so Layer 1 tags stay
queryable against Layer 0 positions:
  - policy_areas  : subset of common.vocab.POLICY_AREAS  (coerced; invented tags dropped)
  - topic_tags    : free-form subjects normalized onto config/topics.yaml via normalize_topic
  - dmk_stance    : opportunity | neutral | risk
  - salience      : high | general
  - dmk_relevance_score : 0..1 noise gate (below threshold -> not handed to Layer 2)
  - opposition_beneficiary, constituency_tags, relevant_leader, dmk_framing

Then the Layer 1 -> Layer 0 hand-off: if the item clears the relevance threshold
AND at least one topic resolved, call ideology_check() on the proposed DMK framing
and stash the full verdict in item.ideology. This is precomputed context, not a
gate — Layer 2 starts already knowing whether the item touches a core DMK position.

Reliability mirrors Layer 0 extraction: hard per-call timeout, retry, JSON-fence
strip + truncation salvage. enrich_item raises on unrecoverable model failure so
the pipeline can isolate and skip that one item.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from backend.common.config import settings
from backend.common.llm_clients import gemini_client, strip_json_fence
from backend.common.vocab import POLICY_AREAS
from backend.layer0_ideology.ideology_check import ideology_check
from backend.layer0_ideology.topics import normalize_topic
from .schema import (
    DMK_STANCES, OPPOSITION_ENTITIES, SALIENCE_LEVELS,
    IngestedArticle, _coerce_one, _coerce_to_vocab,
)

log = logging.getLogger("layer1.enrich")

_ENRICH_SYSTEM = """You are a senior political-intelligence analyst for DMK (Dravida \
Munnetra Kazhagam), the ruling party of Tamil Nadu. You read a news item and tag it with \
structured DMK-specific metadata. It is now 2026; the opposition landscape is AIADMK, BJP, \
and TVK (actor Vijay's party).

Return ONLY a JSON object with EXACTLY these keys:
- "dmk_relevance_score": float 0..1. How directly does this touch DMK, its leaders, its
  policies/schemes, its constituencies, or its political opponents? 0 = unrelated (e.g.
  sports, generic crime), 1 = squarely about DMK politics. Be discriminating.
- "dmk_stance": one of "opportunity" | "neutral" | "risk" — for DMK politically.
- "salience": "high" if it touches a Dravidian-movement core theme (Tamil language /
  anti-Hindi-imposition, state autonomy/federalism, social justice/reservation/anti-caste,
  secularism/rationalism) or a major leader; otherwise "general".
- "policy_areas": a list drawn ONLY from this fixed vocabulary: {policy_areas}. Use [] if
  none apply. Never invent tags outside this list.
- "topics": a list of short free-form subject labels for this item (e.g. "neet_exemption",
  "cauvery_water", "language_policy"). These will be normalized to a canonical ontology.
- "opposition_beneficiary": a list drawn ONLY from {opposition}. Which opponent (if any)
  gains from this item. Use ["none"] if none benefit.
- "constituency_tags": list of specific Tamil Nadu constituency or place names mentioned or
  clearly implicated. [] if none.
- "relevant_leader": the single DMK leader whose portfolio/constituency this most concerns
  (e.g. "M.K. Stalin", "Udhayanidhi Stalin"), or null.
- "dmk_framing": ONE sentence stating how DMK should publicly frame/position on this item —
  the proposed DMK communication. This is what gets ideology-checked, so make it a concrete
  DMK stance, not a summary.

Output the JSON object and nothing else.
"""


def _cfg() -> dict:
    return settings()["layer1"]["enrichment"]


def _salvage_json_object(raw: str) -> Optional[dict]:
    """Recover a JSON object from truncated output: take from the first '{' to the
    last '}' and try to parse. Best-effort; returns None if still unparseable."""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(raw[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _call_gemini(text: str, model_name: str, cfg: dict) -> dict:
    """One enrichment call -> parsed dict. Raises on unrecoverable failure."""
    from google.genai import types

    system = _ENRICH_SYSTEM.format(
        policy_areas=", ".join(POLICY_AREAS),
        opposition=", ".join(OPPOSITION_ENTITIES),
    )
    retries = cfg.get("retries", 1)
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            resp = gemini_client().models.generate_content(
                model=model_name,
                contents=text,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=cfg.get("temperature", 0.1),
                    max_output_tokens=cfg.get("max_output_tokens", 4096),
                    response_mime_type="application/json",
                    http_options=types.HttpOptions(
                        timeout=cfg.get("request_timeout_ms", 90000)),
                ),
            )
            raw = strip_json_fence(resp.text or "")
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                data = _salvage_json_object(raw)
                if data is None:
                    raise ValueError(f"unparseable enrichment JSON: {raw[:200]}…")
                log.warning("recovered enrichment object from truncated JSON")
            if not isinstance(data, dict):
                raise ValueError(f"expected JSON object, got {type(data).__name__}")
            return data
        except Exception as e:
            last_err = e
            if attempt < retries:
                log.warning("enrich attempt %d failed (%s) — retrying", attempt + 1, type(e).__name__)
            else:
                log.error("enrichment failed after %d attempts: %s", retries + 1, e)
    raise RuntimeError(f"enrichment Gemini call failed: {last_err}")


def _clamp01(v) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return 0.0


def enrich_item(item: IngestedArticle, model: Optional[str] = None) -> IngestedArticle:
    """Enrich one article (mutates + returns). Calls ideology_check() when the
    relevance gate passes. Raises RuntimeError if the Gemini call is unrecoverable."""
    cfg = _cfg()
    model_name = model or cfg["model"]
    threshold = float(cfg.get("dmk_relevance_threshold", 0.5))
    # Enrich the English representation; fall back to original text if translation failed.
    text = (item.translated_text or item.raw_text or "")[: cfg.get("chunk_chars", 12000)]

    data = _call_gemini(text, model_name, cfg)  # raises on hard failure

    item.dmk_relevance_score = _clamp01(data.get("dmk_relevance_score"))
    item.dmk_stance = _coerce_one(data.get("dmk_stance"), DMK_STANCES, "neutral")
    item.salience = _coerce_one(data.get("salience"), SALIENCE_LEVELS, "general")
    item.policy_areas = _coerce_to_vocab(data.get("policy_areas"), POLICY_AREAS, "policy_area", item.id)
    opp = _coerce_to_vocab(data.get("opposition_beneficiary"), OPPOSITION_ENTITIES, "opposition", item.id)
    item.opposition_beneficiary = opp or ["none"]
    item.constituency_tags = [str(c).strip() for c in (data.get("constituency_tags") or []) if str(c).strip()]
    item.relevant_leader = (data.get("relevant_leader") or None)
    item.dmk_framing = (data.get("dmk_framing") or "").strip() or None

    # Normalize free-form topics onto the shared canonical ontology.
    matched, unmatched = [], []
    for raw_topic in (data.get("topics") or []):
        if not str(raw_topic).strip():
            continue
        topic, ok = normalize_topic(str(raw_topic))
        (matched if ok else unmatched).append(topic)
    item.topic_tags = list(dict.fromkeys(matched))        # dedup, keep order
    item.topics_unmatched = list(dict.fromkeys(unmatched))

    item.enrichment_model = model_name
    item.ideology_version = settings().get("ideology_version")
    item.enriched_at = datetime.now(timezone.utc).isoformat()

    # --- Layer 1 -> Layer 0 hand-off ---
    # Gate on relevance only (the noise filter); ideology-check every relevant
    # item's DMK framing per the brief. A resolved canonical topic, when present,
    # sharpens retrieval via topic_hint, but is NOT required — many genuinely
    # DMK-relevant strategy stories carry no policy-ontology topic, yet their
    # framing still deserves an alignment check.
    if item.dmk_relevance_score >= threshold:
        framing = item.dmk_framing or item.translated_text or item.raw_text
        topic_hint = item.topic_tags[0] if item.topic_tags else None
        try:
            item.ideology = ideology_check(framing, topic_hint=topic_hint)
        except Exception as e:
            log.error("ideology_check failed for %s: %s", item.id, e)
            item.ideology = {"error": str(e)}
        item.status = "ready"
    else:
        item.ideology = {}
        item.status = "filtered"  # below threshold — kept for audit, not handed downstream
    return item
