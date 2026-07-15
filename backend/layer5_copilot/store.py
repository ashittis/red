"""SQLite store of record for Layer 5 (the copilot / drafting workflow).

One DB, `copilot.db`, holds the workflow's entities. Same conventions as the other
layers: per-request connections from `connect()`, WAL for concurrent dashboard reads,
deterministic ids so writes are idempotent, list/dict fields JSON-encoded into TEXT.

Two things are special here and exist to make the audit invariants un-bypassable:

1. `review_events` is APPEND-ONLY, enforced by DB triggers that ABORT any UPDATE or
   DELETE — so "who turned this draft into an approved statement" is always answerable
   (R-GR-5). There is deliberately no update/delete helper for it.
2. `drafts.state` is written here only via `set_state()`, which workflow.py is the
   sole caller of — generation services never import this module's state writer
   (II.9 isolation: a buggy generator cannot move a draft to Approved).
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from .schema import (
    Citation, Development, Draft, Issue, Projection, ReviewEvent, User, VoiceProfile,
)

log = logging.getLogger("layer5.store")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS issues (
    id          TEXT PRIMARY KEY,
    title       TEXT,
    summary     TEXT,
    status      TEXT,
    created_at  TEXT
);

CREATE TABLE IF NOT EXISTS developments (
    id           TEXT PRIMARY KEY,
    title        TEXT,
    issue_ids    TEXT,   -- JSON [str]
    source_url   TEXT,
    publisher    TEXT,
    published_at TEXT,
    body         TEXT
);

CREATE TABLE IF NOT EXISTS voice_profiles (
    id             TEXT PRIMARY KEY,
    leader_id      TEXT,
    corpus_doc_ids TEXT,  -- JSON [str]
    style_features TEXT,  -- JSON {}
    last_built     TEXT
);

CREATE TABLE IF NOT EXISTS projections (
    id          TEXT PRIMARY KEY,
    issue_id    TEXT,
    leader_id   TEXT,
    stance      TEXT,
    tone        TEXT,
    framing     TEXT,
    humor_level REAL
);

CREATE TABLE IF NOT EXISTS drafts (
    id                TEXT PRIMARY KEY,
    leader_id         TEXT,
    primary_topic     TEXT,
    root_id           TEXT,
    version           INTEGER,
    parent_version_id TEXT,
    issue_id          TEXT,
    projection_id     TEXT,
    type              TEXT,
    source_brief_id   TEXT,
    body              TEXT,   -- JSON {}
    state             TEXT,
    ai_assisted       INTEGER,
    created_by        TEXT,
    created_at        TEXT
);
CREATE INDEX IF NOT EXISTS idx_drf_root   ON drafts(root_id);
CREATE INDEX IF NOT EXISTS idx_drf_leader ON drafts(leader_id);
CREATE INDEX IF NOT EXISTS idx_drf_state  ON drafts(state);

CREATE TABLE IF NOT EXISTS citations (
    id          TEXT PRIMARY KEY,
    draft_id    TEXT,
    claim_span  TEXT,
    source_type TEXT,
    source_ref  TEXT,
    resolved    INTEGER,
    flagged     INTEGER
);
CREATE INDEX IF NOT EXISTS idx_cit_draft ON citations(draft_id);

CREATE TABLE IF NOT EXISTS review_events (
    id         TEXT PRIMARY KEY,
    draft_id   TEXT,
    from_state TEXT,
    to_state   TEXT,
    actor      TEXT,
    reason     TEXT,
    at         TEXT
);
CREATE INDEX IF NOT EXISTS idx_rev_draft ON review_events(draft_id);

-- review_events is append-only: who-approved-what must always be answerable, so the
-- DB itself refuses to mutate or erase audit history (R-GR-5).
CREATE TRIGGER IF NOT EXISTS review_events_no_update
BEFORE UPDATE ON review_events
BEGIN SELECT RAISE(ABORT, 'review_events is append-only'); END;
CREATE TRIGGER IF NOT EXISTS review_events_no_delete
BEFORE DELETE ON review_events
BEGIN SELECT RAISE(ABORT, 'review_events is append-only'); END;

CREATE TABLE IF NOT EXISTS users (
    id   TEXT PRIMARY KEY,
    name TEXT,
    role TEXT
);
"""


def db_path() -> Path:
    return ROOT / settings()["layer5"]["store"]["db_path"]


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False + WAL + busy_timeout: same rationale as the other layers
    # (FastAPI generator-dependency cleanup may close on a different threadpool thread;
    # concurrent dashboard panels read while a transition writes).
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
# small JSON helpers
# --------------------------------------------------------------------------- #
def _dumps(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def _loads(v, default):
    try:
        return json.loads(v) if v else default
    except (json.JSONDecodeError, TypeError):
        return default


# --------------------------------------------------------------------------- #
# Draft
# --------------------------------------------------------------------------- #
_DRAFT_COLS = [
    "id", "leader_id", "primary_topic", "root_id", "version", "parent_version_id",
    "issue_id", "projection_id", "type", "source_brief_id", "body", "state",
    "ai_assisted", "created_by", "created_at",
]


def _draft_to_row(d: Draft) -> dict:
    r = d.to_dict()
    r["body"] = _dumps(r["body"])
    r["ai_assisted"] = 1 if r["ai_assisted"] else 0
    return r


def _row_to_draft(row: sqlite3.Row) -> Draft:
    d = dict(row)
    d["body"] = _loads(d.get("body"), {})
    d["ai_assisted"] = bool(d.get("ai_assisted"))
    return Draft.from_dict(d)


def upsert_draft(conn: sqlite3.Connection, d: Draft) -> None:
    row = _draft_to_row(d)
    cols = ", ".join(_DRAFT_COLS)
    ph = ", ".join("?" for _ in _DRAFT_COLS)
    conn.execute(f"INSERT OR REPLACE INTO drafts ({cols}) VALUES ({ph})",
                 [row[c] for c in _DRAFT_COLS])
    conn.commit()


def get_draft(conn: sqlite3.Connection, draft_id: str) -> Optional[Draft]:
    row = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
    return _row_to_draft(row) if row else None


def lineage(conn: sqlite3.Connection, root_id: str) -> list[Draft]:
    """All versions of a draft lineage, oldest first."""
    rows = conn.execute(
        "SELECT * FROM drafts WHERE root_id = ? ORDER BY version ASC", (root_id,)
    ).fetchall()
    return [_row_to_draft(r) for r in rows]


def head_drafts(
    conn: sqlite3.Connection, leader_id: Optional[str] = None,
    state: Optional[str] = None,
) -> list[Draft]:
    """The newest version of each lineage (what a list view shows), filterable by
    leader and/or current state."""
    rows = conn.execute("SELECT * FROM drafts").fetchall()
    by_root: dict[str, Draft] = {}
    for r in rows:
        d = _row_to_draft(r)
        cur = by_root.get(d.root_id)
        if cur is None or d.version > cur.version:
            by_root[d.root_id] = d
    out = list(by_root.values())
    if leader_id:
        out = [d for d in out if d.leader_id == leader_id]
    if state:
        out = [d for d in out if d.state == state]
    out.sort(key=lambda d: d.created_at or "", reverse=True)
    return out


def head_drafts_for_issue(conn: sqlite3.Connection, issue_id: str) -> list[Draft]:
    """Head version of every draft lineage attached to an issue (for its timeline)."""
    return [d for d in head_drafts(conn) if d.issue_id == issue_id]


def set_state(conn: sqlite3.Connection, draft_id: str, state: str) -> None:
    """Write a draft's state. workflow.py is the ONLY caller (II.9 isolation)."""
    conn.execute("UPDATE drafts SET state = ? WHERE id = ?", (state, draft_id))
    conn.commit()


# --------------------------------------------------------------------------- #
# Citation
# --------------------------------------------------------------------------- #
def upsert_citation(conn: sqlite3.Connection, c: Citation) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO citations "
        "(id, draft_id, claim_span, source_type, source_ref, resolved, flagged) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (c.id, c.draft_id, c.claim_span, c.source_type, c.source_ref,
         1 if c.resolved else 0, 1 if c.flagged else 0),
    )
    conn.commit()


def citations_for(conn: sqlite3.Connection, draft_id: str) -> list[Citation]:
    rows = conn.execute("SELECT * FROM citations WHERE draft_id = ?", (draft_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["resolved"] = bool(d.get("resolved"))
        d["flagged"] = bool(d.get("flagged"))
        out.append(Citation.from_dict(d))
    return out


def has_unresolved_flagged_claims(conn: sqlite3.Connection, draft_id: str) -> bool:
    """The provenance invariant (R-GR-1): a draft cannot reach Approved while any
    flagged factual claim is still unsourced."""
    row = conn.execute(
        "SELECT 1 FROM citations WHERE draft_id = ? AND flagged = 1 AND resolved = 0 LIMIT 1",
        (draft_id,),
    ).fetchone()
    return row is not None


# --------------------------------------------------------------------------- #
# ReviewEvent (append-only — insert + read only, by design)
# --------------------------------------------------------------------------- #
def append_review_event(conn: sqlite3.Connection, e: ReviewEvent) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO review_events "
        "(id, draft_id, from_state, to_state, actor, reason, at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (e.id, e.draft_id, e.from_state, e.to_state, e.actor, e.reason, e.at),
    )
    conn.commit()


def audit_trail(conn: sqlite3.Connection, draft_id: str) -> list[ReviewEvent]:
    """Full lineage of transitions for a draft version, oldest first."""
    rows = conn.execute(
        "SELECT * FROM review_events WHERE draft_id = ? ORDER BY at ASC", (draft_id,)
    ).fetchall()
    return [ReviewEvent.from_dict(dict(r)) for r in rows]


def audit_trail_for_root(conn: sqlite3.Connection, root_id: str) -> list[ReviewEvent]:
    """Every transition across every version of a lineage, oldest first — the
    exportable end-to-end history (R-GR-5)."""
    rows = conn.execute(
        "SELECT re.* FROM review_events re JOIN drafts d ON re.draft_id = d.id "
        "WHERE d.root_id = ? ORDER BY re.at ASC", (root_id,)
    ).fetchall()
    return [ReviewEvent.from_dict(dict(r)) for r in rows]


# --------------------------------------------------------------------------- #
# User
# --------------------------------------------------------------------------- #
def upsert_user(conn: sqlite3.Connection, u: User) -> None:
    conn.execute("INSERT OR REPLACE INTO users (id, name, role) VALUES (?, ?, ?)",
                 (u.id, u.name, u.role))
    conn.commit()


def get_user(conn: sqlite3.Connection, user_id: str) -> Optional[User]:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return User.from_dict(dict(row)) if row else None


# --------------------------------------------------------------------------- #
# Issue / Development / Projection / VoiceProfile (CRUD used from Phase 3+)
# --------------------------------------------------------------------------- #
def upsert_issue(conn: sqlite3.Connection, i: Issue) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO issues (id, title, summary, status, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (i.id, i.title, i.summary, i.status, i.created_at),
    )
    conn.commit()


def list_issues(conn: sqlite3.Connection) -> list[Issue]:
    rows = conn.execute("SELECT * FROM issues ORDER BY created_at DESC").fetchall()
    return [Issue.from_dict(dict(r)) for r in rows]


def get_issue(conn: sqlite3.Connection, issue_id: str) -> Optional[Issue]:
    row = conn.execute("SELECT * FROM issues WHERE id = ?", (issue_id,)).fetchone()
    return Issue.from_dict(dict(row)) if row else None


def _row_to_development(row: sqlite3.Row) -> Development:
    d = dict(row)
    d["issue_ids"] = _loads(d.get("issue_ids"), [])
    return Development.from_dict(d)


def upsert_development(conn: sqlite3.Connection, dv: Development) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO developments "
        "(id, title, issue_ids, source_url, publisher, published_at, body) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (dv.id, dv.title, _dumps(dv.issue_ids), dv.source_url, dv.publisher,
         dv.published_at, dv.body),
    )
    conn.commit()


def list_developments(
    conn: sqlite3.Connection, issue_id: Optional[str] = None,
) -> list[Development]:
    rows = conn.execute(
        "SELECT * FROM developments ORDER BY published_at DESC").fetchall()
    devs = [_row_to_development(r) for r in rows]
    if issue_id:
        devs = [d for d in devs if issue_id in (d.issue_ids or [])]
    return devs


def upsert_projection(conn: sqlite3.Connection, p: Projection) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO projections "
        "(id, issue_id, leader_id, stance, tone, framing, humor_level) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (p.id, p.issue_id, p.leader_id, p.stance, p.tone, p.framing, p.humor_level),
    )
    conn.commit()


def get_projection(conn: sqlite3.Connection, projection_id: str) -> Optional[Projection]:
    row = conn.execute("SELECT * FROM projections WHERE id = ?", (projection_id,)).fetchone()
    return Projection.from_dict(dict(row)) if row else None


def list_projections(
    conn: sqlite3.Connection, issue_id: Optional[str] = None,
    leader_id: Optional[str] = None,
) -> list[Projection]:
    sql = "SELECT * FROM projections WHERE 1=1"
    params: list = []
    if issue_id:
        sql += " AND issue_id = ?"
        params.append(issue_id)
    if leader_id:
        sql += " AND leader_id = ?"
        params.append(leader_id)
    return [Projection.from_dict(dict(r)) for r in conn.execute(sql, params).fetchall()]


def upsert_voice_profile(conn: sqlite3.Connection, v: VoiceProfile) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO voice_profiles "
        "(id, leader_id, corpus_doc_ids, style_features, last_built) VALUES (?, ?, ?, ?, ?)",
        (v.id, v.leader_id, _dumps(v.corpus_doc_ids), _dumps(v.style_features), v.last_built),
    )
    conn.commit()
