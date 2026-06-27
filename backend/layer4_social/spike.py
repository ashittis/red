"""Layer 4 spike stage — rolling-baseline volume-anomaly detection over social posts.

For each canonical topic, compare the latest 24h volume against the trailing per-day baseline
(`layer4.spike.baseline_window_days`). A topic whose current volume exceeds
`baseline * layer4.spike.volume_multiplier` (and clears a small noise floor) is flagged as an
EmergingNarrative. Each flag is cross-referenced against Layer 2: if no validated brief covers
the topic, `related_brief_id` is null — that null is the actionable signal ("voters are talking
about something the narrative engine hasn't briefed yet").

Idempotent: a narrative id is deterministic from (topic, detection-day), so re-running on the
same day updates the same row instead of piling up duplicates.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from backend.common.config import settings
from backend.layer2_narrative import store as l2_store
from . import store
from .schema import EmergingNarrative, SocialPost, make_narrative_id

log = logging.getLogger("layer4.spike")

_CURRENT_WINDOW_HOURS = 24   # "now" bucket compared against the per-day baseline
_MIN_CURRENT_POSTS = 3       # noise floor — never flag a brand-new topic on 1-2 posts


def _scfg() -> dict:
    return settings()["layer4"]["spike"]


def _post_time(p: SocialPost) -> Optional[datetime]:
    raw = p.posted_at or p.fetched_at
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _covering_brief_id(topic: str) -> Optional[str]:
    """Latest validated Layer 2 brief whose primary or member topics cover `topic`, else None."""
    conn = l2_store.connect()
    try:
        l2_store.init_db(conn)
        briefs = l2_store.load_briefs(conn, status="validated")
    except Exception as e:  # L2 absence must not sink Layer 4
        log.warning("spike: could not read Layer 2 briefs: %s", e)
        return None
    finally:
        conn.close()
    for b in briefs:
        if b.primary_topic == topic or topic in (getattr(b, "topics", None) or []):
            return b.id
    return None


def run_spike(conn) -> list[EmergingNarrative]:
    """Detect spiking topics over the baseline window and persist EmergingNarratives.
    Returns the (possibly empty) list of narratives written this run."""
    scfg = _scfg()
    baseline_days = int(scfg.get("baseline_window_days", 7))
    multiplier = float(scfg.get("volume_multiplier", 2.5))

    now = datetime.now(timezone.utc)
    window_start = now - timedelta(days=baseline_days)
    current_cut = now - timedelta(hours=_CURRENT_WINDOW_HOURS)

    posts = store.load_posts(conn, since=window_start.isoformat())
    if not posts:
        log.info("spike: no posts in baseline window")
        return []

    # Bucket post counts per topic into current (last 24h) vs baseline (the rest).
    current: dict[str, int] = defaultdict(int)
    baseline: dict[str, int] = defaultdict(int)
    for p in posts:
        ts = _post_time(p)
        if ts is None:
            continue
        for topic in (p.related_topic_tags or []):
            if ts >= current_cut:
                current[topic] += 1
            else:
                baseline[topic] += 1

    # Trailing days available for the baseline average (exclude the current 24h bucket).
    baseline_span_days = max(baseline_days - 1, 1)
    detected_day = now.strftime("%Y-%m-%d")
    narratives: list[EmergingNarrative] = []

    for topic, cur in current.items():
        if cur < _MIN_CURRENT_POSTS:
            continue
        baseline_per_day = baseline.get(topic, 0) / baseline_span_days
        threshold = baseline_per_day * multiplier
        is_spike = cur > threshold if baseline_per_day > 0 else cur >= _MIN_CURRENT_POSTS
        if not is_spike:
            continue

        brief_id = _covering_brief_id(topic)
        mult = round(cur / baseline_per_day, 2) if baseline_per_day > 0 else float(cur)
        snaps = store.load_snapshots(conn, topic=topic)
        themes = snaps[0].dominant_themes if snaps else []
        desc = (
            f"'{topic}' chatter spiking ({cur} posts/24h vs {baseline_per_day:.1f}/day baseline)"
            + (f" — themes: {', '.join(themes[:3])}" if themes else "")
            + ("" if brief_id else " — NO Layer 2 brief covers this yet")
        )
        narr = EmergingNarrative(
            id=make_narrative_id(topic, detected_day),
            topic=topic,
            detected_at=now.isoformat(),
            description=desc,
            volume_multiplier=mult,
            baseline_volume=round(baseline_per_day, 2),
            current_volume=float(cur),
            related_brief_id=brief_id,
        )
        store.upsert_narrative(conn, narr)
        narratives.append(narr)

    log.info("spike: %d topic(s) flagged as emerging", len(narratives))
    return narratives
