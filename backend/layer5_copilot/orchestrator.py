"""Copilot Orchestrator — stateless intent router (PRD II.2).

The side panel sends `{action, context, params}` where `context` is the Context Object
(II.5: which screen / leader / issue / draft is in focus). The orchestrator resolves the
action to a service call and enforces two product invariants so individual screens never
have to:

  - R-CP-4: a MUTATING action creates a NEW Draft version (never an in-place edit). It
    does this only through the Workflow Service, which is the sole writer of draft state.
  - R-CP-5: the copilot can propose but never approve. No action here ever drives the
    review state machine toward Approved/Rejected — those are human-only and live behind
    the /api/drafts transition endpoint.

It holds no state of its own; everything it needs is in the request plus the stores.
"""
from __future__ import annotations

import logging
from typing import Optional

from . import drafting, guardrail, store, workflow
from .schema import Projection, User

log = logging.getLogger("layer5.orchestrator")

# Guardrail actions run the provenance pass and return citations (neither a new version
# nor free text).
GUARDRAIL_ACTIONS = {"cite_sources"}


class OrchestratorError(Exception):
    """Bad copilot request. `code` maps to an HTTP status in the router:
    unknown_action(422) · missing_context(422) · not_found(404) · generation_failed(502)."""
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def available_actions() -> list[str]:
    return drafting.ALL_ACTIONS + sorted(GUARDRAIL_ACTIONS)


def generate(
    conn, leader_id: str, topic: str, actor: User, projection: Optional[Projection] = None,
) -> dict:
    """Generate a NEW draft lineage from scratch (research -> outline -> draft ->
    guardrail). Distinct from act(), which scopes to an existing draft. Returns the new
    draft (v1, Generated) with its citations already written."""
    try:
        draft = drafting.generate_draft(conn, leader_id, topic, actor, projection)
    except Exception as e:
        log.warning("draft generation failed (%s/%s): %s", leader_id, topic, e)
        raise OrchestratorError("generation_failed", f"generation failed: {e}")
    return {"action": "generate", "kind": "version", "version": draft.to_dict()}


def generate_research(conn, leader_id: str, topic: str, actor: User) -> dict:
    """Produce a deep-research brief (a reviewable artifact, R-IS-2)."""
    try:
        draft = drafting.generate_research_brief(conn, leader_id, topic, actor)
    except Exception as e:
        log.warning("research brief generation failed (%s/%s): %s", leader_id, topic, e)
        raise OrchestratorError("generation_failed", f"generation failed: {e}")
    return {"action": "research", "kind": "version", "version": draft.to_dict()}


def generate_parliament(
    conn, brief_id: str, actor: User, projection: Optional[Projection] = None,
) -> dict:
    """Generate a Parliament-ready speech from an APPROVED research brief (R-IS-3). The
    fact-check gate (R-GR-4) surfaces as a 'brief_not_approved' error if the brief isn't
    approved yet."""
    try:
        draft = drafting.generate_parliament_draft(conn, brief_id, actor, projection)
    except drafting.FactCheckGateError as e:
        raise OrchestratorError("brief_not_approved", str(e))
    except Exception as e:
        log.warning("parliament generation failed (%s): %s", brief_id, e)
        raise OrchestratorError("generation_failed", f"generation failed: {e}")
    return {"action": "parliament", "kind": "version", "version": draft.to_dict()}


def act(
    conn, action: str, context: dict, actor: User, params: Optional[dict] = None,
) -> dict:
    """Resolve one copilot action. Returns a small result envelope:

      mutating -> {"action", "kind": "version", "version": <new Draft dict>}
      read     -> {"action", "kind": "text", "text": "..."}
    """
    params = params or {}
    context = context or {}
    if action not in available_actions():
        raise OrchestratorError("unknown_action", f"unknown copilot action {action!r}")

    # Every action is scoped to a draft in focus (the Context Object's draft_id).
    draft_id = context.get("draft_id")
    if not draft_id:
        raise OrchestratorError(
            "missing_context", f"action {action!r} requires a draft in context (draft_id)")
    draft = store.get_draft(conn, draft_id)
    if draft is None:
        raise OrchestratorError("not_found", f"no draft {draft_id!r}")

    try:
        if action in drafting.MUTATING_ACTIONS:
            new_body = drafting.apply_action(draft.body, action, params)
        elif action in drafting.READ_ACTIONS:
            text = drafting.summarize(draft.body)
        elif action in GUARDRAIL_ACTIONS:
            summary = guardrail.run_guardrail(conn, draft, draft.primary_topic)
    except OrchestratorError:
        raise
    except Exception as e:  # LLM/provider failure (RuntimeError from generate_json, etc.)
        log.warning("copilot action %s failed: %s", action, e)
        raise OrchestratorError("generation_failed", f"generation failed: {e}")

    if action in GUARDRAIL_ACTIONS:
        # Provenance pass: return the citations + a tally. No version, no state change.
        cits = [c.to_dict() for c in store.citations_for(conn, draft_id)]
        return {"action": action, "kind": "citations", "summary": summary, "citations": cits}

    if action in drafting.READ_ACTIONS:
        return {"action": action, "kind": "text", "text": text}

    # Mutating: fork a new version through the Workflow Service (R-CP-4). The orchestrator
    # never sets state itself — new_version records the fork as an audit event and the
    # analyst submits it through the human review machine afterwards.
    child = workflow.new_version(conn, draft_id, new_body, actor, action)
    return {"action": action, "kind": "version", "version": child.to_dict()}
