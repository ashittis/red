"""SQLite store of record for leader briefs.

One row per (narrative-brief x leader) pairing, keyed on the deterministic
leader-brief id so re-running is idempotent. List/dict fields are JSON-encoded into
TEXT columns (same pattern as Layer 1/2 store.py). Layer 4 / the future API read via
`load_leader_briefs()`. Postgres later: schema is flat + JSON-in-TEXT so migration
is mechanical.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from .schema import _JSON_FIELDS, LeaderBrief

log = logging.getLogger("layer3.store")

_COLUMNS = [
    "id", "brief_id", "leader_id", "leader_name", "primary_topic", "topics",
    "salience", "policy_areas", "constituency_tags", "opposition_beneficiary",
    "positioning", "speech_ta", "speech_en_gloss", "talking_points", "what_not_to_say",
    "ideology", "status", "generation_model", "ideology_version",
    "source_brief_status", "created_at",
]

# dict-valued JSON columns get a {} default on read; the rest default to [].
_DICT_JSON_FIELDS = {"ideology"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS leader_briefs (
    id                   TEXT PRIMARY KEY,
    brief_id             TEXT,
    leader_id            TEXT,
    leader_name          TEXT,
    primary_topic        TEXT,
    topics               TEXT,   -- JSON
    salience             TEXT,
    policy_areas         TEXT,   -- JSON
    constituency_tags    TEXT,   -- JSON
    opposition_beneficiary TEXT, -- JSON
    positioning          TEXT,
    speech_ta            TEXT,
    speech_en_gloss      TEXT,
    talking_points       TEXT,   -- JSON [{ta,en}]
    what_not_to_say      TEXT,   -- JSON [str]
    ideology             TEXT,   -- JSON
    status               TEXT,
    generation_model     TEXT,
    ideology_version     TEXT,
    source_brief_status  TEXT,
    created_at           TEXT
);
CREATE INDEX IF NOT EXISTS idx_lbr_status  ON leader_briefs(status);
CREATE INDEX IF NOT EXISTS idx_lbr_leader  ON leader_briefs(leader_id);
CREATE INDEX IF NOT EXISTS idx_lbr_brief   ON leader_briefs(brief_id);
"""


def db_path() -> Path:
    return ROOT / settings()["layer3"]["store"]["db_path"]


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


def seen(conn: sqlite3.Connection, leader_brief_id: str) -> bool:
    """True if this (brief x leader) pairing already exists (idempotent skip)."""
    return conn.execute(
        "SELECT 1 FROM leader_briefs WHERE id = ?", (leader_brief_id,)
    ).fetchone() is not None


def _to_row(lb: LeaderBrief) -> dict:
    d = lb.to_dict()
    for f in _JSON_FIELDS:
        d[f] = json.dumps(d.get(f), ensure_ascii=False)
    return d


def upsert(conn: sqlite3.Connection, lb: LeaderBrief) -> None:
    row = _to_row(lb)
    placeholders = ", ".join("?" for _ in _COLUMNS)
    cols = ", ".join(_COLUMNS)
    conn.execute(
        f"INSERT OR REPLACE INTO leader_briefs ({cols}) VALUES ({placeholders})",
        [row[c] for c in _COLUMNS],
    )
    conn.commit()


def _row_to_brief(row: sqlite3.Row) -> LeaderBrief:
    d = dict(row)
    for f in _JSON_FIELDS:
        default = {} if f in _DICT_JSON_FIELDS else []
        try:
            d[f] = json.loads(d[f]) if d.get(f) else default
        except (json.JSONDecodeError, TypeError):
            d[f] = default
    return LeaderBrief.from_dict(d)


def get(conn: sqlite3.Connection, leader_brief_id: str) -> Optional[LeaderBrief]:
    row = conn.execute("SELECT * FROM leader_briefs WHERE id = ?", (leader_brief_id,)).fetchone()
    return _row_to_brief(row) if row else None


def load_leader_briefs(
    conn: sqlite3.Connection, leader_id: Optional[str] = None,
    brief_id: Optional[str] = None, status: Optional[str] = None,
) -> list[LeaderBrief]:
    """Layer 4 / API read path. Filter by leader, source brief, and/or status."""
    sql = "SELECT * FROM leader_briefs WHERE 1=1"
    params: list = []
    if leader_id:
        sql += " AND leader_id = ?"
        params.append(leader_id)
    if brief_id:
        sql += " AND brief_id = ?"
        params.append(brief_id)
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC"
    return [_row_to_brief(r) for r in conn.execute(sql, params).fetchall()]


def count_by_status(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute("SELECT status, COUNT(*) n FROM leader_briefs GROUP BY status").fetchall()
    return {r["status"]: r["n"] for r in rows}
