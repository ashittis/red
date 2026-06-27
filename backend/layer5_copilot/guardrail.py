"""Guardrail + Provenance Service (Phase 4) — the gate that makes "approved" mean something.

After a draft is generated (or on demand from the copilot's `cite_sources` action), this
pass:

  1. extracts the draft's factual CLAIMS and any QUOTATIONS (vs the leader's own framing);
  2. tries to RESOLVE each factual claim / quote to a source — corpus positions
     (Retrieval positioning mode) or news items (current mode);
  3. writes a Citation per flagged claim: resolved (with a source_ref) or unresolved.

Unresolved flagged claims then BLOCK the draft's transition to Approved (the invariant is
enforced in workflow.py / store.has_unresolved_flagged_claims). This is what R-GR-1/2/3
look like as code rather than policy:

  - own framing is legitimate and is NOT flagged (you may frame your side freely);
  - a factual assertion or an attributed quotation MUST trace to a source, or it stays
    unresolved and cannot reach Approved.

One LLM call does extraction + support-judgement together, fed the candidate source
passages (each carrying a source_ref id), so the model can only cite a real retrieved
source — it cannot invent a citation.
"""
from __future__ import annotations

import logging
from typing import Optional

from backend.common.config import settings
from backend.common.llm_clients import generate_json  # monkeypatched in tests

from . import retrieval, store
from .schema import Citation, Draft, make_citation_id

log = logging.getLogger("layer5.guardrail")

_SYSTEM = (
    "You are RED's provenance guardrail for a DMK leader's draft communication. Your job is "
    "to protect the leader from saying something unsourced under their name.\n"
    "Classify each substantive statement in the draft as one of:\n"
    "  - 'factual': an assertion of fact (an event, statistic, date, action by someone).\n"
    "  - 'quote': words attributed to a named person.\n"
    "  - 'framing': the leader's own opinion / positioning / rhetoric (NOT a checkable fact).\n"
    "Only 'factual' and 'quote' statements need a source. For each, decide whether ANY of "
    "the provided source passages supports it; if so, cite that passage's source_ref. NEVER "
    "invent a source_ref — use only ids that appear in the provided passages. Do not treat "
    "the leader's own framing as needing a source.\n"
    "Return ONLY a JSON object."
)


def _cfg() -> dict:
    return settings()["layer5"]["generation"]


def _draft_text(draft: Draft) -> str:
    """The reviewable prose of a draft — speech fields for a speech, or the brief fields for
    a research_brief — so claim extraction works for both draft types."""
    b = draft.body or {}
    parts = [b.get("speech_en_gloss") or "", b.get("speech_ta") or ""]
    parts += [f"{(p or {}).get('en','')}" for p in (b.get("talking_points") or [])]
    # research_brief fields
    parts += [b.get("history") or "", b.get("opposition_framing") or ""]
    for key in ("key_facts", "prior_positions"):
        v = b.get(key)
        if isinstance(v, list):
            parts += [str(x) for x in v]
    return "\n".join(p for p in parts if p).strip()


def _candidate_sources(topic: str, n: int = 6) -> list[dict]:
    """Corpus positions + news items that could support the draft's claims. Each carries a
    source_ref the model is allowed to cite."""
    srcs: list[dict] = []
    try:
        srcs += retrieval.positioning(topic, n=n)
    except Exception as e:
        log.warning("positioning retrieval failed in guardrail: %s", e)
    try:
        srcs += retrieval.current(topic=topic, n=n)
    except Exception as e:
        log.warning("current retrieval failed in guardrail: %s", e)
    return srcs


def _fmt_sources(srcs: list[dict]) -> str:
    lines = []
    for s in srcs:
        ref = s.get("source_ref") or s.get("id")
        text = s.get("position") or s.get("dmk_framing") or s.get("title") or ""
        origin = s.get("citation_source_type") or "corpus"
        lines.append(f"- source_ref={ref} ({origin}): {text}")
    return "\n".join(lines) or "(no candidate sources available)"


def run_guardrail(conn, draft: Draft, topic: Optional[str] = None) -> dict:
    """Extract claims, resolve to citations, persist them. Returns a summary
    {claims, resolved, unresolved}. Replaces any prior citations for this draft."""
    topic = topic or draft.primary_topic or ""
    text = _draft_text(draft)
    if not text:
        return {"claims": 0, "resolved": 0, "unresolved": 0}

    sources = _candidate_sources(topic)
    valid_refs = {(s.get("source_ref") or s.get("id")) for s in sources}
    src_type = {(s.get("source_ref") or s.get("id")): (s.get("citation_source_type") or "corpus")
                for s in sources}

    user = (
        f"Draft (review this):\n\"\"\"{text}\"\"\"\n\n"
        f"Candidate source passages:\n{_fmt_sources(sources)}\n\n"
        "Return JSON: {\"claims\": [{\"claim\": \"...\", \"type\": \"factual|quote|framing\", "
        "\"supported\": true|false, \"source_ref\": \"<id from the passages>\" | null}]}."
    )
    data, model = generate_json(_SYSTEM, user, _cfg())
    claims = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(claims, list):
        claims = []

    resolved = unresolved = flagged = 0
    seen: set[str] = set()
    # Clear prior citations for this draft so re-running is idempotent (not additive).
    # Commit immediately: if this pass writes no citations (e.g. everything is framing),
    # the clear must still stick — otherwise a stale flagged claim keeps blocking approval.
    conn.execute("DELETE FROM citations WHERE draft_id = ?", (draft.id,))
    conn.commit()

    for c in claims:
        if not isinstance(c, dict):
            continue
        ctype = (c.get("type") or "").lower()
        claim = (c.get("claim") or "").strip()
        if not claim or ctype == "framing":
            continue  # own framing is legitimate and not a provenance risk (R-GR-2)
        flagged += 1
        ref = c.get("source_ref")
        ok = bool(c.get("supported")) and ref in valid_refs  # model can't invent a ref
        cid = make_citation_id(draft.id, claim)
        if cid in seen:
            continue
        seen.add(cid)
        store.upsert_citation(conn, Citation(
            id=cid, draft_id=draft.id, claim_span=claim,
            source_type=src_type.get(ref, "news" if ctype == "quote" else "corpus"),
            source_ref=ref if ok else None, resolved=ok, flagged=True,
        ))
        if ok:
            resolved += 1
        else:
            unresolved += 1

    log.info("guardrail %s: %d flagged claims (%d resolved, %d unresolved) via %s",
             draft.id, flagged, resolved, unresolved, model)
    return {"claims": flagged, "resolved": resolved, "unresolved": unresolved}
