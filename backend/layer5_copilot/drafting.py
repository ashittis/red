"""Drafting Service (minimal, Phase 2) — the copilot's text actions over a draft body.

These are the `summarize / redraft / shorten / expand / change_tone / add_humor /
reframe` actions the side panel offers (R-CP-3). Each runs through the shared
`generate_json` client (GPT-4o primary, Gemini fallback — the same path L2/L3 use; no
new provider), so a copilot edit costs nothing new to operate and degrades the same way
the rest of the system does under an OpenAI quota block.

This module produces *text only*. It never writes draft state or creates versions — the
Orchestrator decides whether a result becomes a new Draft version (via the Workflow
Service). That separation keeps the approval gate un-bypassable (II.9 isolation).

The draft body mirrors the L3 LeaderBrief bundle (speech_ta / speech_en_gloss /
talking_points / what_not_to_say / positioning). Generation stays Tamil-first with an
English gloss so reviewers can read what changed.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from backend.common.config import settings
from backend.common.llm_clients import generate_json  # monkeypatched in tests

from . import guardrail, retrieval, store, timeline, workflow
from .schema import APPROVED, Draft, Projection, make_draft_root_id

log = logging.getLogger("layer5.drafting")


class FactCheckGateError(Exception):
    """Raised when a Parliament-ready draft is requested from a research brief that has not
    been reviewed+approved yet (R-GR-4: 'Parliament-ready' is a reviewed state, never a
    one-click output)."""

# Actions that REWRITE the speech and therefore must produce a new Draft version
# (R-CP-4). Each maps to a one-line instruction injected into the prompt.
MUTATING_ACTIONS: dict[str, str] = {
    "redraft": "Rewrite the speech afresh, keeping the same position and key points but improving flow and impact.",
    "shorten": "Tighten the speech to roughly two-thirds its length without dropping any substantive point.",
    "expand": "Develop the speech with more supporting argument and rhetorical texture, staying on message.",
    "change_tone": "Rewrite the speech in the requested tone (see params.tone), keeping the substance unchanged.",
    "add_humor": "Add light, dignified humour appropriate to the leader's voice; never at the cost of the core message. Keep it restrained.",
    "reframe": "Reframe the speech around the requested angle (see params.framing) while keeping every factual claim intact.",
}

# Read-only actions — they return text for the panel but do NOT create a version.
READ_ACTIONS: set[str] = {"summarize"}

ALL_ACTIONS: list[str] = list(MUTATING_ACTIONS) + sorted(READ_ACTIONS)

# Body keys the rewrite is allowed to return; anything else is ignored on merge.
_REWRITABLE_KEYS = ("speech_ta", "speech_en_gloss", "talking_points", "what_not_to_say")

_SYSTEM = (
    "You are RED's drafting copilot for a DMK leader's communications team. Post-2026 "
    "reality: the DMK is in OPPOSITION in Tamil Nadu; TVK (Vijay) governs. You assist a "
    "human reviewer — you propose, you never approve.\n"
    "Work in the leader's own Tamil voice; keep a faithful English gloss alongside.\n"
    "HARD RULES: do not invent facts, statistics, or events; do not fabricate or attribute "
    "any quotation to a real person; frame your own side's position freely but never "
    "manufacture an opponent's words. If you lack a source for a factual claim, soften it "
    "to the leader's own framing rather than asserting it as fact.\n"
    "Return ONLY a JSON object."
)


def _cfg() -> dict:
    return settings()["layer5"]["generation"]


def _fmt_body(body: dict) -> str:
    tp = body.get("talking_points") or []
    tp_lines = "; ".join(
        f"{(p or {}).get('ta','')} / {(p or {}).get('en','')}" for p in tp
    )
    return (
        f"positioning: {body.get('positioning','')}\n"
        f"speech_ta: {body.get('speech_ta','')}\n"
        f"speech_en_gloss: {body.get('speech_en_gloss','')}\n"
        f"talking_points (ta / en): {tp_lines}\n"
        f"what_not_to_say: {'; '.join(body.get('what_not_to_say') or [])}"
    )


def apply_action(body: dict, action: str, params: Optional[dict] = None) -> dict:
    """Run a MUTATING action and return a NEW body dict (the original is not changed).

    The model returns updated speech fields; we merge them over a copy of the current
    body so untouched fields (positioning, ideology provenance) carry forward."""
    if action not in MUTATING_ACTIONS:
        raise ValueError(f"{action!r} is not a mutating drafting action")
    params = params or {}
    instruction = MUTATING_ACTIONS[action]
    extra = ""
    if action == "change_tone" and params.get("tone"):
        extra = f"\nRequested tone: {params['tone']}"
    if action == "reframe" and params.get("framing"):
        extra = f"\nRequested framing angle: {params['framing']}"
    if action == "add_humor" and params.get("level"):
        extra = f"\nHumour level (0-1): {params['level']}"

    user = (
        f"Current draft:\n{_fmt_body(body)}\n\n"
        f"Task: {instruction}{extra}\n\n"
        "Return a JSON object with keys: speech_ta (Tamil), speech_en_gloss (English gloss), "
        "talking_points (array of {ta, en}), what_not_to_say (array of short English strings). "
        "Keep talking_points and what_not_to_say if you do not change them."
    )
    data, model = generate_json(_SYSTEM, user, _cfg())
    new_body = dict(body)
    for k in _REWRITABLE_KEYS:
        if k in data and data[k] not in (None, ""):
            new_body[k] = data[k]
    new_body["last_action"] = action
    new_body["last_action_model"] = model
    log.info("drafting action %s via %s", action, model)
    return new_body


def summarize(body: dict) -> str:
    """Read-only: a short English summary of the current draft for the panel."""
    user = (
        f"Summarize this draft for a reviewer in 2-3 plain English sentences. Do not add "
        f"new claims.\n\n{_fmt_body(body)}\n\nReturn JSON: {{\"summary\": \"...\"}}."
    )
    data, _ = generate_json(_SYSTEM, user, _cfg())
    return str(data.get("summary", "")).strip()


# --------------------------------------------------------------------------- #
# Full generation pipeline (Phase 4): research -> outline -> draft -> guardrail.
# Each stage is a separate, inspectable call (PRD II.6) so a reviewer can redirect
# cheaply at the outline before a full draft is paid for.
# --------------------------------------------------------------------------- #
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fmt_passages(passages: list[dict], kind: str) -> str:
    out = []
    for p in passages:
        if kind == "current":
            out.append(f"- {p.get('title','')} ({p.get('source_name','')}): {p.get('dmk_framing','')}")
        else:
            out.append(f"- {p.get('position','')} [{p.get('source_title','')}]")
    return "\n".join(out) or "(none)"


def _outline(topic: str, research: dict, projection: Optional[Projection],
             story: str = "") -> dict:
    """Cheap, reviewable structure before full drafting (PRD II.6 stage 2)."""
    proj = ""
    if projection:
        proj = (f"\nProjection — stance: {projection.stance}; tone: {projection.tone}; "
                f"framing: {projection.framing}; humor_level: {projection.humor_level}")
    story_block = f"\n{story}\n" if story else ""
    user = (
        f"Topic: {topic}{proj}\n{story_block}\n"
        f"Org positioning (stated stances, cite-able):\n{_fmt_passages(research.get('positioning', []), 'pos')}\n\n"
        f"Current developments:\n{_fmt_passages(research.get('current', []), 'current')}\n\n"
        "Produce a tight speech outline grounded in the positioning above. Do NOT introduce "
        "facts not present in the positioning or developments. Return JSON: "
        "{\"thesis\": \"...\", \"points\": [\"...\", \"...\"]}."
    )
    data, _ = generate_json(_SYSTEM, user, _cfg())
    return data if isinstance(data, dict) else {"thesis": "", "points": []}


def _expand(leader_id: str, topic: str, outline: dict, research: dict,
            projection: Optional[Projection], story: str = "") -> dict:
    """Expand the approved outline into the leader's Tamil voice (PRD II.6 stage 3)."""
    voice_ex = "\n".join(f"- {p.get('position','')}" for p in research.get("voice", [])) or "(none)"
    humor = f"\nHumour level (0-1, never default-on): {projection.humor_level}" if projection else ""
    story_block = f"\n{story}\n" if story else ""
    user = (
        f"Leader: {leader_id}. Topic: {topic}.\n{story_block}"
        f"Outline thesis: {outline.get('thesis','')}\n"
        f"Outline points: {'; '.join(outline.get('points', []))}\n\n"
        f"Voice exemplars (match this style, do NOT copy their facts):\n{voice_ex}\n\n"
        f"Org positioning (the only facts you may assert):\n{_fmt_passages(research.get('positioning', []), 'pos')}"
        f"{humor}\n\n"
        "Write the speech in the leader's Tamil voice with a faithful English gloss. Assert no "
        "fact absent from the positioning above; everything else is the leader's own framing. "
        "Return JSON: {\"positioning\": \"...\", \"speech_ta\": \"...\", \"speech_en_gloss\": \"...\", "
        "\"talking_points\": [{\"ta\": \"...\", \"en\": \"...\"}], \"what_not_to_say\": [\"...\"]}."
    )
    data, model = generate_json(_SYSTEM, user, _cfg())
    if not isinstance(data, dict):
        data = {}
    data["last_action_model"] = model
    return data


def generate_draft(
    conn, leader_id: str, topic: str, actor, projection: Optional[Projection] = None,
) -> Draft:
    """End-to-end: research (Retrieval, 3 modes) -> outline -> draft -> persist v1
    (Generated) -> guardrail/citation pass. Returns the persisted Draft (with citations
    written, so the approval gate already knows whether it can be approved)."""
    research = retrieval.research(leader_id, topic)
    story = timeline.format_story(timeline.story_context(conn, leader_id, topic))
    outline = _outline(topic, research, projection, story=story)
    body = _expand(leader_id, topic, outline, research, projection, story=story)

    at = _now()
    root = make_draft_root_id(f"gen||{leader_id}||{topic}||{at}")
    draft = Draft(
        id=root, leader_id=leader_id, primary_topic=topic, root_id=root, version=1,
        issue_id=(projection.issue_id if projection else None),
        projection_id=(projection.id if projection else None),
        type="speech", body=body, ai_assisted=True,
        created_by=getattr(actor, "id", None), created_at=at,
    )
    workflow.create_root(conn, draft, actor, reason=f"generated for topic {topic}")
    guardrail.run_guardrail(conn, draft, topic)
    return store.get_draft(conn, root)


# --------------------------------------------------------------------------- #
# Issue deep-research (Phase 6): a sourced brief is a FIRST-CLASS reviewable
# artifact, separate from the speech (PRD R-IS-2). It is a Draft with type
# 'research_brief', so it moves through the SAME review machine + guardrail and
# carries claim-level citations. The Parliament-ready speech (R-IS-3) can only be
# generated from a brief that has been reviewed+APPROVED — that approval IS the
# fact-check gate (R-GR-4).
# --------------------------------------------------------------------------- #
def _research_brief_body(topic: str, research: dict, story: str = "") -> dict:
    story_block = f"\n{story}\n" if story else ""
    user = (
        f"Topic: {topic}\n{story_block}\n"
        f"Org positioning (stated stances, cite-able):\n{_fmt_passages(research.get('positioning', []), 'pos')}\n\n"
        f"Current developments:\n{_fmt_passages(research.get('current', []), 'current')}\n\n"
        "Produce a deep-research brief for a reviewer. Assert no fact absent from the "
        "positioning / developments above. Return JSON: {\"history\": \"...\", "
        "\"key_facts\": [\"...\"], \"prior_positions\": [\"...\"], \"opposition_framing\": \"...\"}."
    )
    data, model = generate_json(_SYSTEM, user, _cfg())
    if not isinstance(data, dict):
        data = {}
    data["last_action_model"] = model
    return data


def generate_research_brief(conn, leader_id: str, topic: str, actor) -> Draft:
    """Produce a sourced deep-research brief (type='research_brief') that enters the review
    machine with claim-level citations. This is the artifact a reviewer fact-checks BEFORE
    any speech is drafted from it."""
    research = retrieval.research(leader_id, topic)
    story = timeline.format_story(timeline.story_context(conn, leader_id, topic))
    body = _research_brief_body(topic, research, story=story)
    at = _now()
    root = make_draft_root_id(f"research||{leader_id}||{topic}||{at}")
    draft = Draft(
        id=root, leader_id=leader_id, primary_topic=topic, root_id=root, version=1,
        type="research_brief", body=body, ai_assisted=True,
        created_by=getattr(actor, "id", None), created_at=at,
    )
    workflow.create_root(conn, draft, actor, reason=f"deep research on {topic}")
    guardrail.run_guardrail(conn, draft, topic)
    return store.get_draft(conn, root)


def _parliament_body(leader_id: str, brief: Draft, research: dict,
                     projection: Optional[Projection]) -> dict:
    b = brief.body or {}
    humor = f"\nHumour level (0-1, never default-on): {projection.humor_level}" if projection else ""
    user = (
        f"Leader: {leader_id}. Topic: {brief.primary_topic}.\n"
        f"APPROVED research brief (these facts are verified — you may rely on them):\n"
        f"  history: {b.get('history','')}\n"
        f"  key_facts: {'; '.join(b.get('key_facts', []))}\n"
        f"  prior_positions: {'; '.join(b.get('prior_positions', []))}\n"
        f"  opposition_framing: {b.get('opposition_framing','')}\n\n"
        f"Voice exemplars (match the style, not the facts):\n"
        + ("\n".join(f"- {p.get('position','')}" for p in research.get('voice', [])) or "(none)")
        + f"{humor}\n\n"
        "Write a Parliament-ready speech in the leader's Tamil voice with an English gloss. "
        "Use ONLY facts from the approved brief above. Return JSON: {\"positioning\": \"...\", "
        "\"speech_ta\": \"...\", \"speech_en_gloss\": \"...\", "
        "\"talking_points\": [{\"ta\": \"...\", \"en\": \"...\"}], \"what_not_to_say\": [\"...\"]}."
    )
    data, model = generate_json(_SYSTEM, user, _cfg())
    if not isinstance(data, dict):
        data = {}
    data["last_action_model"] = model
    return data


def generate_parliament_draft(
    conn, brief_id: str, actor, projection: Optional[Projection] = None,
) -> Draft:
    """Generate a Parliament-ready speech FROM an approved research brief (R-IS-3). Raises
    FactCheckGateError unless the brief is `Approved` — that human approval is the
    fact-check gate (R-GR-4). The new speech still re-runs the guardrail on its own text."""
    brief = store.get_draft(conn, brief_id)
    if brief is None or brief.type != "research_brief":
        raise FactCheckGateError(f"{brief_id!r} is not a research brief")
    if brief.state != APPROVED:
        raise FactCheckGateError(
            f"research brief must be Approved before a Parliament draft (state={brief.state})")

    research = retrieval.research(brief.leader_id, brief.primary_topic)
    body = _parliament_body(brief.leader_id, brief, research, projection)
    at = _now()
    root = make_draft_root_id(f"parliament||{brief_id}||{at}")
    draft = Draft(
        id=root, leader_id=brief.leader_id, primary_topic=brief.primary_topic, root_id=root,
        version=1, type="speech", source_brief_id=brief_id,
        issue_id=(projection.issue_id if projection else brief.issue_id),
        projection_id=(projection.id if projection else None),
        body=body, ai_assisted=True,
        created_by=getattr(actor, "id", None), created_at=at,
    )
    workflow.create_root(conn, draft, actor, reason=f"parliament draft from brief {brief_id}")
    guardrail.run_guardrail(conn, draft, brief.primary_topic)
    return store.get_draft(conn, root)
