# RED — Current Status

_Last updated: 2026-06-24_

**RED** is a 5-layer agentic political-strategy OS for the **DMK** party (Tamil Nadu).
Each layer reads from the one below and validates outward-facing output through Layer 0.

**Political reality the system is built on (post-2026):** DMK **lost** the 2026 assembly
election and is now the **OPPOSITION**; **TVK (Vijay) governs**, Vijay is Chief Minister.
This posture is encoded in the Layer 2 and Layer 3 prompts and the leader profiles.

---

## At a glance

| Layer | Name | Status | Store |
|---|---|---|---|
| 0 | Ideology Engine | ✅ Built (frozen) | ChromaDB (`chroma_db/`) |
| 1 | Ingestion Engine | ✅ Built | `data/ingested/ingested.db` |
| 2 | Narrative Engine | ✅ Built | `data/narratives/narratives.db` |
| 3 | Leader Engine | ✅ Built | `data/leaders/leader_briefs.db` |
| 4 | Social Intelligence | ✅ Built (offline-tested; live run pending creds) | `data/social/social.db` |
| — | API layer (`backend/api/`) | ✅ Built | — |
| — | Frontend (war-room UI) | ✅ Built | — |

```
Layer 4  Social Intelligence   ⬜  (Tamil voter pulse)
Layer 3  Leader Engine         ✅  (per-leader brief + Tamil speech)
Layer 2  Narrative Engine      ✅  (event → DMK strategic brief)
Layer 1  Ingestion Engine      ✅  (raw news → ideology-tagged articles)
Layer 0  Ideology Engine       ✅  (party brain; ideology_check())
         every layer above validates through Layer 0
```

---

## What's implemented

### Layer 0 — Ideology Engine ✅ (frozen)
- DMK corpus (manifestos, speeches, policy docs, founders, etc.) → extracted position
  statements → embedded into ChromaDB (English + multilingual collections).
- Deliverable: `ideology_check(text, topic_hint)` → `{verdict, confidence,
  core_position_violated, conflicting_position_id, explanation, retrieved_positions}`.
- **Do not modify** — interface is frozen; corpus is extended in a separate session.

### Layer 1 — Ingestion Engine ✅
- `backend/layer1_ingestion/` — fetch → semantic dedup → Tamil→EN translate → DMK-aware
  Gemini enrich → relevance-gated `ideology_check()` → SQLite.
- Sources (`config/sources.yaml`): ✅ The Hindu TN + Hindu Tamil; ⛔ dinamani/dinamalar/
  vikatan/nie_tn/murasoli disabled (bad feed URLs); ⏸ Twitter/X + YouTube deferred.
- Scripts: `run_ingestion.py`, `run_backfill.py`, `inspect_item.py`.
- **Data so far:** 5 articles (4 `ready`, 1 `filtered`) — smoke-tested, not run at volume.

### Layer 2 — Narrative Engine ✅
- `backend/layer2_narrative/` — load ready articles → cluster into events (72h window) →
  significance gate → GPT-4o 3-part brief (significance / Tamil frame + EN gloss /
  opposition risk) → re-validate frame via `ideology_check()` → SQLite.
- Scripts: `run_narrative.py`, `inspect_brief.py`.
- **Data so far:** 1 `validated` brief (`education_policy`).
- Read path for L3/L4: `store.load_briefs(conn, since, topic, status)`.

### Layer 3 — Leader Engine ✅ (newest)
- `backend/layer3_leader/` — load L2 `validated` briefs → **route each to leader(s)** by
  closed-vocab overlap (`route_brief_to_leaders`) → GPT-4o per-leader bundle → re-validate
  the speech via `ideology_check()` → SQLite `leader_briefs`.
- **Output bundle:** `positioning`, Tamil `speech_ta` + `speech_en_gloss`, 5 bilingual
  `talking_points`, `what_not_to_say`.
- **Routing is Layer 3's own concern** — `NarrativeBrief` carries no `relevant_leader`.
- Trigger: batch `pipeline.run()` **and** on-demand `pipeline.generate_one(brief_id, leader_id)`.
- Seed profiles (post-2026 opposition roles): `mk_stalin`, `udhayanidhi_stalin`, `kanimozhi`,
  `duraimurugan` (`layer3_leader/profiles/*.json`).
- Scripts: `run_leader.py`, `inspect_leader_brief.py`.
- **Tests:** 10/10 offline pass. Pipeline verified end-to-end (load → route → store →
  manifest); the live GPT call is currently blocked by an OpenAI quota issue (see Blockers).

### Shared infrastructure ✅
- `backend/common/` — `config.py` (settings + `.env` loader), `llm_clients.py` (OpenAI +
  Gemini/Vertex + embeddings), `vocab.py` (`POLICY_AREAS` closed vocab).
- `backend/config/` — `settings.yaml` (all models/paths; `layer1/2/3` blocks),
  `sources.yaml`, `topics.yaml`.
- Conventions across all layers: config-driven models/paths, closed-vocab tags, SQLite
  JSON-in-TEXT stores, deterministic ids (idempotent re-runs), per-item error isolation,
  per-run manifests, hard LLM timeouts + retry + JSON salvage.

---

## What still has to be done

### Blockers (fix first)
1. **OpenAI quota** — the configured key returns `429 insufficient_quota`. This blocks every
   GPT-4o call (Layer 2 brief generation, Layer 3 leader bundles). Restore billing/quota, or
   switch `layer2.generation.model` / `layer3.generation.model` to a funded provider.
2. **Tamil quality gate not yet exercised** — the roadmap's make-or-break (natural political
   Tamil in speeches) can't be reviewed until live generation runs. Use
   `inspect_leader_brief.py` to eyeball `speech_ta` vs `speech_en_gloss` once unblocked.

### Layer 1 hardening
- Replace/repair the disabled Tamil feeds (BBC Tamil `feeds.bbci.co.uk/tamil/rss.xml` is a
  known-working fallback); re-enable once a clean URL is verified.
- Run ingestion at real volume (currently only 5 articles) so L2/L3 have a real corpus.
- Decide on social access (X paid tier / YouTube Data API) before enabling those fetchers.

### Layer 3 follow-ups
- Expand leader roster beyond the 4 seed profiles (roadmap suggests 10–15).
- Optionally let profile fields (`recent_speeches`, approval/media tone) be populated from
  Layer 1/4 data instead of hand-authored.

### Layer 4 — Social Intelligence ✅ (built; live run pending creds)
- `backend/layer4_social/` — YouTube/X/Reddit fetchers + store + pipeline (was already built);
  the **sentiment** and **spike** stages are now implemented (no longer no-op stubs):
  - `sentiment.py` — two-pass Tamil sentiment (Gemini translate → GPT-4o classify, batched) →
    per-(topic, 24h window) `SentimentSnapshot`; reuses Layer 0 `normalize_topic` + Layer 1
    `DMK_STANCES` closed vocab. Writes canonical topic tags back onto posts.
  - `spike.py` — rolling-baseline (`baseline_window_days` / `volume_multiplier`) anomaly →
    `EmergingNarrative`, cross-referenced against Layer 2 (`related_brief_id` null = uncovered =
    actionable).
  - `store.get_social_context(topic)` — the feedback read path for L2/L3 (wiring into their
    prompts is a deliberate follow-up).
- **API**: `GET /api/social/snapshots`, `GET /api/social/narratives`, `POST /api/social/run`
  (run-lock `"social"`). `layer4_status` is honest: `not_built | empty | ready`.
- **Frontend**: real Social Pulse page (sentiment cards + emerging-narrative list); keeps the
  honest empty-state.
- **Tests**: `tests/test_stages.py` (aggregation + spike math) — offline suite 27/27 pass.
- **Pending live run**: add `REDDIT_CLIENT_ID/SECRET` + `YOUTUBE_API_KEY` to `backend/.env` and
  restore OpenAI quota, then `python -u backend/scripts/run_social.py --all`. X stays disabled.

### Cross-cutting (not built)
- **API layer** `backend/api/` — FastAPI exposing each layer + the combined output bundle
  (the roadmap calls for WebSocket streaming to the UI). Nothing serves over HTTP today.
- **Frontend** `frontend/` — dark "war-room" UI (live feed, active-engine stream, social
  pulse, ideology-validated output bundle, leader selector). Currently a README placeholder.
- **Version control** — the repo is **not a git repo**; no history. Consider `git init`.

---

## How to run (from repo root, with the venv active)

```bash
# Layer 1 — ingest news
python -u backend/scripts/run_ingestion.py

# Layer 2 — generate narrative briefs
python -u backend/scripts/run_narrative.py

# Layer 3 — generate leader bundles
python -u backend/scripts/run_leader.py                          # batch (route all validated briefs)
python -u backend/scripts/run_leader.py --brief <evt_id> --leader mk_stalin   # on-demand
python -u backend/scripts/run_leader.py --list-leaders
python -u backend/scripts/inspect_leader_brief.py --leader mk_stalin

# Tests (offline)
cd backend && python -m pytest          # integration tests need API quota + corpus
```

---

## Roadmap / build order
`docs/roadmap.md` (21-day plan), `docs/idea.md` (vision), `backend/ARCHITECTURE.md`
(layer contracts). **Next layer in sequence: Layer 4 (Social Intelligence)** — but the
practical next step is restoring OpenAI quota and running Layers 1–3 at volume to validate
real output quality.
