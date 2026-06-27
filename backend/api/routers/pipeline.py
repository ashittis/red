"""Pipeline-runs router — reads the most recent run manifest of each layer.

Manifests are written by each layer's pipeline to settings()['layerN']['store']
['manifest_dir'] as `run_<YYYYMMDDTHHMMSS>.json` (so the lexically-largest filename is the
newest). Returns one summary row per layer for the "Pipeline Runs" screen and the sidebar's
"what's current" context.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends

from backend.common.config import ROOT, settings
from ..auth import require_token

router = APIRouter(prefix="/api/pipeline-runs", tags=["pipeline"], dependencies=[Depends(require_token)])

# layer label -> (settings layer key, the manifest count key that best represents "items")
_LAYERS = [
    ("ingestion", "layer1", "stored"),
    ("narrative", "layer2", "generated"),
    ("leader", "layer3", "generated"),
    ("social", "layer4", "stored"),
]


def _latest_manifest(manifest_dir: Path) -> dict | None:
    if not manifest_dir.is_dir():
        return None
    runs = sorted(manifest_dir.glob("run_*.json"))
    if not runs:
        return None
    try:
        return json.loads(runs[-1].read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


@router.get("")
def pipeline_runs() -> list[dict]:
    cfg = settings()
    out = []
    for label, key, count_key in _LAYERS:
        rel = cfg.get(key, {}).get("store", {}).get("manifest_dir")
        manifest = _latest_manifest(ROOT / rel) if rel else None
        if manifest is None:
            out.append({"layer": label, "last_run_at": None, "item_count": 0, "status": "never_run"})
        else:
            counts = manifest.get("counts", {})
            out.append({
                "layer": label,
                "last_run_at": manifest.get("run_at"),
                "item_count": counts.get(count_key, 0),
                "status": "ok",
            })
    return out
