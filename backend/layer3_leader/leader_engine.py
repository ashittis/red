"""Leader output generation — the analytical core of Layer 3.

For one (NarrativeBrief x LeaderProfile) pairing: build a context block, ask GPT-4o
for the per-leader bundle as JSON, coerce to the closed vocab / fixed shapes, then
RE-VALIDATE the synthesized speech through Layer 0's ideology_check. The speech is
the outward-facing public utterance — a misaligned or core-violating speech flips
status to 'flagged' for human review (mirrors Layer 2 validating its frame).

Reliability mirrors Layer 0/1/2: hard per-call timeout, a retry, JSON-fence strip +
truncated-object salvage. generate_leader_brief raises on unrecoverable model failure
so the pipeline can isolate and skip that one pairing.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from backend.common.config import settings
from backend.common.llm_clients import generate_json
from backend.common.vocab import POLICY_AREAS
from backend.layer0_ideology.ideology_check import ideology_check
from backend.layer1_ingestion.schema import _coerce_to_vocab
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .schema import LeaderBrief, LeaderProfile, make_leader_brief_id

if TYPE_CHECKING:
    from backend.layer2_narrative.schema import NarrativeBrief

log = logging.getLogger("layer3.leader_engine")


def _gen_cfg() -> dict:
    return settings()["layer3"]["generation"]


def _speech_cfg() -> dict:
    return settings()["layer3"]["speech"]


def _salvage_json_object(raw: str) -> Optional[dict]:
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(raw[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _call_gpt(brief: "NarrativeBrief", profile: LeaderProfile, model_name: str, cfg: dict) -> tuple[dict, str]:
    """One generation call -> (parsed dict, model actually used). Tries the primary
    model, then cfg['fallback_model'] (e.g. Gemini when the OpenAI quota is exhausted).
    Raises on unrecoverable failure across all candidates."""
    sc = _speech_cfg()
    user_prompt = build_user_prompt(
        brief, profile,
        n_talking_points=sc.get("n_talking_points", 5),
        n_what_not_to_say=sc.get("n_what_not_to_say", 2),
        target_words=sc.get("target_words", 300),
    )
    return generate_json(SYSTEM_PROMPT, user_prompt, cfg, primary_model=model_name)


def _normalize_talking_points(raw, n: int) -> list[dict]:
    """Coerce to a list of {'ta','en'} dicts, padded/truncated to n entries."""
    out: list[dict] = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                out.append({"ta": str(item.get("ta") or "").strip(),
                            "en": str(item.get("en") or "").strip()})
            elif isinstance(item, str):  # model returned a bare line -> treat as EN
                out.append({"ta": "", "en": item.strip()})
    return out[:n]


def _normalize_str_list(raw, n: int) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(x).strip() for x in raw if str(x).strip()][:n]


def generate_leader_brief(
    brief: "NarrativeBrief", profile: LeaderProfile, model: Optional[str] = None,
) -> LeaderBrief:
    """Generate one validated/flagged LeaderBrief for a (brief x leader) pairing.
    Raises RuntimeError if the GPT call is unrecoverable (pipeline isolates it)."""
    cfg = _gen_cfg()
    sc = _speech_cfg()
    model_name = model or cfg["model"]
    data, model_used = _call_gpt(brief, profile, model_name, cfg)

    lb = LeaderBrief(
        id=make_leader_brief_id(brief.id, profile.leader_id),
        brief_id=brief.id,
        leader_id=profile.leader_id,
        leader_name=profile.name,
        primary_topic=brief.primary_topic,
        topics=brief.topics,
        salience=brief.salience,
        policy_areas=_coerce_to_vocab(data.get("policy_areas"), POLICY_AREAS, "policy_area", profile.leader_id)
        or brief.policy_areas,
        constituency_tags=brief.constituency_tags,
        opposition_beneficiary=brief.opposition_beneficiary,
        positioning=str(data.get("positioning") or "").strip(),
        speech_ta=str(data.get("speech_ta") or "").strip(),
        speech_en_gloss=str(data.get("speech_en_gloss") or "").strip(),
        talking_points=_normalize_talking_points(data.get("talking_points"), sc.get("n_talking_points", 5)),
        what_not_to_say=_normalize_str_list(data.get("what_not_to_say"), sc.get("n_what_not_to_say", 2)),
        generation_model=model_used,
        ideology_version=settings().get("ideology_version"),
        source_brief_status=brief.status,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    # --- L3 -> L0 validation of the synthesized speech (the outward-facing utterance) ---
    speech_text = lb.speech_en_gloss or lb.speech_ta
    if speech_text:
        try:
            lb.ideology = ideology_check(speech_text, topic_hint=brief.primary_topic)
        except Exception as e:
            log.error("ideology_check failed for leader-brief %s: %s", lb.id, e)
            lb.ideology = {"error": str(e)}
    else:
        lb.ideology = {}
        log.warning("leader-brief %s produced an empty speech", lb.id)

    # Fail-safe: a speech whose ideology check errored or never produced a verdict is
    # NOT validated — it's flagged for review. (An unrun gate must never read as passed.)
    ideo = lb.ideology or {}
    verdict = ideo.get("verdict")
    core_violated = bool(ideo.get("core_position_violated"))
    unvalidated = bool(ideo.get("error")) or verdict is None
    lb.status = "flagged" if (unvalidated or verdict == "misaligned" or core_violated) else "validated"
    return lb
