# 02 — Architecture

## The 5-layer stack
RED is a **priority stack**: the Ideology Engine (Layer 0) is the always-on
foundation, loaded before anything else, and **every layer above validates through
it**. Higher layers read from lower ones.

```
Layer 4 — Social Intelligence   what TN voters are actually saying
Layer 3 — Leader Engine         what a specific MLA/MP should say & do
Layer 2 — Narrative Engine      what an event means for DMK (the brief)
Layer 1 — Ingestion Engine      pull the world in, DMK-tag it at the door
Layer 0 — Ideology Engine       DMK's documented 75-year doctrine  ◀── all validate here
```

## End-to-end data flow
```
 RSS / social ──▶ [L1] fetch → dedup → translate → DMK-enrich ──▶ ingested.db
                                    │ (every enriched item carries a Layer-0 verdict)
                                    ▼
                    [L2] cluster articles into EVENTS → generate 3-part DMK BRIEF
                         → re-validate the recommended frame via Layer 0
                         → status validated | flagged ──▶ narratives.db
                                    │
                    ┌───────────────┴───────────────┐
                    ▼                                ▼
   [L3] route brief → leader → speech +     [L4] fetch social posts → (sentiment +
        talking points → validate via L0          spike detection: DEFERRED) → social.db
        → leader_briefs.db
```
At every generative step the **outward-facing claim** (enrichment framing, brief
frame, leader speech) is passed through `Layer0.ideology_check()` before it's trusted.

## Cross-layer contracts (why the layers compose)
The layers stay queryable against each other because they share **closed vocabularies**:

- **`POLICY_AREAS`** (`backend/common/vocab.py`) — a fixed list (federalism,
  language_policy, social_justice, social_welfare, education, …). Layer 1 enrichment,
  Layer 0 positions, Layer 2/3 outputs all tag from the *same* list, so a topic in one
  layer matches the same topic in another.
- **Canonical topic ontology** (`backend/config/topics.yaml` + `normalize_topic()`) —
  free-form topics get normalized to canonical ids, so "anti-Hindi", "hindi imposition"
  and "language_policy" collapse to one id across all layers.
- **`ideology_check(text, topic_hint)`** — Layer 0's single, frozen interface.
- **`DMK_STANCES`** = `[opportunity, neutral, risk]` — defined once in Layer 1, reused
  verbatim by Layer 4 (never redefined).
- **`ideology_version`** (e.g. `DMK_v2026_1`) — stamped on everything; all layers agree.

## The validation pattern (the spine)
Three distinct validation points, all through the same Layer 0 function:
1. **Layer 1** checks *source material* — the proposed DMK framing of an incoming
   article (precomputed context, not a gate).
2. **Layer 2** checks its *own synthesis* — the recommended frame it invented. A frame
   that violates a **core** DMK position → brief marked `flagged` for human review.
3. **Layer 3** checks the *outward utterance* — the drafted leader speech. Misaligned →
   `flagged`, not auto-published.

This is what "ideology-consistent by construction" means in practice.

## Repository layout
```
red/
├── backend/
│   ├── common/            shared: config, vocab, llm_clients (OpenAI + Gemini/Vertex + e5)
│   ├── config/            settings.yaml (models/paths/tiers), topics.yaml, sources.yaml, harvest_sources.yaml
│   ├── layer0_ideology/   schema, extract, embed_store, ideology_check  (the corpus engine)
│   ├── layer1_ingestion/  fetchers/, dedup, translate, enrich, store, pipeline
│   ├── layer2_narrative/  cluster, narrative, prompts, store, pipeline
│   ├── layer3_leader/     profiles/, leader_engine, profiles.py, prompts, store, pipeline
│   ├── layer4_social/     fetchers/, sentiment, spike, sources, store, pipeline
│   ├── api/               FastAPI: main, auth, deps, run_lock, routers/*
│   ├── scripts/           run_extraction/embedding/check/corpus, acquire/, prepare_drops, curate_harvest
│   └── data/              raw/ extracted/ chroma_db/ ingested/ narratives/ leaders/ social/ corpus/
├── frontend/              React + Vite + Tailwind war-room UI
├── docs/                  this documentation + the original idea/roadmap/research
└── requirements.txt       (at repo root; .venv lives here too)
```

## Tech stack
| Concern | Choice |
|---|---|
| LLM — extraction / enrichment / translation / OCR | **Gemini 2.5 Flash via Vertex AI** (2.5 Pro as escalation) |
| LLM — judging / generation (briefs, speeches) | **OpenAI GPT-4o** (Gemini 2.5-flash fallback on quota) |
| Embeddings — English | OpenAI `text-embedding-3-small` |
| Embeddings — Tamil / multilingual | local `intfloat/multilingual-e5-large-instruct` |
| Vector store (Layer 0) | **ChromaDB** — two collections (English + multilingual) |
| Layer 1–4 storage | **SQLite** (one db per layer, WAL mode) |
| API | **FastAPI** + uvicorn, bearer-token auth |
| Frontend | **React 18 + TypeScript + Vite + Tailwind 4**, Recharts, Radix UI |
| Runtime | Python 3.11 venv; Vertex auth via `gcloud` ADC |

## Reliability patterns (applied everywhere)
Hard-won from building the corpus pipeline, now standard across the system:
- **Per-call timeout + per-item retry + skip-on-fail** on every LLM loop.
- **Truncated-JSON salvage** — recover valid objects from a cut-off model response.
- **Deterministic ids + upsert** — every record idempotent; re-runs never duplicate.
- **Per-run manifests** — each pipeline writes a JSON run-log with stage counts.
- **SQLite `check_same_thread=False` + WAL + busy_timeout** — so concurrent dashboard
  requests don't collide (a real bug that was found and fixed).
