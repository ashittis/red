"""Config loader — every layer reads model names and paths from here, so a model
swap or path change is a one-file edit (backend/config/settings.yaml).

ROOT is the backend dir; data/, config/, chroma_db/ all live under it.
Secrets load from backend/.env first, then the repo-root .env as a fallback.
"""
from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

# backend/ root (this file is at backend/common/config.py)
ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parent

# Load env once at import. backend/.env wins; repo-root .env fills gaps.
load_dotenv(REPO_ROOT / ".env")
load_dotenv(ROOT / ".env", override=True)


@functools.lru_cache(maxsize=1)
def settings() -> dict[str, Any]:
    """Parse backend/config/settings.yaml once and cache it."""
    with open(ROOT / "config" / "settings.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@functools.lru_cache(maxsize=1)
def topics() -> dict[str, Any]:
    """Parse the canonical topic ontology once and cache it."""
    cfg = settings()
    with open(ROOT / cfg["paths"]["topics"], encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve(rel_path: str) -> Path:
    """Resolve a config-relative path against the backend root."""
    return ROOT / rel_path
