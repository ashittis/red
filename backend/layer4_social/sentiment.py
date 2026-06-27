"""Layer 4 sentiment stage — two-pass (translate -> classify) over raw social posts,
aggregated into per-(topic, window) SentimentSnapshots.

Pass 1 (translate): non-English posts -> English via the cheap Gemini model so the
classifier reads one language. Pass 2 (classify): a BATCHED LLM call labels each post with
an observed voter-sentiment bucket (positive|negative|neutral|mixed), canonical topic ids
(normalize_topic), a short paraphrased theme, and a strategic dmk_stance — reusing Layer 1's
EXACT closed vocab (opportunity|neutral|risk). The two axes are deliberately distinct: raw
voter sentiment vs the cross-layer strategic read. Tags are written back onto each post, then
posts are grouped by topic and counted into snapshots. Closed vocabs are reused, never reinvented.

Idempotent: a snapshot id is deterministic from (topic, window) so re-running a window
updates the same row rather than duplicating it.
"""
from __future__ import annotations

import json
import logging
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Optional

from backend.common.config import settings
from backend.common.llm_clients import generate_json
from backend.layer0_ideology.topics import normalize_topic
from . import store
from .schema import (
    DMK_STANCES,
    SENTIMENT_LABELS,
    SentimentSnapshot,
    SocialPost,
    _coerce_one,
    make_snapshot_id,
)

log = logging.getLogger("layer4.sentiment")

_CLASSIFY_BATCH = 15          # posts per classify call — keeps token cost bounded
_TRANSLATE_BATCH = 20
_MAX_THEMES = 4               # dominant_themes kept per snapshot
_MAX_SAMPLES = 5             # sample_post_ids kept per snapshot


# --------------------------------------------------------------------------- #
# Config helpers
# --------------------------------------------------------------------------- #

def _scfg() -> dict:
    return settings()["layer4"]["sentiment"]


def _llm_cfg(model_key: str, fallback_key: Optional[str], scfg: dict) -> dict:
    """Shape a generate_json cfg from the layer4.sentiment block."""
    return {
        "model": scfg[model_key],
        "fallback_model": scfg.get(fallback_key) if fallback_key else None,
        "temperature": scfg.get("temperature", 0.0),
        "max_output_tokens": 4096,
        "request_timeout_ms": 90000,
        "retries": 1,
    }


def _chunks(seq: list, n: int):
    for i in range(0, len(seq), n):
        yield seq[i : i + n]


# --------------------------------------------------------------------------- #
# Pass 1 — translate non-English posts
# --------------------------------------------------------------------------- #

_TRANSLATE_SYSTEM = (
    "You are a precise Tamil->English translator for political social-media monitoring. "
    "Translate each numbered post to natural English, preserving sentiment and intent. "
    'Return ONLY a JSON object: {"translations": [{"i": <int>, "en": "<english>"}]}.'
)


def _english_texts(posts: list[SocialPost], scfg: dict) -> dict[str, str]:
    """Map post.id -> English text. English posts pass through; others are translated
    (batched). On any translation failure the raw text is used as a safe fallback."""
    out: dict[str, str] = {p.id: (p.raw_text or "") for p in posts}
    pending = [p for p in posts if (p.raw_language or "").lower() != "en" and (p.raw_text or "").strip()]
    tcfg = _llm_cfg("translate_model", None, scfg)

    for batch in _chunks(pending, _TRANSLATE_BATCH):
        numbered = "\n".join(f"{i}. {p.raw_text}" for i, p in enumerate(batch))
        try:
            data, _ = generate_json(_TRANSLATE_SYSTEM, numbered, tcfg)
            for row in data.get("translations", []):
                idx = row.get("i")
                if isinstance(idx, int) and 0 <= idx < len(batch) and row.get("en"):
                    out[batch[idx].id] = str(row["en"]).strip()
        except Exception as e:  # translation is best-effort; raw text already seeded
            log.warning("translate batch failed (%d posts): %s — using raw text", len(batch), e)
    return out


# --------------------------------------------------------------------------- #
# Pass 2 — classify
# --------------------------------------------------------------------------- #

_CLASSIFY_SYSTEM = (
    "You analyze Tamil-Nadu political social-media posts for the DMK party (now in OPPOSITION; "
    "TVK/Vijay governs). For EACH numbered post return:\n"
    "  - sentiment: voter sentiment, one of [positive, negative, neutral, mixed]\n"
    "  - topics: 1-3 short issue labels (e.g. 'education policy', 'law and order')\n"
    "  - theme: a <=8-word paraphrase of what the post is about (never quote verbatim)\n"
    "  - dmk_stance: strategic read for the DMK, one of [opportunity, neutral, risk]\n"
    'Return ONLY JSON: {"posts": [{"i": <int>, "sentiment": "...", "topics": ["..."], '
    '"theme": "...", "dmk_stance": "..."}]}.'
)


def _classify(posts: list[SocialPost], texts: dict[str, str], scfg: dict) -> dict[str, dict]:
    """Map post.id -> {sentiment, topics(canonical), theme, dmk_stance}. Unclassified
    posts are simply omitted (skipped), never guessed."""
    ccfg = _llm_cfg("classify_model", "classify_fallback_model", scfg)
    result: dict[str, dict] = {}

    for batch in _chunks(posts, _CLASSIFY_BATCH):
        numbered = "\n".join(f"{i}. {texts.get(p.id, p.raw_text or '')}" for i, p in enumerate(batch))
        try:
            data, _ = generate_json(_CLASSIFY_SYSTEM, numbered, ccfg)
        except Exception as e:
            log.error("classify batch failed (%d posts): %s — skipping batch", len(batch), e)
            continue
        for row in data.get("posts", []):
            idx = row.get("i")
            if not (isinstance(idx, int) and 0 <= idx < len(batch)):
                continue
            topics = []
            for raw in (row.get("topics") or [])[:3]:
                cid, _matched = normalize_topic(str(raw))
                if cid and cid not in topics:
                    topics.append(cid)
            result[batch[idx].id] = {
                "sentiment": _coerce_one(row.get("sentiment"), SENTIMENT_LABELS, "neutral"),
                "topics": topics,
                "theme": str(row.get("theme") or "").strip(),
                "dmk_stance": _coerce_one(row.get("dmk_stance"), DMK_STANCES, "neutral"),
            }
    return result


# --------------------------------------------------------------------------- #
# Aggregate -> snapshots
# --------------------------------------------------------------------------- #

def _dominant(counter: Counter, default: str) -> str:
    return counter.most_common(1)[0][0] if counter else default


def _aggregate(
    posts: list[SocialPost],
    labels: dict[str, dict],
    window_start: str,
    window_end: str,
    model_used: str,
    now_iso: str,
) -> list[SentimentSnapshot]:
    """Group classified posts by canonical topic into one snapshot per (topic, window)."""
    by_topic: dict[str, list[SocialPost]] = {}
    for p in posts:
        lab = labels.get(p.id)
        if not lab:
            continue
        for topic in lab["topics"] or ["unclassified"]:
            by_topic.setdefault(topic, []).append(p)

    snaps: list[SentimentSnapshot] = []
    for topic, members in by_topic.items():
        sentiments = Counter(labels[m.id]["sentiment"] for m in members)
        stances = Counter(labels[m.id]["dmk_stance"] for m in members)
        themes = Counter(labels[m.id]["theme"] for m in members if labels[m.id]["theme"])
        snaps.append(SentimentSnapshot(
            id=make_snapshot_id(topic, window_start, window_end),
            topic=topic,
            window_start=window_start,
            window_end=window_end,
            n_posts=len(members),
            sentiment_distribution={k: sentiments.get(k, 0) for k in SENTIMENT_LABELS},
            dmk_stance=_dominant(stances, "neutral"),
            dominant_themes=[t for t, _ in themes.most_common(_MAX_THEMES)],
            sample_post_ids=[m.id for m in members[:_MAX_SAMPLES]],
            classification_model=model_used,
            generated_at=now_iso,
        ))
    return snaps


# --------------------------------------------------------------------------- #
# Public entry point (called by pipeline._sentiment_stage)
# --------------------------------------------------------------------------- #

def run_sentiment(conn, since: Optional[datetime] = None) -> list[SentimentSnapshot]:
    """Two-pass classify the recent window of posts, write tags back, persist and return
    the resulting snapshots. Returns [] when there is nothing to classify."""
    scfg = _scfg()
    now = datetime.now(timezone.utc)
    window_start_dt = since or (now - timedelta(hours=int(scfg.get("window_hours", 24))))
    window_start, window_end = window_start_dt.isoformat(), now.isoformat()

    posts = store.load_posts(conn, since=window_start)
    if not posts:
        log.info("sentiment: no posts in window since %s", window_start)
        return []

    texts = _english_texts(posts, scfg)
    labels = _classify(posts, texts, scfg)
    if not labels:
        log.warning("sentiment: classification produced no labels for %d posts", len(posts))
        return []

    # Write canonical tags back onto each classified post (fills related_topic_tags).
    for p in posts:
        lab = labels.get(p.id)
        if lab and lab["topics"]:
            p.related_topic_tags = lab["topics"]
            store.upsert_post(conn, p)

    model_used = scfg.get("classify_model", "")
    snaps = _aggregate(posts, labels, window_start, window_end, model_used, now.isoformat())
    for s in snaps:
        store.upsert_snapshot(conn, s)
    log.info("sentiment: %d post(s) -> %d snapshot(s)", len(labels), len(snaps))
    return snaps
