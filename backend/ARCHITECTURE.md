# RED Backend — Architecture & Layer Plan

Monorepo split: **`backend/`** (this) + **`frontend/`** (UI, planned). `requirements.txt`
and `.venv` live at the repo root; everything Python lives under `backend/`.

RED is a 5-layer agentic stack (per `docs/roadmap.md`). **Layer 0 is built**;
Layers 1–4 are **planned here, not yet implemented**. Each layer is its own package
under `backend/`, sharing infrastructure via `backend/common/`.

```
┌─ Layer 4  Social Intelligence  (Tamil voter pulse)
├─ Layer 3  Leader Engine        (per-MLA briefs, speeches)
├─ Layer 2  Narrative Engine     (event → DMK frame)
├─ Layer 1  Ingestion Engine     (raw world → ideology-tagged context)
└─ Layer 0  Ideology Engine      (always-on foundation)   ✅ BUILT
        every layer above validates through Layer 0's ideology_check()
```

## Current structure (built)

```
backend/
├── common/                     # shared infra — used by ALL layers
│   ├── config.py               #   settings + topics loader (ROOT = backend/)
│   ├── vocab.py                #   POLICY_AREAS, SOURCE_TYPES, STRENGTHS (cross-layer)
│   └── llm_clients.py          #   OpenAI + Gemini(Vertex) clients, embeddings
├── config/
│   ├── settings.yaml           #   models, paths, tiers, authority weights
│   └── topics.yaml             #   canonical topic ontology
├── layer0_ideology/            # ✅ Layer 0 — Ideology Engine
│   ├── schema.py               #   PositionStatement (atomic unit)
│   ├── extract.py              #   docs → positions (Gemini) + manifest
│   ├── embed_store.py          #   positions → ChromaDB (2 collections)
│   └── ideology_check.py       #   ideology_check() — the deliverable
├── scripts/
│   ├── run_extraction.py  run_embedding.py  run_check.py
│   └── acquire/                #   download / ocr_gemini / transcribe / metadata
├── tests/
├── data/                       # raw + extracted corpus, manifest
└── chroma_db/                  # vector store (gitignored)
```

## Planned layers (NOT built — shape only)

Each is a sibling package `backend/layerN_<name>/`, reusing `common/` (config,
LLM clients, embeddings) and calling `layer0_ideology.ideology_check()` before any
output leaves the system. Build order follows the roadmap (1 → 4).

### `backend/layer1_ingestion/`  — Ingestion Engine
Pull the raw world in, ideology-tag it at the door.
- **Sources:** Tamil RSS (Dinamani, Dinamalar, Murasoli), The Hindu TN, social.
- **Pipeline:** fetch → dedup → DMK-aware enrichment (tag policy_area from the
  SAME `common/vocab.POLICY_AREAS`, opportunity/risk, affected constituencies) → store.
- **Likely modules:** `sources.py` (feed registry), `fetch.py`, `enrich.py`
  (Gemini, prompt mirrors Layer 0's closed vocab), `store.py` (Postgres or Chroma).
- **Reuses:** `common.llm_clients`, `common.vocab`, `layer0.ideology_check`.

### `backend/layer2_narrative/`  — Narrative Engine
Event → "what does this mean for DMK?"
- **Output:** 3-part brief — political significance, recommended frame, opposition
  risk (AIADMK/BJP). System prompt permanently DMK-framed.
- **Likely modules:** `narrative.py` (brief generator), `prompts.py`.
- **Reuses:** Layer 1 enriched events as input; validates frame via `ideology_check`.

### `backend/layer3_leader/`  — Leader Engine
Strategy → what a specific MLA/MP should say.
- **Data:** per-leader JSON profiles (style, constituency issues, approval).
- **Output:** positioning rec + Tamil speech draft + bilingual talking points +
  "what not to say". Every output ideology-checked before return.
- **Likely modules:** `profiles/` (leader data), `leader_engine.py`, `speech.py`.

### `backend/layer4_social/`  — Social Intelligence
Tamil Nadu voter pulse.
- **Monitor:** X, YouTube/Facebook comments, Telegram, r/tamilnadu.
- **Pipeline:** two-pass Tamil sentiment (Gemini translate → GPT-4o classify),
  emerging-narrative + spike detection. Feeds Layers 2 & 3 as real-time context.
- **Likely modules:** `collectors/`, `sentiment.py`, `trends.py`.

### Cross-cutting (added when a layer needs it)
- **`backend/api/`** — FastAPI service exposing each layer + the output bundle to
  `frontend/` (WebSocket streaming for the war-room UI).
- **`common/`** grows as needed: a shared Postgres client, a translation helper,
  a Tamil-text utility — promoted here the moment a second layer needs them.

## Conventions for new layers
1. New layer = new `backend/layerN_<name>/` package with `__init__.py`.
2. All model names + paths come from `config/settings.yaml` (never hardcoded).
3. Policy/topic tags come from `common/vocab.py` + `config/topics.yaml` — never
   free text, so layers stay queryable against each other.
4. Anything outward-facing runs through `layer0_ideology.ideology_check()` first.
5. Shared code → `common/`. Layer-specific prompts/logic stay in the layer.
