"""Brief generation — the analytical core of Layer 2.

For one clustered Event: assemble a context block from the top-K member articles
(already DMK-tagged by Layer 1, each carrying its own Layer 0 verdict), ask GPT-4o
for the 3-part brief as JSON, then RE-VALIDATE the synthesized recommended frame
through Layer 0's ideology_check. The frame is the only outward-facing claim in the
brief; a misaligned or core-violating frame flips status to 'flagged' for review.

This validation is distinct from Layer 1's: Layer 1 checks source material; Layer 2
checks its OWN synthesis — a recommendation nobody made until Layer 2 made it.

Reliability mirrors Layer 0/1: hard per-call timeout, a retry, JSON-fence strip +
truncation salvage. generate_brief raises on unrecoverable model failure so the
pipeline can isolate and skip that one event.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from backend.common.config import settings
from backend.common.llm_clients import generate_json
from backend.common.vocab import POLICY_AREAS
from backend.layer0_ideology.ideology_check import ideology_check
from backend.layer1_ingestion.schema import _coerce_to_vocab
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .schema import Event, NarrativeBrief, make_event_id

log = logging.getLogger("layer2.narrative")


def _cfg() -> dict:
    return settings()["layer2"]["generation"]


def _context_block(event: Event) -> str:
    """Render the event's member articles + prior tags into the prompt context."""
    lines = [
        f"EVENT primary topic: {event.primary_topic}",
        f"Topics covered: {', '.join(event.topics) or '(none)'}",
        f"Salience: {event.salience}   Aggregate DMK relevance: {event.agg_relevance:.2f}",
        f"Time window: {event.window_start} .. {event.window_end}",
        f"Opposition beneficiary (from Layer 1): {', '.join(event.opposition_beneficiary) or 'none'}",
        f"Affected constituencies: {', '.join(event.constituency_tags) or '(none noted)'}",
        f"Sources: {', '.join(event.source_names)}",
        "",
        f"--- {len(event.members)} ARTICLE(S) IN THIS EVENT ---",
    ]
    for i, m in enumerate(event.members, 1):
        verdict = (m.ideology or {}).get("verdict", "n/a")
        body = (m.translated_text or m.raw_text or "")[:1500]
        lines += [
            f"\n[{i}] {m.source_name} | stance={m.dmk_stance} | salience={m.salience} "
            f"| prior_ideology={verdict}",
            f"    title: {m.title}",
            f"    text:  {body}",
        ]
    return "\n".join(lines)


def _salvage_json_object(raw: str) -> Optional[dict]:
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(raw[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _call_gpt(context_block: str, model_name: str, cfg: dict) -> tuple[dict, str]:
    """One generation call -> (parsed dict, model actually used). Tries the primary
    model, then cfg['fallback_model'] (e.g. Gemini when the OpenAI quota is exhausted).
    Raises on unrecoverable failure across all candidates."""
    return generate_json(SYSTEM_PROMPT, build_user_prompt(context_block), cfg, primary_model=model_name)


def _normalize_frame(raw) -> dict:
    """Coerce the model's recommended_frame into {'ta': str, 'en': str}."""
    if isinstance(raw, dict):
        return {"ta": str(raw.get("ta") or "").strip(), "en": str(raw.get("en") or "").strip()}
    if isinstance(raw, str):  # model returned a bare string — treat as the EN gloss
        return {"ta": "", "en": raw.strip()}
    return {"ta": "", "en": ""}


def generate_brief(event: Event, model: Optional[str] = None) -> NarrativeBrief:
    """Generate one validated/flagged NarrativeBrief for an event.
    Raises RuntimeError if the GPT call is unrecoverable (pipeline isolates it)."""
    cfg = _cfg()
    model_name = model or cfg["model"]
    data, model_used = _call_gpt(_context_block(event), model_name, cfg)

    frame = _normalize_frame(data.get("recommended_frame"))
    brief = NarrativeBrief(
        id=make_event_id(event.primary_topic, event.article_ids),
        primary_topic=event.primary_topic,
        topics=event.topics,
        article_ids=event.article_ids,
        source_names=event.source_names,
        n_articles=len(event.members),
        window_start=event.window_start,
        window_end=event.window_end,
        salience=event.salience,
        agg_relevance=event.agg_relevance,
        opposition_beneficiary=event.opposition_beneficiary,
        policy_areas=_coerce_to_vocab(data.get("policy_areas"), POLICY_AREAS, "policy_area", event.primary_topic)
        or event.policy_areas,
        constituency_tags=event.constituency_tags,
        significance=str(data.get("significance") or "").strip(),
        recommended_frame=frame,
        opposition_risk=str(data.get("opposition_risk") or "").strip(),
        generation_model=model_used,
        ideology_version=settings().get("ideology_version"),
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    # --- L2 -> L0 validation of the synthesized frame (the outward-facing claim) ---
    frame_text = frame["en"] or frame["ta"]
    if frame_text:
        try:
            brief.ideology = ideology_check(frame_text, topic_hint=event.primary_topic)
        except Exception as e:
            log.error("ideology_check failed for event %s: %s", brief.id, e)
            brief.ideology = {"error": str(e)}
    else:
        brief.ideology = {}
        log.warning("event %s produced an empty recommended frame", brief.id)

    # Fail-safe: a brief whose ideology check errored or never produced a verdict is
    # NOT validated — it's flagged for review. (An unrun gate must never read as passed.)
    ideo = brief.ideology or {}
    verdict = ideo.get("verdict")
    core_violated = bool(ideo.get("core_position_violated"))
    unvalidated = bool(ideo.get("error")) or verdict is None
    brief.status = "flagged" if (unvalidated or verdict == "misaligned" or core_violated) else "validated"
    return brief
