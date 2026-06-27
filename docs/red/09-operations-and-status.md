# 09 — Operations & Current Status

## Built vs. deferred (honest snapshot)
| Component | Status |
|---|---|
| **Layer 0 — Ideology Engine** | ✅ **complete** — 11,913 positions, 20/20 acceptance test passing, Phase 0 signed off |
| **Layer 0 — corpus** | ✅ Tiers A/B/C ingested (manifestos, budget speeches, governor's addresses, policy notes, Periyar/Anna/Kalaignar). Gaps (party constitution, resolutions, Stalin video speeches) logged in `data/corpus/missing_sources.csv` |
| **Layer 1 — Ingestion** | ✅ built end-to-end (fetch → dedup → translate → enrich → store) |
| **Layer 2 — Narrative** | ✅ built end-to-end (cluster → brief → validate → store) |
| **Layer 3 — Leader** | ✅ built end-to-end (route → generate → validate → store); 4 leader profiles |
| **Layer 4 — Social** | 🟡 **fetch + store live; sentiment + spike are deferred stubs** |
| **API (FastAPI)** | ✅ all routers; bearer auth; run-lock; SQLite concurrency bug fixed |
| **Frontend (war-room)** | ✅ all 8 pages; honest empty/loading/error states |
| **Cross-layer imports** | ✅ all 5 layers + API import cleanly (structural integration verified) |

**Remaining substantive work:** a **live whole-stack data run** (L1 ingest → L2 brief →
L3 speech → L4 social, end to end through the API/UI) and **enabling Layer 4's sentiment
+ spike stages**.

## Environment
- **Python 3.11** venv at repo-root `.venv`; `requirements.txt` at repo root.
- **Gemini via Vertex AI** — `backend/.env` has `GOOGLE_CLOUD_PROJECT`,
  `GOOGLE_CLOUD_LOCATION`, `GOOGLE_GENAI_USE_VERTEXAI=true`; auth via
  `gcloud auth application-default login`.
- **OpenAI** — `OPENAI_API_KEY` in `backend/.env` (judge + English embeddings).
- **API token** — `API_AUTH_TOKEN` in `backend/.env` (the war-room bearer token).
- Optional Layer 4 creds: `YOUTUBE_API_KEY`, `X_BEARER_TOKEN`, `REDDIT_CLIENT_*`.
- System deps for OCR/audio: `poppler`, `ffmpeg` (brew).

## Running it
```bash
# from repo root, venv active
# 1) backend API
python -m uvicorn backend.api.main:app --reload          # http://localhost:8000

# 2) frontend war-room (separate terminal)
cd frontend && npm run dev                                # http://localhost:5173
# paste the API_AUTH_TOKEN into the gate to enter
```

### Run the pipelines (each writes a manifest + is idempotent)
```bash
python backend/scripts/run_corpus.py                      # Layer 0: extract+embed corpus
# Layers 1-4 run via their pipeline.run() — exposed as POST /api/{briefs,leaders,social}/run
#   and the ingestion pipeline; trigger from the dashboard "Run" buttons or:
#   python -c "from backend.layer1_ingestion import pipeline; print(pipeline.ingest_all())"
#   python -c "from backend.layer2_narrative import pipeline; print(pipeline.run())"
#   python -c "from backend.layer3_leader   import pipeline; print(pipeline.run())"
#   python -c "from backend.layer4_social    import pipeline; print(pipeline.run())"
```

### Layer 0 corpus tooling
```bash
python backend/scripts/acquire/download.py   ...          # fetch a public PDF
python backend/scripts/acquire/ocr_gemini.py ...          # Gemini vision OCR (Tamil)
python backend/scripts/prepare_drops.py --dir founders    # convert dropped files + metadata
python backend/scripts/run_corpus.py --dir founders       # extract+embed a tier
python backend/scripts/run_check.py "some statement"      # one-off ideology check
python -m pytest backend/tests/test_ideology_check.py -m integration -v   # 20-statement acceptance
```

## Data on disk
```
backend/data/
├── raw/            source documents by tier (manifestos, founders, literature, …)
├── extracted/      Layer 0 position JSON per document
├── chroma_db/      Layer 0 vector store (positions_en, positions_multi)
├── ingested/       Layer 1: ingested.db + manifests
├── narratives/     Layer 2: narratives.db + manifests
├── leaders/        Layer 3: leader_briefs.db + manifests
├── social/         Layer 4: social.db + manifests
└── corpus/         REPORT.md, source_inventory.csv, missing_sources.csv, curation_log.csv
```

## Known issues / lessons banked
- **Whisper-small on CPU is inadequate for Tamil** political speech (garbled output) —
  needs whisper-large/GPU or a Tamil ASR service before that Tier-B source is usable.
- **SQLite + FastAPI** needs `check_same_thread=False` + WAL (fixed across all 4 layer
  stores) — concurrent dashboard panel loads 500'd before this.
- **Transient OpenAI network blips** can interrupt long embed runs — `run_corpus` now
  has per-doc embed retry + a skip-extraction fast path so recovery is instant.
- Archive harvesting is **low-precision** — it needs the LLM **quality gate**
  (`curate_harvest.py`) to quarantine noise (film certs, unrelated theses, garbled OCR)
  before ingestion.

## Cost controls
- Bulk extraction/translation/enrichment use **Gemini 2.5-flash** (cheap, fast); only
  the judge + brief/speech generation use **GPT-4o**.
- Layer 4 **X reads are circuit-broken** by a monthly ceiling (`x_read_counter`).
- All pipelines are **idempotent** — re-runs skip unchanged work, no duplicate spend.

## Security note
Outputs that go public (briefs' frames, leader speeches) are **gated by Layer 0** and
surfaced as `validated` / `flagged` — `flagged` items require human review before use.
The API is a single shared-token internal tool; rotate `API_AUTH_TOKEN` and the LLM keys
if they're ever exposed.
