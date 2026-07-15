"""In-process run locks — guarantee one pipeline run at a time per layer.

A pipeline run is blocking and can take minutes (Gemini ~30s/call). The run endpoints
are sync `def` handlers, so FastAPI runs them in its threadpool; this module gives each
pipeline a `threading.Lock` acquired non-blocking, so a second concurrent request gets a
clean 409 instead of two overlapping runs. Single-process only — fine for one team's tool.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

from fastapi import HTTPException, status

_locks: dict[str, threading.Lock] = {
    "ingestion": threading.Lock(),
    "briefs": threading.Lock(),
    "leaders": threading.Lock(),
    "social": threading.Lock(),
}


@contextmanager
def guard(name: str):
    """Hold the named pipeline's lock for the duration; 409 if already held."""
    lock = _locks[name]
    if not lock.acquire(blocking=False):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"a {name} run is already in progress",
        )
    try:
        yield
    finally:
        lock.release()
