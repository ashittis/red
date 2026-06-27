"""SQLite store of record for ingested+enriched articles.

One row per article, keyed on the deterministic `id` (URL hash) so re-ingesting
is idempotent. `content_hash` lets us detect a changed article and skip unchanged
re-fetches. List/dict fields are JSON-encoded into TEXT columns. Layer 2 reads via
`load_ready_items()` (a query, not a directory glob).

Postgres later: the schema is intentionally flat + JSON-in-TEXT so the migration
is mechanical.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from .schema import _JSON_FIELDS, IngestedArticle

log = logging.getLogger("layer1.store")

_COLUMNS = [
    "id", "source_id", "source_name", "source_type", "title", "raw_text",
    "raw_language", "content_hash", "fetched_at", "url", "published_at",
    "status", "dedup_cluster_id", "translated_text",
    "dmk_relevance_score", "dmk_stance", "salience", "opposition_beneficiary",
    "constituency_tags", "policy_areas", "topic_tags", "topics_unmatched",
    "relevant_leader", "dmk_framing", "ideology",
    "enrichment_model", "translation_model", "ideology_version", "enriched_at",
]

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS articles (
    id                   TEXT PRIMARY KEY,
    source_id            TEXT,
    source_name          TEXT,
    source_type          TEXT,
    title                TEXT,
    raw_text             TEXT,
    raw_language         TEXT,
    content_hash         TEXT,
    fetched_at           TEXT,
    url                  TEXT,
    published_at         TEXT,
    status               TEXT,
    dedup_cluster_id     TEXT,
    translated_text      TEXT,
    dmk_relevance_score  REAL,
    dmk_stance           TEXT,
    salience             TEXT,
    opposition_beneficiary TEXT,   -- JSON
    constituency_tags    TEXT,     -- JSON
    policy_areas         TEXT,     -- JSON
    topic_tags           TEXT,     -- JSON
    topics_unmatched     TEXT,     -- JSON
    relevant_leader      TEXT,
    dmk_framing          TEXT,
    ideology             TEXT,     -- JSON
    enrichment_model     TEXT,
    translation_model    TEXT,
    ideology_version     TEXT,
    enriched_at          TEXT
);
CREATE INDEX IF NOT EXISTS idx_articles_status     ON articles(status);
CREATE INDEX IF NOT EXISTS idx_articles_stance      ON articles(dmk_stance);
CREATE INDEX IF NOT EXISTS idx_articles_published   ON articles(published_at);
CREATE INDEX IF NOT EXISTS idx_articles_content     ON articles(content_hash);
"""


def db_path() -> Path:
    rel = settings()["layer1"]["store"]["db_path"]
    return ROOT / rel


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


def seen(conn: sqlite3.Connection, article_id: str, content_hash: str) -> bool:
    """True if this id is already stored with the SAME content (idempotent skip)."""
    row = conn.execute("SELECT content_hash FROM articles WHERE id = ?", (article_id,)).fetchone()
    return row is not None and row["content_hash"] == content_hash


def _to_row(item: IngestedArticle) -> dict:
    d = item.to_dict()
    for f in _JSON_FIELDS:
        d[f] = json.dumps(d.get(f), ensure_ascii=False)
    return d


def upsert(conn: sqlite3.Connection, item: IngestedArticle) -> None:
    """Insert or replace one article. Idempotent on id."""
    row = _to_row(item)
    placeholders = ", ".join("?" for _ in _COLUMNS)
    cols = ", ".join(_COLUMNS)
    conn.execute(
        f"INSERT OR REPLACE INTO articles ({cols}) VALUES ({placeholders})",
        [row[c] for c in _COLUMNS],
    )
    conn.commit()


def _row_to_article(row: sqlite3.Row) -> IngestedArticle:
    d = dict(row)
    for f in _JSON_FIELDS:
        try:
            d[f] = json.loads(d[f]) if d.get(f) else ([] if f != "ideology" else {})
        except (json.JSONDecodeError, TypeError):
            d[f] = [] if f != "ideology" else {}
    return IngestedArticle.from_dict(d)


def get(conn: sqlite3.Connection, article_id: str) -> Optional[IngestedArticle]:
    row = conn.execute("SELECT * FROM articles WHERE id = ?", (article_id,)).fetchone()
    return _row_to_article(row) if row else None


def load_ready_items(conn: sqlite3.Connection, since: Optional[str] = None) -> list[IngestedArticle]:
    """Layer 2's read path: enriched items that cleared the relevance gate."""
    sql = "SELECT * FROM articles WHERE status = 'ready'"
    params: list = []
    if since:
        sql += " AND (published_at IS NULL OR published_at >= ?)"
        params.append(since)
    sql += " ORDER BY published_at DESC"
    return [_row_to_article(r) for r in conn.execute(sql, params).fetchall()]


def count_by_status(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute("SELECT status, COUNT(*) n FROM articles GROUP BY status").fetchall()
    return {r["status"]: r["n"] for r in rows}
