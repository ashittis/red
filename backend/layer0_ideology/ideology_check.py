"""Layer 0 Step 6 — the function every other RED layer calls. The Phase 0
deliverable.

ideology_check(text) -> verdict. Retrieves the most relevant historical DMK
positions from BOTH vector collections, then asks the alignment judge (GPT-4o)
whether the proposed text is consistent with them. Holds the layer-specific
judge prompt; uses the shared OpenAI client + embedding functions.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Optional

from backend.common.config import settings
from backend.common.llm_clients import embed_english, embed_multilingual, generate_json
from .embed_store import get_chroma_client, get_collections

log = logging.getLogger("layer0.ideology_check")

_JUDGE_SYSTEM = (
    "You are an expert on DMK's 75-year ideology and political history "
    "(Dravidian movement, Periyar's rationalism, Anna, Kalaignar, M.K. Stalin's "
    "governance). You judge whether a proposed communication aligns with DMK's "
    "documented positions."
)


def judge_alignment(
    proposed_text: str, retrieved_positions: list[dict], model: Optional[str] = None
) -> dict:
    """Judge a proposed text against retrieved historical positions → verdict dict."""
    cfg = settings()["validation"]
    model_name = model or cfg["model"]
    user = f"""Retrieved historical DMK positions (JSON):
{json.dumps(retrieved_positions, ensure_ascii=False, indent=2)}

Proposed communication:
\"\"\"{proposed_text}\"\"\"

Assess alignment with DMK's documented positions. If NOTHING retrieved is actually
relevant to the proposed text, say so honestly in the explanation and default to
"aligned" rather than forcing a judgment against irrelevant context.

Return ONLY a JSON object with keys:
  "verdict": "aligned" | "partially_aligned" | "misaligned",
  "confidence": number between 0 and 1,
  "conflicting_position_id": the id of the contradicted position, or null,
  "explanation": 1-2 sentences; if misaligned, NAME the specific position contradicted,
  "core_position_violated": true only if a position with strength "core" is contradicted.
"""
    # Route through the shared helper so the judge auto-falls back to Gemini when the
    # OpenAI quota is exhausted (validation.fallback_model). Returns which model judged.
    verdict, judge_model = generate_json(_JUDGE_SYSTEM, user, cfg, primary_model=model_name)
    verdict["judge_model"] = judge_model
    return verdict


def _results_to_dicts(res) -> list[dict]:
    out = []
    ids = (res.get("ids") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    for i, _id in enumerate(ids):
        meta = metas[i] if i < len(metas) else {}
        out.append({
            "id": _id,
            "distance": dists[i] if i < len(dists) else None,
            "topic": meta.get("topic"),
            "position": docs[i] if i < len(docs) else meta.get("position"),
            "strength": meta.get("strength"),
            "source_type": meta.get("source_type"),
            "source_title": meta.get("source_title"),
            "source_authority": meta.get("source_authority"),
            "year": meta.get("year"),
        })
    return out


def _retrieve_relevant_positions(query_text: str, n_results: int = 5) -> list[dict]:
    """Query BOTH collections (multilingual sometimes surfaces a Tamil-sourced
    position the English embedding misses), merge, dedupe by id, sort by distance.

    Per-collection isolation: the English collection is embedded with OpenAI, so if
    that embedding call fails (e.g. quota exhausted) we skip JUST that collection and
    still retrieve from the LOCAL e5 multilingual collection — retrieval stays
    quota-free, only its recall degrades. The English collection can't be queried with
    e5 vectors (incompatible space), so skipping is the correct fallback, not swapping.
    """
    en_col, multi_col = get_collections(get_chroma_client())

    merged: dict[str, dict] = {}
    for kind, col in (("english", en_col), ("multilingual", multi_col)):
        if col.count() == 0:
            continue
        try:
            qvec = (embed_english([query_text]) if kind == "english"
                    else embed_multilingual([query_text], is_query=True))
        except Exception as e:  # embedding provider unavailable (e.g. OpenAI quota)
            log.warning("skipping %s collection — embedding failed: %s", kind, e)
            continue
        for hit in _results_to_dicts(col.query(query_embeddings=qvec, n_results=n_results)):
            prev = merged.get(hit["id"])
            if prev is None or (hit["distance"] is not None and
                                (prev["distance"] is None or hit["distance"] < prev["distance"])):
                merged[hit["id"]] = hit

    hits = list(merged.values())
    hits.sort(key=lambda h: (h["distance"] is None, h["distance"]))
    return hits[:n_results]


def ideology_check(proposed_text: str, topic_hint: Optional[str] = None) -> dict:
    """Main entry point. Returns the judge verdict enriched with retrieved positions
    and latency. Never silently fails — if the corpus has no relevant material,
    returns a low-confidence 'aligned' with an honest explanation."""
    t0 = time.perf_counter()
    n = settings()["validation"]["max_retrieved_positions"]
    query = f"{topic_hint}: {proposed_text}" if topic_hint else proposed_text
    retrieved = _retrieve_relevant_positions(query, n_results=n)

    if not retrieved:
        return {
            "verdict": "aligned", "confidence": 0.2, "conflicting_position_id": None,
            "explanation": (
                "No relevant positions found in the corpus — Layer 0 may not cover "
                "this area yet. Treating as aligned by default (low confidence)."
            ),
            "core_position_violated": False, "retrieved_positions": [],
            "latency_seconds": round(time.perf_counter() - t0, 3),
        }

    verdict = judge_alignment(proposed_text, retrieved)
    verdict["retrieved_positions"] = retrieved
    verdict["latency_seconds"] = round(time.perf_counter() - t0, 3)
    return verdict


def explain_verdict_for_humans(result: dict) -> str:
    """Readable formatting for manual CLI testing."""
    lines = [f"VERDICT: {result.get('verdict', '?').upper()}  (confidence {result.get('confidence')})"]
    if result.get("core_position_violated"):
        lines.append("  *** CORE POSITION VIOLATED ***")
    lines.append(f"  {result.get('explanation', '')}")
    if result.get("conflicting_position_id"):
        lines.append(f"  conflicts with: {result['conflicting_position_id']}")
    lines.append(f"  latency: {result.get('latency_seconds')}s")
    for h in result.get("retrieved_positions") or []:
        lines.append(
            f"    - [{h.get('strength')}] {h.get('topic')}: {h.get('position')} "
            f"(d={h.get('distance')}, {h.get('source_title')})"
        )
    return "\n".join(lines)
