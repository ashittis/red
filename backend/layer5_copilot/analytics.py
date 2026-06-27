"""Analytics (Phase 6) — the PRD I.8 success metrics, computed from copilot.db.

All metrics derive from the same audit/draft/citation tables the workflow already writes,
so they need no extra instrumentation:

  - control:   % of draft lineages that reached Approved (the hard invariant's health).
  - throughput: median research->approved time, from the first Generated audit event of a
                lineage to its Approved event.
  - sourcing:  % of flagged factual claims that have a resolved citation (R-GR-1).
  - by_state:  how many lineages sit in each review state right now.

A "lineage" is one draft thread (keyed by root_id); we measure the head version's state.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from . import store
from .schema import APPROVED, ARCHIVED


def _parse(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


def _median(xs: list[float]) -> Optional[float]:
    if not xs:
        return None
    s = sorted(xs)
    n = len(s)
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2


def compute(conn) -> dict:
    heads = store.head_drafts(conn)
    total = len(heads)

    by_state: dict[str, int] = {}
    approved_like = 0
    cycle_hours: list[float] = []
    for d in heads:
        by_state[d.state] = by_state.get(d.state, 0) + 1
        if d.state in (APPROVED, ARCHIVED):
            approved_like += 1
        # research -> approved time across the whole lineage's audit trail.
        trail = store.audit_trail_for_root(conn, d.root_id)
        started = next((_parse(e.at) for e in trail if e.to_state == "Generated"), None)
        approved_at = next((_parse(e.at) for e in trail if e.to_state == APPROVED), None)
        if started and approved_at and approved_at >= started:
            cycle_hours.append((approved_at - started).total_seconds() / 3600.0)

    # sourcing: resolved / flagged across every draft's citations.
    flagged = resolved = 0
    for d in heads:
        for c in store.citations_for(conn, d.id):
            if c.flagged:
                flagged += 1
                if c.resolved:
                    resolved += 1

    return {
        "total_drafts": total,
        "by_state": by_state,
        "approved_rate": round(approved_like / total, 3) if total else None,
        "median_research_to_approved_hours": (
            round(m, 2) if (m := _median(cycle_hours)) is not None else None
        ),
        "claims_flagged": flagged,
        "claims_resolved": resolved,
        "sourcing_rate": round(resolved / flagged, 3) if flagged else None,
    }
