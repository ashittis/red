# RED Backend — Layer 0: Ideology Engine (Phase 0)

The always-on foundation of RED. It validates any proposed political
communication against DMK's documented 75-year ideology and returns an alignment
verdict. Every higher layer (ingestion, narrative, leader, social) calls
`ideology_check()`. Layers 1–4 are planned in [`ARCHITECTURE.md`](ARCHITECTURE.md).

Built per `../docs/PHASE0_BUILD_PLAN (1).md` (the 7-step build) and
`../docs/deep-research-report.md` (corpus tiers, metadata, ontology, validation).

All commands run from the **repo root** (`~/etc/red`); the venv + `requirements.txt`
live there, code lives under `backend/`.

## Pipeline

```
raw DMK docs ──[extract / Gemini(Vertex)]──► PositionStatement JSON + manifest
            ──[embed_store / OpenAI EN + local e5]──► ChromaDB (2 collections)
ideology_check(text) ── retrieve top-5 (both collections) ── judge (GPT-4o) ──► verdict
```

## Setup

```bash
# from repo root (~/etc/red)
python3.11 -m venv .venv && source .venv/bin/activate   # 3.11 — torch/whisper lag on 3.14
pip install -r requirements.txt          # heavy: torch (e5), whisper, chromadb
cp backend/.env.example backend/.env      # then fill in keys (see below)
# system deps for acquisition: brew install poppler ffmpeg
```

**Auth (configured in `backend/.env`):**
- **Gemini → Vertex AI:** `GOOGLE_GENAI_USE_VERTEXAI=true` + `GOOGLE_CLOUD_PROJECT`
  + `GOOGLE_CLOUD_LOCATION`. Credentials come from Application Default Credentials —
  run once: `gcloud auth application-default login`.
- **OpenAI:** `OPENAI_API_KEY` (alignment judge + English embeddings).

> Core-only (skip OCR/whisper for now):
> `pip install chromadb sentence-transformers openai google-genai pyyaml python-dotenv pytest`
>
> VS Code: set the interpreter to `.venv/bin/python` so diagnostics resolve imports.

Confirm the model names in `backend/config/settings.yaml` are still current before a
real run — valid on 2026-06-22; provider lineups drift.

## Workflow (one step at a time — verify before advancing)

```bash
# 0.5  Acquire corpus (auto-retrieve easy items; OCR/transcribe the hard ones)
python backend/scripts/acquire/download.py   --url <pdf-url> --dest backend/data/raw/manifestos \
        --type manifesto --language en --title "DMK Manifesto 2024" --provenance dmk.in
python backend/scripts/acquire/ocr_gemini.py --pdf <scanned.pdf> --type literature --language ta \
        --title "Nenjukku Needhi" --provenance archive.org --max-pages 5
python backend/scripts/acquire/transcribe.py --url <video> --dest backend/data/raw/speeches \
        --title "Stalin IDay 2023" --provenance youtube/KalaignarTV

# 4  Extract -> positions (start on 2-3 pages; READ the JSON before scaling)
python backend/scripts/run_extraction.py --file backend/data/raw/manifestos/dmk_2024.txt \
        --title "DMK Manifesto 2024" --type manifesto --language en

# 5  Embed -> ChromaDB (both collections)
python backend/scripts/run_embedding.py

# 6  Check (the deliverable)
python backend/scripts/run_check.py "DMK supports Hindi as the national language" --topic language_policy

# 7  Acceptance test (real API calls; refine the 20 cases against YOUR corpus)
python -m pytest backend/tests/test_ideology_check.py -m integration -v
```

Fast unit tests (no API): `python -m pytest backend/tests` (integration excluded by default).

## Phase 0 exit criteria

- tier_1 (2024 manifesto + Stalin CM speeches) extracted + embedded.
- `ideology_check()` returns a verdict in well under 5s.
- 20/20 (or close, documented) verdicts a DMK-literate reviewer agrees with.
- Manifest tracks extracted/embedded state; re-running is idempotent (no dupes).
- Every position traces back to a source. Target: ≥1000 validated positions for the
  full Tier A–C corpus.

## Layout

| Path | Purpose |
|---|---|
| `common/config.py` | Settings + topics loader (single source of truth) |
| `common/vocab.py` | Closed cross-layer vocab (`POLICY_AREAS`, `SOURCE_TYPES`, `STRENGTHS`) |
| `common/llm_clients.py` | OpenAI + Gemini(Vertex) clients, embeddings |
| `config/settings.yaml` · `config/topics.yaml` | Models/paths/tiers · topic ontology |
| `layer0_ideology/schema.py` | `PositionStatement` (most important file) |
| `layer0_ideology/extract.py` | Document → validated positions + manifest |
| `layer0_ideology/embed_store.py` | Positions → ChromaDB |
| `layer0_ideology/ideology_check.py` | `ideology_check()` — Phase 0 deliverable |
| `scripts/run_*.py` · `scripts/acquire/*.py` | Pipeline CLIs · corpus acquisition |
| `tests/` | Schema round-trip + 20-statement acceptance |

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the full 5-layer plan.
