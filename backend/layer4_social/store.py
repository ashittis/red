"""SQLite store of record for Layer 4 social intelligence.

Three tables mirror the three schema units (social_posts, sentiment_snapshots,
emerging_narratives), all keyed on a deterministic `id` so re-fetch / re-aggregate is
idempotent. A fourth tiny table, `x_read_counter`, backs the X cost circuit-breaker:
cumulative reads per billing-month, so a bug can't run up a pay-per-use bill.

The snapshot/narrative tables are created now but stay empty until the deferred
sentiment + spike stages run. Same flat + JSON-in-TEXT shape as Layers 1-3 so a
later Postgres migration is mechanical.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from .schema import (
    _NARRATIVE_JSON_FIELDS,
    _POST_JSON_FIELDS,
    _SNAPSHOT_JSON_FIELDS,
    EmergingNarrative,
    SentimentSnapshot,
    SocialPost,
)

log = logging.getLogger("layer4.store")

_POST_COLUMNS = [
    "id", "source_type", "source_id", "source_name", "raw_text", "raw_language",
    "fetched_at", "posted_at", "author_handle", "engagement_count",
    "related_topic_tags", "related_leader",
]
_SNAPSHOT_COLUMNS = [
    "id", "topic", "window_start", "window_end", "n_posts",
    "sentiment_distribution", "dmk_stance", "dominant_themes", "sample_post_ids",
    "classification_model", "generated_at",
]
_NARRATIVE_COLUMNS = [
    "id", "topic", "detected_at", "description", "volume_multiplier",
    "baseline_volume", "current_volume", "related_brief_id",
]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS social_posts (
    id                 TEXT PRIMARY KEY,
    source_type        TEXT,
    source_id          TEXT,
    source_name        TEXT,
    raw_text           TEXT,
    raw_language       TEXT,
    fetched_at         TEXT,
    posted_at          TEXT,
    author_handle      TEXT,
    engagement_count   INTEGER,
    related_topic_tags TEXT,   -- JSON
    related_leader     TEXT
);
CREATE INDEX IF NOT EXISTS idx_posts_source_type ON social_posts(source_type);
CREATE INDEX IF NOT EXISTS idx_posts_posted      ON social_posts(posted_at);

CREATE TABLE IF NOT EXISTS sentiment_snapshots (
    id                     TEXT PRIMARY KEY,
    topic                  TEXT,
    window_start           TEXT,
    window_end             TEXT,
    n_posts                INTEGER,
    sentiment_distribution TEXT,   -- JSON
    dmk_stance             TEXT,
    dominant_themes        TEXT,   -- JSON
    sample_post_ids        TEXT,   -- JSON
    classification_model   TEXT,
    generated_at           TEXT
);
CREATE INDEX IF NOT EXISTS idx_snap_topic ON sentiment_snapshots(topic);

CREATE TABLE IF NOT EXISTS emerging_narratives (
    id                TEXT PRIMARY KEY,
    topic             TEXT,
    detected_at       TEXT,
    description       TEXT,
    volume_multiplier REAL,
    baseline_volume   REAL,
    current_volume    REAL,
    related_brief_id  TEXT
);
CREATE INDEX IF NOT EXISTS idx_narr_topic ON emerging_narratives(topic);

-- X cost circuit-breaker: cumulative reads per billing-month (period = 'YYYY-MM').
CREATE TABLE IF NOT EXISTS x_read_counter (
    period TEXT PRIMARY KEY,
    reads  INTEGER NOT NULL DEFAULT 0
);
"""


def db_path() -> Path:
    rel = settings()["layer4"]["store"]["db_path"]
    return ROOT / rel


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    # timeout + WAL + busy_timeout: the dashboard fires several panel requests at
    # once and each opens its own connection and runs init_db (a CREATE TABLE write).
    # Without this, concurrent writers hit "database is locked" -> 500. WAL lets
    # readers and one writer coexist; busy_timeout makes writers wait, not error.
    conn = sqlite3.connect(str(p), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db(conn: Optional[sqlite3.Connection] = None) -> None:
    own = conn is None
    conn = conn or connect()
    try:
        conn.executescript(_SCHEMA)
        conn.commit()
    finally:
        if own:
            conn.close()


# --------------------------------------------------------------------------- #
# Generic JSON round-trip
# --------------------------------------------------------------------------- #

def _to_row(item, json_fields) -> dict:
    d = item.to_dict()
    for f in json_fields:
        d[f] = json.dumps(d.get(f), ensure_ascii=False)
    return d


def _decode_json(d: dict, json_fields, dict_fields=()) -> dict:
    for f in json_fields:
        default = {} if f in dict_fields else []
        try:
            d[f] = json.loads(d[f]) if d.get(f) else default
        except (json.JSONDecodeError, TypeError):
            d[f] = default
    return d


def _upsert(conn, table, columns, item, json_fields) -> None:
    row = _to_row(item, json_fields)
    placeholders = ", ".join("?" for _ in columns)
    cols = ", ".join(columns)
    conn.execute(
        f"INSERT OR REPLACE INTO {table} ({cols}) VALUES ({placeholders})",
        [row[c] for c in columns],
    )
    conn.commit()


# --------------------------------------------------------------------------- #
# SocialPost
# --------------------------------------------------------------------------- #

def seen(conn: sqlite3.Connection, post_id: str) -> bool:
    """True if this post id is already stored (idempotent skip on re-fetch)."""
    return conn.execute(
        "SELECT 1 FROM social_posts WHERE id = ?", (post_id,)
    ).fetchone() is not None


def upsert_post(conn: sqlite3.Connection, post: SocialPost) -> None:
    _upsert(conn, "social_posts", _POST_COLUMNS, post, _POST_JSON_FIELDS)


def _row_to_post(row: sqlite3.Row) -> SocialPost:
    return SocialPost.from_dict(_decode_json(dict(row), _POST_JSON_FIELDS))


def get_post(conn: sqlite3.Connection, post_id: str) -> Optional[SocialPost]:
    row = conn.execute("SELECT * FROM social_posts WHERE id = ?", (post_id,)).fetchone()
    return _row_to_post(row) if row else None


def load_posts(
    conn: sqlite3.Connection,
    since: Optional[str] = None,
    topic: Optional[str] = None,
    source_type: Optional[str] = None,
) -> list[SocialPost]:
    """Read path for the (deferred) sentiment stage: posts, optionally filtered."""
    sql = "SELECT * FROM social_posts WHERE 1=1"
    params: list = []
    if source_type:
        sql += " AND source_type = ?"
        params.append(source_type)
    if since:
        sql += " AND (posted_at IS NULL OR posted_at >= ?)"
        params.append(since)
    sql += " ORDER BY posted_at DESC"
    posts = [_row_to_post(r) for r in conn.execute(sql, params).fetchall()]
    if topic:  # JSON list membership — filter in Python (small volumes)
        posts = [p for p in posts if topic in (p.related_topic_tags or [])]
    return posts


def count_by_source_type(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute(
        "SELECT source_type, COUNT(*) n FROM social_posts GROUP BY source_type"
    ).fetchall()
    return {r["source_type"]: r["n"] for r in rows}


# --------------------------------------------------------------------------- #
# SentimentSnapshot / EmergingNarrative  (written by deferred stages)
# --------------------------------------------------------------------------- #

def upsert_snapshot(conn: sqlite3.Connection, snap: SentimentSnapshot) -> None:
    _upsert(conn, "sentiment_snapshots", _SNAPSHOT_COLUMNS, snap, _SNAPSHOT_JSON_FIELDS)


def get_snapshot(conn: sqlite3.Connection, snap_id: str) -> Optional[SentimentSnapshot]:
    row = conn.execute(
        "SELECT * FROM sentiment_snapshots WHERE id = ?", (snap_id,)
    ).fetchone()
    if not row:
        return None
    d = _decode_json(dict(row), _SNAPSHOT_JSON_FIELDS, dict_fields=("sentiment_distribution",))
    return SentimentSnapshot.from_dict(d)


def _row_to_snapshot(row: sqlite3.Row) -> SentimentSnapshot:
    d = _decode_json(dict(row), _SNAPSHOT_JSON_FIELDS, dict_fields=("sentiment_distribution",))
    return SentimentSnapshot.from_dict(d)


def load_snapshots(
    conn: sqlite3.Connection,
    since: Optional[str] = None,
    topic: Optional[str] = None,
) -> list[SentimentSnapshot]:
    """API + feedback read path: snapshots newest-first, optionally filtered."""
    sql = "SELECT * FROM sentiment_snapshots WHERE 1=1"
    params: list = []
    if topic:
        sql += " AND topic = ?"
        params.append(topic)
    if since:
        sql += " AND (window_end IS NULL OR window_end >= ?)"
        params.append(since)
    sql += " ORDER BY window_end DESC"
    return [_row_to_snapshot(r) for r in conn.execute(sql, params).fetchall()]


def upsert_narrative(conn: sqlite3.Connection, narr: EmergingNarrative) -> None:
    _upsert(conn, "emerging_narratives", _NARRATIVE_COLUMNS, narr, _NARRATIVE_JSON_FIELDS)


def get_narrative(conn: sqlite3.Connection, narr_id: str) -> Optional[EmergingNarrative]:
    row = conn.execute(
        "SELECT * FROM emerging_narratives WHERE id = ?", (narr_id,)
    ).fetchone()
    return EmergingNarrative.from_dict(dict(row)) if row else None


def load_narratives(
    conn: sqlite3.Connection,
    since: Optional[str] = None,
    topic: Optional[str] = None,
) -> list[EmergingNarrative]:
    """API + feedback read path: emerging narratives newest-first, optionally filtered."""
    sql = "SELECT * FROM emerging_narratives WHERE 1=1"
    params: list = []
    if topic:
        sql += " AND topic = ?"
        params.append(topic)
    if since:
        sql += " AND (detected_at IS NULL OR detected_at >= ?)"
        params.append(since)
    sql += " ORDER BY detected_at DESC"
    return [EmergingNarrative.from_dict(dict(r)) for r in conn.execute(sql, params).fetchall()]


def get_social_context(conn: sqlite3.Connection, topic: str) -> dict:
    """Layer 4's feedback contract for Layers 2/3: the latest sentiment read plus any
    active emerging narratives for a topic. Empty dict-ish when Layer 4 has nothing yet,
    so callers degrade gracefully (no social signal != error)."""
    snaps = load_snapshots(conn, topic=topic)
    narrs = load_narratives(conn, topic=topic)
    return {
        "topic": topic,
        "latest_snapshot": snaps[0].to_dict() if snaps else None,
        "active_narratives": [n.to_dict() for n in narrs],
    }


# --------------------------------------------------------------------------- #
# X cost circuit-breaker counter
# --------------------------------------------------------------------------- #

def get_period_reads(conn: sqlite3.Connection, period: str) -> int:
    """Cumulative X reads charged in `period` (e.g. '2026-06'). 0 if none yet."""
    row = conn.execute(
        "SELECT reads FROM x_read_counter WHERE period = ?", (period,)
    ).fetchone()
    return int(row["reads"]) if row else 0


def incr_reads(conn: sqlite3.Connection, period: str, n: int) -> int:
    """Add `n` reads to `period`'s tally; return the new cumulative total."""
    conn.execute(
        "INSERT INTO x_read_counter (period, reads) VALUES (?, ?) "
        "ON CONFLICT(period) DO UPDATE SET reads = reads + excluded.reads",
        (period, int(n)),
    )
    conn.commit()
    return get_period_reads(conn, period)
