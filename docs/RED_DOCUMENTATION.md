# RED — Complete System Documentation

_Single-file compilation of docs/red/ — as-built reference, generated from the running code._

---

# RED — System Documentation

**RED** is an agentic AI **operating system for political strategy**, built for the
DMK (Dravida Munnetra Kazhagam) in Tamil Nadu. It turns the raw flow of political
information — news, events, social chatter — into **coordinated, ideology-consistent
strategic action**, without replacing the human strategist at the centre.

This folder documents **what RED actually is and how it works today** — grounded in
the running code, not the aspirational pitch.

## Read in this order

| # | Doc | What it covers |
|---|---|---|
| 01 | [Overview & Business Purpose](01-overview-and-business.md) | What RED is, who uses it, the value, the one-line pitch |
| 02 | [Architecture](02-architecture.md) | The 5-layer stack, data flow, cross-layer contracts, tech stack |
| 03 | [Layer 0 — Ideology Engine](03-layer0-ideology.md) | The always-on DMK ideology validator (the moat) |
| 04 | [Layer 1 — Ingestion Engine](04-layer1-ingestion.md) | News → DMK-tagged intelligence |
| 05 | [Layer 2 — Narrative Engine](05-layer2-narrative.md) | Events → DMK strategic briefs |
| 06 | [Layer 3 — Leader Engine](06-layer3-leader.md) | Briefs → per-leader speeches & talking points |
| 07 | [Layer 4 — Social Intelligence](07-layer4-social.md) | Voter sentiment & emerging-narrative spikes |
| 08 | [API & War-Room UI](08-api-and-frontend.md) | FastAPI backend + React dashboard |
| 09 | [Operations & Current Status](09-operations-and-status.md) | How to run it, what's built vs deferred |

## The system in one diagram

```
        ┌──────────────────────────────────────────────────────────┐
        │  WAR-ROOM UI (React)  ◀──▶  API (FastAPI, bearer auth)     │
        └──────────────────────────────────────────────────────────┘
                                     │
   Layer 4  Social Intelligence  ─ voter sentiment & spikes ─┐
   Layer 3  Leader Engine        ─ per-MLA speech + tactics  │  every layer
   Layer 2  Narrative Engine     ─ event → DMK brief         │  validates through
   Layer 1  Ingestion Engine     ─ news → DMK-tagged context │  Layer 0
   Layer 0  Ideology Engine      ─ DMK's documented doctrine ◀┘  (ideology_check)
```

## Current political reality encoded in the system
RED is built for the **post-2026** Tamil Nadu landscape: **DMK is in OPPOSITION**;
**TVK (Vijay) governs** as the administration. Every generative prompt (Layers 2 & 3)
reasons from DMK's opposition posture — holding the TVK government to account and
rebuilding toward the next election. AIADMK and BJP remain the conventional rivals.

## One-line pitch
> RED is an agentic political operating system — ideology, ingestion, narrative,
> leadership, and social-intelligence engines working together to convert political
> information into coordinated strategic action, helping a party think faster, test
> deeper, and decide better without replacing the strategist.


---

# 01 — Overview & Business Purpose

## What RED is
RED is an **agentic intelligence platform for political strategy**. It is *not* a
content generator and *not* a campaign-automation toy. It is the **decision,
narrative, leadership, and intelligence operating layer** that sits underneath a
party's strategy operation — the system a strategy team uses to **think, test, and
coordinate before they act**.

The core bet: a political strategy operation already has what AI can't replicate —
field intelligence, political judgment, constituency understanding, leadership
relationships, and cultural/regional context. RED doesn't replace any of that. It
becomes the **intelligence layer that makes those existing capabilities faster,
deeper, and more coordinated**.

## The business problem it solves
A modern party drowns in political information — dozens of news outlets (Tamil +
English), social chatter, opposition moves, policy shifts — and must respond in
**hours**, ideologically consistent, leader-specific, and tested against opposition
attack. Today that takes multiple teams several days and is done by disconnected
people. RED compresses that to **minutes**, as one coordinated, ideology-checked
process.

| Capability | Without RED | With RED |
|---|---|---|
| Read the political world | Many analysts, slow, partial | Layer 1 ingests + DMK-tags news continuously |
| "What does this event mean for us?" | Consultants, days | Layer 2 produces a DMK-framed brief in minutes |
| "What should *this* leader say?" | Generic talking points | Layer 3 generates leader-specific speech + tactics |
| "What are voters actually saying?" | No team can process the volume | Layer 4 tracks sentiment + emerging spikes |
| "Is this on-message ideologically?" | Human gut-check, inconsistent | Layer 0 validates every output against 75 yrs of doctrine |

## Who uses it
A **single strategy team** (internal tool). One shared access token gates a
**war-room dashboard**. The strategist stays the decision-maker; RED provides more
context, more simulation, more institutional memory, and more leverage.

## Why DMK specifically (the moat)
DMK has **75+ years of documented ideology** — Dravidian-movement philosophy,
Periyar's rationalism, Annadurai, Kalaignar's corpus, M.K. Stalin's governance
record. That corpus is extraordinary and *trainable* in a way a generic party's
never could be. RED's **Layer 0 (Ideology Engine)** is built on it — the competitive
moat that makes every recommendation ideologically consistent.

Two hard, DMK-specific requirements shape the whole system:
- **Tamil-primary, bilingual.** Speeches, news, and voter sentiment are mostly in
  Tamil. Every layer handles Tamil as a first-class language, not an afterthought.
- **Constituency-level granularity.** What matters in one constituency differs from
  another. Leader profiles and enrichment carry constituency tags.

## The operating model
```
Traditional:  Research → Consultants → Campaign → Execution

RED-enabled:  Research → RED intelligence layer → Strategy team
              → Leader decisions → Execution → Continuous learning
```

## Status in one line
**Layer 0 is complete and validated** (11,913 ideology positions, 20/20 acceptance).
**Layers 1–3 are built end-to-end.** **Layer 4 ingests social posts; its sentiment +
spike analysis are deferred stubs.** A **FastAPI backend + React war-room UI** tie it
together. See [09 — Operations & Status](09-operations-and-status.md) for the precise
built-vs-deferred breakdown.


---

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


---

# 03 — Layer 0: Ideology Engine

**The moat.** An always-on service that checks any proposed political communication
against DMK's documented 75-year ideology and returns an **alignment verdict**. Every
other layer calls it before trusting an outward-facing output.

## Business purpose
Make sure **nothing RED produces contradicts DMK's identity**. It answers: *"Is this
statement consistent with what DMK has always stood for — and if not, which specific
documented position does it violate?"* It is the institutional memory that compounds.

## The atomic unit: `PositionStatement`
Every piece of the corpus is one extracted DMK political position
(`backend/layer0_ideology/schema.py`):

| Field | Meaning |
|---|---|
| `id` | deterministic hash of (source + topic + position) → idempotent |
| `topic` | normalized canonical topic id |
| `position` | the stance, **paraphrased in English** (never long verbatim) |
| `position_original_language` | short Tamil fragment if politically significant |
| `strength` | `core` / `stated` / `implied` — how binding (drives validation severity) |
| `policy_areas` | from the closed `POLICY_AREAS` vocab |
| `source_type` | manifesto / speech / policy_doc / foundational_ideology / literature / … |
| `source_title`, `source_excerpt`, `source_language` | provenance (short, paraphrased) |
| `source_confidence`, `source_authority` | 0–1 trust weights by tier |
| `speaker`, `year`, `constituency_relevance` | attribution + locality |
| `ideology_version`, `superseded_by`, `active` | versioning / lifecycle |

## How `ideology_check()` works
`ideology_check(proposed_text, topic_hint=None)`:
1. Embed the text with **both** the OpenAI English embedder and the local Tamil e5
   embedder.
2. Query **both** ChromaDB collections (`positions_en`, `positions_multi`), merge &
   dedupe by id, keep the top-5 nearest positions. (Querying both means a Tamil-sourced
   position can surface even for English input.)
3. Send those retrieved positions + the proposed text to the **GPT-4o judge** (with a
   Gemini fallback if OpenAI quota is exhausted).
4. Return a verdict dict:
   ```json
   {
     "verdict": "aligned | partially_aligned | misaligned",
     "confidence": 0.0-1.0,
     "conflicting_position_id": "pos_… | null",
     "explanation": "names the contradicted position if misaligned",
     "core_position_violated": true|false,
     "retrieved_positions": [ … ],
     "latency_seconds": 1.2,
     "judge_model": "gpt-4o"
   }
   ```
If nothing relevant is retrieved, it returns a **low-confidence "aligned"** with an
honest "corpus may not cover this yet" — it never fabricates a verdict.

**Resilience:** if the English embedder fails (e.g. OpenAI down), retrieval falls back
to the local e5 multilingual collection only — the check degrades gracefully instead of
failing.

## The corpus today
**11,913 embedded positions** across a tiered, authority-weighted source base:

| Tier | Authority | Sources ingested | Positions |
|---|---|---|---|
| **A** Core doctrine | 1.0 | 4 manifestos (2021/24/26, EN+TA), Governor's Address ×3, 7 dept policy notes | ~7,350 |
| **B** Leadership/practice | 0.8 | 3 TN budget speeches | ~1,936 |
| **C** Foundational philosophy | 0.6 | Periyar Collected Works, Anna's books, Kalaignar (Nenjukku Needhi, Kuraloviyam) | ~2,625 |
| **D** Literary/contextual | 0.3 | (folded into C — Kalaignar literary works) | — |

Two extraction modes by source type:
- **Policy docs** (manifestos, speeches) → dense, per-position extraction; `core`
  reserved for foundational pillars only.
- **Books / founders' writings** → **sparse thematic** extraction (themes only, never
  `core`, low authority) so a 400-page novel doesn't flood the corpus.

See [09 — Operations](09-operations-and-status.md) and `backend/data/corpus/REPORT.md`
for the full source inventory + the `missing_sources.csv` of items that couldn't be
legally/publicly obtained.

## How the corpus was built (the pipeline)
```
acquire (download / Gemini-OCR / archive.org harvest)
  → prepare_drops.py  (folder→type, Tamil auto-OCR, metadata)
  → run_corpus.py     (chunked thematic/dense extraction → embed into ChromaDB)
```
Hardened with timeout + retry + JSON-salvage; a **skip-extraction fast path** re-embeds
existing extractions instantly on recovery; everything idempotent by deterministic id.

## Quality gate (Phase 0 exit)
A **20-statement acceptance test** (`backend/tests/test_ideology_check.py`) — 10
statements that should be `aligned`, 10 that should be `misaligned`, grounded in the
real corpus. **Currently 20/20 passing.** This is the formal sign-off that downstream
layers can safely build on Layer 0.

## Why it's the foundation
Because every layer above calls `ideology_check()`, the corpus growing only *improves*
quality — it never changes the interface. That's what let Layers 1–4 be built in
parallel against a frozen contract.


---

# 04 — Layer 1: Ingestion Engine

**Pull the raw world in and DMK-tag it at the door**, so every downstream layer reasons
on pre-tagged intelligence instead of raw news.

## Business purpose
No human team can read every Tamil + English outlet continuously and consistently tag
each story for DMK relevance, stance, opposition angle, and affected constituencies.
Layer 1 does exactly that — turning a firehose of news into a structured, queryable,
ideology-aware feed.

## Sources (`backend/config/sources.yaml`)
**Enabled RSS feeds:**
- `the_hindu_tn` — The Hindu, Tamil Nadu (English)
- `hindu_tamil` — The Hindu Tamil edition (Tamil)
- `bbc_tamil` — BBC Tamil (Tamil)
- `manual_field` — analyst field-intel submissions (JSON)

**Disabled (feed verification pending):** New Indian Express TN, Dinamani, Dinamalar,
Vikatan, Murasoli. (Social sources — KTV YouTube, X, r/tamilnadu — belong to Layer 4.)

## The pipeline (`pipeline.py`)
`fetch → idempotency check → semantic dedup → translate → DMK-enrich → store`

1. **Fetch** (`fetchers/rss_media.py`) — `feedparser` pulls up to 25 items/feed (30s
   timeout). Extracts title, URL, body (HTML-stripped), published time. Per-entry error
   isolation.
2. **Idempotency** — `store.seen(id, content_hash)` skips unchanged articles already
   stored.
3. **Semantic dedup** (`dedup.py`) — the *same story across outlets* is collapsed:
   - Embed title + first 1000 chars with the local multilingual **e5** model.
   - Cosine ≥ **0.88** (config `layer1.dedup.similarity_threshold`) **and** within a
     **48-hour** window → linked; union-find clusters them.
   - Canonical = longest body (most complete), tie-broken by earliest publish.
   - On embedding failure → falls back to exact-id dedup.
4. **Translate** (`translate.py`) — Tamil/mixed → English via **Gemini 2.5-flash**
   (temp 0, faithful-translation prompt, preserves named entities). English passes
   through. Only canonical (non-duplicate) items are translated.
5. **DMK enrichment** (`enrich.py`) — one **Gemini 2.5-flash** JSON call produces the
   DMK metadata (see below).
6. **Store** (`store.py`) — upsert into `data/ingested/ingested.db`, table `articles`.
   A per-run manifest (`data/ingested/manifest/run_*.json`) logs stage counts.

## DMK-aware enrichment (the core value)
The enrichment prompt ("senior political-intelligence analyst for DMK") returns, per
article:

| Field | Meaning |
|---|---|
| `dmk_relevance_score` | 0–1: how squarely this is DMK politics (a noise gate) |
| `dmk_stance` | `opportunity` / `neutral` / `risk` for DMK |
| `salience` | `high` if it touches a Dravidian-core theme or major leader, else `general` |
| `policy_areas` | subset of the closed `POLICY_AREAS` vocab |
| `topic_tags` | free topics normalized to canonical `topics.yaml` ids (`topics_unmatched` flags gaps) |
| `opposition_beneficiary` | which rival gains: `AIADMK` / `BJP` / **`TVK`** / `others` / `none` |
| `constituency_tags` | TN constituencies / places mentioned |
| `relevant_leader` | the single DMK leader most concerned (e.g. "M.K. Stalin") |
| `dmk_framing` | **one sentence**: the proposed DMK public positioning/critique |

> `TVK` is in the opposition-beneficiary vocab because of the **post-2026 reality** —
> TVK now governs, so an event helping the administration is a distinct signal.

## The Layer 1 → Layer 0 hand-off
If `dmk_relevance_score ≥ 0.5`, Layer 1 calls
`ideology_check(dmk_framing, topic_hint=…)` and stores the **full verdict** on the
article (`ideology` field). This is **precomputed context, not a gate** — the article is
marked `ready` regardless; Layer 2 inherits the verdict for free. Below the threshold,
the item is `filtered` (kept for audit, not passed downstream).

## Output: `IngestedArticle`
Persisted with provenance (id, source, title, raw_text, content_hash, url, published_at),
lifecycle (`status`: raw→deduped→translated→ready|filtered, `dedup_cluster_id`,
`translated_text`), all enrichment fields above, the Layer 0 `ideology` verdict, and meta
(models used, `ideology_version`, `enriched_at`).

## Reliability
Per-item error isolation, JSON-salvage on truncated enrichment, translation-failure
fallback to raw text, deterministic ids + upsert. Config under `layer1:` in
`settings.yaml`.

## In the UI
The **Live Feed** page (`/live`) lists ready articles — title, source, published time,
DMK-relevance %. Triggered by `POST /api/ingestion`… (run via the Layer 1 pipeline).


---

# 05 — Layer 2: Narrative Engine

**The event-to-strategy converter.** It answers the one question a strategist asks of
any development: *"What does this mean for DMK, and what should we say?"* Its output is
the **Brief** — the strategic core of RED.

## Business purpose
Raw news isn't strategy. Layer 2 reads the DMK-tagged articles from Layer 1, groups
related ones into a single **event**, and produces a **DMK-framed 3-part strategic
brief** — fast, consistent, and pre-checked against DMK doctrine. This is the work that
normally takes consultants days.

## Step 1 — cluster articles into Events (`cluster.py`)
`cluster_events(articles, window_hours=72, top_k=5)`:
- Two `ready` articles are **linked** if they share a Layer 1 `dedup_cluster_id`
  (same story) **or** share a `topic_tag`, **and** fall within **72 hours**.
- **Union-find** merges links into connected components — each component is one Event.
- Each Event carries: `primary_topic` (most frequent), the **top-5** most DMK-relevant
  members, and **aggregate signal** over *all* members (max salience, max relevance,
  unioned opposition_beneficiary / policy_areas / constituency_tags), plus the time
  window. Events are transient (never stored).

**Significance gate** (cheap, pre-LLM): an event qualifies if `agg_relevance ≥ 0.6`
(or, if `require_high_salience` is on, only `salience == high` events). Non-significant
events never reach the (expensive) generation model.

## Step 2 — generate the 3-part brief (`narrative.py` + `prompts.py`)
A single **GPT-4o** call (fallback Gemini 2.5-flash on quota; temp 0.3) over a context
block built from the event's top members. The system prompt is **permanently
DMK-framed** and encodes the post-2026 reality (DMK in opposition; TVK governs; reason
as a DMK strategist, never a neutral analyst).

The brief has exactly three parts:

| Part | What it is |
|---|---|
| **`significance`** | ~2 paragraphs: what happened and why it matters *to DMK as the opposition* — the real stakes, not a neutral summary |
| **`recommended_frame`** | `{ "ta": "<one crisp Tamil line DMK should say publicly>", "en": "<English gloss>" }` — natural political Tamil, the actual messaging |
| **`opposition_risk`** | ~1 paragraph: how adversaries respond — the **governing TVK administration** explicitly, plus AIADMK and BJP |

Plus `policy_areas` coerced to the closed vocab.

## Step 3 — validate the frame through Layer 0
The brief's `recommended_frame` (its *own invented* outward claim) is passed to
`ideology_check(frame_en, topic_hint=primary_topic)`. The verdict sets the brief's
**status**:
- **`validated`** — verdict `aligned` and no `core_position_violated`.
- **`flagged`** — errored, `misaligned`, or a **core** DMK position violated → routed
  to human review, **not** auto-published.

This is the key quality gate: Layer 2 checks the line *it itself wrote*, so a brief can
never quietly recommend something off-doctrine.

## Output: `NarrativeBrief`
Stored in `data/narratives/narratives.db` (table `briefs`, idempotent by id derived
from topic + article_ids). Carries identity/provenance (topics, article_ids,
source_names, n_articles, window), aggregate signal (salience, agg_relevance,
opposition_beneficiary, policy_areas, constituency_tags), the three brief parts, the
Layer 0 `ideology` verdict, `status`, and meta (generation_model, ideology_version,
created_at). A per-run manifest logs counts (events, gated_out, generated, flagged,
failed).

## In the UI
The **Briefs** page (`/briefs`) shows briefs in two columns — **Needs Review**
(flagged) vs **Validated** — with a "High salience" filter and a detail modal (full
significance, the ideology verdict + confidence, source articles, frame). A "Run briefs"
button triggers `POST /api/briefs/run`. The **Dashboard** headline — *"X% of briefs
validated against DMK ideology"* — comes straight from these statuses.

## Config (`layer2:` in settings.yaml)
generation `gpt-4o` (+ `gemini-2.5-flash` fallback), cluster window 72h / top_k 5,
significance `min_relevance 0.6`, store path `data/narratives/narratives.db`.


---

# 06 — Layer 3: Leader Engine

**From strategy to a specific leader's voice.** Layer 2 says what an event means for
DMK; Layer 3 says **what a particular leader should actually say and do about it** — in
their own style, in Tamil, validated against doctrine.

## Business purpose
Generic talking points are useless. A statesmanlike line for M.K. Stalin is wrong for
the combative youth register of Udhayanidhi, or the literary, rights-focused voice of
Kanimozhi. Layer 3 gives **each leader a dedicated intelligence layer** that turns a
validated brief into a ready-to-use, leader-specific output bundle.

## Leader profiles (`backend/layer3_leader/profiles/`)
Four hand-authored profiles (JSON), each with `name`, `role`, `constituency`,
`communication_style` (tone, language mix, signature phrases, **avoids**),
`focus_areas`, `policy_areas` (closed vocab), `topics` (canonical), `approval_indicators`:

| Leader | Role (post-2026) | Voice |
|---|---|---|
| **M.K. Stalin** | Leader of the Opposition; DMK President | Statesmanlike, measured, invokes Kalaignar/Dravidian legacy |
| **Udhayanidhi Stalin** | Deputy Gen-Sec; MLA Chepauk | Youthful, direct, combative vs the TVK govt |
| **Kanimozhi** | Deputy Gen-Sec; MP Thoothukudi | Literary, bilingual, language & women's-rights focus |
| **Duraimurugan** | Gen-Sec; MLA Katpadi | Veteran, organisational, Cauvery/water & cadre |

Each profile encodes **what the leader avoids** (e.g. Stalin avoids personal attacks on
Vijay's film career; Udhayanidhi avoids caste-specific language) — the model obeys these.

## Brief → leader routing (`profiles.py`)
`route_brief_to_leaders()` scores each (brief, profile) pair by **closed-vocab overlap**
— shared `policy_areas` + shared `topics` + constituency match. Pairs above
`min_overlap` (default 1) are ranked and generated. So a federalism/water brief routes
to Duraimurugan; an education/NEET brief to Udhayanidhi; a language brief to Kanimozhi.

## Generation (`leader_engine.py`)
`generate_leader_brief(brief, profile)` → one **GPT-4o** call (fallback Gemini
2.5-flash; temp 0.4). The system prompt is a **DMK speechwriter writing in ONE leader's
voice**, post-2026 opposition posture, obeying the leader's style + avoids. It produces
the **output bundle**:

| Output | What it is |
|---|---|
| `positioning` | 1 English paragraph: the strategic recommendation for this leader |
| `speech_ta` | ~300-word **Tamil** speech draft in the leader's natural register |
| `speech_en_gloss` | English gloss of the speech (so non-Tamil reviewers can check it) |
| `talking_points` | **5** bilingual points, each `{ "ta": …, "en": … }` |
| `what_not_to_say` | **2** English cautions — the danger box |
| `policy_areas` | closed-vocab tags |

## Validate the speech through Layer 0
The drafted **speech** (the outward-facing public utterance) is passed to
`ideology_check(speech_text, topic_hint=primary_topic)`. Verdict sets status:
`validated` (aligned, no core violation) or **`flagged`** (errored / misaligned / core
violation) → human review before anyone speaks it.

## Output: `LeaderBrief`
Stored in `data/leaders/leader_briefs.db` (idempotent by `brief_id + leader_id`).
Carries the brief link, leader identity, inherited signal (salience, policy_areas,
constituency_tags, opposition_beneficiary), the full output bundle, the Layer 0
`ideology` verdict, `status`, and meta. A per-run manifest logs routed/generated/flagged
counts.

## In the UI
- **Leaders** page (`/leaders`) — roster cards (name, role, "N briefs · 30d").
- **Leader detail** (`/leaders/:id`) — profile header, all-time validated/flagged
  counts, a list of recent leader-briefs, and a **Speech Panel**: positioning, the Tamil
  speech + English gloss, talking points, and the red **"what NOT to say"** box.
- `POST /api/leaders/run` (batch) and `POST /api/leaders/run-one` (one brief → one
  leader, on demand for a strategist).

## Config (`layer3:` in settings.yaml)
generation `gpt-4o` (+ fallback), speech `target_words 300` / `n_talking_points 5` /
`n_what_not_to_say 2`, routing `min_overlap 1`, store `data/leaders/leader_briefs.db`.


---

# 07 — Layer 4: Social Intelligence

**What Tamil Nadu voters are actually saying** — and which conversations are spiking
that no brief covers yet. This is the real-time voter-pulse layer.

> ⚠️ **Current status:** the **fetch → store** spine is built and live. The
> **sentiment analysis** and **spike detection** stages are **deferred stubs** (no-op)
> — their full logic is written and configured but not yet executing (originally
> blocked on OpenAI quota). So today Layer 4 collects posts but does not yet produce
> sentiment snapshots or emerging-narrative spikes. The UI shows this honestly
> ("No snapshots yet").

## Business purpose
No human team can read the volume of Tamil political social chatter. Layer 4 is designed
to surface, in near-real-time: **how voters feel** about each topic, **which way DMK
should read it** (opportunity/risk), and — most actionably — **topics spiking in volume
that Layer 2 hasn't briefed**, i.e. "voters are talking about something we have no line
on yet."

## Sources (`backend/config/sources.yaml`, `sources.py`, `fetchers/`)
| Source | Platform | Auth | Cost model |
|---|---|---|---|
| `ktv_youtube` — Kalaignar TV | YouTube Data API v3 | `YOUTUBE_API_KEY` | free quota (~10k units/day) |
| `twitter_x` — DMK/Stalin/TVK/AIADMK queries | X official API | `X_BEARER_TOKEN` | **pay-per-read (~$0.005)** — hard ceiling |
| `reddit_tamilnadu` — r/tamilnadu | Reddit (PRAW, read-only) | client id/secret | free/cheap |

Each fetcher pulls posts **and** comments, normalizes to a `SocialPost` (deterministic
id, source, raw_text, language, posted_at, author_handle, engagement_count), with
per-item error isolation.

**X cost circuit-breaker** (`x_fetcher.py`): a `within_budget()` check against an
`x_read_counter` table keyed by billing month (`YYYY-MM`). It re-checks **after every
page** and halts mid-run if `layer4.x.monthly_read_ceiling` (default 5000 ≈ $25/mo) is
hit. Fail-safe: ceiling ≤ 0 → fetch nothing.

## The pipeline (`pipeline.py`)
`fetch → store → [sentiment: deferred] → [spike: deferred]`

1. **Fetch** (`_gather`) — enabled sources, per-source isolation → `list[SocialPost]`.
2. **Store** (`_process`) — idempotent upsert into `data/social/social.db` table
   `social_posts`. Manifest logs fetched/stored/skipped/failed.
3. **Sentiment** (`_sentiment_stage` → `sentiment.py`) — **DEFERRED STUB.**
4. **Spike** (`_spike_stage` → `spike.py`) — **DEFERRED STUB.**

## Designed sentiment logic (when enabled) — two-pass Tamil
- **Pass 1 — translate:** batch non-English posts → English via **Gemini 2.5-flash**
  (cheap, deterministic). Failure → use raw text.
- **Pass 2 — classify:** batch via **GPT-4o** (fallback Gemini). Per post →
  `sentiment` (`positive/negative/neutral/mixed`), canonical `topics` (via
  `normalize_topic`), an ≤8-word paraphrased `theme` (never a verbatim quote), and
  `dmk_stance` (`opportunity/neutral/risk` — Layer 1's exact vocab).
- **Aggregate** posts by topic over a 24h window into a **`SentimentSnapshot`**:
  `sentiment_distribution` (counts), modal `dmk_stance`, top dominant themes, sample
  post ids.

## Designed spike logic (when enabled) — rolling baseline
`run_spike()` compares last-24h volume per topic against a trailing **7-day** baseline.
If `current > baseline_per_day × 2.5` (and ≥ 3 posts), it emits an **`EmergingNarrative`**.
Crucially, it **cross-references Layer 2 briefs**: if no validated brief covers that
topic, `related_brief_id = null` — **the actionable signal**: "this is spiking and we
have no line on it."

## Storage
`data/social/social.db` (WAL): tables `social_posts`, `sentiment_snapshots`,
`emerging_narratives`, `x_read_counter`. All ids deterministic (idempotent). A
`get_social_context(topic)` helper is the contract for feeding social signal back into
Layers 2/3 (deferred until sentiment/spike run).

## In the UI
**Social Pulse** page (`/social`) reads `/api/social/snapshots` + `/api/social/narratives`
and renders an **honest three-state** view:
- **`empty`** (current) — "Layer 4 is live but no sentiment snapshots yet. Add
  social-source credentials and run a social pass to populate this view."
- **`ready`** — KPI cards (topics tracked, posts analyzed, emerging spikes, uncovered
  spikes), an emerging-narratives table (with Uncovered/Briefed badges), and
  per-topic sentiment-snapshot cards (stacked sentiment bar + dmk_stance badge +
  dominant themes).
- **`not_built`** — should not happen once tables exist.

It **never fabricates** sentiment numbers — an empty layer reads as empty.

## Config (`layer4:` in settings.yaml)
fetch limits per platform; `x.monthly_read_ceiling 5000`; sentiment
`translate gemini-2.5-flash` / `classify gpt-4o`, `window_hours 24`; spike
`baseline_window_days 7` / `volume_multiplier 2.5`; store `data/social/social.db`.


---

# 08 — API & War-Room UI

The backend exposes the layers over **FastAPI**; the **React war-room dashboard** is
how a strategist actually uses RED.

## API — auth & safety
- **Bearer-token auth** (`backend/api/auth.py`): every route except `/health` requires
  `Authorization: Bearer <token>`, matched against `API_AUTH_TOKEN` in `backend/.env`.
  Missing/wrong token → **401**; missing server config → 500 (loud-fail, never
  allow-all).
- **Run lock** (`run_lock.py`): a per-layer `threading.Lock`. Only one pipeline run per
  layer at a time; a second concurrent `/run` → **409 Conflict**.
- **Per-request DB connections** (`deps.py`): a generator dependency per layer that
  connects, `init_db()`s, yields, and closes. Connections use
  **`check_same_thread=False` + WAL + busy_timeout** so FastAPI's threadpool can close a
  connection on a different thread and concurrent dashboard requests don't collide.
  *(This was a real bug — concurrent panel loads 500'd until this fix.)*
- **CORS** allows the Vite dev origin (`:5173`); in dev, Vite proxies `/api` → `:8000`.
- `GET /health` → `{"status":"ok"}` (open, for liveness).

## API — routes
| Router | Method + path | Purpose |
|---|---|---|
| **Briefs** (L2) | `GET /api/briefs` | list briefs; filter `status` / `topic` / `limit` |
| | `GET /api/briefs/{id}` | one brief (404 if absent) |
| | `POST /api/briefs/run` | trigger Layer 2 pipeline (guarded) |
| **Leaders** (L3) | `GET /api/leaders` | roster + 30-day brief counts |
| | `GET /api/leaders/{id}` | profile + stats + recent leader-briefs |
| | `GET /api/leaders/{id}/briefs/{leader_brief_id}` | one leader-brief (speech bundle) |
| | `POST /api/leaders/run` | trigger Layer 3 batch (guarded) |
| | `POST /api/leaders/run-one` | route one brief → one leader on demand |
| **Ingestion** (L1) | `GET /api/ingestion/items` | ready articles (id, title, source, published, relevance) |
| **Social** (L4) | `GET /api/social/snapshots` | `{layer4_status, snapshots[]}` |
| | `GET /api/social/narratives` | emerging narratives |
| | `POST /api/social/run` | trigger Layer 4 (guarded) |
| **Pipeline runs** | `GET /api/pipeline-runs` | per-layer last-run summary (from manifests) |

`/run` endpoints wrap each layer's `pipeline.run()`. Read endpoints serialize the
layer's stored records via their `to_dict()`.

## Frontend — stack & auth
- **React 18 + TypeScript + Vite 5 + Tailwind 4**, Recharts (charts), Radix UI
  (primitives), Lucide (icons), react-router 6.
- **Token gate** (`TokenGate.tsx`): paste the shared bearer token → validated against
  `GET /api/briefs?limit=1` → stored in `localStorage` (`red_api_token`). Any 401
  later fires a `red-unauthorized` event → token cleared → back to the gate.
- **`api/client.ts`** attaches the token to every request; **`useApi<T>(path)`** is the
  fetch-with-state hook (data/loading/error/reload) used by every page.

## Frontend — pages (the war-room)
| Nav | Route | Shows | Calls |
|---|---|---|---|
| **Dashboard** | `/dashboard` | "% briefs validated" hero, KPI cards, briefs-per-day bar + status pie, recent briefs; "Run briefs" | `/api/briefs`, `/api/leaders`, `/api/pipeline-runs` |
| **Briefs** | `/briefs` | two columns Needs-Review vs Validated, high-salience filter, detail modal | `/api/briefs` |
| **Leaders** | `/leaders` | roster cards | `/api/leaders` |
| **Leader detail** | `/leaders/:id` | profile, validated/flagged counts, recent briefs, **Speech Panel** (positioning, Tamil speech + gloss, talking points, "what NOT to say") | `/api/leaders/{id}` (+ brief) |
| **Live Feed** | `/live` | ingested articles table (title, source, published, relevance %) | `/api/ingestion/items` |
| **Pipeline Runs** | `/runs` | 4 layer cards: item count, last run, ok/never-run | `/api/pipeline-runs` |
| **Social Pulse** | `/social` | sentiment snapshots + emerging narratives, or honest empty state | `/api/social/snapshots` + `/narratives` |
| **Settings** | `/settings` | masked token, dark-mode toggle, sign-out | — |

## Design principles in the UI
- **Honest states.** Loading → skeletons; empty → page-specific "nothing yet + how to
  populate it"; Layer 4 distinguishes `empty` (built, no data) from `not_built`. It
  **never shows placeholder/fake numbers**.
- **Status is first-class.** Briefs and leader-briefs surface `validated` vs
  `flagged (needs review)` everywhere, because human review of flagged outputs is part
  of the workflow, not an edge case.
- **Single-team tool.** One token, one process; concurrency guards + a thin, intentional
  surface rather than multi-tenant complexity.


---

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


---

