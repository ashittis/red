#!/usr/bin/env python3
"""Pre-flight check (PHASE0 Step 0/3 gate): confirm every external dependency
authenticates and responds before spending time on the corpus.

  python backend/scripts/smoke_test.py

Tests: OpenAI embeddings, OpenAI chat (judge), Gemini via Vertex (with model
discovery if the configured one is unavailable), and local e5 embeddings.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.common.config import settings  # noqa: E402

OK, FAIL = "✅", "❌"

# Candidate Gemini models to fall back to if the configured one is unavailable
# (model lineups drift; 1.5 is retired on Vertex by 2026).
GEMINI_CANDIDATES = [
    "gemini-2.5-pro", "gemini-2.5-flash",
    "gemini-2.0-flash", "gemini-2.0-flash-001",
    "gemini-1.5-pro",
]


def test_openai_embed():
    from backend.common.llm_clients import embed_english
    v = embed_english(["language policy and federalism"])[0]
    print(f"{OK} OpenAI embeddings: dim={len(v)}")


def test_openai_chat():
    from backend.common.llm_clients import openai_client
    model = settings()["validation"]["model"]
    r = openai_client().chat.completions.create(
        model=model, max_tokens=5,
        messages=[{"role": "user", "content": "Reply with the word OK"}],
    )
    print(f"{OK} OpenAI chat ({model}): {r.choices[0].message.content!r}")


def test_gemini():
    from google.genai import types
    from backend.common.llm_clients import gemini_client
    client = gemini_client()
    configured = settings()["extraction"]["model"]

    candidates = [configured] + [m for m in GEMINI_CANDIDATES if m != configured]
    last_err = None
    for model in candidates:
        try:
            r = client.models.generate_content(
                model=model, contents="Reply with the word OK",
                config=types.GenerateContentConfig(max_output_tokens=5, temperature=0),
            )
            tag = "configured" if model == configured else "FALLBACK — update settings.yaml"
            print(f"{OK} Gemini/Vertex ({model}) [{tag}]: {(r.text or '').strip()!r}")
            return model
        except Exception as e:
            last_err = e
            msg = str(e)
            if "aiplatform.googleapis.com" in msg or "has not been used" in msg or "SERVICE_DISABLED" in msg:
                print(f"{FAIL} Vertex AI API not enabled. Run:")
                print("    gcloud services enable aiplatform.googleapis.com --project storyboard-494709")
                return None
            print(f"   …{model} unavailable ({type(e).__name__})")
    print(f"{FAIL} No Gemini model worked. Last error: {last_err}")
    return None


def test_e5():
    from backend.common.llm_clients import embed_multilingual
    v = embed_multilingual(["தமிழ் மொழி"], is_query=False)[0]
    print(f"{OK} Local e5 multilingual: dim={len(v)} (downloads the model on first run)")


def main():
    print("=== RED Layer 0 — dependency smoke test ===")
    for name, fn in [
        ("OpenAI embeddings", test_openai_embed),
        ("OpenAI chat", test_openai_chat),
        ("Gemini / Vertex", test_gemini),
        ("Local e5", test_e5),
    ]:
        try:
            fn()
        except Exception as e:
            print(f"{FAIL} {name}: {type(e).__name__}: {str(e)[:200]}")
    print("=== done ===")


if __name__ == "__main__":
    main()
