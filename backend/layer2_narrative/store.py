"""SQLite store of record for narrative briefs.

One row per event-brief, keyed on the deterministic event id so re-running is
idempotent. List/dict fields are JSON-encoded into TEXT columns (same pattern as
Layer 1's store.py). Layers 3/4 read via `load_briefs()`. Postgres later: schema
is flat + JSON-in-TEXT so migration is mechanical.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from .schema import _JSON_FIELDS, NarrativeBrief

log = logging.getLogger("layer2.store")

_COLUMNS = [
    "id", "primary_topic", "topics", "article_ids", "source_names", "n_articles",
    "window_start", "window_end", "salience", "agg_relevance",
    "opposition_beneficiary", "policy_areas", "constituency_tags",
    "significance", "recommended_frame", "opposition_risk",
    "ideology", "status", "generation_model", "ideology_version", "created_at",
]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS briefs (
    id                   TEXT PRIMARY KEY,
    primary_topic        TEXT,
    topics               TEXT,   -- JSON
    article_ids          TEXT,   -- JSON
    source_names         TEXT,   -- JSON
    n_articles           INTEGER,
    window_start         TEXT,
    window_end           TEXT,
    salience             TEXT,
    agg_relevance        REAL,
    opposition_beneficiary TEXT, -- JSON
    policy_areas         TEXT,   -- JSON
    constituency_tags    TEXT,   -- JSON
    significance         TEXT,
    recommended_frame    TEXT,   -- JSON {ta,en}
    opposition_risk      TEXT,
    ideology             TEXT,   -- JSON
    status               TEXT,
    generation_model     TEXT,
    ideology_version     TEXT,
    created_at           TEXT
);
CREATE INDEX IF NOT EXISTS idx_briefs_status  ON briefs(status);
CREATE INDEX IF NOT EXISTS idx_briefs_topic   ON briefs(primary_topic);
CREATE INDEX IF NOT EXISTS idx_briefs_window  ON briefs(window_end);
"""


def db_path() -> Path:
    return ROOT / settings()["layer2"]["store"]["db_path"]


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI's generator-dependency cleanup (conn.close)
    # can run on a different threadpool thread than the one that opened it.
    # timeout + WAL: tolerate the dashboard's concurrent panel requests.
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


def seen(conn: sqlite3.Connection, brief_id: str) -> bool:
    """True if a brief for this event id already exists (idempotent skip)."""
    return conn.execute("SELECT 1 FROM briefs WHERE id = ?", (brief_id,)).fetchone() is not None


def _to_row(brief: NarrativeBrief) -> dict:
    d = brief.to_dict()
    for f in _JSON_FIELDS:
        d[f] = json.dumps(d.get(f), ensure_ascii=False)
    return d


def upsert(conn: sqlite3.Connection, brief: NarrativeBrief) -> None:
    row = _to_row(brief)
    placeholders = ", ".join("?" for _ in _COLUMNS)
    cols = ", ".join(_COLUMNS)
    conn.execute(
        f"INSERT OR REPLACE INTO briefs ({cols}) VALUES ({placeholders})",
        [row[c] for c in _COLUMNS],
    )
    conn.commit()


def _row_to_brief(row: sqlite3.Row) -> NarrativeBrief:
    d = dict(row)
    for f in _JSON_FIELDS:
        default = {} if f in ("recommended_frame", "ideology") else []
        try:
            d[f] = json.loads(d[f]) if d.get(f) else default
        except (json.JSONDecodeError, TypeError):
            d[f] = default
    return NarrativeBrief.from_dict(d)


def get(conn: sqlite3.Connection, brief_id: str) -> Optional[NarrativeBrief]:
    row = conn.execute("SELECT * FROM briefs WHERE id = ?", (brief_id,)).fetchone()
    return _row_to_brief(row) if row else None


def load_briefs(
    conn: sqlite3.Connection, since: Optional[str] = None,
    topic: Optional[str] = None, status: Optional[str] = None,
) -> list[NarrativeBrief]:
    """Layer 3/4 read path. Filter by recency, topic, and/or status."""
    sql = "SELECT * FROM briefs WHERE 1=1"
    params: list = []
    if since:
        sql += " AND (window_end IS NULL OR window_end >= ?)"
        params.append(since)
    if topic:
        sql += " AND primary_topic = ?"
        params.append(topic)
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC"
    return [_row_to_brief(r) for r in conn.execute(sql, params).fetchall()]


def count_by_status(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute("SELECT status, COUNT(*) n FROM briefs GROUP BY status").fetchall()
    return {r["status"]: r["n"] for r in rows}
