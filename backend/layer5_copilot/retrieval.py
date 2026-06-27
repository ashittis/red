"""Retrieval Service (Phase 3) — the Layer-0 corpus + News store, split THREE ways.

The corpus is not one undifferentiated RAG blob (PRD II.7). The same vector store answers
three different questions, so we expose three retrievers with different source-type
filters and different return shapes:

  - voice(leader_id)      -> stylistic EXEMPLAR passages (how the leader / lineage speaks).
                             Returns style, not facts; used to ground drafting in a voice.
  - positioning(topic)    -> the org's STATED stances on a topic, each with a citation
                             (manifestos / resolutions / policy docs / assembly / speeches).
  - current(topic)        -> dated, sourced DEVELOPMENTS from the Layer 1 News store.

It reuses Layer 0's dual-collection ChromaDB query (English via OpenAI + multilingual via
local e5) exactly as ideology_check does — same quota-resilient degrade: if the OpenAI
embedding fails, we still retrieve from the local e5 collection. The News store is plain
Layer 1 SQLite, so `current` needs no embeddings at all.

Positioning passages carry `source_ref` + `source_type="corpus"` so a Phase-4 guardrail
pass can resolve a Citation straight from a retrieved position.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from backend.common.config import settings
from backend.common.llm_clients import embed_english, embed_multilingual
from backend.layer0_ideology.embed_store import get_chroma_client, get_collections
from backend.layer3_leader import profiles as l3_profiles
from backend.layer1_ingestion import store as l1_store

from . import store
from .schema import VoiceProfile, make_voice_profile_id

log = logging.getLogger("layer5.retrieval")

# Source types that carry VOICE (how something is said) vs POSITIONING (what is stated).
# Drawn from common.vocab.SOURCE_TYPES / settings.source_authority.
VOICE_SOURCE_TYPES = ["speech", "foundational_ideology", "literature", "party_publication"]
POSITIONING_SOURCE_TYPES = [
    "manifesto", "resolution", "policy_doc", "assembly_record", "press_release", "speech",
]


def _query_corpus(query_text: str, n_results: int, where: Optional[dict] = None) -> list[dict]:
    """Query BOTH corpus collections with an optional metadata `where` filter, merge,
    dedupe by id, sort by distance. Mirrors ideology_check._retrieve_relevant_positions
    (incl. its per-collection quota-fallback) but parameterized by filter."""
    en_col, multi_col = get_collections(get_chroma_client())
    merged: dict[str, dict] = {}
    for kind, col in (("english", en_col), ("multilingual", multi_col)):
        if col.count() == 0:
            continue
        try:
            qvec = (embed_english([query_text]) if kind == "english"
                    else embed_multilingual([query_text], is_query=True))
        except Exception as e:  # embedding provider down (e.g. OpenAI quota) — skip, don't fail
            log.warning("skipping %s collection — embedding failed: %s", kind, e)
            continue
        res = col.query(query_embeddings=qvec, n_results=n_results, where=where or None)
        ids = (res.get("ids") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        for i, _id in enumerate(ids):
            meta = metas[i] if i < len(metas) else {}
            dist = dists[i] if i < len(dists) else None
            hit = {
                "id": _id, "distance": dist,
                "topic": meta.get("topic"), "position": docs[i] if i < len(docs) else meta.get("position"),
                "strength": meta.get("strength"), "source_type": meta.get("source_type"),
                "source_title": meta.get("source_title"), "source_authority": meta.get("source_authority"),
                "speaker": meta.get("speaker"), "year": meta.get("year"),
            }
            prev = merged.get(_id)
            if prev is None or (dist is not None and (prev["distance"] is None or dist < prev["distance"])):
                merged[_id] = hit
    hits = list(merged.values())
    hits.sort(key=lambda h: (h["distance"] is None, h["distance"]))
    return hits[:n_results]


def _where_source_types(types: list[str]) -> dict:
    return {"source_type": {"$in": types}} if types else {}


def voice(leader_id: str, query: Optional[str] = None, n: int = 5) -> list[dict]:
    """Stylistic exemplar passages for grounding a draft in the leader's / lineage voice.

    The query is seeded from the leader's profile (name + signature phrases + focus) so we
    surface passages that sound like them; we filter to stylistic source types, NOT to
    facts. Returns exemplars tagged mode='voice'."""
    prof = l3_profiles.get_profile(leader_id)
    seed_bits = [leader_id]
    if prof is not None:
        style = prof.communication_style or {}
        seed_bits = [prof.name, *(style.get("signature_phrases") or []), *(prof.focus_areas or [])]
    seed = query or " ".join(b for b in seed_bits if b) or leader_id
    hits = _query_corpus(seed, n, where=_where_source_types(VOICE_SOURCE_TYPES))
    for h in hits:
        h["mode"] = "voice"
    return hits


def positioning(topic: str, query: Optional[str] = None, n: int = 5) -> list[dict]:
    """The org's stated stances on a topic, each shaped as a resolvable citation
    (source_ref = position id, source_type = 'corpus'). Tagged mode='positioning'."""
    seed = query or topic
    hits = _query_corpus(seed, n, where=_where_source_types(POSITIONING_SOURCE_TYPES))
    out = []
    for h in hits:
        out.append({
            **h, "mode": "positioning",
            # citation-resolution fields (consumed by the Phase-4 guardrail pass)
            "source_ref": h["id"], "citation_source_type": "corpus",
        })
    return out


def current(
    topic: Optional[str] = None, since: Optional[str] = None, n: int = 10,
    conn=None,
) -> list[dict]:
    """Dated, sourced developments from the Layer 1 News store. No embeddings — plain
    SQLite read of ready articles, filtered to those tagged with `topic`. Tagged
    mode='current'. Accepts an injected L1 connection (tests); else opens its own."""
    own = conn is None
    conn = conn or l1_store.connect()
    try:
        l1_store.init_db(conn)
        items = l1_store.load_ready_items(conn, since=since)
    finally:
        if own:
            conn.close()
    if topic:
        items = [a for a in items if topic in (a.topic_tags or [])]
    out = []
    for a in items[:n]:
        out.append({
            "mode": "current", "id": a.id, "title": a.title,
            "source_name": a.source_name, "url": a.url, "published_at": a.published_at,
            "dmk_framing": a.dmk_framing, "dmk_stance": a.dmk_stance,
            "topic_tags": a.topic_tags,
            # citation-resolution fields (news source)
            "source_ref": a.id, "citation_source_type": "news",
        })
    return out


def research(leader_id: str, topic: str, n: int = 5) -> dict:
    """Bundle all three modes for one (leader, topic) — the 'research' step the Phase-4
    drafting pipeline consumes before outlining."""
    return {
        "voice": voice(leader_id, n=n),
        "positioning": positioning(topic, n=n),
        "current": current(topic=topic, n=n),
    }


# --------------------------------------------------------------------------- #
# VoiceProfile builder (R-LD-3 — the profile is inspectable: "why it sounds this way")
# --------------------------------------------------------------------------- #
def build_voice_profile(copilot_conn, leader_id: str, n: int = 8) -> VoiceProfile:
    """Assemble a leader's VoiceProfile from corpus exemplars + their declared style, and
    persist it. `corpus_doc_ids` are the exemplar position ids; `style_features` keeps the
    declared style plus a few exemplar passages so a reviewer can see the basis."""
    prof = l3_profiles.get_profile(leader_id)
    exemplars = voice(leader_id, n=n)
    style = (prof.communication_style if prof else {}) or {}
    vp = VoiceProfile(
        id=make_voice_profile_id(leader_id),
        leader_id=leader_id,
        corpus_doc_ids=[h["id"] for h in exemplars],
        style_features={
            "tone": style.get("tone"),
            "language_mix": style.get("language_mix"),
            "signature_phrases": style.get("signature_phrases") or [],
            "avoids": style.get("avoids") or [],
            "exemplars": [
                {"id": h["id"], "position": h.get("position"), "source_title": h.get("source_title")}
                for h in exemplars[:5]
            ],
        },
        last_built=datetime.now(timezone.utc).isoformat(),
    )
    store.upsert_voice_profile(copilot_conn, vp)
    log.info("built voice profile for %s (%d exemplars)", leader_id, len(exemplars))
    return vp
