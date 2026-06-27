"""Seed importer — wrap existing Layer 3 LeaderBriefs as Layer 5 seed Drafts.

The lower layers already generate per-leader speech bundles (LeaderBrief). Rather than
re-draft from scratch, we import each one as version 1 of a Draft lineage in the
`Generated` state, so it immediately enters the review state machine. Read-only against
`leader_briefs.db`; writes only into `copilot.db`. Idempotent — the draft root id is
derived from the source LeaderBrief id, so re-running upserts the same v1.

Usage:  python -u backend/scripts/run_seed_drafts.py   (or call import_all() in code)
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from backend.layer3_leader import store as l3_store
from backend.layer3_leader.schema import LeaderBrief

from . import store
from .schema import (
    GENERATED, Draft, ReviewEvent, make_draft_root_id, make_review_event_id,
)

log = logging.getLogger("layer5.seed")

# The system actor credited with the import (drafts are AI-assisted, R-GR-6).
SEED_ACTOR = "usr_system_seed"


def _body_from_brief(lb: LeaderBrief) -> dict:
    """The draft artifact mirrors the LeaderBrief bundle so the UI renders it the
    same way (Tamil speech + English gloss + bilingual talking points + cautions)."""
    return {
        "positioning": lb.positioning,
        "speech_ta": lb.speech_ta,
        "speech_en_gloss": lb.speech_en_gloss,
        "talking_points": lb.talking_points,
        "what_not_to_say": lb.what_not_to_say,
        "ideology": lb.ideology,  # carried from L3's own L0 validation, for the reviewer
    }


def draft_from_brief(lb: LeaderBrief) -> Draft:
    root_id = make_draft_root_id(lb.id)
    return Draft(
        id=root_id, leader_id=lb.leader_id, primary_topic=lb.primary_topic,
        root_id=root_id, version=1, parent_version_id=None,
        issue_id=None, projection_id=None, type="speech", source_brief_id=lb.id,
        body=_body_from_brief(lb), state=GENERATED, ai_assisted=True,
        created_by=SEED_ACTOR, created_at=lb.created_at or datetime.now(timezone.utc).isoformat(),
    )


def import_all(
    copilot_conn=None, leader_id: Optional[str] = None, status: Optional[str] = None,
) -> dict:
    """Import every LeaderBrief (optionally filtered) as a seed Draft v1. Records a
    creation ReviewEvent per new lineage. Returns a small summary."""
    own = copilot_conn is None
    copilot_conn = copilot_conn or store.connect()
    l3_conn = l3_store.connect()
    imported = skipped = 0
    try:
        store.init_db(copilot_conn)
        l3_store.init_db(l3_conn)
        briefs = l3_store.load_leader_briefs(l3_conn, leader_id=leader_id, status=status)
        for lb in briefs:
            d = draft_from_brief(lb)
            if store.get_draft(copilot_conn, d.id) is not None:
                skipped += 1
                continue
            store.upsert_draft(copilot_conn, d)
            store.append_review_event(copilot_conn, ReviewEvent(
                id=make_review_event_id(d.id, GENERATED, d.created_at),
                draft_id=d.id, from_state=None, to_state=GENERATED,
                actor=SEED_ACTOR, reason=f"seeded from leader_brief {lb.id}", at=d.created_at,
            ))
            imported += 1
    finally:
        l3_conn.close()
        if own:
            copilot_conn.close()
    log.info("seed import: %d imported, %d already present", imported, skipped)
    return {"imported": imported, "skipped": skipped}
