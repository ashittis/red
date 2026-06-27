"""Layer 5 — Human-in-the-loop Drafting Copilot data model.

This layer re-centres RED on a reviewed comms workflow: the lower layers (L0-L4)
research and *generate*; here a trained team *reviews, refines, and approves* before
anything leaves the building under a leader's name. The spine is the Draft review
state machine (see STATES / TRANSITIONS below) plus an append-only audit log.

Field/serialization conventions mirror Layer 1/2/3 schema.py so the SQLite +
JSON-in-TEXT patterns stay identical across layers (deterministic sha256 ids,
list/dict fields JSON-encoded into TEXT columns, flat tables for a mechanical
Postgres migration later).

Entities (PRD II.4):
  Issue / Development  — durable topic + its dated, sourced events (seedable from L1/L2)
  VoiceProfile         — a leader's corpus-grounded style basis (built in Phase 3)
  Projection           — how a leader is positioned on an issue (Phase 5)
  Draft                — a versioned, state-tracked artifact (L3 LeaderBrief = seed v1)
  Citation             — a claim-level link from draft text to a corpus/news source
  ReviewEvent          — one immutable audit row per state transition
  User                 — analyst | reviewer | approver | admin (RBAC)
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Optional

# --------------------------------------------------------------------------- #
# Review state machine (PRD I.6) — the spine.
#
# There is no path from generation to external use that skips human approval.
# Approve/Reject are human-only (enforced by RBAC in workflow.py); every
# transition appends an immutable ReviewEvent.
# --------------------------------------------------------------------------- #
GENERATED = "Generated"
IN_REVIEW = "InReview"
REVISED = "Revised"
APPROVED = "Approved"
REJECTED = "Rejected"
ARCHIVED = "Archived"

STATES: list[str] = [GENERATED, IN_REVIEW, REVISED, APPROVED, REJECTED, ARCHIVED]

# Allowed (from -> to) transitions. Anything not listed here is rejected by
# workflow.transition(). Mirrors the mermaid diagram in the PRD.
TRANSITIONS: set[tuple[str, str]] = {
    (GENERATED, IN_REVIEW),   # assigned to reviewer
    (IN_REVIEW, GENERATED),   # redirect (regenerate with new guidance)
    (IN_REVIEW, REVISED),     # human edits (incl. copilot-assisted edits)
    (REVISED, IN_REVIEW),     # re-submit
    (IN_REVIEW, APPROVED),    # reviewer approves (human-only)
    (IN_REVIEW, REJECTED),    # reviewer rejects (reason required)
    (APPROVED, ARCHIVED),     # used / superseded
}

# Terminal states — no outbound transitions.
TERMINAL_STATES: set[str] = {REJECTED, ARCHIVED}

# Transitions gated to the approver/admin roles (R-CP-5 / I.6: approve+reject are
# human-only privileged actions). Everything else is open to analyst+.
APPROVER_ONLY_TARGETS: set[str] = {APPROVED, REJECTED}

# Transitions that require a free-text reason on the ReviewEvent.
REASON_REQUIRED_TARGETS: set[str] = {REJECTED}

# RBAC roles, least -> most privilege.
ROLES: list[str] = ["analyst", "reviewer", "approver", "admin"]


# --------------------------------------------------------------------------- #
# Deterministic id helpers (idempotent re-runs; mirror make_leader_brief_id).
# --------------------------------------------------------------------------- #
def _hid(prefix: str, key: str, n: int = 24) -> str:
    return f"{prefix}_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:n]


def make_draft_root_id(seed_key: str) -> str:
    """Root (v1) id for a draft lineage. For an L3-seeded draft, seed_key is the
    source LeaderBrief id, so re-importing the same brief is idempotent."""
    return _hid("drf", (seed_key or "").strip())


def make_draft_version_id(root_id: str, version: int) -> str:
    """Deterministic id for version N of a lineage. v1's id == its root_id."""
    if version <= 1:
        return root_id
    return _hid("drf", f"{root_id}||v{version}")


def make_issue_id(title: str) -> str:
    return _hid("iss", (title or "").strip().lower())


def make_development_id(source_url: str, title: str = "") -> str:
    return _hid("dev", (source_url or title or "").strip().lower())


def make_projection_id(issue_id: str, leader_id: str) -> str:
    return _hid("prj", f"{issue_id}||{(leader_id or '').strip().lower()}")


def make_voice_profile_id(leader_id: str) -> str:
    return _hid("vpr", (leader_id or "").strip().lower())


def make_citation_id(draft_id: str, claim_span: str) -> str:
    return _hid("cit", f"{draft_id}||{(claim_span or '').strip()}")


def make_review_event_id(draft_id: str, to_state: str, at: str) -> str:
    # `at` (timestamp) is part of the key: a draft can re-enter a state, and each
    # entry is a distinct immutable audit row.
    return _hid("rev", f"{draft_id}||{to_state}||{at}", n=24)


def make_user_id(name: str) -> str:
    return _hid("usr", (name or "").strip().lower(), n=16)


# --------------------------------------------------------------------------- #
# Dataclasses
# --------------------------------------------------------------------------- #
def _filter_known(cls, d: dict[str, Any]) -> dict[str, Any]:
    known = cls.__dataclass_fields__.keys()
    return {k: v for k, v in d.items() if k in known}


@dataclass
class User:
    id: str
    name: str
    role: str = "analyst"  # analyst | reviewer | approver | admin

    @property
    def can_approve(self) -> bool:
        return self.role in ("approver", "admin")

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "role": self.role}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "User":
        return cls(**_filter_known(cls, d))


@dataclass
class Issue:
    id: str
    title: str
    summary: str = ""
    status: str = "open"  # open | closed
    created_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "summary": self.summary,
                "status": self.status, "created_at": self.created_at}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Issue":
        return cls(**_filter_known(cls, d))


@dataclass
class Development:
    id: str
    title: str
    issue_ids: list[str] = field(default_factory=list)
    source_url: Optional[str] = None
    publisher: Optional[str] = None
    published_at: Optional[str] = None
    body: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "issue_ids": self.issue_ids,
                "source_url": self.source_url, "publisher": self.publisher,
                "published_at": self.published_at, "body": self.body}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Development":
        return cls(**_filter_known(cls, d))


@dataclass
class VoiceProfile:
    id: str
    leader_id: str
    corpus_doc_ids: list[str] = field(default_factory=list)
    style_features: dict = field(default_factory=dict)
    last_built: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "leader_id": self.leader_id,
                "corpus_doc_ids": self.corpus_doc_ids,
                "style_features": self.style_features, "last_built": self.last_built}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "VoiceProfile":
        return cls(**_filter_known(cls, d))


@dataclass
class Projection:
    id: str
    issue_id: str
    leader_id: str
    stance: str = ""
    tone: str = ""
    framing: str = ""
    humor_level: float = 0.0  # 0.0 = none (never default-on, R-IS-4)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "issue_id": self.issue_id, "leader_id": self.leader_id,
                "stance": self.stance, "tone": self.tone, "framing": self.framing,
                "humor_level": self.humor_level}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Projection":
        return cls(**_filter_known(cls, d))


# JSON-serialized columns on Draft — store.py round-trips these.
DRAFT_JSON_FIELDS = ("body",)


@dataclass
class Draft:
    """One version of a draft. Every copilot mutation creates a NEW Draft row
    (R-CP-4: never silent in-place mutation), chained via parent_version_id and
    sharing root_id across the lineage. `state` is written ONLY by workflow.py."""
    id: str
    leader_id: str
    primary_topic: str = ""
    # --- lineage / versioning ---
    root_id: str = ""                       # v1's id; constant across the lineage
    version: int = 1
    parent_version_id: Optional[str] = None
    # --- context ---
    issue_id: Optional[str] = None
    projection_id: Optional[str] = None
    type: str = "speech"                     # speech | statement | response | brief
    source_brief_id: Optional[str] = None    # the L3 LeaderBrief this was seeded from
    # --- the artifact (mirrors LeaderBrief's bundle: speech_ta/gloss/points/...) ---
    body: dict = field(default_factory=dict)
    # --- review ---
    state: str = GENERATED
    ai_assisted: bool = True                  # R-GR-6: internal AI-origin labelling
    # --- meta ---
    created_by: Optional[str] = None
    created_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "leader_id": self.leader_id, "primary_topic": self.primary_topic,
            "root_id": self.root_id, "version": self.version,
            "parent_version_id": self.parent_version_id, "issue_id": self.issue_id,
            "projection_id": self.projection_id, "type": self.type,
            "source_brief_id": self.source_brief_id, "body": self.body,
            "state": self.state, "ai_assisted": self.ai_assisted,
            "created_by": self.created_by, "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Draft":
        return cls(**_filter_known(cls, d))


@dataclass
class Citation:
    """A claim-level link from draft text to a corpus doc or news source (R-GR-1).

    A `flagged` factual claim that is not yet `resolved` blocks the draft's
    transition to Approved (the provenance invariant, enforced in workflow.py).
    """
    id: str
    draft_id: str
    claim_span: str                          # the asserted claim text
    source_type: str = "corpus"              # corpus | news
    source_ref: Optional[str] = None         # resolved corpus position / news item id
    resolved: bool = False
    flagged: bool = True                      # is this a factual claim needing a source?

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "draft_id": self.draft_id, "claim_span": self.claim_span,
                "source_type": self.source_type, "source_ref": self.source_ref,
                "resolved": self.resolved, "flagged": self.flagged}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Citation":
        return cls(**_filter_known(cls, d))


@dataclass
class ReviewEvent:
    """One immutable audit row per Draft state transition (R-GR-5). Never updated
    or deleted — store.py installs DB triggers that ABORT UPDATE/DELETE."""
    id: str
    draft_id: str
    from_state: Optional[str]
    to_state: str
    actor: str                               # user id
    reason: Optional[str] = None
    at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "draft_id": self.draft_id, "from_state": self.from_state,
                "to_state": self.to_state, "actor": self.actor, "reason": self.reason,
                "at": self.at}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ReviewEvent":
        return cls(**_filter_known(cls, d))
