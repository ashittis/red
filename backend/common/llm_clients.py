"""Shared LLM/embedding infrastructure for every layer. All external API calls
funnel through here, so swapping a model or auth mode is a one-file change.

Gemini supports two auth modes (auto-detected from env):
  - Vertex AI: GOOGLE_GENAI_USE_VERTEXAI=true + GOOGLE_CLOUD_PROJECT + GOOGLE_CLOUD_LOCATION
               (auth via Application Default Credentials — `gcloud auth application-default login`)
  - API key:   GEMINI_API_KEY (Google AI Studio)

Layer-specific prompt logic (DMK extraction, ideology judging) lives in the
layer packages, not here — this file stays generic.
"""
from __future__ import annotations

import json
import logging
import os
import re
from functools import lru_cache
from typing import Optional

from .config import settings

log = logging.getLogger("llm_clients")


def _env_true(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


# ------------------------------------------------------------------ #
# Client singletons (heavy SDKs imported lazily on first use).
# ------------------------------------------------------------------ #


@lru_cache(maxsize=1)
def openai_client():
    from openai import OpenAI

    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("OPENAI_API_KEY not set (put it in backend/.env)")
    return OpenAI(api_key=key)


@lru_cache(maxsize=1)
def gemini_client():
    """Current Gemini SDK (google-generativeai is end-of-life). Vertex or API key."""
    from google import genai

    if _env_true("GOOGLE_GENAI_USE_VERTEXAI"):
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
        if not project:
            raise RuntimeError(
                "GOOGLE_GENAI_USE_VERTEXAI=true but GOOGLE_CLOUD_PROJECT not set. "
                "Also run `gcloud auth application-default login` for credentials."
            )
        return genai.Client(vertexai=True, project=project, location=location)

    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError(
            "No Gemini auth: set GOOGLE_GENAI_USE_VERTEXAI=true (+ project/location) "
            "or GEMINI_API_KEY in backend/.env"
        )
    return genai.Client(api_key=key)


@lru_cache(maxsize=1)
def e5_model():
    """multilingual-e5-large-instruct — large model, load ONCE (lazy singleton)."""
    from sentence_transformers import SentenceTransformer

    name = settings()["embeddings"]["multilingual"]["model"]
    return SentenceTransformer(name)


# ------------------------------------------------------------------ #
# Generic helpers
# ------------------------------------------------------------------ #


def strip_json_fence(text: str) -> str:
    """Models sometimes wrap JSON in ```json ... ``` fences — strip them."""
    t = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.DOTALL)
    return m.group(1).strip() if m else t


def _salvage_json_object(raw: str) -> Optional[dict]:
    """Recover a JSON object from truncated output: take from the first '{' to the
    last '}' and try to parse. Best-effort; returns None if still unparseable.
    (Same logic Layers 0-3 each carry locally; centralized for generate_json.)"""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(raw[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _provider_for(model_name: str) -> str:
    """Infer which client a model id belongs to (overridable via cfg['provider'])."""
    m = (model_name or "").lower()
    if m.startswith(("gemini", "models/gemini")):
        return "gemini"
    return "openai"  # gpt-*, o1/o3/o4, etc.


def _openai_json(system_prompt: str, user_prompt: str, model_name: str, cfg: dict) -> str:
    resp = openai_client().chat.completions.create(
        model=model_name,
        temperature=cfg.get("temperature", 0.3),
        max_tokens=cfg.get("max_output_tokens", 4096),
        response_format={"type": "json_object"},
        timeout=cfg.get("request_timeout_s", 90),
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    return resp.choices[0].message.content or ""


def _gemini_json(system_prompt: str, user_prompt: str, model_name: str, cfg: dict) -> str:
    from google.genai import types

    timeout_ms = cfg.get("request_timeout_ms") or int(cfg.get("request_timeout_s", 90)) * 1000
    resp = gemini_client().models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=cfg.get("temperature", 0.3),
            max_output_tokens=cfg.get("max_output_tokens", 4096),
            response_mime_type="application/json",
            http_options=types.HttpOptions(timeout=timeout_ms),
        ),
    )
    return resp.text or ""


def generate_json(
    system_prompt: str, user_prompt: str, cfg: dict, primary_model: Optional[str] = None,
) -> tuple[dict, str]:
    """Generate a JSON object from a system+user prompt, trying the primary model and
    AUTOMATICALLY falling back to cfg['fallback_model'] on any failure (e.g. an OpenAI
    429 insufficient_quota -> Gemini). Returns (parsed_dict, model_actually_used) so the
    caller can record which model produced the output. Raises RuntimeError if every
    candidate fails.

    cfg keys used: model, fallback_model (opt), provider/fallback_provider (opt; else
    inferred from the model id), temperature, max_output_tokens, request_timeout_s,
    request_timeout_ms (opt), retries.
    """
    primary = primary_model or cfg["model"]
    candidates = [primary]
    fb = cfg.get("fallback_model")
    if fb and fb != primary:
        candidates.append(fb)
    retries = int(cfg.get("retries", 1))
    last_err: Optional[Exception] = None

    for idx, model_name in enumerate(candidates):
        is_primary = idx == 0
        provider = cfg.get("provider") if is_primary else cfg.get("fallback_provider")
        provider = provider or _provider_for(model_name)
        call = _gemini_json if provider == "gemini" else _openai_json
        for attempt in range(retries + 1):
            try:
                raw = strip_json_fence(call(system_prompt, user_prompt, model_name, cfg))
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    data = _salvage_json_object(raw)
                    if data is None:
                        raise ValueError(f"unparseable JSON: {raw[:200]}…")
                    log.warning("recovered object from truncated JSON (%s)", model_name)
                if not isinstance(data, dict):
                    raise ValueError(f"expected JSON object, got {type(data).__name__}")
                if not is_primary:
                    log.info("generated via fallback model %s", model_name)
                return data, model_name
            except Exception as e:
                last_err = e
                if attempt < retries:
                    log.warning("%s attempt %d failed (%s) — retrying",
                                model_name, attempt + 1, type(e).__name__)
                else:
                    log.warning("%s failed after %d attempts: %s", model_name, retries + 1, e)
        if idx + 1 < len(candidates):
            log.warning("falling back from %s to %s", model_name, candidates[idx + 1])
    raise RuntimeError(f"generation failed on all models {candidates}: {last_err}")


def embed_english(texts: list[str]) -> list[list[float]]:
    """English embeddings via the OpenAI embeddings API."""
    cfg = settings()["embeddings"]["english"]
    resp = openai_client().embeddings.create(model=cfg["model"], input=texts)
    return [d.embedding for d in resp.data]


def embed_multilingual(texts: list[str], is_query: bool) -> list[list[float]]:
    """Multilingual (Tamil + English) embeddings via local e5.

    CRITICAL: e5 requires a literal "query: " prefix on search queries and
    "passage: " on indexed corpus documents — a training-time convention that,
    if skipped, silently degrades retrieval with no error. Enforced here so
    callers can't forget.
    """
    prefix = "query: " if is_query else "passage: "
    vecs = e5_model().encode(
        [prefix + t for t in texts], normalize_embeddings=True, convert_to_numpy=True
    )
    return [v.tolist() for v in vecs]
