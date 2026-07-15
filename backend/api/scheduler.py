"""Auto-refresh scheduler — keeps the war-room current without manual CLI runs.

"Real-time" for news is necessarily periodic: RSS feeds update on the order of minutes,
and each cycle runs LLM-heavy stages (Gemini translate/enrich, narrative synthesis). So
this is an in-process asyncio loop that, on an interval, runs the live chain end to end:

    Layer 1 ingest_all  ->  Layer 2 narrative.run  ->  Layer 5 seed_news.import_news

The frontend then polls the read endpoints (and GET /api/refresh/status) so every screen
reflects the latest without a manual click. The heavy pipeline runs in a worker thread
(asyncio.to_thread) so it never blocks the event loop, and each stage is guarded by the
existing per-layer run-locks so it can't collide with a manual run.

COST/QUOTA: every cycle makes real Vertex/OpenAI calls. Interval + on/off are configurable
(settings.yaml `realtime:` or env RED_REALTIME_ENABLED / RED_REALTIME_INTERVAL_MIN). It is
OFF unless explicitly enabled, so it never silently burns quota.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException

from backend.common.config import settings
from backend.layer1_ingestion import pipeline as l1
from backend.layer2_narrative import pipeline as l2
from backend.layer5_copilot import seed_news
from .run_lock import guard

log = logging.getLogger("api.scheduler")

_state: dict = {
    "enabled": False, "interval_s": 900.0, "run_narrative": True,
    "running": False, "runs": 0,
    "last_started": None, "last_finished": None,
    "last_result": None, "last_error": None,
}
_task: Optional[asyncio.Task] = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _env_bool(name: str) -> Optional[bool]:
    v = os.environ.get(name)
    if v is None:
        return None
    return v.strip().lower() in ("1", "true", "yes", "on")


def _cfg() -> tuple[bool, float, bool]:
    """(enabled, interval_seconds, run_narrative) — env overrides settings.yaml `realtime`."""
    rc = (settings().get("realtime") or {}) if isinstance(settings(), dict) else {}
    enabled = _env_bool("RED_REALTIME_ENABLED")
    if enabled is None:
        enabled = bool(rc.get("enabled", False))
    interval_min = os.environ.get("RED_REALTIME_INTERVAL_MIN")
    interval_min = float(interval_min) if interval_min else float(rc.get("interval_minutes", 15))
    run_narrative = bool(rc.get("run_narrative", True))
    return enabled, max(1.0, interval_min) * 60.0, run_narrative


def _run_pipeline_sync(run_narrative: bool) -> dict:
    """One full refresh cycle (blocking). Each stage is lock-guarded and isolated so a
    single stage failing (e.g. quota) degrades that stage, never the whole loop."""
    summary: dict = {}
    # 1) Ingest fresh news from the enabled feeds.
    try:
        with guard("ingestion"):
            summary["ingestion"] = l1.ingest_all()
    except HTTPException:
        summary["ingestion"] = {"skipped": "a run is already in progress"}
    except Exception as e:
        log.warning("ingestion stage failed: %s", e)
        summary["ingestion"] = {"error": str(e)}
    # 2) Cluster + synthesize narrative briefs (LLM).
    if run_narrative:
        try:
            with guard("briefs"):
                summary["narrative"] = l2.run()
        except HTTPException:
            summary["narrative"] = {"skipped": "a run is already in progress"}
        except Exception as e:
            log.warning("narrative stage failed: %s", e)
            summary["narrative"] = {"error": str(e)}
    # 3) Rebuild Issues + Developments for the News board (cheap, no LLM).
    try:
        summary["seed"] = seed_news.import_news()
    except Exception as e:
        log.warning("seed stage failed: %s", e)
        summary["seed"] = {"error": str(e)}
    return summary


async def refresh_once() -> dict:
    """Run one cycle now. No-op (returns a skip) if a cycle is already running."""
    if _state["running"]:
        return {"skipped": "refresh already running"}
    _, _, run_narrative = _cfg()
    _state["running"] = True
    _state["last_started"] = _now()
    _state["last_error"] = None
    log.info("auto-refresh: cycle start")
    try:
        result = await asyncio.to_thread(_run_pipeline_sync, run_narrative)
        _state["last_result"] = result
        _state["runs"] += 1
        log.info("auto-refresh: cycle done — %s", result)
        return result
    except Exception as e:  # belt-and-braces; stages already catch their own
        _state["last_error"] = str(e)
        log.exception("auto-refresh cycle crashed")
        return {"error": str(e)}
    finally:
        _state["running"] = False
        _state["last_finished"] = _now()


async def _loop(interval_s: float) -> None:
    # Small initial delay so app startup stays snappy, then refresh on the interval.
    await asyncio.sleep(5)
    while True:
        try:
            await refresh_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("scheduler tick error")
        await asyncio.sleep(interval_s)


def start() -> None:
    """Launch the loop if enabled. Called from the app's startup lifespan."""
    global _task
    enabled, interval_s, run_narrative = _cfg()
    _state.update(enabled=enabled, interval_s=interval_s, run_narrative=run_narrative)
    if not enabled:
        log.info("realtime scheduler DISABLED — set realtime.enabled=true (settings.yaml) "
                 "or RED_REALTIME_ENABLED=true to turn on auto-refresh")
        return
    _task = asyncio.create_task(_loop(interval_s))
    log.info("realtime scheduler ON — refreshing every %.0fs", interval_s)


async def stop() -> None:
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass


def trigger() -> bool:
    """Fire a one-off refresh in the background (manual 'Refresh now'). Returns False if a
    cycle is already running."""
    if _state["running"]:
        return False
    asyncio.create_task(refresh_once())
    return True


def status() -> dict:
    enabled, interval_s, run_narrative = _cfg()
    return {**_state, "enabled": enabled, "interval_s": interval_s, "run_narrative": run_narrative}
