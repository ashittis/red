"""Workflow Service — the review state machine and the SINGLE writer of Draft state.

This is the spine of the human-in-the-loop guarantee (PRD I.6). Every move a draft
makes between states goes through `transition()`, which:

  1. checks the (from -> to) move is allowed (schema.TRANSITIONS);
  2. enforces RBAC — Approve/Reject are approver-only (schema.APPROVER_ONLY_TARGETS);
  3. enforces the provenance invariant — a draft cannot reach Approved while a flagged
     factual claim is unsourced (R-GR-1);
  4. requires a reason where the machine demands one (e.g. Reject);
  5. writes the new state via store.set_state (the only place that does) and
  6. appends an immutable ReviewEvent.

Copilot/drafting mutations never touch state directly; they call `new_version()` to
fork a child draft (R-CP-4) and let the analyst submit it through the machine.

Raise `WorkflowError` for any illegal request; the API layer maps it to 4xx.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from . import store
from .schema import (
    APPROVER_ONLY_TARGETS, GENERATED, IN_REVIEW, REASON_REQUIRED_TARGETS, REVISED,
    TERMINAL_STATES, TRANSITIONS, Draft, ReviewEvent, User,
    make_draft_version_id, make_review_event_id,
)

log = logging.getLogger("layer5.workflow")


class WorkflowError(Exception):
    """Illegal transition, missing permission, missing reason, or blocked invariant.

    `code` is a short machine tag the API maps to an HTTP status:
      not_found(404) · illegal_transition(409) · forbidden(403) ·
      reason_required(422) · unresolved_citations(409)
    """
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def transition(
    conn, draft_id: str, to_state: str, actor: User, reason: Optional[str] = None,
) -> Draft:
    """Move a draft to `to_state` as `actor`. Returns the updated Draft.

    All four invariants are checked here; this is the only function that changes a
    draft's state, so the approval gate cannot be bypassed by a generator bug."""
    draft = store.get_draft(conn, draft_id)
    if draft is None:
        raise WorkflowError("not_found", f"no draft {draft_id!r}")

    from_state = draft.state
    if from_state in TERMINAL_STATES:
        raise WorkflowError(
            "illegal_transition", f"{from_state} is terminal; no transition allowed")
    if (from_state, to_state) not in TRANSITIONS:
        raise WorkflowError(
            "illegal_transition", f"{from_state} -> {to_state} is not an allowed transition")

    # RBAC: approve/reject are human-only privileged actions (I.6, R-CP-5).
    if to_state in APPROVER_ONLY_TARGETS and not actor.can_approve:
        raise WorkflowError(
            "forbidden",
            f"role {actor.role!r} cannot move a draft to {to_state} (approver/admin only)")

    # Reason is mandatory where the machine demands it (Reject).
    if to_state in REASON_REQUIRED_TARGETS and not (reason or "").strip():
        raise WorkflowError("reason_required", f"a reason is required to move to {to_state}")

    # Provenance invariant (R-GR-1): no Approved while flagged claims are unsourced.
    from .schema import APPROVED
    if to_state == APPROVED and store.has_unresolved_flagged_claims(conn, draft_id):
        raise WorkflowError(
            "unresolved_citations",
            "draft has unresolved flagged claims; resolve all citations before approval")

    store.set_state(conn, draft_id, to_state)
    at = _now()
    store.append_review_event(conn, ReviewEvent(
        id=make_review_event_id(draft_id, to_state, at),
        draft_id=draft_id, from_state=from_state, to_state=to_state,
        actor=actor.id, reason=(reason or None), at=at,
    ))
    draft.state = to_state
    log.info("draft %s: %s -> %s by %s", draft_id, from_state, to_state, actor.id)
    return draft


def create_root(conn, draft: Draft, actor: User, reason: str = "generated") -> Draft:
    """Persist a brand-new draft lineage (version 1) in `Generated` and record its
    creation as the first audit event. Used by the drafting pipeline and the seed
    importer — both create fresh lineages rather than forking an existing one."""
    draft.state = GENERATED
    draft.version = 1
    draft.parent_version_id = None
    if not draft.root_id:
        draft.root_id = draft.id
    store.upsert_draft(conn, draft)
    at = draft.created_at or _now()
    store.append_review_event(conn, ReviewEvent(
        id=make_review_event_id(draft.id, GENERATED, at),
        draft_id=draft.id, from_state=None, to_state=GENERATED,
        actor=actor.id, reason=reason, at=at,
    ))
    return draft


def new_version(
    conn, parent_id: str, new_body: dict, actor: User, action: str,
) -> Draft:
    """Fork a child draft from `parent_id` carrying `new_body` (R-CP-4: copilot/edit
    actions create a new version, never mutate in place).

    The child enters `Revised` if the parent was already in the review loop, else
    `Generated`. The fork is itself recorded as an audit event so the lineage is
    intact. Returns the new head Draft."""
    parent = store.get_draft(conn, parent_id)
    if parent is None:
        raise WorkflowError("not_found", f"no draft {parent_id!r}")

    child_state = REVISED if parent.state in (IN_REVIEW, REVISED) else GENERATED
    version = parent.version + 1
    child_id = make_draft_version_id(parent.root_id, version)
    at = _now()
    child = Draft(
        id=child_id, leader_id=parent.leader_id, primary_topic=parent.primary_topic,
        root_id=parent.root_id, version=version, parent_version_id=parent.id,
        issue_id=parent.issue_id, projection_id=parent.projection_id, type=parent.type,
        source_brief_id=parent.source_brief_id, body=new_body, state=child_state,
        ai_assisted=True, created_by=actor.id, created_at=at,
    )
    store.upsert_draft(conn, child)
    store.append_review_event(conn, ReviewEvent(
        id=make_review_event_id(child_id, child_state, at),
        draft_id=child_id, from_state=parent.state, to_state=child_state,
        actor=actor.id, reason=f"copilot:{action}", at=at,
    ))
    log.info("draft lineage %s: v%d created by %s (%s)", parent.root_id, version, actor.id, action)
    return child
