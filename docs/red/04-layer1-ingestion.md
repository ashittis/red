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
